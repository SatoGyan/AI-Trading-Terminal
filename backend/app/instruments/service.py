import csv
import io
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.instrument import Instrument

KITE_MASTER_URL = "https://api.kite.trade/instruments"
ZERODHA_DEFAULT_INDEX_SYMBOLS = ("NIFTY 50", "NIFTY BANK")
INDEX_UNDERLYINGS = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX"}


INDEX_SYMBOL_ALIASES = {
    "NIFTY": ("NIFTY 50", "NIFTY"),
    "BANKNIFTY": ("NIFTY BANK", "BANKNIFTY"),
    "FINNIFTY": ("NIFTY FIN SERVICE", "FINNIFTY"),
    "MIDCPNIFTY": ("NIFTY MID SELECT", "MIDCPNIFTY"),
    "SENSEX": ("SENSEX",),
    "BANKEX": ("BANKEX",),
}
INDEX_UNDERLYINGS = set(INDEX_SYMBOL_ALIASES)


def _symbol_key(value: str) -> str:
    return "".join(character for character in value.upper() if character.isalnum())


def zerodha_default_index_mappings(rows) -> list[dict[str, int | str]]:
    """Build the standard NIFTY 50 and NIFTY BANK Kite subscriptions."""
    by_symbol = {
        _symbol_key(row.trading_symbol): row
        for row in rows
        if row.exchange.upper() == "NSE"
        and row.segment.upper() == "INDICES"
        and row.token > 0
    }
    mappings: list[dict[str, int | str]] = []
    for default_symbol in ("NIFTY 50", "NIFTY BANK"):
        row = by_symbol.get(_symbol_key(default_symbol))
        if row is not None:
            mappings.append({
                "token": row.token,
                "symbol": row.trading_symbol,
                "mapping": f"{row.token}:{row.trading_symbol}",
                "underlying": "NIFTY" if default_symbol == "NIFTY 50" else "BANKNIFTY",
            })
    return mappings


def zerodha_fno_feed_mappings(
    index_rows, equity_rows, fno_underlyings: set[str]
) -> tuple[list[dict[str, int | str]], list[str]]:
    """Build Kite subscriptions for all current F&O underlyings and index feeds."""
    index_by_symbol = {
        _symbol_key(row.trading_symbol): row
        for row in index_rows
        if row.exchange.upper() == "NSE"
        and row.segment.upper() == "INDICES"
        and row.token > 0
    }
    equity_by_symbol = {
        row.trading_symbol.upper(): row
        for row in equity_rows
        if row.exchange.upper() == "NSE"
        and row.instrument_type.upper() == "EQ"
        and row.token > 0
    }
    mappings: list[dict[str, int | str]] = []
    mapped: set[str] = set()
    used_tokens: set[int] = set()

    # Keep the two main index feeds available even when their options are absent.
    for default_symbol in ("NIFTY 50", "NIFTY BANK"):
        row = index_by_symbol.get(_symbol_key(default_symbol))
        if row is not None:
            mappings.append({
                "token": row.token,
                "symbol": row.trading_symbol,
                "mapping": f"{row.token}:{row.trading_symbol}",
                "underlying": "NIFTY" if default_symbol == "NIFTY 50" else "BANKNIFTY",
            })
            used_tokens.add(row.token)

    for underlying in sorted({item.strip().upper() for item in fno_underlyings}):
        if not underlying:
            continue
        row = None
        if underlying in INDEX_SYMBOL_ALIASES:
            for alias in INDEX_SYMBOL_ALIASES[underlying]:
                row = index_by_symbol.get(_symbol_key(alias))
                if row is not None:
                    break
        else:
            row = equity_by_symbol.get(underlying)

        if row is None:
            continue
        mapped.add(underlying)
        if row.token in used_tokens:
            continue
        mappings.append({
            "token": row.token,
            "symbol": row.trading_symbol,
            "mapping": f"{row.token}:{row.trading_symbol}",
            "underlying": underlying,
        })
        used_tokens.add(row.token)

    missing = sorted(
        {item.strip().upper() for item in fno_underlyings if item.strip()}
        - mapped
    )
    return mappings, missing


def _normalized_row(row: dict[str, str]) -> dict[str, str]:
    return {
        "".join(character for character in key.lower() if character.isalnum()): (
            value.strip() if isinstance(value, str) else ""
        )
        for key, value in row.items()
        if key is not None
    }


def _value(row: dict[str, str], *keys: str, default: str = "") -> str:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return default


def _parse_expiry(value: str) -> date | None:
    candidate = value.strip()
    if not candidate or candidate in {"0", "0000-00-00", "1970-01-01"}:
        return None
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(candidate, fmt).date()
        except ValueError:
            continue
    return None


def _decimal(value: str, default: str) -> Decimal:
    try:
        parsed = Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        return Decimal(default)
    return parsed if parsed.is_finite() else Decimal(default)


