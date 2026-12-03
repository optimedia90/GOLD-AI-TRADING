"""Phase 11 trade journal and reporting.

This is a manual/read-only journal. Records are never represented as broker fills
unless the user explicitly enters verified execution details.
"""
from __future__ import annotations
import csv
import io
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.signal_history import _database


JOURNAL_FIELDS = (
    "signal_id", "symbol", "direction", "entry", "stop_loss", "targets_json",
    "exit_price", "exit_reason", "opened_at", "closed_at", "strategy",
    "timeframe", "session", "volatility", "market_regime", "signal_explanation",
    "net_r", "net_pnl", "commission", "swap", "notes", "record_type",
)


def init_trade_journal() -> None:
    with _database() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS trade_journal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL CHECK(direction IN ('BUY','SELL')),
                entry REAL NOT NULL,
                stop_loss REAL,
                targets_json TEXT NOT NULL DEFAULT '[]',
                exit_price REAL,
                exit_reason TEXT NOT NULL DEFAULT '',
                opened_at TEXT NOT NULL,
                closed_at TEXT,
                strategy TEXT NOT NULL DEFAULT '',
                timeframe TEXT NOT NULL DEFAULT '',
                session TEXT NOT NULL DEFAULT '',
                volatility TEXT NOT NULL DEFAULT '',
                market_regime TEXT NOT NULL DEFAULT '',
                signal_explanation TEXT NOT NULL DEFAULT '',
                net_r REAL,
                net_pnl REAL,
                commission REAL NOT NULL DEFAULT 0,
                swap REAL NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                record_type TEXT NOT NULL DEFAULT 'manual_execution',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_trade_journal_closed ON trade_journal(closed_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_trade_journal_signal ON trade_journal(signal_id)")


def _validate_trade(payload: dict[str, Any], partial: bool = False) -> dict[str, Any]:
    allowed = set(JOURNAL_FIELDS) | {"targets"}
    unknown = set(payload) - allowed
    if unknown:
        raise ValueError("Unsupported fields: " + ", ".join(sorted(unknown)))
    result = dict(payload)
    if "direction" in result and result["direction"] not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL.")
    for key in ("entry", "stop_loss", "exit_price", "net_r", "net_pnl", "commission", "swap"):
        if key in result and result[key] is not None:
            if isinstance(result[key], bool) or not isinstance(result[key], (int, float)) or not math.isfinite(float(result[key])):
                raise ValueError(key + " must be a finite number.")
            result[key] = float(result[key])
    for key in ("symbol", "opened_at"):
        if not partial and (not result.get(key) or not isinstance(result[key], str)):
            raise ValueError(key + " is required.")
    if not partial and ("direction" not in result or "entry" not in result):
        raise ValueError("direction and entry are required.")
    if "targets" in result:
        targets = result.pop("targets")
        if not isinstance(targets, list) or len(targets) > 10:
            raise ValueError("targets must be a list with at most 10 items.")
        result["targets_json"] = json.dumps(targets, separators=(",", ":"))
    if "targets_json" in result and not isinstance(result["targets_json"], str):
        result["targets_json"] = json.dumps(result["targets_json"], separators=(",", ":"))
    for key in ("symbol","exit_reason","strategy","timeframe","session","volatility","market_regime","signal_explanation","notes","record_type","targets_json"):
        if key in result and result[key] is not None and (not isinstance(result[key], str) or len(result[key]) > 5000):
            raise ValueError(key + " must be text of at most 5000 characters.")
    return result


def create_trade(payload: dict[str, Any]) -> dict[str, Any]:
    values = _validate_trade(payload)
    columns = [key for key in JOURNAL_FIELDS if key in values]
    params = [values[key] for key in columns]
    with _database() as db:
        cursor = db.execute(
            "INSERT INTO trade_journal (" + ",".join(columns) + ") VALUES (" + ",".join("?" for _ in columns) + ")",
            params,
        )
        row = db.execute("SELECT * FROM trade_journal WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _row(row)


def update_trade(trade_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    values = _validate_trade(payload, partial=True)
    if not values:
        raise ValueError("At least one field is required.")
    columns = list(values)
    with _database() as db:
        exists = db.execute("SELECT id FROM trade_journal WHERE id=?", (trade_id,)).fetchone()
        if not exists:
            return None
        db.execute("UPDATE trade_journal SET " + ",".join(k+"=?" for k in columns) + " WHERE id=?",
                   [values[k] for k in columns] + [trade_id])
        row = db.execute("SELECT * FROM trade_journal WHERE id=?", (trade_id,)).fetchone()
    return _row(row)


def _row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    try:
        item["targets"] = json.loads(item.pop("targets_json") or "[]")
    except json.JSONDecodeError:
        item["targets"] = []
    if item.get("opened_at") and item.get("closed_at"):
        try:
            start = datetime.fromisoformat(item["opened_at"].replace("Z","+00:00"))
            end = datetime.fromisoformat(item["closed_at"].replace("Z","+00:00"))
            item["time_in_trade_seconds"] = max(0, int((end-start).total_seconds()))
        except ValueError:
            item["time_in_trade_seconds"] = None
    else:
        item["time_in_trade_seconds"] = None
    return item


def list_trades(symbol: str | None = None, timeframe: str | None = None, limit: int = 500, start: str | None = None, end: str | None = None) -> list[dict[str, Any]]:
    clauses, params = [], []
    if symbol:
        clauses.append("symbol=?"); params.append(symbol)
    if timeframe:
        clauses.append("timeframe=?"); params.append(timeframe)
    if start:
        clauses.append("COALESCE(closed_at,opened_at)>=?"); params.append(start)
    if end:
        clauses.append("COALESCE(closed_at,opened_at)<=?"); params.append(end)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with _database() as db:
        rows = db.execute("SELECT * FROM trade_journal"+where+" ORDER BY COALESCE(closed_at,opened_at) DESC,id DESC LIMIT ?",
                          (*params, max(1,min(int(limit),5000)))).fetchall()
    return [_row(r) for r in rows]


def build_trade_analytics(trades: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [t for t in trades if t.get("closed_at") and t.get("net_r") is not None]
    closed = sorted(closed, key=lambda x: (x.get("closed_at") or "", x.get("id") or 0))
    values = [float(t["net_r"]) for t in closed]
    wins = [v for v in values if v > 0]; losses = [v for v in values if v < 0]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    cumulative=peak=max_dd=0.0; equity=[]
    max_w=max_l=cur_w=cur_l=0
    for value in values:
        cumulative += value; peak=max(peak,cumulative); max_dd=max(max_dd,peak-cumulative)
        cur_w=cur_w+1 if value>0 else 0; cur_l=cur_l+1 if value<0 else 0
        max_w=max(max_w,cur_w); max_l=max(max_l,cur_l)
        equity.append({"trade":len(equity)+1,"closed_at":closed[len(equity)].get("closed_at"),"cumulative_r":round(cumulative,5),"drawdown_r":round(peak-cumulative,5)})
    def group(key):
        result={}
        for t in closed:
            label=str(t.get(key) or "Unknown")
            row=result.setdefault(label,{"trades":0,"wins":0,"net_r":0.0,"values":[]})
            v=float(t["net_r"]); row["trades"]+=1; row["wins"]+=v>0; row["net_r"]+=v; row["values"].append(v)
        return {k:{"trades":v["trades"],"win_rate_percent":round(v["wins"]/v["trades"]*100,2),"net_r":round(v["net_r"],5),"expectancy_r":round(v["net_r"]/v["trades"],5)} for k,v in result.items()}
    periods={"daily": {}, "weekly": {}, "monthly": {}}
    for t in closed:
        stamp=str(t.get("closed_at") or "")
        if len(stamp)>=10:
            day=stamp[:10]; week="unknown"; month=stamp[:7]
            try:
                dt=datetime.fromisoformat(stamp.replace("Z","+00:00")); iso=dt.isocalendar(); week=f"{iso.year}-W{iso.week:02d}"
            except ValueError: pass
            for key,label in (("daily",day),("weekly",week),("monthly",month)):
                periods.setdefault(key,{}).setdefault(label,0.0)
                periods[key][label]+=float(t["net_r"])
    distribution={"<-2R":0,"-2R to -1R":0,"-1R to 0R":0,"0R to 1R":0,"1R to 2R":0,">=2R":0}
    for v in values:
        label="<-2R" if v < -2 else "-2R to -1R" if v < -1 else "-1R to 0R" if v <= 0 else "0R to 1R" if v < 1 else "1R to 2R" if v < 2 else ">=2R"
        distribution[label]+=1
    return {
        "closed_trades":len(values),"open_trades":sum(not t.get("closed_at") for t in trades),
        "wins":len(wins),"losses":len(losses),"win_rate_percent":round(len(wins)/len(values)*100,2) if values else None,
        "profit_factor":round(gross_win/gross_loss,5) if gross_loss else ("infinite" if gross_win else None),
        "expectancy_r":round(sum(values)/len(values),5) if values else None,
        "net_r":round(sum(values),5),"average_r":round(sum(values)/len(values),5) if values else None,
        "max_drawdown_r":round(max_dd,5),"max_consecutive_wins":max_w,"max_consecutive_losses":max_l,
        "equity_curve":equity,"trade_distribution":distribution,
        "monthly_heatmap":periods["monthly"],"daily_results":periods["daily"],"weekly_results":periods["weekly"],
        "by_direction":group("direction"),"by_strategy":group("strategy"),"by_timeframe":group("timeframe"),
        "by_session":group("session"),"by_volatility":group("volatility"),"by_market_regime":group("market_regime"),
        "basis":"Only journal trades with closed_at and net_r are included. R-multiples are user-entered or verified values; open and missing-R trades are excluded.",
    }


def export_csv(trades: list[dict[str, Any]]) -> str:
    fields=["id","signal_id","symbol","direction","entry","stop_loss","targets","exit_price","exit_reason","opened_at","closed_at","time_in_trade_seconds","strategy","timeframe","session","volatility","market_regime","net_r","net_pnl","commission","swap","signal_explanation","notes","record_type"]
    output=io.StringIO(); writer=csv.DictWriter(output,fieldnames=fields,extrasaction="ignore");writer.writeheader()
    for trade in trades:
        row=dict(trade);row["targets"]=json.dumps(row.get("targets",[]),separators=(",",":"));writer.writerow(row)
    return output.getvalue()


def build_pdf_report(trades: list[dict[str, Any]], analytics: dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    buffer=io.BytesIO(); doc=SimpleDocTemplate(buffer,pagesize=landscape(A4),rightMargin=28,leftMargin=28,topMargin=28,bottomMargin=28)
    styles=getSampleStyleSheet(); story=[Paragraph("Gold AI Trading — Performance & Trade Journal",styles["Title"]),Spacer(1,12)]
    metrics=[["Metric","Result"],["Closed trades",str(analytics["closed_trades"])],["Win rate",str(analytics["win_rate_percent"])],["Profit factor",str(analytics["profit_factor"])],["Expectancy (R)",str(analytics["expectancy_r"])],["Net R",str(analytics["net_r"])],["Maximum drawdown (R)",str(analytics["max_drawdown_r"])],["Max consecutive wins / losses",f'{analytics["max_consecutive_wins"]} / {analytics["max_consecutive_losses"]}']]
    table=Table(metrics,colWidths=[220,220]);table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#172554")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.grey),("PADDING",(0,0),(-1,-1),6)]));story.extend([table,Spacer(1,16),Paragraph("Recent journal records",styles["Heading2"])])
    rows=[["ID","Symbol","Side","Entry","Exit","Exit reason","Net R","Strategy","Closed"]]
    for t in trades[:100]:
        rows.append([str(t.get("id","")),t.get("symbol",""),t.get("direction",""),str(t.get("entry","")),str(t.get("exit_price") or ""),t.get("exit_reason","")[:24],str(t.get("net_r") if t.get("net_r") is not None else ""),t.get("strategy","")[:18],str(t.get("closed_at") or "")[:16]])
    detail=Table(rows,repeatRows=1,colWidths=[28,55,35,55,55,95,42,75,85]);detail.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e5e7eb")),("GRID",(0,0),(-1,-1),.3,colors.grey),("FONTSIZE",(0,0),(-1,-1),7),("VALIGN",(0,0),(-1,-1),"TOP"),("PADDING",(0,0),(-1,-1),4)]));story.append(detail)
    story.append(Spacer(1,8));story.append(Paragraph("Report basis: manually journaled/verified trade data only. This report is not proof of broker execution.",styles["Italic"]))
    doc.build(story);return buffer.getvalue()
