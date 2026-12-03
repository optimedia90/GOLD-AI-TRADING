import json

from app import signal_history as store


def _shadow_signal():
    return {
        "candle_time": "2026-12-03T14:00:00+00:00",
        "direction": "SELL",
        "entry": 2300.0,
        "stop_loss": 2310.0,
        "take_profits": [
            {"level": "TP1", "price": 2290.0},
            {"level": "TP2", "price": 2280.0},
            {"level": "TP3", "price": 2270.0},
        ],
    }


def test_shadow_records_partial_target_sequence_then_final_target(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "shadow-sequence.db"))
    store.init_shadow_db()
    store.record_shadow_assessment("XAUUSD", "M15", _shadow_signal())

    first = store.resolve_shadow_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-03T14:15:00+00:00", "high": 2302.0, "low": 2288.0},
    ])
    row = store.list_shadow_history("XAUUSD", "M15")[0]
    assert first == 0
    assert row["outcome"] == "pending"
    sequence = json.loads(row["touch_sequence_json"])
    assert [event["level"] for event in sequence] == ["TP1"]

    second = store.resolve_shadow_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-03T14:30:00+00:00", "high": 2295.0, "low": 2270.0},
    ])
    row = store.list_shadow_history("XAUUSD", "M15")[0]
    assert second == 1
    assert row["outcome"] == "win"
    assert [event["level"] for event in json.loads(row["touch_sequence_json"])] == [
        "TP1", "TP2", "TP3"
    ]


def test_shadow_same_candle_stop_and_targets_records_ambiguity_stop_first(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNAL_DB_PATH", str(tmp_path / "shadow-ambiguous.db"))
    store.init_shadow_db()
    store.record_shadow_assessment("XAUUSD", "M15", _shadow_signal())

    resolved = store.resolve_shadow_outcomes("XAUUSD", "M15", [
        {"time": "2026-12-03T14:15:00+00:00", "high": 2311.0, "low": 2265.0},
    ])
    row = store.list_shadow_history("XAUUSD", "M15")[0]
    assert resolved == 1
    assert row["outcome"] == "loss"
    event = json.loads(row["touch_sequence_json"])[0]
    assert event["event"] == "stop_loss_touch"
    assert event["ambiguous_same_candle_targets"] == ["TP1", "TP2", "TP3"]