def parse_instrument_master(
    content: str,
    source: str = "ZERODHA",
    synced_at: datetime | None = None,
) -> list[dict]:
    if source.strip().upper() != "ZERODHA":
        raise ValueError("Only the Zerodha Kite instrument master is supported")
    if not content.strip():
        raise ValueError("Instrument master file is empty")

    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        raise ValueError("Instrument master header row is missing")
    headers = {
        "".join(character for character in field.lower() if character.isalnum())
        for field in reader.fieldnames if field
    }
    if "instrumenttoken" not in headers or not headers.intersection({"tradingsymbol", "symbol"}):
        raise ValueError("Instrument master header is missing required token/symbol columns")

    timestamp = synced_at or datetime.now(UTC)
    instruments: dict[tuple[str, int], dict] = {}
    for raw_row in reader:
        row = _normalized_row(raw_row)
        exchange = _value(row, "exchange").upper()
        token_text = _value(row, "instrumenttoken")
        symbol = _value(row, "tradingsymbol", "symbol")
        underlying = _value(row, "name", "underlying", "symbol").upper()
        if not underlying:
            match = re.match(
                r"^(BANKNIFTY|MIDCPNIFTY|FINNIFTY|NIFTY|SENSEX|BANKEX)", symbol.upper()
            )
            underlying = match.group(1) if match else symbol.upper()
        raw_type = _value(row, "instrumenttype", "type").upper()
        option_type = _value(row, "optiontype", "optt").upper()
        instrument_type = option_type if option_type in {"CE", "PE"} else raw_type
        if not exchange or not symbol or not underlying or not token_text:
            continue
        try:
            token = int(token_text)
        except ValueError:
            continue
        if token <= 0:
            continue
        lot_size = int(_decimal(_value(row, "lotsize", default="1"), "1"))
        tick_size = _decimal(_value(row, "ticksize", default="0.05"), "0.05")
        if lot_size <= 0:
            lot_size = 1
        if tick_size <= 0:
            tick_size = Decimal("0.05")
        instruments[(exchange, token)] = {
            "source": "ZERODHA",
            "exchange": exchange,
            "segment": _value(row, "segment", default=exchange).upper(),
            "token": token,
            "trading_symbol": symbol,
            "underlying": underlying,
            "instrument_type": instrument_type or "UNKNOWN",
            "expiry": _parse_expiry(_value(row, "expiry")),
            "strike": _decimal(_value(row, "strike"), "0"),
            "lot_size": lot_size,
            "tick_size": tick_size,
            "synced_at": timestamp,
        }
    parsed = list(instruments.values())
    if not parsed:
        raise ValueError("No valid Zerodha instrument rows were found in the master file")

    # Derivative "name" values are not a reliable canonical key across all
    # segments. Resolve the NFO underlying from the longest NSE EQ trading-symbol
    # prefix (and known index aliases), while retaining the provider name only
    # as a fallback when no exchange-symbol prefix matches.
    nse_equity_symbols = {
        row["trading_symbol"].upper()
        for row in parsed
        if row["exchange"] == "NSE" and row["instrument_type"] == "EQ"
    }
    known_underlyings = sorted(
        nse_equity_symbols | INDEX_UNDERLYINGS,
        key=len,
        reverse=True,
    )
    for row in parsed:
        if row["exchange"] != "NFO" or row["instrument_type"] not in {"CE", "PE", "FUT"}:
            continue
        trading_symbol = row["trading_symbol"].upper()
        match = next(
            (symbol for symbol in known_underlyings if trading_symbol.startswith(symbol)),
            None,
        )
        if match:
            row["underlying"] = match

    return parsed


async def _download_kite_master(api_key: str, access_token: str) -> str:
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        response = await client.get(
            KITE_MASTER_URL,
            headers={
                "X-Kite-Version": "3",
                "Authorization": f"token {api_key}:{access_token}",
            },
        )
        response.raise_for_status()
        return response.text


async def sync_instrument_master(
    db: AsyncSession,
    source: str,
    access_token: str,
    broker_api_key: str | None = None,
) -> dict[str, int | str]:
    if source.strip().upper() != "ZERODHA":
        raise ValueError("Only the Zerodha Kite instrument master is supported")
    if not broker_api_key:
        raise ValueError("Zerodha API key is not configured")
    timestamp = datetime.now(UTC)
    raw = await _download_kite_master(broker_api_key, access_token)
    rows = parse_instrument_master(raw, synced_at=timestamp)
    exchanges = sorted({row["exchange"] for row in rows})
    for start in range(0, len(rows), 500):
        statement = pg_insert(Instrument).values(rows[start : start + 500])
        statement = statement.on_conflict_do_update(
            constraint="uq_instruments_source_exchange_token",
            set_={
                key: getattr(statement.excluded, key)
                for key in (
                    "segment", "trading_symbol", "underlying", "instrument_type",
                    "expiry", "strike", "lot_size", "tick_size", "synced_at",
                )
            },
        )
        await db.execute(statement)
    await db.execute(
        delete(Instrument).where(
            Instrument.source == "ZERODHA",
            Instrument.exchange.in_(exchanges),
            Instrument.synced_at != timestamp,
        )
    )
    await db.commit()
    return {
        "source": "ZERODHA",
        "instrument_count": len(rows),
        "exchange_count": len(exchanges),
        "exchanges": ",".join(exchanges),
    }
