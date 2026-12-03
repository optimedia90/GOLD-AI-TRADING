import { useCallback, useEffect, useState } from 'react'
import { Activity, AlertTriangle, Brain, RefreshCw, ShieldCheck } from 'lucide-react'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const TIMEFRAMES = ['M5', 'M15', 'H1', 'H4']

function pretty(value) {
  if (value === null || value === undefined || value === '') return '—'
  return String(value).replaceAll('_', ' ')
}

export default function Phase3AnalysisPage({ timeframe = 'M15' }) {
  const [selectedTimeframe, setSelectedTimeframe] = useState(TIMEFRAMES.includes(timeframe) ? timeframe : 'M15')
  const [payload, setPayload] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const refresh = useCallback(async (signal) => {
    try {
      const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe: selectedTimeframe })
      const response = await fetch(API_BASE + '/api/v1/analysis/phase3?' + params, {
        signal, headers: { Accept: 'application/json' },
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || data.message || 'Phase 3 analysis request failed.')
      if (data.status !== 'ok') throw new Error(data.message || 'Phase 3 analysis is unavailable.')
      setPayload(data)
      setError('')
    } catch (requestError) {
      if (requestError.name !== 'AbortError') {
        setPayload(null)
        setError(requestError.message || 'Unable to load Phase 3 analysis.')
      }
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [selectedTimeframe])

  useEffect(() => {
    const controller = new AbortController()
    Promise.resolve().then(() => {
      if (!controller.signal.aborted) {
        setLoading(true)
        refresh(controller.signal)
      }
    })
    return () => controller.abort()
  }, [refresh])

  const quality = payload?.signal_quality || {}
  const regime = payload?.market_regime || {}
  const falseRisk = payload?.false_signal_detection || {}
  const explanation = payload?.signal_explanation || {}
  const strategies = payload?.strategy_confluence?.strategy_votes || []
  const scenarios = payload?.strategy_performance_comparison?.scenarios || []
  const walkForward = payload?.walk_forward_comparison?.combined_out_of_sample || []

  return (
    <div className="advanced-strategy-page phase3-page">
      <div className="page-title-row">
        <div>
          <div className="eyebrow">PHASE 3 · ADVANCED AI ANALYSIS</div>
          <h1>Advanced AI Analysis</h1>
          <p className="advanced-subtitle">Multi-strategy evidence, historical analogues, market regime and signal diagnostics. Shadow mode only.</p>
        </div>
        <button className="chart-tool" onClick={() => refresh()} disabled={loading}><RefreshCw size={14} /> Refresh</button>
      </div>

      <div className="panel advanced-toolbar">
        <div><strong>XAUUSD</strong><small>Gold / US Dollar · MT5 completed candles</small></div>
        <div className="timeframes">{TIMEFRAMES.map(tf => <button key={tf} className={selectedTimeframe === tf ? 'selected' : ''} onClick={() => setSelectedTimeframe(tf)}>{tf}</button>)}</div>
      </div>

      {error && <div className="advanced-error" role="alert"><AlertTriangle size={16} /> {error}</div>}
      {loading && !payload && <div className="panel advanced-loading"><Activity className="spin" /> Loading Phase 3 analysis…</div>}

      {payload && <>
        <div className="advanced-metric-grid">
          <div className="advanced-metric"><span>Signal quality</span><strong>{quality.score ?? '—'} / 100</strong><small>{pretty(quality.label)} · rule evidence, not probability</small></div>
          <div className="advanced-metric"><span>Market regime</span><strong>{pretty(regime.regime)}</strong><small>{pretty(regime.trend)} · {pretty(regime.volatility)} volatility</small></div>
          <div className="advanced-metric"><span>False-signal risk</span><strong>{falseRisk.risk_score ?? '—'} / 100</strong><small>{pretty(falseRisk.risk_label)}</small></div>
          <div className="advanced-metric"><span>Historical analogues</span><strong>{payload.historical_patterns?.matches ?? '—'}</strong><small>Minimum sample: {payload.historical_patterns?.minimum_matches ?? 5}</small></div>
        </div>

        <section className="panel advanced-alerts">
          <strong><Brain size={16} /> AI-style signal explanation · deterministic</strong>
          <p>{explanation.headline}</p>
          <p>{explanation.plain_language}</p>
          <div className="advanced-data-row"><span>Supporting strategies</span><b>{explanation.supporting_factors?.join(', ') || 'None'}</b></div>
          <div className="advanced-data-row"><span>Opposing strategies</span><b>{explanation.opposing_factors?.join(', ') || 'None'}</b></div>
          {explanation.risk_warnings?.map((warning, index) => <p className="caution" key={index}>{warning}</p>)}
        </section>

        <div className="advanced-component-grid">
          <section className="panel advanced-component-card">
            <div className="advanced-card-heading"><strong>Multiple strategy confluence</strong><span className="advanced-status good">{pretty(payload.strategy_confluence?.quality_label)}</span></div>
            {strategies.map(item => <div className="advanced-data-row" key={item.strategy}><span>{item.strategy}</span><b>{item.vote} · {item.weight} pts</b></div>)}
          </section>
          <section className="panel advanced-component-card">
            <div className="advanced-card-heading"><strong>False signal detection</strong><span className="advanced-status caution">{pretty(falseRisk.risk_label)}</span></div>
            {falseRisk.flags?.length ? falseRisk.flags.map(item => <div className="advanced-data-row" key={item.code}><span>{item.reason}</span><b>+{item.points}</b></div>) : <p>No current warning flags.</p>}
          </section>
          <section className="panel advanced-component-card">
            <div className="advanced-card-heading"><strong>Historical pattern recognition</strong><span className="advanced-status caution">{payload.historical_patterns?.matches ?? 0} matches</span></div>
            <div className="advanced-data-row"><span>Up / down / flat</span><b>{payload.historical_patterns?.up ?? 0} / {payload.historical_patterns?.down ?? 0} / {payload.historical_patterns?.flat ?? 0}</b></div>
            <div className="advanced-data-row"><span>Favorable / adverse to signal</span><b>{payload.historical_patterns?.favorable_matches ?? '—'} / {payload.historical_patterns?.adverse_matches ?? '—'}</b></div>
            <div className="advanced-data-row"><span>Historical favorable share</span><b>{payload.historical_patterns?.favorable_share_percent == null ? '—' : payload.historical_patterns.favorable_share_percent + '%'}</b></div>
            <div className="advanced-news-note">{payload.historical_patterns?.sample_warning || payload.historical_patterns?.message}</div>
            <small className="advanced-muted">{payload.historical_patterns?.method || 'Analogue method unavailable.'}</small>
            {(payload.historical_patterns?.analogue_examples || []).slice(-5).map((item, index) => <div className="advanced-data-row" key={item.pattern_end_time || index}><span>{item.pattern_end_time || 'Historical match'} · {item.similarity_percent}% match</span><b>{item.outcome} · {item.forward_change}</b></div>)}
          </section>
          <section className="panel advanced-component-card">
            <div className="advanced-card-heading"><strong>Walk-forward strategy comparison</strong><span className="advanced-status caution">Out of sample</span></div>
            {walkForward.map(item => <div className="advanced-data-row" key={item.scenario}><span>{item.label || item.scenario}</span><b>{item.net_r ?? '—'} R · {item.closed_trades ?? 0} trades</b></div>)}
            {!walkForward.length && <p>More historical candles are needed for walk-forward comparison.</p>}
          </section>
        </div>

        <section className="panel advanced-component-card">
          <div className="advanced-card-heading"><strong>Strategy performance comparison</strong><span className="advanced-status caution">Historical simulation</span></div>
          <div className="advanced-data-row"><b>Scenario</b><b>Closed · Win rate · Net R</b></div>
          {scenarios.map(item => <div className="advanced-data-row" key={item.scenario}><span>{item.label || item.scenario}</span><b>{item.closed_trades ?? 0} · {item.win_rate_percent ?? '—'}% · {item.net_r ?? '—'} R</b></div>)}
          <small className="advanced-muted">Fixed predeclared filters; sample size and costs matter. No automatic strategy switching.</small>
        </section>
      </>}

      <div className="advanced-footer-note"><ShieldCheck size={14} /> Shadow analysis only. No signal override, no broker orders, no live AI provider, and no guaranteed outcome.</div>
    </div>
  )
}
