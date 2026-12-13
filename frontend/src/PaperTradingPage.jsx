import { useCallback, useEffect, useMemo, useState } from 'react'
import { Activity, AlertTriangle, ArrowDownRight, ArrowUpRight, CheckCircle2, Clock3, RefreshCw, ShieldCheck, Wallet, X } from 'lucide-react'
import './PaperTradingPage.css'

const API_BASE_RAW = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const API_BASE = API_BASE_RAW.endsWith('/') ? API_BASE_RAW.slice(0, -1) : API_BASE_RAW

const number = value => Number.isFinite(Number(value)) ? Number(value) : 0
const money = (value, currency = 'AUD') => new Intl.NumberFormat('en-AU', { style: 'currency', currency, maximumFractionDigits: 2 }).format(number(value))
const price = value => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 3 }) : '—'
const dateTime = value => value ? new Date(value).toLocaleString() : '—'

const EMPTY_FORM = { symbol: 'XAUUSD', direction: 'BUY', entry: '', stop_loss: '', take_profit: '', spread_price: '0', slippage_price: '0', notes: '' }

async function request(path, options = {}) {
  const response = await fetch(API_BASE + path, {
    ...options,
    headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.detail || data.message || 'Paper trading API request failed.')
  return data
}

function Metric({ label, value, detail, tone = '' }) {
  return <div className="paper-metric"><span>{label}</span><strong className={tone}>{value}</strong><small>{detail}</small></div>
}

export default function PaperTradingPage() {
  const [account, setAccount] = useState(null)
  const [monitorStatus, setMonitorStatus] = useState(null)
  const [openTrades, setOpenTrades] = useState([])
  const [closedTrades, setClosedTrades] = useState([])
  const [form, setForm] = useState(EMPTY_FORM)
  const [closePrices, setClosePrices] = useState({})
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState('open')
  const [entryConfirmation, setEntryConfirmation] = useState(null)
  const [entryConfirmationError, setEntryConfirmationError] = useState('')

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const [accountData, openData, closedData] = await Promise.all([
        request('/api/v1/paper/account'),
        request('/api/v1/paper/trades?status=open&limit=100'),
        request('/api/v1/paper/trades?status=closed&limit=100'),
      ])
      setAccount(accountData)
      setOpenTrades(openData.items || [])
      setClosedTrades(closedData.items || [])
      setError('')
      request('/api/v1/paper/monitor/status').then(setMonitorStatus).catch(() => setMonitorStatus(null))
    } catch (err) {
      setError(err.message || 'Unable to load paper account.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const initialLoad = setTimeout(() => loadData(true), 0)
    const timer = setInterval(() => loadData(true), 10000)
    return () => {
      clearTimeout(initialLoad)
      clearInterval(timer)
    }
  }, [loadData])

  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const loadEntryConfirmation = async () => {
      try {
        const data = await request('/api/v1/setups/entry-confirmation?symbol=XAUUSD', { signal: controller.signal })
        if (!cancelled) { setEntryConfirmation(data); setEntryConfirmationError('') }
      } catch (err) {
        if (!cancelled && err.name !== 'AbortError') setEntryConfirmationError(err.message || 'Entry confirmation unavailable.')
      }
    }
    loadEntryConfirmation()
    const timer = setInterval(loadEntryConfirmation, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [])

  const useConfirmedSetup = () => {
    if (!entryConfirmation?.paper_setup_eligible || entryConfirmation.direction === 'WAIT') return
    setForm({
      ...EMPTY_FORM,
      symbol: entryConfirmation.symbol || 'XAUUSD',
      direction: entryConfirmation.direction,
      entry: String(entryConfirmation.plan?.entry_reference ?? ''),
      stop_loss: String(entryConfirmation.plan?.stop_loss ?? ''),
      take_profit: String(entryConfirmation.plan?.take_profits?.[0] ?? ''),
      notes: 'Prefilled from SMC Entry Confirmation. Verify fresh quote and risk before manually opening this paper trade.',
    })
    setNotice('SMC plan copied into the paper form. Review all values; no trade has been opened.')
  }

  const totalPnl = useMemo(() => closedTrades.reduce((sum, trade) => sum + number(trade.pnl), 0), [closedTrades])
  const winCount = useMemo(() => closedTrades.filter(trade => number(trade.pnl) > 0).length, [closedTrades])
  const winRate = closedTrades.length ? (winCount / closedTrades.length) * 100 : 0
  const currency = account?.currency || 'AUD'
  const riskAmount = account?.balance ? number(account.balance) * number(account.risk_percent) / 100 : 0

  const updateForm = (key, value) => setForm(current => ({ ...current, [key]: value }))

  const openPosition = async event => {
    event.preventDefault()
    if (busy) return
    if (!window.confirm('Open this simulated paper position? No broker order will be sent.')) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const payload = {
        ...form,
        entry: Number(form.entry),
        stop_loss: Number(form.stop_loss),
        take_profit: Number(form.take_profit),
        spread_price: Number(form.spread_price || 0),
        slippage_price: Number(form.slippage_price || 0),
      }
      await request('/api/v1/paper/trades', { method: 'POST', body: JSON.stringify(payload) })
      setNotice('Paper position opened. Automatic SL/TP monitoring checks open positions while the backend is running.')
      setForm(EMPTY_FORM)
      setTab('open')
      await loadData(true)
    } catch (err) {
      setError(err.message || 'Could not open paper position.')
    } finally {
      setBusy(false)
    }
  }

  const closePosition = async trade => {
    const raw = closePrices[trade.id]
    const exit = Number(raw)
    if (!raw || !Number.isFinite(exit) || exit <= 0) {
      setError('Enter a valid simulated exit price before closing.')
      return
    }
    if (!window.confirm('Close this virtual position at ' + price(exit) + '? No broker order will be sent.')) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await request('/api/v1/paper/trades/' + trade.id + '/close', {
        method: 'POST',
        body: JSON.stringify({ exit_price: exit }),
      })
      setNotice('Paper position closed and virtual account balance updated.')
      setClosePrices(current => ({ ...current, [trade.id]: '' }))
      await loadData(true)
    } catch (err) {
      setError(err.message || 'Could not close paper position.')
    } finally {
      setBusy(false)
    }
  }

  if (loading && !account) return <div className="paper-page"><div className="paper-loading"><RefreshCw className="paper-spin" size={18}/> Loading isolated paper account…</div></div>

  return (
    <div className="paper-page">
      <div className="paper-page-heading">
        <div>
          <div className="paper-eyebrow"><span/> SIMULATION ONLY · NO BROKER EXECUTION</div>
          <h1>Paper Trading</h1>
          <p>Practice XAUUSD trade planning, track virtual risk and review your closed-trade results.</p>
        </div>
        <button className="paper-refresh" type="button" onClick={() => loadData()} disabled={loading}><RefreshCw size={14} className={loading ? 'paper-spin' : ''}/> Refresh</button>
      </div>

      {error && <div className="paper-alert paper-error"><AlertTriangle size={16}/><span>{error}</span><button type="button" onClick={() => setError('')} aria-label="Dismiss error"><X size={14}/></button></div>}
      {notice && <div className="paper-alert paper-success"><CheckCircle2 size={16}/><span>{notice}</span><button type="button" onClick={() => setNotice('')} aria-label="Dismiss message"><X size={14}/></button></div>}

      {account?.status === 'not_initialized' ? (
        <div className="paper-empty-account"><Wallet size={24}/><h3>Paper account not initialized</h3><p>Create the virtual account through the API before opening a practice position.</p></div>
      ) : (
        <>
          <div className="paper-metrics">
            <Metric label="VIRTUAL BALANCE" value={money(account?.balance, currency)} detail={'Starting: ' + money(account?.starting_balance, currency)} tone="paper-gold"/>
            <Metric label="RISK PER TRADE" value={(number(account?.risk_percent)).toFixed(2) + '%'} detail={'Approx. risk: ' + money(riskAmount, currency)}/>
            <Metric label="OPEN POSITIONS" value={String(openTrades.length)} detail="Maximum one open position"/>
            <Metric label="CLOSED TRADES" value={String(closedTrades.length)} detail={'Win rate: ' + winRate.toFixed(1) + '%'}/>
            <Metric label="REALIZED P/L" value={money(totalPnl, currency)} detail="Based on latest 100 closed trades" tone={totalPnl >= 0 ? 'paper-positive' : 'paper-negative'}/>
          </div>

          <div className="paper-mode-strip"><ShieldCheck size={16}/><span><b>Paper-only protection active</b> — virtual units are used, not broker lots. Automatic SL/TP monitoring runs only while the backend is online.</span><span className="paper-mode-pill">BROKER ORDERS OFF</span></div>

          <div className="paper-monitor-status" aria-live="polite">
            <div className="paper-monitor-heading">
              <div><span className="paper-section-kicker">AUTOMATIC SL / TP MONITOR</span><strong>{monitorStatus?.running ? 'Worker running' : monitorStatus?.enabled ? 'Worker not running' : monitorStatus ? 'Monitor disabled' : 'Status unavailable'}</strong></div>
              <span className={'paper-monitor-indicator ' + (monitorStatus?.running ? 'online' : 'offline')}>{monitorStatus?.running ? 'ACTIVE' : 'CHECK STATUS'}</span>
            </div>
            <div className="paper-monitor-details">
              <span>Cycle: <b>{monitorStatus?.last_status || 'Waiting'}</b></span>
              <span>Interval: <b>{Number.isFinite(Number(monitorStatus?.interval_seconds)) ? Number(monitorStatus.interval_seconds) + ' sec' : '—'}</b></span>
              <span>Last check: <b>{dateTime(monitorStatus?.last_cycle_completed_at)}</b></span>
              <span>Checked: <b>{Number(monitorStatus?.last_checked_positions || 0)}</b></span>
              <span>Auto-closed: <b>{Number(monitorStatus?.last_closed_positions || 0)}</b></span>
            </div>
            {monitorStatus?.last_error && <p className="paper-monitor-error">{monitorStatus.last_error}</p>}
            <p className="paper-monitor-note">{openTrades.length ? 'Open virtual positions are checked only against fresh, valid MT5 quotes.' : 'No open positions to monitor. A successful cycle does not mean a market quote was received.'}</p>
          </div>

          <section className="paper-entry-assist">
            <div className="paper-entry-assist-heading">
              <div><span className="paper-section-kicker">SMC ENTRY CONFIRMATION · XAUUSD H1</span><strong>{entryConfirmation?.paper_setup_eligible ? entryConfirmation.direction + ' SETUP ELIGIBLE' : 'WAIT · NO CONFIRMED SETUP'}</strong></div>
              <span className={entryConfirmation?.data_freshness?.status === 'fresh' ? 'fresh' : 'stale'}>{entryConfirmation?.data_freshness?.status === 'fresh' ? 'FRESH H1 DATA' : 'STALE / UNVERIFIED DATA'}</span>
            </div>
            <p>{entryConfirmation?.reason || entryConfirmationError || 'Loading SMC confirmation and paper risk checks…'}</p>
            <div className="paper-entry-checks">
              {Object.entries({
                confirmed_bos: 'BOS', directional_liquidity_sweep: 'Liquidity sweep',
                order_block_or_fvg_retest: 'OB / FVG retest',
                multi_timeframe_alignment: 'MTF alignment',
                risk_guard_clear: 'Risk guard',
                risk_policy_within_limits: 'Risk limits',
                paper_account_ready: 'Paper account',
                fresh_h1_candle: 'Fresh H1 candle',
              }).map(([key, label]) => {
                const passed = entryConfirmation?.checks?.[key] === true
                return <span key={key} className={passed ? 'passed' : 'blocked'}>{label}: {passed ? 'PASS' : 'WAIT'}</span>
              })}
            </div>
            <div className="paper-entry-assist-footer">
              <small>Risk cap 0.5% · Daily loss cap 2% · One open position · Broker orders disabled</small>
              <button type="button" onClick={useConfirmedSetup} disabled={!entryConfirmation?.paper_setup_eligible || busy}>Prefill paper form</button>
            </div>
          </section>

          <div className="paper-layout">
            <section className="paper-card">
              <div className="paper-card-heading"><div><span className="paper-section-kicker">MANUAL SIMULATION</span><h2>Open a paper position</h2></div><span className="paper-count">Risk cap ≤ 2%</span></div>
              <form className="paper-form" onSubmit={openPosition}>
                <label>Symbol<input value={form.symbol} onChange={e => updateForm('symbol', e.target.value.toUpperCase())} maxLength={20} required/></label>
                <label>Direction<select value={form.direction} onChange={e => updateForm('direction', e.target.value)}><option value="BUY">BUY / LONG</option><option value="SELL">SELL / SHORT</option></select></label>
                <label>Entry price<input type="number" step="any" min="0" value={form.entry} onChange={e => updateForm('entry', e.target.value)} placeholder="e.g. 4300.00" required/></label>
                <label>Stop loss<input type="number" step="any" min="0" value={form.stop_loss} onChange={e => updateForm('stop_loss', e.target.value)} placeholder="Required" required/></label>
                <label>Take profit<input type="number" step="any" min="0" value={form.take_profit} onChange={e => updateForm('take_profit', e.target.value)} placeholder="Required" required/></label>
                <label>Spread (price)<input type="number" step="any" min="0" value={form.spread_price} onChange={e => updateForm('spread_price', e.target.value)}/></label>
                <label>Slippage (price)<input type="number" step="any" min="0" value={form.slippage_price} onChange={e => updateForm('slippage_price', e.target.value)}/></label>
                <label className="paper-notes-field">Trade notes<textarea rows="2" maxLength="1000" value={form.notes} onChange={e => updateForm('notes', e.target.value)} placeholder="Why are you taking this setup?"/></label>
                <button className="paper-primary-action" type="submit" disabled={busy || openTrades.length > 0 || account?.status !== 'ok'}>{busy ? 'Processing…' : openTrades.length ? 'One position already open' : 'Open virtual position'}</button>
              </form>
              <p className="paper-form-note">The account engine validates SL/TP direction, minimum 1:1 risk/reward, available account and daily loss guard before saving.</p>
            </section>

            <section className="paper-card paper-position-card">
              <div className="paper-card-heading"><div><span className="paper-section-kicker">TRADE LEDGER</span><h2>Position history</h2></div><Activity size={17} className="paper-muted-icon"/></div>
              <div className="paper-tabs">
                <button type="button" className={tab === 'open' ? 'active' : ''} onClick={() => setTab('open')}>Open ({openTrades.length})</button>
                <button type="button" className={tab === 'closed' ? 'active' : ''} onClick={() => setTab('closed')}>Closed ({closedTrades.length})</button>
              </div>
              {tab === 'open' ? (
                openTrades.length ? <div className="paper-trade-list">{openTrades.map(trade => (
                  <article className="paper-trade-row" key={trade.id}>
                    <div className="paper-trade-top"><div><b>{trade.symbol}</b><span className={'paper-direction ' + trade.direction.toLowerCase()}>{trade.direction === 'BUY' ? <ArrowUpRight size={13}/> : <ArrowDownRight size={13}/>}{trade.direction}</span></div><small>#{trade.id} · {dateTime(trade.entry_time)}</small></div>
                    <div className="paper-trade-grid"><div><span>Entry</span><b>{price(trade.entry)}</b></div><div><span>Stop loss</span><b className="paper-negative">{price(trade.stop_loss)}</b></div><div><span>Take profit</span><b className="paper-positive">{price(trade.take_profit)}</b></div><div><span>Virtual units</span><b>{number(trade.units).toFixed(4)}</b></div><div><span>Risk amount</span><b>{money(trade.risk_amount, currency)}</b></div></div>
                    <div className="paper-close-row"><label>Manual exit price<input type="number" step="any" min="0" value={closePrices[trade.id] || ''} onChange={e => setClosePrices(current => ({ ...current, [trade.id]: e.target.value }))} placeholder="Exit price"/></label><button type="button" onClick={() => closePosition(trade)} disabled={busy}>Close virtual trade</button></div>
                  </article>
                ))}</div> : <div className="paper-empty"><Clock3 size={22}/><b>No open paper positions</b><span>Open a manually planned simulation to see it here. No trade is opened automatically.</span></div>
              ) : (
                closedTrades.length ? <div className="paper-trade-list">{closedTrades.map(trade => (
                  <article className="paper-trade-row paper-closed-row" key={trade.id}>
                    <div className="paper-trade-top"><div><b>{trade.symbol}</b><span className={'paper-direction ' + trade.direction.toLowerCase()}>{trade.direction}</span><span className={'paper-pnl ' + (number(trade.pnl) >= 0 ? 'positive' : 'negative')}>{money(trade.pnl, currency)}</span></div><small>#{trade.id} · {dateTime(trade.exit_time)}</small></div>
                    <div className="paper-trade-grid"><div><span>Entry → Exit</span><b>{price(trade.entry)} → {price(trade.exit_price)}</b></div><div><span>Stop loss</span><b>{price(trade.stop_loss)}</b></div><div><span>Take profit</span><b>{price(trade.take_profit)}</b></div><div><span>Exit reason</span><b>{(trade.exit_reason || 'manual').replaceAll('_', ' ')}</b></div><div><span>Virtual units</span><b>{number(trade.units).toFixed(4)}</b></div></div>
                    {trade.notes && <p className="paper-trade-notes">{trade.notes}</p>}
                  </article>
                ))}</div> : <div className="paper-empty"><Clock3 size={22}/><b>No closed trades yet</b><span>Closed paper positions will appear here with their realized P/L.</span></div>
              )}
            </section>
          </div>
        </>
      )}
      <div className="paper-disclaimer"><AlertTriangle size={14}/> This is a practice ledger, not financial advice or a live trading terminal. Prices and results are simulated from the values entered or fresh MT5 quotes used by the paper monitor.</div>
    </div>
  )
}
