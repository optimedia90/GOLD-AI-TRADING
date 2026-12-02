import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity, AlertTriangle, CheckCircle2, Clock3, Layers3, RefreshCw,
  ShieldAlert, ShieldCheck, TrendingDown, TrendingUp, Waves,
} from 'lucide-react'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const TIMEFRAMES = ['M5', 'M15', 'H1', 'H4']

function label(value) {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  return String(value).replaceAll('_', ' ')
}

function statusTone(status) {
  const value = String(status || '').toLowerCase()
  if (['ok', 'confirmed', 'passed', 'high', 'bullish', 'aligned', 'context_ready'].includes(value)) return 'good'
  if (['error', 'blocked', 'weak', 'bearish', 'conflict'].includes(value)) return 'bad'
  return 'caution'
}

function Metric({ title, value, detail, tone = 'neutral' }) {
  return (
    <div className="advanced-metric">
      <span>{title}</span>
      <strong className={tone}>{label(value)}</strong>
      {detail && <small>{detail}</small>}
    </div>
  )
}

function ComponentCard({ title, status, children }) {
  return (
    <section className="panel advanced-component-card">
      <div className="advanced-card-heading">
        <strong>{title}</strong>
        <span className={'advanced-status ' + statusTone(status)}>{label(status)}</span>
      </div>
      {children}
    </section>
  )
}

