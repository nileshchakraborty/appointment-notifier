import asyncio

from appointment_notifier.battery_alert import BatteryAlert, STATE_KEY
from appointment_notifier.store import AlertStore


def set_battery(root, capacity, status):
    battery = root / "BAT0"
    battery.mkdir(exist_ok=True)
    (battery / "type").write_text("Battery\n")
    (battery / "capacity").write_text(f"{capacity}\n")
    (battery / "status").write_text(f"{status}\n")


def test_alert_fires_once_and_rearms_after_recharge(tmp_path):
    store = AlertStore(tmp_path / "state.sqlite3")
    sent = []
    alert = BatteryAlert(store, lambda chat, message: sent.append((chat, message)), ("123",), tmp_path)

    set_battery(tmp_path, 15, "Discharging")
    asyncio.run(alert.check_once())
    assert sent == []

    set_battery(tmp_path, 14, "Discharging")
    asyncio.run(alert.check_once())
    asyncio.run(alert.check_once())
    assert len(sent) == 1
    assert sent[0][0] == "123"
    assert "14%" in sent[0][1]
    assert store.get_state(STATE_KEY) == "1"

    set_battery(tmp_path, 18, "Charging")
    asyncio.run(alert.check_once())
    set_battery(tmp_path, 19, "Discharging")
    asyncio.run(alert.check_once())
    assert len(sent) == 1

    set_battery(tmp_path, 20, "Charging")
    asyncio.run(alert.check_once())
    assert store.get_state(STATE_KEY) == "0"
    set_battery(tmp_path, 14, "Discharging")
    asyncio.run(alert.check_once())
    assert len(sent) == 2


def test_alert_retries_failed_send_and_ignores_charging(tmp_path):
    store = AlertStore(tmp_path / "state.sqlite3")
    calls = []

    def send(chat, message):
        calls.append(chat)
        if len(calls) == 1:
            raise OSError("network unavailable")

    alert = BatteryAlert(store, send, ("123",), tmp_path)
    set_battery(tmp_path, 12, "Charging")
    asyncio.run(alert.check_once())
    assert calls == []
    set_battery(tmp_path, 12, "Discharging")
    try:
        asyncio.run(alert.check_once())
    except OSError:
        pass
    assert store.get_state(STATE_KEY) != "1"
    asyncio.run(alert.check_once())
    assert calls == ["123", "123"]
    assert store.get_state(STATE_KEY) == "1"


def test_alert_does_not_repeat_successful_recipient_when_another_fails(tmp_path):
    store = AlertStore(tmp_path / "state.sqlite3")
    calls = []

    def send(chat, message):
        calls.append(chat)
        if chat == "456" and calls.count("456") == 1:
            return {"ok": False}
        return {"ok": True}

    alert = BatteryAlert(store, send, ("123", "456"), tmp_path)
    set_battery(tmp_path, 10, "Discharging")
    try:
        asyncio.run(alert.check_once())
    except RuntimeError:
        pass
    asyncio.run(alert.check_once())
    assert calls == ["123", "456", "456"]
    assert store.get_state(STATE_KEY) == "1"
