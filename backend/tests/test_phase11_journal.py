import json
from app.phase11_journal import (
    build_trade_analytics, create_trade, export_csv, init_trade_journal,
    list_trades, update_trade,
)


def sample_trades():
    return [
        {"id":1,"symbol":"XAUUSD","direction":"BUY","entry":100,"opened_at":"2026-01-01T09:00:00+00:00","closed_at":"2026-01-01T10:00:00+00:00","net_r":2.0,"strategy":"Trend","timeframe":"M15","session":"London","volatility":"Normal","market_regime":"Trend"},
        {"id":2,"symbol":"XAUUSD","direction":"SELL","entry":100,"opened_at":"2026-01-02T09:00:00+00:00","closed_at":"2026-01-02T10:00:00+00:00","net_r":-1.0,"strategy":"Reversal","timeframe":"M5","session":"NY","volatility":"High","market_regime":"Range"},
        {"id":3,"symbol":"XAUUSD","direction":"BUY","entry":100,"opened_at":"2026-01-03T09:00:00+00:00","closed_at":"2026-01-03T10:00:00+00:00","net_r":0.5,"strategy":"Trend","timeframe":"M15","session":"London","volatility":"Normal","market_regime":"Trend"},
        {"id":4,"symbol":"XAUUSD","direction":"BUY","entry":100,"opened_at":"2026-01-04T09:00:00+00:00","closed_at":None,"net_r":None,"strategy":"Trend","timeframe":"M15","session":"London","volatility":"Normal","market_regime":"Trend"},
    ]


def test_analytics_closed_trades_and_breakdowns():
    result=build_trade_analytics(sample_trades())
    assert result["closed_trades"]==3
    assert result["open_trades"]==1
    assert result["win_rate_percent"]==66.67
    assert result["profit_factor"]==2.5
    assert result["net_r"]==1.5
    assert result["expectancy_r"]==0.5
    assert result["max_drawdown_r"]==1.0
    assert result["by_direction"]["BUY"]["trades"]==2
    assert result["by_strategy"]["Trend"]["trades"]==2
    assert result["by_timeframe"]["M5"]["trades"]==1
    assert result["by_session"]["London"]["trades"]==2
    assert result["by_volatility"]["High"]["trades"]==1
    assert result["by_market_regime"]["Range"]["trades"]==1
    assert result["monthly_heatmap"]["2026-01"]==1.5
    assert sum(result["trade_distribution"].values())==3
    assert result["equity_curve"][-1]["cumulative_r"]==1.5


def test_trade_journal_create_update_and_duration(tmp_path,monkeypatch):
    from app import signal_history
    monkeypatch.setattr(signal_history,"_db_path",lambda:tmp_path/"signals.sqlite3")
    init_trade_journal()
    item=create_trade({"symbol":"XAUUSD","direction":"BUY","entry":2000,"stop_loss":1990,
        "targets":[{"level":"TP1","price":2020}],"opened_at":"2026-01-01T09:00:00+00:00",
        "strategy":"SMC","timeframe":"M15","session":"London","net_r":None})
    assert item["targets"][0]["price"]==2020
    updated=update_trade(item["id"],{"exit_price":2020,"exit_reason":"TP1","closed_at":"2026-01-01T10:30:00+00:00","net_r":2.0,"net_pnl":20})
    assert updated["time_in_trade_seconds"]==5400
    assert len(list_trades())==1
    csv_text=export_csv(list_trades())
    assert "signal_id" in csv_text and "TP1" in csv_text


def test_open_trade_without_r_not_in_performance():
    result=build_trade_analytics([sample_trades()[-1]])
    assert result["closed_trades"]==0
    assert result["win_rate_percent"] is None
    assert result["expectancy_r"] is None
    assert result["net_r"]==0
