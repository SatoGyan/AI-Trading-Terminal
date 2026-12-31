from app.services.settings_service import ALLOWED_SETTING_KEYS


def test_only_non_trading_ui_settings_are_editable_in_phase_one():
    assert "ui_preferences" in ALLOWED_SETTING_KEYS
    assert "live_trading_enabled" not in ALLOWED_SETTING_KEYS
    assert "default_execution_broker" not in ALLOWED_SETTING_KEYS