export default function AdvancedStrategyPage({ timeframe = 'M15' }) {
  const [selectedTimeframe, setSelectedTimeframe] = useState(TIMEFRAMES.includes(timeframe) ? timeframe : 'M15')
  const [payload, setPayload] = useState(null)
  const [feedState, setFeedState] = useState('loading')
  const [error, setError] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  useEffect(() => {
    if (TIMEFRAMES.includes(timeframe)) setSelectedTimeframe(timeframe)
  }, [timeframe])

  const refresh = useCallback(async (signal) => {
    setFeedState(previous => previous === 'connected' ? 'refreshing' : 'loading')
    try {
      const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe: selectedTimeframe })
      const response = await fetch(API_BASE + '/api/v1/strategy/advanced?' + params, {
        signal, headers: { Accept: 'application/json' },
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || data.message || 'Advanced strategy request failed.')
      if (data.status !== 'ok') throw new Error(data.message || 'Completed MT5 candle data is not available.')
      setPayload(data)
      setFeedState('connected')
      setError('')
      setLastUpdated(new Date())
    } catch (requestError) {
      if (requestError.name === 'AbortError') return
      setFeedState('offline')
      setError(requestError.message || 'Unable to load advanced strategy analysis.')
    }
  }, [selectedTimeframe])

  useEffect(() => {
    const controller = new AbortController()
    refresh(controller.signal)
    const timer = setInterval(() => refresh(controller.signal), 30000)
    return () => {
      controller.abort()
      clearInterval(timer)
    }
  }, [refresh])

  const components = payload?.components || {}
  const structure = components.market_structure || {}
  const liquidity = components.liquidity || {}
  const zones = components.order_blocks_fvg || {}
  const premium = components.premium_discount || {}
  const mtf = components.multi_timeframe || {}
  const confluence = components.confluence || {}
  const context = components.trend_strength_volatility_news || {}
  const session = components.session_strategy || {}
  const news = context.news_risk || {}
  const readiness = payload?.readiness || {}

  const timeframeRows = useMemo(() => {
    const source = mtf.timeframes || mtf.trends || mtf
    return TIMEFRAMES.map(tf => {
      const item = source?.[tf] || {}
      return { timeframe: tf, trend: item.trend || item.bias || item.direction || (typeof item === 'string' ? item : 'unknown'), detail: item.reason || item.structure || '' }
    })
  }, [mtf])

  const orderBlockCount = (zones.bullish_order_blocks?.length || 0) + (zones.bearish_order_blocks?.length || 0)
  const fvgCount = (zones.bullish_fvgs?.length || 0) + (zones.bearish_fvgs?.length || 0)
  const direction = confluence.direction || confluence.bias || 'WAIT'
  const trend = structure.trend || structure.bias || 'unknown'
  const trendStrength = context.trend_strength || {}
  const volatility = context.volatility_regime || {}
  const adx = trendStrength.adx_14 ?? trendStrength.adx ?? null
  const newsStatus = news.status || 'unavailable'

  return (
    <div className="advanced-strategy-page">
      <div className="page-title-row">
        <div>
          <div className="eyebrow">PHASE 2 · SHADOW ANALYSIS</div>
          <h1>Advanced Strategy Engine</h1>
          <p className="advanced-subtitle">Live strategy context from completed MetaTrader 5 candles. Analysis only; no order execution.</p>
        </div>
        <div className={'advanced-feed-pill ' + (feedState === 'connected' || feedState === 'refreshing' ? 'good' : 'caution')}>
          <i /> {feedState === 'connected' ? 'LIVE ANALYSIS' : feedState === 'refreshing' ? 'UPDATING' : feedState.toUpperCase()}
        </div>
      </div>

      <div className="panel advanced-toolbar">
        <div><strong>XAUUSD</strong><small>Gold / US Dollar · MT5</small></div>
        <div className="advanced-toolbar-actions">
          <div className="timeframes">{TIMEFRAMES.map(tf => <button key={tf} className={selectedTimeframe === tf ? 'selected' : ''} onClick={() => setSelectedTimeframe(tf)}>{tf}</button>)}</div>
          <button className="chart-tool" onClick={() => refresh()}><RefreshCw size={14} /> Refresh</button>
        </div>
      </div>

      {error && <div className="advanced-error" role="alert"><AlertTriangle size={16} /> {error}</div>}

      {payload && <>
        <div className="advanced-readiness panel">
          <div className="advanced-readiness-icon">{readiness.status === 'blocked' ? <ShieldAlert /> : <ShieldCheck />}</div>
          <div className="advanced-readiness-copy">
            <span>ENGINE READINESS</span>
            <strong className={statusTone(readiness.status)}>{label(readiness.status)}</strong>
            <small>{readiness.is_trade_signal ? 'Signal eligibility is reported by the engine.' : 'Context analysis only · This is not a trade signal.'}</small>
          </div>
          <div className="advanced-readiness-meta">
            <span>Session: <b>{label(session.session)}</b></span>
            <span>Trade window: <b>{session.trade_window ? 'Open' : 'Closed / unknown'}</b></span>
            <span>News: <b className={statusTone(newsStatus)}>{label(newsStatus)} · {label(news.risk)}</b></span>
          </div>
        </div>

        <div className="advanced-metric-grid">
          <Metric title="Market structure" value={trend} tone={statusTone(trend)} detail={structure.last_swing ? 'Latest swing available' : 'Structure analysis'} />
          <Metric title="Confluence direction" value={direction} tone={statusTone(direction)} detail={`BUY ${confluence.scores?.BUY ?? '—'} · SELL ${confluence.scores?.SELL ?? '—'}`} />
          <Metric title="ADX (14)" value={adx === null ? '—' : Number(adx).toFixed(2)} detail={label(trendStrength.label || trendStrength.strength)} />
          <Metric title="Volatility regime" value={volatility.label || volatility.regime || 'unknown'} tone={statusTone(volatility.label || volatility.regime)} detail={volatility.atr_14 != null ? `ATR ${Number(volatility.atr_14).toFixed(2)}` : ''} />
        </div>

        <div className="advanced-component-grid">
          <ComponentCard title="Market Structure · BOS" status={structure.status}>
            <div className="advanced-data-row"><span>Trend</span><b>{label(trend)}</b></div>
            <div className="advanced-data-row"><span>Break of Structure</span><b>{label(structure.bos_validation?.status || structure.bos?.status)}</b></div>
            <div className="advanced-data-row"><span>CHoCH validation</span><b>{label(components.choch_validation?.status)}</b></div>
          </ComponentCard>
          <ComponentCard title="Liquidity Sweep" status={liquidity.status}>
            <div className="advanced-data-row"><span>Sweep validation</span><b>{label(liquidity.sweep_validation?.status)}</b></div>
            <div className="advanced-data-row"><span>Detected sweeps</span><b>{liquidity.liquidity_sweeps?.length ?? (liquidity.liquidity_sweep ? 1 : 0)}</b></div>
            <div className="advanced-data-row"><span>Equal liquidity pools</span><b>{liquidity.equal_highs?.length ?? 0} highs · {liquidity.equal_lows?.length ?? 0} lows</b></div>
          </ComponentCard>
          <ComponentCard title="Order Blocks & FVG" status={zones.status}>
            <div className="advanced-data-row"><span>Order blocks</span><b>{orderBlockCount}</b></div>
            <div className="advanced-data-row"><span>Fair Value Gaps</span><b>{fvgCount}</b></div>
            <div className="advanced-data-row"><span>Bullish / bearish OB</span><b>{zones.bullish_order_blocks?.length ?? 0} / {zones.bearish_order_blocks?.length ?? 0}</b></div>
          </ComponentCard>
          <ComponentCard title="Premium / Discount" status={premium.status}>
            <div className="advanced-data-row"><span>Zone</span><b>{label(premium.zone || premium.location)}</b></div>
            <div className="advanced-data-row"><span>Position in range</span><b>{premium.position_percent == null ? '—' : Number(premium.position_percent).toFixed(1) + '%'}</b></div>
            <div className="advanced-data-row"><span>Range high / low</span><b>{premium.range_high ?? '—'} / {premium.range_low ?? '—'}</b></div>
          </ComponentCard>
          <ComponentCard title="Multi-Timeframe Alignment" status={mtf.status}>
            <div className="advanced-mtf-list">{timeframeRows.map(row => <div key={row.timeframe}><b>{row.timeframe}</b><span className={statusTone(row.trend)}>{label(row.trend)}</span></div>)}</div>
            <small className="advanced-muted">Timeframe alignment is contextual, not a probability.</small>
          </ComponentCard>
          <ComponentCard title="Trend & Volatility" status={context.status || trendStrength.status}>
            <div className="advanced-data-row"><span>ADX (14)</span><b>{adx == null ? '—' : Number(adx).toFixed(2)}</b></div>
            <div className="advanced-data-row"><span>Volatility</span><b>{label(volatility.label || volatility.regime)}</b></div>
            <div className="advanced-data-row"><span>ATR (14)</span><b>{volatility.atr_14 == null ? '—' : Number(volatility.atr_14).toFixed(2)}</b></div>
          </ComponentCard>
          <ComponentCard title="Session Strategy" status={session.status}>
            <div className="advanced-data-row"><span>Active session</span><b>{label(session.session)}</b></div>
            <div className="advanced-data-row"><span>Strategy profile</span><b>{label(session.strategy)}</b></div>
            <div className="advanced-data-row"><span>Trade window</span><b>{session.trade_window ? 'Open' : 'Closed'}</b></div>
          </ComponentCard>
          <ComponentCard title="Economic News Risk" status={newsStatus}>
            <div className="advanced-data-row"><span>Risk</span><b className={statusTone(news.risk)}>{label(news.risk)}</b></div>
            <div className="advanced-data-row"><span>Calendar source</span><b>{label(news.source || 'Not connected')}</b></div>
            <div className="advanced-news-note">{news.reason || news.note || 'No nearby USD event returned by the configured calendar.'}</div>
          </ComponentCard>
        </div>

        {(readiness.blockers?.length > 0 || readiness.cautions?.length > 0) && <section className="panel advanced-alerts">
          <strong><AlertTriangle size={15} /> Readiness checks</strong>
          {readiness.blockers?.map((item, index) => <p key={'b' + index} className="bad">Blocker: {item}</p>)}
          {readiness.cautions?.map((item, index) => <p key={'c' + index} className="caution">Caution: {item}</p>)}
        </section>}
      </>}

      {!payload && !error && <div className="panel advanced-loading"><Activity className="spin" /> Loading completed-candle strategy analysis…</div>}

      <div className="advanced-footer-note">
        <AlertTriangle size={14} /> Shadow mode only. No BUY/SELL override, no broker orders, and no guaranteed trading outcome.
        {lastUpdated && <span>Last updated {lastUpdated.toLocaleTimeString()}</span>}
      </div>
    </div>
  )
}
