import { useCallback, useEffect, useState } from 'react'
import { Activity, AlertTriangle, RefreshCw, ShieldCheck, Wallet } from 'lucide-react'
import './PaperTradingPage.css'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const money = value => Number.isFinite(Number(value)) ? Number(value).toFixed(2) : '—'

export default function PaperTradingPage() {
  const [account, setAccount] = useState(null)
  const [positions, setPositions] = useState([])
  const [ledger, setLedger] = useState([])
  const [history, setHistory] = useState([])
  const [quote, setQuote] = useState(null)
  const [direction, setDirection] = useState('BUY')
  const [stopLoss, setStopLoss] = useState('')
  const [takeProfit, setTakeProfit] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const request = useCallback(async (path, options = {}) => {
    const response = await fetch(API_BASE + path, {
      ...options,
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) },
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data.detail || data.message || 'Paper trading request failed.')
    return data
  }, [])

  const refresh = useCallback(async () => {
    try {
      const [a, p, l, h] = await Promise.all([
        request('/api/v1/paper-trading/account'),
        request('/api/v1/paper-trading/positions'),
        request('/api/v1/paper-trading/ledger?limit=30'),
        request('/api/v1/paper-trading/history?limit=50'),
      ])
      setAccount(a.account)
      setQuote(a.quote)
      setPositions(p.positions || [])
      setLedger(l.ledger || [])
      setHistory(h.trades || [])
      setError('')
    } catch (e) {
      setError(e.message || 'Unable to load paper account.')
    }
  }, [request])

  useEffect(() => {
    const initial = setTimeout(refresh, 0)
    const timer = setInterval(refresh, 5000)
    return () => {
      clearTimeout(initial)
      clearInterval(timer)
    }
  }, [refresh])

  const open = async () => {
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await request('/api/v1/paper-trading/positions', {
        method: 'POST',
        body: JSON.stringify({ direction, stop_loss: Number(stopLoss), take_profit: Number(takeProfit) }),
      })
      setNotice('Paper ' + direction + ' position opened at ' + money(result.fill.price) + '. No broker order was sent.')
      setStopLoss(''); setTakeProfit('')
      await refresh()
    } catch (e) { setError(e.message || 'Unable to open simulated position.') }
    finally { setBusy(false) }
  }

  const close = async id => {
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await request('/api/v1/paper-trading/positions/' + id + '/close', { method: 'POST' })
      setNotice('Paper position closed. Realized P/L: ' + money(result.position.realized_pnl) + ' USDT.')
      await refresh()
    } catch (e) { setError(e.message || 'Unable to close simulated position.') }
    finally { setBusy(false) }
  }

  const reset = async () => {
    if (!window.confirm('Reset the paper account balance to 1,000 USDT? Closed trade history will remain.')) return
    setBusy(true); setError(''); setNotice('')
    try {
      await request('/api/v1/paper-trading/reset', { method: 'POST' })
      setNotice('Paper account balance reset to 1,000 USDT.')
      await refresh()
    } catch (e) { setError(e.message || 'Unable to reset paper account.') }
    finally { setBusy(false) }
  }

  return <div className="workspace-page paper-page">
    <div className="workspace-page-heading">
      <div><span className="eyebrow">SIMULATED EXECUTION · NO BROKER ORDERS</span><h2>Internal Paper Trading</h2><p>Independent virtual account for strategy validation. Uses fresh MT5 quotes for simulated fills only.</p></div>
      <span className="page-demo-tag"><ShieldCheck size={14}/> PAPER ACCOUNT</span>
    </div>
    <div className="paper-account-banner panel">
      <div><span>Virtual account balance</span><strong>{money(account?.balance)} <small>USDT</small></strong><em>{quote?.status === 'fresh' ? 'Fresh XAUUSD quote' : 'Waiting for fresh XAUUSD quote'}</em></div>
      <Wallet size={30}/>
    </div>
    <div className="workspace-metrics">
      {[
        ['Equity', money(account?.equity) + ' USDT', 'Balance + floating P/L'],
        ['Floating P/L', money(account?.floating_pnl) + ' USDT', 'Marked from latest fresh quote'],
        ['Used margin', money(account?.used_margin) + ' USDT', '1:100 leverage'],
        ['Free margin', money(account?.free_margin) + ' USDT', 'Available simulated margin'],
      ].map((item, i) => <div className="workspace-metric panel" key={item[0]}><span>{item[0]}</span><strong className={i === 1 ? (Number(account?.floating_pnl) >= 0 ? 'green' : 'red') : ''}>{item[1]}</strong><small>{item[2]}</small></div>)}
    </div>
    <section className="panel page-panel">
      <div className="panel-heading"><b><Activity size={15} className="gold-text"/> Account configuration</b><span className="paper-status">SIMULATED ONLY</span></div>
      <div className="paper-config-grid">
        <div><span>Initial balance</span><strong>1,000 USDT</strong></div>
        <div><span>Leverage</span><strong>1:100</strong></div>
        <div><span>Fixed volume</span><strong>0.01 lot</strong></div>
        <div><span>Risk ceiling</span><strong>0.5% of balance · $5 initially</strong></div>
        <div><span>Instrument</span><strong>XAUUSD</strong></div>
        <div><span>Open positions</span><strong>{account?.open_positions ?? '—'} / 1</strong></div>
      </div>
      <p className="paper-note"><AlertTriangle size={14}/> P/L and margin use a configurable XAUUSD contract-size assumption of 100 troy ounces per standard lot and a 1:1 USD/USDT approximation. Confirm contract specifications before interpreting results as broker-equivalent.</p>
    </section>
    <section className="panel page-panel">
      <div className="panel-heading"><b>Open simulated position</b><span className={quote?.status === 'fresh' ? 'green' : 'red'}>{quote?.status === 'fresh' ? 'QUOTE FRESH' : 'QUOTE NOT FRESH'}</span></div>
      <div className="paper-trade-form">
        <label>Direction<select value={direction} onChange={e => setDirection(e.target.value)}><option value="BUY">BUY</option><option value="SELL">SELL</option></select></label>
        <label>Stop loss<input type="number" step="0.01" value={stopLoss} onChange={e => setStopLoss(e.target.value)} placeholder="Required price"/></label>
        <label>Take profit<input type="number" step="0.01" value={takeProfit} onChange={e => setTakeProfit(e.target.value)} placeholder="Required price"/></label>
        <button className="gold-action" disabled={busy || quote?.status !== 'fresh' || positions.length > 0 || !stopLoss || !takeProfit || !Number.isFinite(Number(stopLoss)) || !Number.isFinite(Number(takeProfit))} onClick={open}>{busy ? 'Processing…' : 'Open 0.01 lot paper trade'}</button>
      </div>
      <p className="muted-paragraph">BUY fills at Ask; SELL fills at Bid. Entry is taken from the live quote, not typed manually. Stop-loss risk above $5 is rejected. One open position maximum.</p>
      {error && <p className="paper-error" role="alert">{error}</p>}
      {notice && <p className="paper-notice" role="status">{notice}</p>}
    </section>
    <section className="panel page-panel">
      <div className="panel-heading"><b>Open positions</b><button className="signal-export" onClick={refresh} disabled={busy}><RefreshCw size={13}/> Refresh</button></div>
      {positions.length ? <div className="paper-table-wrap"><table className="paper-table"><thead><tr><th>Side</th><th>Lot</th><th>Entry</th><th>SL</th><th>TP</th><th>Risk</th><th>Floating P/L</th><th/></tr></thead><tbody>{positions.map(p => <tr key={p.id}><td>{p.direction}</td><td>{p.lot}</td><td>{money(p.entry)}</td><td>{money(p.stop_loss)}</td><td>{money(p.take_profit)}</td><td>{money(p.risk_amount)}</td><td>{money(p.unrealized_pnl)}</td><td><button className="signal-export" disabled={busy || quote?.status !== 'fresh'} onClick={() => close(p.id)}>Close</button></td></tr>)}</tbody></table></div> : <div className="empty-state">No open simulated positions.</div>}
      <p className="muted-paragraph">SL/TP checks run whenever the account is refreshed and a fresh quote is available. The API does not run a background price stream when the dashboard is closed.</p>
    </section>
    <section className="panel page-panel">
      <div className="panel-heading"><b>Paper account ledger</b><button className="signal-export" onClick={reset} disabled={busy || positions.length > 0}>Reset balance</button></div>
      {ledger.length ? <div className="paper-table-wrap"><table className="paper-table"><thead><tr><th>Event</th><th>Amount</th><th>Balance after</th><th>Position</th><th>Time (UTC)</th></tr></thead><tbody>{ledger.map(row => <tr key={row.id}><td>{row.event}</td><td>{money(row.amount)}</td><td>{money(row.balance_after)}</td><td>{row.position_id ?? '—'}</td><td>{new Date(row.created_at).toLocaleString()}</td></tr>)}</tbody></table></div> : <div className="empty-state">No account activity recorded yet.</div>}
    </section>
    <section className="panel page-panel">
      <div className="panel-heading"><b>Closed trade history</b><span className="muted">{history.length} records</span></div>
      {history.length ? <div className="paper-table-wrap"><table className="paper-table"><thead><tr><th>Side</th><th>Lot</th><th>Entry</th><th>Exit</th><th>Realized P/L</th><th>Close reason</th><th>Closed (UTC)</th></tr></thead><tbody>{history.map(row => <tr key={row.id}><td>{row.direction}</td><td>{row.lot}</td><td>{money(row.entry)}</td><td>{money(row.exit_price)}</td><td className={Number(row.realized_pnl) >= 0 ? 'green' : 'red'}>{money(row.realized_pnl)} USDT</td><td>{row.close_reason}</td><td>{row.closed_at ? new Date(row.closed_at).toLocaleString() : '—'}</td></tr>)}</tbody></table></div> : <div className="empty-state">Closed trades will appear here after a paper position is closed.</div>}
    </section>
    <div className="signal-disclaimer"><AlertTriangle size={15}/> This is an internal simulation, not a funded account. No MetaTrader order functions are called. A fresh MT5 quote is still required for entries and exits; stale or unavailable prices block simulated trading.</div>
  </div>
}
