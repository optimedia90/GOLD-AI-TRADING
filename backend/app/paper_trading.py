"""Internal paper-trading account. This module never calls broker order APIs."""
from __future__ import annotations
import os, sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

INITIAL_BALANCE=1000.0
LEVERAGE=100
FIXED_LOT=0.01
CONTRACT_SIZE=float(os.getenv("PAPER_CONTRACT_SIZE","100"))
MAX_RISK_FRACTION=0.005
SYMBOL="XAUUSD"
_lock=RLock()

def _now(): return datetime.now(timezone.utc).isoformat()
def _db_path():
    p=Path(os.getenv("PAPER_TRADING_DB_PATH","data/paper_trading.db"))
    return p if p.is_absolute() else Path(__file__).resolve().parents[1]/p

@contextmanager
def _db():
    p=_db_path(); p.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(p,timeout=10); c.row_factory=sqlite3.Row
    try:
        c.execute("PRAGMA journal_mode=WAL"); yield c; c.commit()
    except Exception: c.rollback(); raise
    finally: c.close()

def init_paper_account():
    with _lock,_db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS paper_account(id INTEGER PRIMARY KEY CHECK(id=1),balance REAL NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS paper_positions(id INTEGER PRIMARY KEY AUTOINCREMENT,symbol TEXT NOT NULL,direction TEXT NOT NULL CHECK(direction IN ('BUY','SELL')),lot REAL NOT NULL,entry REAL NOT NULL,stop_loss REAL NOT NULL,take_profit REAL NOT NULL,margin_used REAL NOT NULL,risk_amount REAL NOT NULL,status TEXT NOT NULL DEFAULT 'open',opened_at TEXT NOT NULL,closed_at TEXT,exit_price REAL,realized_pnl REAL,close_reason TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS paper_ledger(id INTEGER PRIMARY KEY AUTOINCREMENT,event TEXT NOT NULL,amount REAL NOT NULL,balance_after REAL NOT NULL,position_id INTEGER,created_at TEXT NOT NULL,details TEXT NOT NULL DEFAULT '')""")
        c.execute("INSERT OR IGNORE INTO paper_account VALUES(1,?,?,?)",(INITIAL_BALANCE,_now(),_now()))

def _account(c):
    row=c.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
    if row is None: raise RuntimeError("Paper account is not initialized.")
    return row
def _opens(c): return c.execute("SELECT * FROM paper_positions WHERE status='open' ORDER BY id").fetchall()
def _pnl(side,entry,price,lot):
    return round(((price-entry) if side=="BUY" else (entry-price))*CONTRACT_SIZE*lot,2)

def _account_payload(c,mark_price=None):
    a=_account(c); positions=_opens(c); floating=0.0; margin=0.0
    for p in positions:
        margin+=float(p["margin_used"])
        if mark_price is not None: floating+=_pnl(p["direction"],float(p["entry"]),mark_price,float(p["lot"]))
    balance=float(a["balance"]); equity=round(balance+floating,2)
    return {"account_type":"internal_paper","currency":"USDT","balance":round(balance,2),"equity":equity,"floating_pnl":round(floating,2),"used_margin":round(margin,2),"free_margin":round(equity-margin,2),"leverage":LEVERAGE,"initial_balance":INITIAL_BALANCE,"fixed_lot":FIXED_LOT,"open_positions":len(positions),"max_open_positions":1,"risk_limit_percent":MAX_RISK_FRACTION*100,"contract_size":CONTRACT_SIZE,"contract_assumption":"XAUUSD contract size is configured as 100 troy ounces per standard lot; verify contract sizing before relying on P/L.","execution_mode":"simulated_only","broker_orders_enabled":False}

def get_account(mark_price=None):
    with _lock,_db() as c: return {"status":"ok","account":_account_payload(c,mark_price)}
def list_positions(mark_price=None):
    with _lock,_db() as c:
        items=[]
        for p in _opens(c):
            item=dict(p); item["unrealized_pnl"]=_pnl(p["direction"],float(p["entry"]),mark_price,float(p["lot"])) if mark_price is not None else None
            items.append(item)
        return {"status":"ok","positions":items,"execution_mode":"simulated_only"}

def open_position(direction,stop_loss,take_profit,price):
    side=direction.upper()
    if side not in {"BUY","SELL"}: raise ValueError("Direction must be BUY or SELL.")
    if not all(isinstance(x,(int,float)) and x>0 for x in (stop_loss,take_profit,price)): raise ValueError("Entry, stop loss and take profit must be positive numbers.")
    entry=float(price); sl=float(stop_loss); tp=float(take_profit)
    if side=="BUY" and not sl<entry<tp: raise ValueError("For BUY, stop loss must be below entry and take profit above entry.")
    if side=="SELL" and not tp<entry<sl: raise ValueError("For SELL, take profit must be below entry and stop loss above entry.")
    risk=round(abs(entry-sl)*CONTRACT_SIZE*FIXED_LOT,2)
    with _lock,_db() as c:
        a=_account(c)
        if _opens(c): raise ValueError("Only one open paper position is allowed at a time.")
        if risk>float(a["balance"])*MAX_RISK_FRACTION+1e-8: raise ValueError("Stop-loss risk $" + format(risk,".2f") + " exceeds the 0.5% account risk cap.")
        margin=round(entry*CONTRACT_SIZE*FIXED_LOT/LEVERAGE,2)
        if margin>_account_payload(c)["free_margin"]: raise ValueError("Insufficient free margin for this paper position.")
        cur=c.execute("""INSERT INTO paper_positions(symbol,direction,lot,entry,stop_loss,take_profit,margin_used,risk_amount,status,opened_at) VALUES(?,?,?,?,?,?,?,?, 'open',?)""",(SYMBOL,side,FIXED_LOT,entry,sl,tp,margin,risk,_now()))
        pid=int(cur.lastrowid)
        c.execute("INSERT INTO paper_ledger(event,amount,balance_after,position_id,created_at,details) VALUES(?,?,?,?,?,?)",("OPEN",0.0,float(a["balance"]),pid,_now(),side+" 0.01 XAUUSD @ "+str(entry)))
        return {"status":"ok","position":dict(c.execute("SELECT * FROM paper_positions WHERE id=?",(pid,)).fetchone()),"account":_account_payload(c),"execution_mode":"simulated_only","broker_orders_enabled":False}

def close_position(position_id,price,reason="manual"):
    if not isinstance(price,(int,float)) or price<=0: raise ValueError("Exit price must be positive.")
    with _lock,_db() as c:
        p=c.execute("SELECT * FROM paper_positions WHERE id=? AND status='open'",(position_id,)).fetchone()
        if p is None: raise ValueError("Open paper position not found.")
        pnl=_pnl(p["direction"],float(p["entry"]),float(price),float(p["lot"]))
        a=_account(c); balance=round(float(a["balance"])+pnl,2)
        c.execute("UPDATE paper_positions SET status='closed',closed_at=?,exit_price=?,realized_pnl=?,close_reason=? WHERE id=?",(_now(),float(price),pnl,reason[:80],position_id))
        c.execute("UPDATE paper_account SET balance=?,updated_at=? WHERE id=1",(balance,_now()))
        c.execute("INSERT INTO paper_ledger(event,amount,balance_after,position_id,created_at,details) VALUES(?,?,?,?,?,?)",("CLOSE",pnl,balance,position_id,_now(),reason[:80]))
        return {"status":"ok","position":dict(c.execute("SELECT * FROM paper_positions WHERE id=?",(position_id,)).fetchone()),"account":_account_payload(c),"execution_mode":"simulated_only","broker_orders_enabled":False}

def reset_account():
    with _lock,_db() as c:
        if _opens(c): raise ValueError("Close all open paper positions before resetting the account.")
        c.execute("UPDATE paper_account SET balance=?,updated_at=? WHERE id=1",(INITIAL_BALANCE,_now()))
        c.execute("INSERT INTO paper_ledger(event,amount,balance_after,position_id,created_at,details) VALUES(?,?,?,?,?,?)",("RESET",0.0,INITIAL_BALANCE,None,_now(),"Operator reset to initial balance"))
        return {"status":"ok","account":_account_payload(c),"execution_mode":"simulated_only"}

def list_ledger(limit=50):
    with _lock,_db() as c:
        rows=c.execute("SELECT * FROM paper_ledger ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
        return {"status":"ok","ledger":[dict(r) for r in rows]}


def list_closed_positions(limit=50):
    with _lock,_db() as conn:
        rows=conn.execute("SELECT * FROM paper_positions WHERE status='closed' ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
        return {"status":"ok","trades":[dict(row) for row in rows],"execution_mode":"simulated_only"}
