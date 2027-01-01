from app.market_data.manager import MarketFeedManager


def test_market_feed_status_exposes_zerodha_token_mappings_after_refresh():
    manager = MarketFeedManager()
    manager._broker = "ZERODHA"
    manager._zerodha_token_symbols = {
        256265: "NIFTY 50",
        260105: "NIFTY BANK",
        11242242: "NIFTY2710523350CE",
    }
    manager._symbols = list(manager._zerodha_token_symbols.values())

    status = manager.status()

    assert status["broker"] == "ZERODHA"
    assert status["subscriptions"] == 3
    assert status["subscription_mappings"] == [
        {"token": 256265, "symbol": "NIFTY 50"},
        {"token": 260105, "symbol": "NIFTY BANK"},
        {"token": 11242242, "symbol": "NIFTY2710523350CE"},
    ]
