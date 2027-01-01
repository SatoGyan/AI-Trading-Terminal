from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.instruments.service import (
    parse_instrument_master,
    zerodha_default_index_mappings,
    zerodha_fno_feed_mappings,
)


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
    assert row["expiry"].isoformat() == "2027-01-27"
    assert row["strike"] == Decimal("26000")
    assert row["lot_size"] == 65


def test_parse_kite_csv_accepts_long_underlying_names():
    long_name = "A long underlying or company label exceeding forty characters"
    content = (
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,"
        "strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        f"5720579,22347,EXAMPLE,{long_name},10.0,,0,0.05,1,EQ,NSE,NSE\n"
    )
    rows = parse_instrument_master(content, "ZERODHA")
    assert len(rows) == 1
    assert rows[0]["underlying"] == long_name.upper()
    assert len(rows[0]["underlying"]) > 40


def test_instrument_master_rejects_non_zerodha_provider_and_empty_content():
    with pytest.raises(ValueError, match="Only the Zerodha"):
        parse_instrument_master("header\n", "OTHER")
    with pytest.raises(ValueError, match="empty"):
        parse_instrument_master(" ")


def test_instrument_master_rejects_non_numeric_tokens_and_missing_headers():
    content = (
        "instrument_token,tradingsymbol,name,instrument_type,exchange\n"
        "ABC,NIFTY,NIFTY,CE,NFO\n"
    )
    with pytest.raises(ValueError, match="No valid"):
        parse_instrument_master(content, "ZERODHA")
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
        SimpleNamespace(
            exchange="NFO", segment="NFO-OPT", trading_symbol="NIFTY27JANCE", token=111
        ),
    ]
    assert zerodha_default_index_mappings(rows) == [
        {
            "token": 256265,
            "symbol": "NIFTY 50",
            "mapping": "256265:NIFTY 50",
            "underlying": "NIFTY",
        },
        {
            "token": 260105,
            "symbol": "NIFTY BANK",
            "mapping": "260105:NIFTY BANK",
            "underlying": "BANKNIFTY",
        },
    ]


def test_zerodha_fno_feed_mappings_cover_all_synced_underlyings():
    index_rows = [
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY 50", token=256265
        ),
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY BANK", token=260105
        ),
    ]
    equity_rows = [
        SimpleNamespace(exchange="NSE", instrument_type="EQ", trading_symbol="INFY", token=408065),
        SimpleNamespace(
            exchange="NSE",
            instrument_type="EQ",
            trading_symbol="RELIANCE",
            token=738561,
        ),
    ]
    mappings, missing = zerodha_fno_feed_mappings(
        index_rows, equity_rows, {"NIFTY", "BANKNIFTY", "INFY", "RELIANCE", "MISSING"}
    )
    assert [item["token"] for item in mappings] == [256265, 260105, 408065, 738561]
    assert missing == ["MISSING"]


def test_zerodha_fno_feed_mapping_does_not_use_non_equity_rows():
    index_rows = []
    equity_rows = [
        SimpleNamespace(exchange="NSE", instrument_type="INDEX", trading_symbol="INFY", token=1),
        SimpleNamespace(exchange="NFO", instrument_type="EQ", trading_symbol="RELIANCE", token=2),
    ]
    mappings, missing = zerodha_fno_feed_mappings(
        index_rows, equity_rows, {"INFY", "RELIANCE"}
    )
    assert mappings == []
    assert missing == ["INFY", "RELIANCE"]

def test_parse_kite_derivative_underlying_uses_nse_equity_trading_symbol():
    content = (
        "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,"
        "strike,tick_size,lot_size,instrument_type,segment,exchange\n"
        "408065,1594,RELIANCE,RELIANCE INDUSTRIES LIMITED,1000,,0,0.05,1,EQ,NSE,NSE\n"
        "123456,55555,RELIANCE27JAN1200CE,RELIANCE INDUSTRIES LIMITED,10,2027-01-28,"
        "1200,0.05,250,CE,NFO-OPT,NFO\n"
    )
    rows = parse_instrument_master(content, "ZERODHA")
    option = next(row for row in rows if row["exchange"] == "NFO")
    assert option["underlying"] == "RELIANCE"


def test_zerodha_fno_feed_mappings_resolve_additional_index_aliases():
    index_rows = [
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY 50", token=256265
        ),
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY BANK", token=260105
        ),
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY FIN SERVICE", token=257801
        ),
        SimpleNamespace(
            exchange="NSE", segment="INDICES", trading_symbol="NIFTY MID SELECT", token=288009
        ),
    ]
    mappings, missing = zerodha_fno_feed_mappings(
        index_rows,
        [],
        {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"},
    )
    assert {item["underlying"] for item in mappings} == {
        "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"
    }
    assert missing == []
