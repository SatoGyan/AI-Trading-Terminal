import csv
import io
import re
import zipfile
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


def zerodha_default_index_mappings(rows) -> list[dict[str, int | str]]:
    """Build default Kite index subscriptions from the synced NSE index rows."""
    by_symbol = {
        row.trading_symbol.upper(): row
        for row in rows
        if row.exchange.upper() == "NSE"
        and row.segment.upper() == "INDICES"
        and row.trading_symbol.upper() in ZERODHA_DEFAULT_INDEX_SYMBOLS
        and row.token > 0
    }
    return [
        {
            "token": by_symbol[symbol].token,
            "symbol": by_symbol[symbol].trading_symbol,
            "mapping": f"{by_symbol[symbol].token}:{by_symbol[symbol].trading_symbol}",
        }
        for symbol in ZERODHA_DEFAULT_INDEX_SYMBOLS
        if symbol in by_symbol
    ]


def zerodha_fno_feed_mappings(
    index_rows,
    equity_rows,
    fno_underlyings: set[str],
) -> tuple[list[dict[str, int | str]], list[str]]:
    """Build one Kite subscription list for index feeds and the synced F&O equity universe."""
    mappings = zerodha_default_index_mappings(index_rows)
    by_symbol = {
        row.trading_symbol.upper(): row
        for row in equity_rows
        if row.exchange.upper() == "NSE"
        and row.instrument_type.upper() == "EQ"
        and row.token > 0
    }
    mapped: set[str] = set()
    used_tokens = {int(item["token"]) for item in mappings}

    for underlying in sorted(fno_underlyings):
        name = underlying.strip().upper()
        if not name or name in INDEX_UNDERLYINGS:
            continue
        row = by_symbol.get(name)
        if row is None:
            continue
        if row.token in used_tokens:
            mapped.add(name)
            continue
        mappings.append(
            {
                "token": row.token,
                "symbol": row.trading_symbol,
                "mapping": f"{row.token}:{row.trading_symbol}",
                "underlying": name,
            }
        )
        used_tokens.add(row.token)
        mapped.add(name)

    expected = {item for item in fno_underlyings if item.upper() not in INDEX_UNDERLYINGS}
    missing = sorted(expected - mapped)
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
    formats = (
        "%Y-%m-%d",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y%m%d",
    )
    for date_format in formats:
        try:
            return datetime.strptime(candidate, date_format).date()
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
    source: str,
    fallback_exchange: str | None = None,
    synced_at: datetime | None = None,
) -> list[dict]:
    provider = source.strip().upper()
    if provider not in {"SHOONYA", "ZERODHA"}:
        raise ValueError("Unsupported instrument master provider")
    if not content.strip():
        raise ValueError("Instrument master file is empty")

    sample = content[:8192]
    delimiter = ","
    if provider == "SHOONYA":
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",|").delimiter
        except csv.Error:
            delimiter = "|"

    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValueError("Instrument master header row is missing")
    normalized_headers = {
        "".join(character for character in field.lower() if character.isalnum())
        for field in reader.fieldnames
        if field
    }
    token_headers = {"instrumenttoken", "token", "tk"}
    symbol_headers = {"tradingsymbol", "tsym", "symbol"}
    if not normalized_headers.intersection(token_headers) or not normalized_headers.intersection(
        symbol_headers
    ):
        raise ValueError(
            "Instrument master header is missing required token/symbol columns"
        )

    sync_timestamp = synced_at or datetime.now(UTC)
    instruments: dict[tuple[str, int], dict] = {}
    for raw_row in reader:
        row = _normalized_row(raw_row)
        exchange = _value(row, "exchange", "exch", default=fallback_exchange or "").upper()
        token_text = _value(row, "instrumenttoken", "token", "tk")
        symbol = _value(row, "tradingsymbol", "trading_symbol", "tsym", "symbol")
        underlying = _value(row, "name", "cname", "underlying", "symbol").upper()
        if not underlying:
            match = re.match(
                r"^(BANKNIFTY|MIDCPNIFTY|FINNIFTY|NIFTY|SENSEX|BANKEX)",
                symbol.upper(),
            )
            underlying = match.group(1) if match else symbol.upper()
        raw_type = _value(
            row, "instrumenttype", "instrument", "instname", "type"
        ).upper()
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
        lot_size = int(_decimal(_value(row, "lotsize", "lot_size", "ls", default="1"), "1"))
        tick_size = _decimal(
            _value(row, "ticksize", "tick_size", "ti", default="0.05"), "0.05"
        )
        if lot_size <= 0:
            lot_size = 1
        if tick_size <= 0:
            tick_size = Decimal("0.05")

        instrument = {
            "source": provider,
            "exchange": exchange,
            "segment": _value(row, "segment", default=exchange).upper(),
            "token": token,
            "trading_symbol": symbol,
            "underlying": underlying,
            "instrument_type": instrument_type or "UNKNOWN",
            "expiry": _parse_expiry(_value(row, "expiry")),
            "strike": _decimal(_value(row, "strike", "strikeprice"), "0"),
            "lot_size": lot_size,
            "tick_size": tick_size,
            "synced_at": sync_timestamp,
        }
        instruments[(exchange, token)] = instrument

    parsed = list(instruments.values())
    if not parsed:
        raise ValueError("No valid instrument rows were found in the master file")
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


