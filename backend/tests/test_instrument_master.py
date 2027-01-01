from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.instruments.service import (
    parse_instrument_master,
    shoonya_default_feed_subscriptions,
    zerodha_default_feed_mappings,
)


def test_parse_shoonya_pipe_delimited_option_master():
    content = (
        "Exchange|Token|LotSize|Symbol|TradingSymbol|Expiry|Instrument|"
        "OptionType|StrikePrice|TickSize\n"
        "NFO|123456|65|NIFTY|NIFTY27JAN26000CE|27-Jan-2027|OPTIDX|CE|26000|0.05\n"
    )
    rows = parse_instrument_master(
        content,
        "SHOONYA",
        synced_at=datetime(2026, 12, 31, tzinfo=UTC),
    )
    assert len(rows) == 1
    row = rows[0]
    assert row["exchange"] == "NFO"
    assert row["token"] == 123456
    assert row["underlying"] == "NIFTY"
    assert row["trading_symbol"] == "NIFTY27JAN26000CE"
    assert row["instrument_type"] == "CE"
    assert row["expiry"].isoformat() == "2027-01-27"
    assert row["strike"] == Decimal("26000")
    assert row["lot_size"] == 65


def test_parse_kite_csv_instrument_master():
    content = (
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,"
        "strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "5720578,22346,NIFTY27JAN26000CE,NIFTY,115.5,2027-01-27,"
        "26000,0.05,65,CE,NFO-OPT,NFO\n"
    )
    rows = parse_instrument_master(content, "ZERODHA")
    assert len(rows) == 1
    row = rows[0]
    assert row["token"] == 5720578
    assert row["exchange"] == "NFO"
    assert row["segment"] == "NFO-OPT"
    assert row["underlying"] == "NIFTY"
    assert row["instrument_type"] == "CE"
    assert row["strike"] == Decimal("26000")
    assert row["lot_size"] == 65


def test_parse_kite_csv_accepts_long_underlying_names():
    long_name = "A long underlying or company label exceeding forty characters"
    content = (
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,"
        "strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        f"5720579,22347,EXAMPLE,{long_name},10.0,,0,0.05,1,EQ,NSE-equity,NSE\n"
    )
    rows = parse_instrument_master(content, "ZERODHA")
    assert len(rows) == 1
    assert rows[0]["underlying"] == long_name.upper()
    assert len(rows[0]["underlying"]) > 40


def test_instrument_master_rejects_unknown_provider_and_empty_content():
    with pytest.raises(ValueError, match="Unsupported"):
        parse_instrument_master("header\n", "OTHER")
    with pytest.raises(ValueError, match="empty"):
        parse_instrument_master(" ", "SHOONYA")


def test_instrument_master_rejects_non_numeric_tokens_and_missing_headers():
    content = "Exchange|Token|Symbol|TradingSymbol\nNFO|ABC|NIFTY|BAD\n"
    with pytest.raises(ValueError, match="No valid"):
        parse_instrument_master(content, "SHOONYA")
    with pytest.raises(ValueError, match="header"):
        parse_instrument_master("just text", "ZERODHA")

def test_zerodha_default_feed_mappings_use_synced_nse_indices():
    rows = [
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY BANK", token=260105
        ),
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY 50", token=256265
        ),
        # Do not accidentally subscribe an option contract as an index.
        SimpleNamespace(
            exchange="NFO", segment="NFO-OPT", trading_symbol="NIFTY27JANCE", token=111
        ),
    ]

    assert zerodha_default_feed_mappings(rows) == [
        {"token": 256265, "symbol": "NIFTY 50", "mapping": "256265:NIFTY 50"},
        {"token": 260105, "symbol": "NIFTY BANK", "mapping": "260105:NIFTY BANK"},
    ]


def test_shoonya_default_feed_subscriptions_use_synced_nse_indices():
    rows = [
        SimpleNamespace(exchange="NSE", trading_symbol="BANKNIFTY", token=26009),
        SimpleNamespace(exchange="NSE", trading_symbol="NIFTY", token=26000),
        SimpleNamespace(exchange="NFO", trading_symbol="NIFTY", token=123456),
    ]

    assert shoonya_default_feed_subscriptions(rows) == [
        {
            "token": 26000,
            "symbol": "NIFTY",
            "subscription": "NSE|26000",
            "underlying": "NIFTY",
        },
        {
            "token": 26009,
            "symbol": "BANKNIFTY",
            "subscription": "NSE|26009",
            "underlying": "BANKNIFTY",
        },
    ]
