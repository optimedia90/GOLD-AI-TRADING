import { useCallback, useEffect, useState } from 'react'
import { Activity, AlertTriangle, RefreshCw, ShieldCheck, FlaskConical, Radio, Database } from 'lucide-react'

const API = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

function Metric({ label, value, note }) {
  return <div className="advanced-metric"><span>{label}</span><strong>{value ?? '—'}</strong>{note && <small>{note}</small>}</div>
}

export default function Phase15Page({ timeframe = 'M15' }) {
  const [validation, setValidation] = useState(null)
  const [shadow, setShadow] = useState(null)
  const [stability, setStability] = useState(null)
  const [loading, setLoading] = useState(false)
  const [stepping, setStepping] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const request = async (url, options = {}) => {
    const response = await fetch(API + url, { headers: { Accept: 'application/json', 'Content-Type': 'application/json' }, ...options })
    const data = await response.json()
    if (!response.ok) throw new Error(data.detail || data.message || 'Phase 15 request failed.')
    return data
  }

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const [s, h] = await Promise.all([
        request('/api/v1/phase15/stability'),
        request('/api/v1/phase15/shadow?limit=100'),
      ])
      setStability(s); setShadow(h); setError('')
    } catch (e) { setError(e.message || 'Unable to load Phase 15 status.') }
    finally { setLoading(false) }
  }, [])

  useEffect(() => { const timer = setTimeout(() => { refresh() }, 0); return () => clearTimeout(timer) }, [refresh])

  const runValidation = async () => {
    setLoading(true); setNotice('')
    try {
      const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '500' })
      const market = await request('/api/v1/market-data/candles?' + params)
      if (market.status !== 'ok' || !Array.isArray(market.candles)) throw new Error(market.message || 'Historical MT5 candles are unavailable.')
      const result = await request('/api/v1/phase15/historical/validate', {
        method: 'POST', body: JSON.stringify({ candles: market.candles, walk_forward_folds: 4, monte_carlo_runs: 1000, seed: 1501 }),
      })
      setValidation(result); setNotice('Historical regime and chronology report generated. Trade statistics require supplied closed-trade R multiples.')
      setError('')
    } catch (e) { setError(e.message || 'Historical validation failed.') }
    finally { setLoading(false) }
  }

  const runShadowStep = async () => {
    setStepping(true); setNotice('')
    try {
      const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe })
      const result = await request('/api/v1/phase15/shadow/step?' + params, { method: 'POST' })
      setNotice(result.status === 'ok' ? 'Shadow step completed. Virtual trade ledger reconciled; no broker orders were sent.' : (result.message || result.status))
      await refresh(); setError('')
    } catch (e) { setError(e.message || 'Shadow step failed.') }
    finally { setStepping(false) }
  }

  const counts = shadow?.counts || {}
  const integrity = stability?.database?.integrity
  return (
    <div className="advanced-strategy-page phase3-page">
      <div className="page-title-row">
        <div><div className="eyebrow">PHASE 15 · VALIDATION & RELIABILITY</div><h1>Validation & Shadow Mode</h1>
          <p className="advanced-subtitle">Historical regime coverage, statistical diagnostics, virtual signal tracking and persistent service health.</p></div>
        <button className="chart-tool" onClick={refresh} disabled={loading}><RefreshCw size={14}/> Refresh</button>
      </div>
      <div className="panel advanced-toolbar"><div><strong>XAUUSD</strong><small>{timeframe} · MT5 read-only market data · virtual execution only</small></div>
        <div className="timeframes"><button onClick={runValidation} disabled={loading}><FlaskConical size={14}/> Run validation</button><button onClick={runShadowStep} disabled={stepping}><Radio size={14}/> {stepping ? 'Processing…' : 'Run shadow step'}</button></div>
      </div>
      {error && <div className="advanced-error" role="alert"><AlertTriangle size={16}/>{error}</div>}
      {notice && <div className="advanced-news-note">{notice}</div>}
      <div className="advanced-metric-grid">
        <Metric label="SQLite integrity" value={integrity || 'Checking'} note={stability?.status || 'Service status'}/>
        <Metric label="Open virtual trades" value={counts.open ?? 0} note="Persisted across restarts"/>
        <Metric label="Closed virtual trades" value={counts.closed ?? 0} note="SL / TP reconciled"/>
        <Metric label="Tracked candles" value={stability?.database?.counts?.shadow_candles ?? 0} note="Duplicate-safe candle keys"/>
      </div>
      <section className="panel advanced-component-card">
        <div className="advanced-card-heading"><strong><Activity size={16}/> 15.1 · Historical validation</strong><span className="advanced-status caution">{validation?.status || 'Not run'}</span></div>
        {validation ? <>
          <div className="advanced-data-row"><span>Historical candles</span><b>{validation.candle_count}</b></div>
          <div className="advanced-data-row"><span>Regimes observed</span><b>{validation.regime_coverage?.regimes_observed?.join(', ') || '—'}</b></div>
          <div className="advanced-data-row"><span>Trending / ranging coverage</span><b>{String(!!validation.regime_coverage?.trending)} / {String(!!validation.regime_coverage?.ranging)}</b></div>
          <div className="advanced-data-row"><span>High / low volatility coverage</span><b>{String(!!validation.regime_coverage?.high_volatility)} / {String(!!validation.regime_coverage?.low_volatility)}</b></div>
          <div className="advanced-data-row"><span>Chronological walk-forward folds</span><b>{validation.walk_forward?.folds?.length ?? 0}</b></div>
          <div className="advanced-data-row"><span>Out-of-sample holdout candles</span><b>{validation.out_of_sample?.holdout_candles ?? 0}</b></div>
        </> : <p>Run validation to inspect the currently available historical MT5 sample. This page does not fabricate missing market regimes.</p>}
      </section>
      <section className="panel advanced-component-card">
        <div className="advanced-card-heading"><strong><FlaskConical size={16}/> 15.2 · Statistical testing</strong><span className="advanced-status caution">Diagnostics</span></div>
        <div className="advanced-data-row"><span>Closed trade sample size</span><b>{validation?.trade_distribution?.sample_size ?? 0}</b></div>
        <div className="advanced-data-row"><span>Win rate / Net R</span><b>{validation?.trade_distribution?.win_rate_percent ?? '—'}% / {validation?.trade_distribution?.net_r ?? '—'} R</b></div>
        <div className="advanced-data-row"><span>Monte Carlo</span><b>{validation?.monte_carlo?.runs ? validation.monte_carlo.runs + ' runs' : 'Awaiting closed-trade R data'}</b></div>
        <div className="advanced-data-row"><span>Parameter sensitivity</span><b>{validation?.parameter_sensitivity?.status || 'Requires predeclared parameter grid'}</b></div>
        <small className="advanced-muted">Walk-forward here describes chronological candle folds. It is not strategy-performance walk-forward until each fold is evaluated by the strategy simulator. Trade distribution and Monte Carlo require closed-trade R multiples.</small>
      </section>
      <section className="panel advanced-component-card">
        <div className="advanced-card-heading"><strong><Radio size={16}/> 15.3 · Shadow mode</strong><span className="advanced-status good">No broker orders</span></div>
        {(shadow?.trades || []).slice(0, 12).map(t => <div className="advanced-data-row" key={t.id}><span>{t.symbol} · {t.timeframe} · {t.direction} · {t.entry_time}</span><b>{t.status === 'open' ? 'OPEN' : t.outcome?.toUpperCase() + ' · ' + (t.r_multiple ?? '—') + 'R'}</b></div>)}
        {!shadow?.trades?.length && <p>No virtual trades recorded yet. Run a shadow step when MT5 data is available.</p>}
      </section>
      <section className="panel advanced-component-card">
        <div className="advanced-card-heading"><strong><Database size={16}/> 15.4 · Stability & recovery</strong><span className="advanced-status good">{integrity === 'ok' ? 'Healthy' : 'Check status'}</span></div>
        <div className="advanced-data-row"><span>Database integrity</span><b>{integrity || '—'}</b></div>
        <div className="advanced-data-row"><span>Restart recovery</span><b>{stability?.restart_recovery || '—'}</b></div>
        <div className="advanced-data-row"><span>Duplicate candle protection</span><b>{stability?.duplicate_candle_guard || '—'}</b></div>
        {(stability?.recent_stability_events || []).map((event, i) => <div className="advanced-data-row" key={i}><span>{event.event_type}</span><b>{event.event_time}</b></div>)}
      </section>
      <div className="advanced-footer-note"><ShieldCheck size={14}/> Shadow mode is virtual only. No broker order placement, modification or closure is available in Phase 15.</div>
    </div>
  )
}