async def _download_shoonya_master(exchange: str) -> str:
    url = SHOONYA_MASTER_URLS[exchange]
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()

    try:
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            files = [name for name in archive.namelist() if not name.endswith("/")]
            if not files:
                raise ValueError("Shoonya instrument master archive is empty")
            file_name = next(
                (name for name in files if name.lower().endswith(".txt")),
                files[0],
            )
            raw = archive.read(file_name)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Invalid Shoonya {exchange} instrument master archive") from exc
    return raw.decode("utf-8-sig", errors="replace")


async def sync_instrument_master(
    db: AsyncSession,
    source: str,
    access_token: str,
    broker_api_key: str | None = None,
) -> dict[str, int | str]:
    provider = source.strip().upper()
    sync_timestamp = datetime.now(UTC)
    if provider == "ZERODHA":
        if not broker_api_key:
            raise ValueError("Zerodha API key is not configured")
        raw = await _download_kite_master(broker_api_key, access_token)
        rows = parse_instrument_master(raw, provider, synced_at=sync_timestamp)
        exchanges = sorted({row["exchange"] for row in rows})
    elif provider == "SHOONYA":
        rows = []
        exchanges = list(SHOONYA_MASTER_URLS)
        for exchange in exchanges:
            raw = await _download_shoonya_master(exchange)
            rows.extend(
                parse_instrument_master(
                    raw,
                    provider,
                    fallback_exchange=exchange,
                    synced_at=sync_timestamp,
                )
            )
    else:
        raise ValueError("Unsupported broker for instrument master sync")

    for start in range(0, len(rows), 500):
        batch = rows[start : start + 500]
        statement = pg_insert(Instrument).values(batch)
        statement = statement.on_conflict_do_update(
            constraint="uq_instruments_source_exchange_token",
            set_={
                key: getattr(statement.excluded, key)
                for key in (
                    "segment",
                    "trading_symbol",
                    "underlying",
                    "instrument_type",
                    "expiry",
                    "strike",
                    "lot_size",
                    "tick_size",
                    "synced_at",
                )
            },
        )
        await db.execute(statement)

    await db.execute(
        delete(Instrument).where(
            Instrument.source == provider,
            Instrument.exchange.in_(exchanges),
            Instrument.synced_at != sync_timestamp,
        )
    )
    await db.commit()
    return {
        "source": provider,
        "instrument_count": len(rows),
        "exchange_count": len(exchanges),
        "exchanges": ",".join(exchanges),
    }
