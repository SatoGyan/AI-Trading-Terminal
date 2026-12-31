import json
import struct

import pytest

from app.brokers.shoonya.market_data import ShoonyaTickParser
from app.brokers.zerodha.market_data import parse_kite_binary_message


def test_shoonya_parser_merges_incremental_updates():
    parser = ShoonyaTickParser()
    full = {
        "t": "tk", "e": "NSE", "tk": "22", "ts": "DEMO-EQ", "lp": "100",
        "o": "98", "h": "101", "l": "97", "c": "96", "pc": "4.16",
        "v": "1000", "ft": "1798718400",
    }
    tick = parser.parse(json.dumps(full))
    assert tick is not None
    assert tick.last_price == 100
    assert tick.volume == 1000
    assert tick.source == "SHOONYA"

    update = parser.parse(json.dumps({"t": "tf", "e": "NSE", "tk": "22", "lp": "100.5"}))
    assert update is not None
    assert update.last_price == 100.5
    assert update.open_price == 98
    assert update.high_price == 101
    assert update.low_price == 97
    assert update.volume == 1000


def _frame(packet: bytes) -> bytes:
    return struct.pack(">H", 1) + struct.pack(">H", len(packet)) + packet


def test_kite_parser_reads_index_quote_packet():
    packet = struct.pack(
        ">7i", 256265, 2500000, 2520000, 2480000, 2490000, 2495000, 5000
    )
    ticks = parse_kite_binary_message(_frame(packet), {256265: "NIFTY 50"})
    assert len(ticks) == 1
    tick = ticks[0]
    assert tick.symbol == "NIFTY 50"
    assert tick.last_price == 25000
    assert tick.open_price == 24900
    assert tick.high_price == 25200
    assert tick.low_price == 24800
    assert tick.previous_close == 24950
    assert tick.source == "ZERODHA"


def test_kite_parser_reads_equity_quote_packet_and_ignores_heartbeats():
    packet = bytearray(44)
    struct.pack_into(">2i", packet, 0, 408065, 12345)
    struct.pack_into(">5i", packet, 8, 100, 12300, 10000, 20000, 18000)
    struct.pack_into(">4i", packet, 28, 12000, 12400, 11900, 12100)
    ticks = parse_kite_binary_message(_frame(bytes(packet)), {408065: "INFY"})
    assert ticks[0].last_price == 123.45
    assert ticks[0].volume == 10000
    assert ticks[0].open_price == 120
    assert ticks[0].high_price == 124
    assert ticks[0].low_price == 119
    assert parse_kite_binary_message(b"\x00", {}) == []


def test_kite_parser_ignores_zero_ltp_even_when_previous_close_exists():
    packet = bytearray(44)
    struct.pack_into(">2i", packet, 0, 11242242, 0)
    struct.pack_into(">5i", packet, 8, 0, 0, 0, 0, 0)
    struct.pack_into(">4i", packet, 28, 0, 0, 0, 269445)

    ticks = parse_kite_binary_message(
        _frame(bytes(packet)),
        {11242242: "NIFTY2710523350CE"},
    )

    assert ticks == []


def test_kite_parser_rejects_truncated_packet():
    with pytest.raises(ValueError, match="Truncated"):
        parse_kite_binary_message(b"\x00\x01\x00", {})
