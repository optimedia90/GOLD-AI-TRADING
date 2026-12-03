from app.intelligence import build_intelligence_report
from app.phase13_ai import PROMPT_VERSION, _validate_output, answer_with_optional_llm, provider_status
from app.assistant import answer_market_question


def candles(count=90):
    rows=[]
    price=2000.0
    for i in range(count):
        close=price+0.5
        rows.append({"time":f"2026-12-01T{i:02d}:00:00+00:00","open":price,
                     "high":close+0.2,"low":price-0.2,"close":close})
        price=close
    return rows


def signal():
    return {
        "symbol":"XAUUSD","timeframe":"M15","direction":"WAIT",
        "reason":"No directional setup; wait for confirmation.",
        "confidence":0,"source":"MetaTrader 5",
        "indicators":{"ema_9":2001.0,"ema_21":2000.0,"rsi_14":55.0,"atr_14":1.2},
        "market_structure":{"trend":"bullish"},
        "strategy_context":{"trend_strength":{"label":"strong","adx_14":27},
                            "volatility_regime":{"label":"normal"},
                            "news_risk":{"status":"ok","risk":"low"}},
        "multi_timeframe":{"alignment":"aligned","higher_timeframe_bias":"bullish",
                           "lower_timeframe_bias":"bullish"},
        "support_resistance_liquidity":{"liquidity_sweep":{"type":"sell_side"}},
        "order_blocks_fvg":{"bullish_order_blocks":[{"fresh":True}],"bearish_order_blocks":[],
                            "bullish_fvgs":[],"bearish_fvgs":[]},
        "premium_discount":{"zone":"discount"},
    }


def test_phase13_intelligence_contains_all_requested_evidence_groups():
    report=build_intelligence_report(signal(),[],candles())
    market=report["market_intelligence"]
    assert market["market_regime"]["status"]=="ok"
    assert "rsi_14" in market["momentum"]
    assert market["liquidity"]["liquidity_sweep"]["type"]=="sell_side"
    assert market["multi_timeframe"]["alignment"]=="aligned"
    assert market["strategy_comparison"]["strategy_votes"]
    assert market["historical_analogues"]["status"] in {"ok","insufficient_data"}
    assert report["signal_explanation"]["direction"]=="WAIT"
    assert report["signal_explanation"]["no_trade_reason"]
    assert report["signal_explanation"]["evidence_source"]


def test_assistant_can_summarize_backtest_context():
    result=answer_market_question("Summarize my backtest",signal(),{},backtest={
        "status":"ok","symbol":"XAUUSD","timeframe":"M15",
        "execution_model":"next candle open; conservative SL-first",
        "metrics":{"closed_trades":20,"win_rate_percent":55,"net_r":4.2,
                   "expectancy_r":0.21,"max_drawdown_r":2.1}})
    assert "20 closed trades" in result["response"]
    assert "historical simulation" in result["response"]


def test_optional_llm_is_disabled_by_default(monkeypatch):
    for key in ("AI_API_BASE_URL","AI_API_KEY","AI_MODEL"):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv("AI_PROVIDER","disabled")
    assert provider_status()["enabled"] is False
    result=answer_with_optional_llm("Explain this",{"signal":signal()})
    assert result["used"] is False


def test_llm_output_validation_rejects_empty_or_oversized_text():
    import pytest
    with pytest.raises(ValueError):
        _validate_output(" ")
    with pytest.raises(ValueError):
        _validate_output("x"*5000)
    assert "<script>" not in _validate_output("<script>alert(1)</script>Safe text")
    assert PROMPT_VERSION=="gold-assistant-v1.0"
