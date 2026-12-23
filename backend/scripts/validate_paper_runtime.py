"""Read-only MT5 market data; all trades are local simulated ledger records."""
import json
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
root = Path(tempfile.mkdtemp(prefix="gold-ai-runtime-"))
for key, name in (("PAPER_TRADING_DB_PATH", "paper.db"),
                  ("RISK_GUARD_DB_PATH", "risk.db"),
                  ("PAPER_AUTO_TRADER_STATE_DB_PATH", "auto.db")):
    os.environ[key] = str(root / name)
os.environ["PAPER_AUTO_TRADING_ENABLED"] = "false"

from app import paper_trading as paper
from app.mt5_market_data import get_tick
from app.risk_guard import set_kill_switch
from app.paper_monitor_worker import midnight_snapshot_cycle


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def quote(symbol):
    q = get_tick(symbol)
    require(q.get("status") == "ok", f"{symbol} unavailable: {q}")
    require(0 <= q["age_seconds"] <= 120, "Stale quote")
    return q


def run():
    print("Isolated database directory:", root)
    paper.init_paper_db()
    paper.create_account(10000, "AUD", 0.5, 2)
    for direction in ("BUY", "SELL"):
        q = quote("XAUUSD")
        quote("AUDUSD")
        mid = (q["bid"] + q["ask"]) / 2
        spread = q["ask"] - q["bid"]
        fill = q["ask"] if direction == "BUY" else q["bid"]
        distance = max(2.0, spread * 4)
        sign = 1 if direction == "BUY" else -1
        before = paper.get_account()["balance"]
        result = paper.open_verified_manual_trade("XAUUSD", direction, mid,
            fill - sign * distance, fill + sign * distance * 2, spread)
        trade = result["trade"]
        require(0 < trade["risk_amount"] <= min(50, before * 0.005) + 1e-8, "Risk exceeds cap")
        require(trade["contract_size"] > 0 and trade["volume_lots"] > 0, "Invalid sizing")
        require(result["broker_execution"]["orders_enabled"] is False, "Unsafe execution flag")
        mark = quote("XAUUSD")
        fx = quote("AUDUSD")
        executable = mark["bid"] if direction == "BUY" else mark["ask"]
        usd = sign * (executable - trade["entry"]) * trade["volume_lots"] * trade["contract_size"]
        expected = usd / (fx["ask"] if usd >= 0 else fx["bid"])
        floating, _ = paper.value_paper_trade(trade, executable, lambda _: fx)
        require(math.isclose(floating, expected, abs_tol=1e-8), "Floating P&L mismatch")
        try:
            paper.close_trade(trade["id"], executable, quote_provider=lambda _: {**fx, "age_seconds": 121})
        except ValueError:
            pass
        else:
            raise RuntimeError("Stale FX close accepted")
        require(paper.get_trade(trade["id"])["status"] == "open", "Stale close mutated trade")
        require(paper.get_account()["balance"] == before, "Stale close mutated balance")
        closed = paper.close_trade(trade["id"], executable, quote_provider=lambda _: fx)
        require(math.isclose(closed["account"]["balance"], before + expected, abs_tol=1e-8), "Balance mismatch")
        print(json.dumps({"direction": direction, "lots": trade["volume_lots"],
            "risk_aud": trade["risk_amount"], "floating_aud": floating,
            "closed_balance": closed["account"]["balance"], "stale_fx_rejected": True}))
    set_kill_switch(True)
    try:
        paper.open_trade("XAUUSD", "BUY", 2000, 1990, 2020)
    except ValueError as exc:
        require("kill switch" in str(exc), str(exc))
    else:
        raise RuntimeError("Kill switch bypass")
    print("Kill switch verified; isolated switch remains enabled")
    print("Midnight diagnostic:", midnight_snapshot_cycle())
    print("RUNTIME CHECKS PASSED (not an actual midnight rollover)")


if __name__ == "__main__":
    run()
