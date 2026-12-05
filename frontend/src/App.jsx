import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, ArrowDownRight, BarChart3, Bell, Bot, Brain, CalendarDays, CandlestickChart,
  Clock3, Crosshair, Gauge, Globe2, Home, Layers3,
  LineChart, Menu, MessageSquare, Settings, ShieldCheck, SlidersHorizontal,
  Sparkles, Target, TrendingUp, UserRound, Wallet, Zap
} from 'lucide-react'
const AISignalsPage = lazy(() => import('./AISignalsPage'))
const AdditionalPages = lazy(() => import('./AdditionalPages'))
import './App.css'

const navItems = [
  { label: 'Dashboard', icon: Home },
  { label: 'AI Signals', icon: Crosshair },
  { label: 'Live Chart', icon: CandlestickChart },
  { label: 'AI Analysis', icon: Brain },
  { label: 'AI Intelligence', icon: Sparkles },
  { label: 'AI Bots Control', icon: Bot },
  { label: 'Signal History', icon: Clock3 },
  { label: 'Performance', icon: Activity },
  { label: 'Backtesting', icon: BarChart3 },
  { label: 'News & Calendar', icon: CalendarDays },
  { label: 'Risk Management', icon: ShieldCheck },
  { label: 'AI Assistant', icon: MessageSquare },
  { label: 'Settings', icon: Settings },
]

function GoldChart({ timeframe, onFeedUpdate }) {
  const chartRef = useRef(null)
  const apiBaseRaw = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
  const apiBase = apiBaseRaw.endsWith('/') ? apiBaseRaw.slice(0, -1) : apiBaseRaw

  useEffect(() => {
    if (!chartRef.current) return
    let chart
    let resizeObserver
    let cancelled = false
    let candleRequestInFlight = false
    let tickRequestInFlight = false
    let indicatorRequestInFlight = false
    let initialized = false
    let chartLoadFailed = false
    let chartLibrary = null
    let candleSeries
    let volumeSeries
    let ema9Series
    let ema21Series
    let latestBar = null
    let lastTickTimeMsc = 0
    let lastIndicatorRefresh = 0
    const controller = new AbortController()
    const timeframeSeconds = { M1: 60, M5: 300, M15: 900, H1: 3600, H4: 14400, D1: 86400 }
    const periodSeconds = timeframeSeconds[timeframe] || 60
    const toChartTime = value => Math.floor(new Date(value).getTime() / 1000)
    const candleParams = count => new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: String(count) })
    const fetchJson = async url => {
      const response = await fetch(url, { signal: controller.signal, headers: { Accept: 'application/json' } })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || data.message || 'MT5 market-data request failed.')
      return data
    }
    const validRows = items => items.map(item => ({
      time: toChartTime(item.time), open: Number(item.open), high: Number(item.high),
      low: Number(item.low), close: Number(item.close),
    })).filter(item => Number.isFinite(item.time) && [item.open, item.high, item.low, item.close].every(Number.isFinite))
    const updateIndicators = async () => {
      if (indicatorRequestInFlight || cancelled) return
      indicatorRequestInFlight = true
      try {
        const data = await fetchJson(apiBase + '/api/v1/market-data/indicators?' + candleParams('200'))
        const items = Array.isArray(data.indicators) ? data.indicators : []
        const ema9 = items.filter(item => Number.isFinite(item.ema_9)).map(item => ({ time: toChartTime(item.time), value: Number(item.ema_9) }))
        const ema21 = items.filter(item => Number.isFinite(item.ema_21)).map(item => ({ time: toChartTime(item.time), value: Number(item.ema_21) }))
        if (ema9Series && ema9.length) ema9Series.setData(ema9)
        if (ema21Series && ema21.length) ema21Series.setData(ema21)
        lastIndicatorRefresh = Date.now()
      } finally {
        indicatorRequestInFlight = false
      }
    }

    const loadChart = async () => {
      if (candleRequestInFlight || cancelled) return
      candleRequestInFlight = true
      try {
        const count = initialized ? 2 : 120
        const candleData = await fetchJson(apiBase + '/api/v1/market-data/candles?' + candleParams(count))
        if (candleData.status !== 'ok' || !Array.isArray(candleData.candles) || !candleData.candles.length) {
          throw new Error(candleData.message || 'MT5 candle feed is unavailable.')
        }
        if (cancelled) return
        chartLoadFailed = false
        const rows = validRows(candleData.candles)
        if (!rows.length) throw new Error('MT5 returned invalid candle data.')
        const latestCandle = candleData.candles[candleData.candles.length - 1]
        const latestRow = rows[rows.length - 1]
        if (!initialized) {
          // Load the charting library only when the chart component mounts.
          chartLibrary = chartLibrary || await import('lightweight-charts')
          if (cancelled) return
          const { createChart, CandlestickSeries, HistogramSeries, LineSeries } = chartLibrary
          chart = createChart(chartRef.current, {
            width: chartRef.current.clientWidth, height: 340,
            layout: { background: { color: '#07111d' }, textColor: '#9aa9bb', fontFamily: 'Inter, Segoe UI, sans-serif' },
            grid: { vertLines: { color: 'rgba(111,139,166,.10)' }, horzLines: { color: 'rgba(111,139,166,.10)' } },
            rightPriceScale: { borderColor: 'rgba(129,155,180,.18)' },
            timeScale: { borderColor: 'rgba(129,155,180,.18)', timeVisible: true },
            crosshair: { vertLine: { color: '#d5ad50', labelBackgroundColor: '#8a6724' }, horzLine: { color: '#d5ad50', labelBackgroundColor: '#8a6724' } },
            handleScroll: true, handleScale: true,
          })
          candleSeries = chart.addSeries(CandlestickSeries, {
            upColor: '#19c889', downColor: '#f05e68', borderUpColor: '#19c889',
            borderDownColor: '#f05e68', wickUpColor: '#19c889', wickDownColor: '#f05e68',
          })
          candleSeries.setData(rows)
          volumeSeries = chart.addSeries(HistogramSeries, {
            priceFormat: { type: 'volume' }, priceScaleId: '', color: 'rgba(25,200,137,.45)',
          })
          volumeSeries.setData(candleData.candles.map((item, index) => ({
            time: rows[index]?.time, value: Number(item.tick_volume) || 0,
            color: Number(item.close) >= Number(item.open) ? 'rgba(25,200,137,.38)' : 'rgba(240,94,104,.38)',
          })).filter(item => item.time !== undefined))
          ema9Series = chart.addSeries(LineSeries, { color: '#26a7ff', lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
          ema21Series = chart.addSeries(LineSeries, { color: '#e6b84f', lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
          latestBar = { ...latestRow }
          chart.timeScale().fitContent()
          resizeObserver = new ResizeObserver(() => chart?.applyOptions({ width: chartRef.current?.clientWidth || 700 }))
          resizeObserver.observe(chartRef.current)
          initialized = true
          try { await updateIndicators() } catch (error) {
            if (error.name !== 'AbortError') console.warn('Initial indicator load failed:', error)
          }
        } else {
          // Refresh candle/volume history less often; the tick endpoint updates price between snapshots.
          candleSeries.update(latestRow)
          volumeSeries.update({
            time: latestRow.time,
            value: Number(latestCandle.tick_volume) || 0,
            color: Number(latestCandle.close) >= Number(latestCandle.open) ? 'rgba(25,200,137,.38)' : 'rgba(240,94,104,.38)',
          })
          latestBar = { ...latestRow }
        }
        onFeedUpdate({ status: 'candles_only', price: Number(latestCandle.close), time: latestCandle.time, source: candleData.source || 'MetaTrader 5 terminal' })
        chartRef.current?.setAttribute('data-feed-status', 'connected')
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') {
          chartLoadFailed = true
          onFeedUpdate({ status: 'offline', error: error.message })
          chartRef.current?.setAttribute('data-feed-status', 'offline')
          chartRef.current?.setAttribute('aria-label', error.message)
        }
      } finally {
        candleRequestInFlight = false
      }
    }

    const loadTick = async () => {
      if (!initialized || tickRequestInFlight || cancelled || !latestBar) return
      tickRequestInFlight = true
      try {
        const requestStartedAt = performance.now()
        const tick = await fetchJson(apiBase + '/api/v1/market-data/tick?symbol=XAUUSD')
        const requestRttMs = Math.round(performance.now() - requestStartedAt)
        if (cancelled) return
        if (tick.status !== 'ok') {
          onFeedUpdate({ status: 'candles_only', price: latestBar.close, time: new Date(latestBar.time * 1000).toISOString(), source: 'MetaTrader 5 historical candles', error: tick.message || 'MT5 live tick is unavailable.', roundTripMs: requestRttMs })
          return
        }
        const tickTime = tick.time_msc ? Math.floor(Number(tick.time_msc) / 1000) : toChartTime(tick.time)
        const tickTimeMsc = Number(tick.time_msc) || tickTime * 1000
        const price = Number(tick.price)
        if (!Number.isFinite(tickTime) || !Number.isFinite(price) || price <= 0) {
          onFeedUpdate({ status: 'candles_only', price: latestBar.close, time: new Date(latestBar.time * 1000).toISOString(), source: 'MetaTrader 5 historical candles', error: 'MT5 returned an invalid tick.', roundTripMs: requestRttMs })
          return
        }
        const tickAgeMs = Math.max(0, Date.now() - tickTimeMsc)
        onFeedUpdate({
          status: tickAgeMs > 5000 ? 'stale' : 'connected',
          price, time: tick.time, source: tick.source || 'MetaTrader 5 terminal',
          roundTripMs: requestRttMs, tickAgeMs,
        })
        if (tickTimeMsc <= lastTickTimeMsc) return
        lastTickTimeMsc = tickTimeMsc
        const tickBarTime = Math.floor(tickTime / periodSeconds) * periodSeconds
        if (tickBarTime > latestBar.time) {
          // A new timeframe candle has started; obtain its broker OHLC and volume snapshot.
          void loadChart()
          return
        }
        if (tickBarTime < latestBar.time) return
        latestBar = {
          ...latestBar,
          high: Math.max(latestBar.high, price),
          low: Math.min(latestBar.low, price),
          close: price,
        }
        candleSeries.update(latestBar)
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') {
          onFeedUpdate({ status: 'candles_only', price: latestBar.close, time: new Date(latestBar.time * 1000).toISOString(), source: 'MetaTrader 5 historical candles', error: error.message || 'MT5 tick request failed.' })
          console.warn('MT5 tick refresh failed:', error)
        }
      } finally {
        tickRequestInFlight = false
      }
    }

    const handleVisibilityChange = () => {
      if (document.visibilityState !== 'visible' || cancelled) return
      // Browsers throttle background tabs; refresh the chart snapshot and tick immediately on return.
      void loadChart()
      if (initialized) void loadTick()
    }
    document.addEventListener('visibilitychange', handleVisibilityChange)
    chartRef.current.setAttribute('data-feed-status', 'loading')
    void loadChart()
    const tickTimer = setInterval(loadTick, 250)
    const recoveryTimer = setInterval(() => {
      // Retry only failed initial/chart snapshots; do not poll candle history continuously.
      if (!initialized || chartLoadFailed) void loadChart()
    }, 3000)
    const indicatorTimer = setInterval(() => {
      if (initialized && Date.now() - lastIndicatorRefresh >= 15000) {
        void updateIndicators().catch(error => {
          if (!cancelled && error.name !== 'AbortError') console.warn('Indicator refresh failed:', error)
        })
      }
    }, 15000)
    return () => {
      cancelled = true
      controller.abort()
      clearInterval(tickTimer)
      clearInterval(recoveryTimer)
      clearInterval(indicatorTimer)
      document.removeEventListener('visibilitychange', handleVisibilityChange)
      resizeObserver?.disconnect()
      chart?.remove()
    }
  }, [timeframe, apiBase, onFeedUpdate])

  return <div className="chart-canvas" ref={chartRef} />
}

function SignalCard({ timeframe }) {
  const apiBaseRaw = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
  const apiBase = apiBaseRaw.endsWith('/') ? apiBaseRaw.slice(0, -1) : apiBaseRaw
  const [payload, setPayload] = useState(null)
  const [feedState, setFeedState] = useState('loading')

  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()

    const loadSignal = async () => {
      if (!['M1', 'M5', 'M15', 'H1', 'H4'].includes(timeframe)) {
        setPayload(null)
        setFeedState('unsupported')
        return
      }
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe })
        const response = await fetch(apiBase + '/api/v1/signals/latest?' + params, {
          signal: controller.signal,
          headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Signal API request failed.')
        if (!cancelled) {
          setPayload(data)
          setFeedState(data.status === 'ok' ? 'connected' : 'unavailable')
        }
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') {
          setPayload(null)
          setFeedState('offline')
        }
      }
    }

    loadSignal()
    const timer = setInterval(loadSignal, 30000)
    return () => {
      cancelled = true
      controller.abort()
      clearInterval(timer)
    }
  }, [timeframe, apiBase])

  const signal = payload?.signal
  const direction = signal?.direction || 'WAIT'
  const isSetup = direction === 'BUY' || direction === 'SELL'
  const formatPrice = value => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'
  const takeProfits = signal?.take_profits || []
  const DirectionIcon = direction === 'SELL' ? ArrowDownRight : direction === 'BUY' ? TrendingUp : Clock3

  return (
    <section className="panel signal-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Sparkles size={17} /></span> Rule-Based Trading Signal</div>
        <span className="confidence-pill"><span /> {feedState === 'connected' ? 'MT5 LIVE ANALYSIS' : feedState === 'loading' ? 'LOADING' : 'NO LIVE SIGNAL'}</span>
      </div>
      <div className="signal-direction"><DirectionIcon size={28} /> <span>{direction} XAUUSD</span></div>
      <div className="signal-levels">
        <div><span><Wallet size={15} /> Entry Price</span><strong>{formatPrice(signal?.entry)}</strong></div>
        <div><span><ShieldCheck size={15} /> Stop Loss (SL)</span><strong className="red">{formatPrice(signal?.stop_loss)}</strong></div>
        {[0, 1, 2].map(index => <div key={index}><span><Target size={15} /> Take Profit {index + 1} (TP{index + 1})</span><strong className="green">{formatPrice(takeProfits[index]?.price)}</strong></div>)}
      </div>
      <div className="signal-meta"><span>Risk : Reward</span><b>{isSetup ? signal?.risk_reward || 'ATR-based' : '—'}</b></div>
      <div className="signal-meta"><span>Rule checklist score</span><b>{isSetup ? (signal?.confidence ?? 0) + '%' : '—'}</b></div>
      <div className="meter"><span style={{ width: (isSetup ? signal?.confidence || 0 : 0) + '%' }} /></div>
      <div className="signal-validity"><span>Signal status</span><b><Clock3 size={14} /> {feedState === 'connected' ? signal?.status?.toUpperCase().replace('_', ' ') : feedState.toUpperCase()}</b></div>
      <p className="demo-note"><AlertTriangle size={13} /> {signal?.reason || (feedState === 'offline' ? 'Backend unavailable. Start the FastAPI server.' : feedState === 'unsupported' ? 'D1 is not enabled for the MT5 signal engine.' : 'Waiting for MT5 signal data.')} No broker orders are enabled.</p>
      {payload?.source && <p className="demo-note">Source: {payload.source} · {timeframe} · Completed candle analysis</p>}
    </section>
  )
}

function BotsPanel({ timeframe }) {
  const agentNames = [
    'Trend Analysis', 'Price Action', 'SMC Analysis', 'Liquidity',
    'Support & Resistance', 'Indicator Analysis', 'Multi-Timeframe', 'News Intelligence',
    'Volatility', 'Entry & Exit Planning', 'Risk Management', 'Signal Validation',
  ]
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const load = async () => {
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe })
        const response = await fetch(apiBase + '/api/v1/agents/analysis?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Agent analysis request failed.')
        if (!cancelled) { setReport(data); setError('') }
      } catch (err) {
        if (!cancelled && err.name !== 'AbortError') { setReport(null); setError(err.message) }
      }
    }
    load()
    const timer = setInterval(load, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [timeframe])

  const activeReport = report?.timeframe === timeframe ? report : null
  const loading = !activeReport && !error
  const agents = Array.isArray(activeReport?.agents) ? activeReport.agents : []
  const statusLabel = status => ({
    ok: 'Evaluated', planned: 'Plan ready', no_setup: 'No setup',
    advisory: 'Advisory', unknown: 'Unknown', unavailable: 'Unavailable',
  }[status] || 'Not evaluated')
  const statusClass = status => status === 'ok' ? 'is-ok'
    : status === 'planned' || status === 'no_setup' || status === 'advisory' ? 'is-neutral' : 'is-wait'
  const summary = activeReport?.summary
  const master = activeReport?.master_controller
  const masterLabel = master?.status === 'completed' ? 'PIPELINE READY'
    : loading ? 'CHECKING' : 'WAITING FOR DATA'
  return (
    <section className="panel bots-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Bot size={18} /></span> Specialist Analysis</div>
        <span className="muted">{summary ? summary.evaluated + '/' + summary.total + ' evaluated' : '12 modules'}</span>
      </div>
      <div className="bot-list">
        {agentNames.map((name, index) => {
          const agent = agents.find(item => item.name === name || (name === 'Indicator Analysis' && item.name === 'Indicator'))
          const status = agent?.status || (loading ? 'checking' : 'unavailable')
          const label = agent ? statusLabel(status) : loading ? 'Checking' : 'Waiting for MT5'
          return (
            <div className="bot-row" key={name} title={agent?.summary || error || ''}>
              <span className="bot-number">{index + 1}</span>
              <span className="bot-name">{name}</span>
              <span className={'bot-state ' + statusClass(status)}><i /> {label}</span>
            </div>
          )
        })}
      </div>
      <div className="master-controller">
        <div className="master-icon"><Bot size={25} /></div>
        <div>
          <strong>Deterministic Analysis Pipeline</strong>
          <small>{master?.type || error || 'Runs when verified MT5 candles are available; not autonomous AI workers.'}</small>
        </div>
        <span className="running"><i /> {masterLabel}</span>
      </div>
      {activeReport?.limitations?.[0] && <p className="demo-note">{activeReport.limitations[0]}</p>}
    </section>
  )
}

function MultiTimeframePanel() {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const load = async () => {
      try {
        const response = await fetch(apiBase + '/api/v1/market-data/multi-timeframe?symbol=XAUUSD', {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Multi-timeframe request failed.')
        if (!cancelled) { setReport(data); setLoading(false) }
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') { setReport(null); setLoading(false) }
      }
    }
    load()
    const timer = setInterval(load, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [])
  const timeframes = ['H4', 'H1', 'M15', 'M5']
  const values = report?.timeframes || {}
  const label = trend => trend && trend !== 'unknown' ? trend.toUpperCase() : 'INSUFFICIENT DATA'
  const tone = trend => trend === 'bullish' ? 'green' : trend === 'bearish' ? 'red' : 'wait'
  return (
    <div className="panel lower-panel">
      <div className="panel-heading">
        <div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div>
        <span className="muted">{report?.status === 'ok' ? report.alignment : loading ? 'Checking' : 'No data'}</span>
      </div>
      {timeframes.map(tf => {
        const item = values[tf]
        return <div className="tf-row" key={tf}><b>{tf}</b><span className={tone(item?.trend)}>{item?.status === 'ok' ? label(item.trend) : loading ? 'Loading…' : 'Not loaded'}</span></div>
      })}
      <p className="demo-note">{report?.status === 'ok'
        ? 'Higher: ' + label(report.higher_timeframe_bias) + ' · Lower: ' + label(report.lower_timeframe_bias) + ' · Agreement count, not probability.'
        : 'Live MT5 candles are required. No sample timeframe bias is displayed.'}</p>
    </div>
  )
}


const APP_SETTINGS_STORAGE_KEY = 'gold-ai-trading-settings-v1'

function getSavedAppSettings() {
  try {
    const settings = JSON.parse(window.localStorage.getItem(APP_SETTINGS_STORAGE_KEY) || 'null')
    return {
      timeframe: ['M1', 'M5', 'M15', 'H1', 'H4', 'D1'].includes(settings?.timeframe) ? settings.timeframe : 'H1',
      notifications: typeof settings?.notifications === 'boolean' ? settings.notifications : true,
      compact: typeof settings?.compact === 'boolean' ? settings.compact : false,
    }
  } catch {
    return { timeframe: 'H1', notifications: true, compact: false }
  }
}

function App() {
  const [activeNav, setActiveNav] = useState('Dashboard')
  const [savedAppSettings] = useState(getSavedAppSettings)
  const [timeframe, setTimeframe] = useState(savedAppSettings.timeframe)
  const [marketFeed, setMarketFeed] = useState({ status: 'checking', price: null, time: null, source: null, roundTripMs: null, tickAgeMs: null })
  const [terminalStatus, setTerminalStatus] = useState('checking')
  const [marketSession, setMarketSession] = useState('Loading…')
  useEffect(() => {
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const controller = new AbortController()
    let cancelled = false
    const refreshSession = async () => {
      try {
        const response = await fetch(apiBase + '/api/v1/market-data/session', {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Market session request failed.')
        if (!cancelled) setMarketSession(data.session || 'Not available')
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setMarketSession('Unavailable')
      }
    }
    refreshSession()
    const timer = setInterval(refreshSession, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [])
  const handleFeedUpdate = useCallback((update) => setMarketFeed(update), [])
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const refreshConnection = async () => {
      try {
        const response = await fetch((import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '') + '/api/v1/system/status', {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        if (!response.ok) throw new Error('System status request failed.')
        const status = await response.json()
        if (cancelled) return
        const market = status.market_data || {}
        setTerminalStatus(market.status || 'offline')
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setTerminalStatus('offline')
      }
    }
    refreshConnection()
    const timer = setInterval(refreshConnection, 15000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [])

  const hasVerifiedCandlePrice = ['connected', 'stale', 'candles_only'].includes(marketFeed.status)
  const formattedGoldPrice = hasVerifiedCandlePrice && Number.isFinite(Number(marketFeed.price))
    ? "$" + Number(marketFeed.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "—"
  const [dashboardAnalysis, setDashboardAnalysis] = useState({ status: 'loading', sentiment: null, trend: null, rsi: null, atr: null, message: null, timestamp: null })
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshDashboardAnalysis = async () => {
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '200' })
        const response = await fetch(apiBase + '/api/v1/market-data/indicators?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Indicator request failed.')
        if (cancelled) return
        const latest = data.latest || data.indicators?.[data.indicators.length - 1] || null
        const ema9 = Number(latest?.ema_9)
        const ema21 = Number(latest?.ema_21)
        const rsi = Number(latest?.rsi_14)
        const validEma = Number.isFinite(ema9) && Number.isFinite(ema21)
        const sentiment = validEma && Number.isFinite(rsi)
          ? (ema9 > ema21 && rsi >= 55 ? 'Bullish' : ema9 < ema21 && rsi <= 45 ? 'Bearish' : 'Neutral')
          : null
        const candleTime = data.latest_candle?.time || latest?.time || null
        setDashboardAnalysis({
          status: data.status === 'ok' && latest ? 'connected' : 'unavailable',
          sentiment, trend: validEma ? (ema9 > ema21 ? 'BULLISH' : ema9 < ema21 ? 'BEARISH' : 'NEUTRAL') : null,
          rsi: Number.isFinite(rsi) ? rsi : null,
          atr: Number.isFinite(Number(latest?.atr_14)) ? Number(latest.atr_14) : null,
          message: data.message || null, timestamp: candleTime,
        })
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setDashboardAnalysis({
          status: 'offline', sentiment: null, trend: null, rsi: null, atr: null, message: error.message, timestamp: null,
        })
      }
    }
    refreshDashboardAnalysis()
    const timer = setInterval(refreshDashboardAnalysis, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [timeframe])
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)
  const [showProfile, setShowProfile] = useState(false)

  return (
    <div className={'app-shell ' + (savedAppSettings.compact ? 'compact-ui' : '')}>
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle navigation" aria-expanded={mobileMenu}><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> TRADING INTELLIGENCE WORKSPACE</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> UI Preview</div>
        <div className="top-chip"><Activity size={15} /> {marketFeed.status === 'connected' ? 'Live quote' : marketFeed.status === 'stale' ? 'Quote stale' : marketFeed.status === 'candles_only' ? 'Candles only · no live tick' : marketFeed.status === 'checking' ? 'Checking quote' : 'Quote unavailable'}</div>
        <div className="top-chip broker-chip"><Wallet size={15} /> {terminalStatus === 'connected' || terminalStatus === 'terminal_ready' ? 'MT5 Connected' : terminalStatus === 'checking' ? 'MT5 Checking' : 'MT5 Offline'} {terminalStatus !== 'connected' && terminalStatus !== 'terminal_ready' && <AlertTriangle size={14} className="red" />}</div>
        <button className="icon-button notification-button" aria-label="Notifications" aria-pressed={showNotifications} onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} />{savedAppSettings.notifications && <i />}</button>
        <button className="icon-button" aria-label="User profile" onClick={() => { setShowProfile(!showProfile); setShowNotifications(false) }}><UserRound size={18} /></button>
        {showProfile && <div className="notification-popover profile-popover"><strong>Demo Operator</strong><p>Gold AI workspace</p><small>Profile service is not connected.</small><button className="text-action" onClick={() => { setActiveNav("Settings"); setShowProfile(false) }}>Open settings</button></div> }
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong>{savedAppSettings.notifications ? <><p>No live alerts connected yet.</p><small>Notification preference is enabled; live alert delivery is not connected.</small></> : <><p>Notifications are turned off.</p><small>Enable Signal notifications in Settings to show alert status here.</small></>}</div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} aria-current={activeNav === label ? 'page' : undefined} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.2 · Demo</small>
          </div>
        </aside>
        {mobileMenu && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMobileMenu(false)} />}

        <main className="main-content">
          <Suspense fallback={<div className="panel" role="status" style={{ padding: 24 }}>Loading workspace…</div>}>
          {activeNav === 'Dashboard' ? (
          <>
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> {marketFeed.status === 'connected' ? 'MT5 LIVE MARKET DATA' : 'DEMO / FEED UNAVAILABLE'}</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' || marketFeed.status === 'stale' ? (marketFeed.status === 'stale' ? 'STALE MT5 TICK · ' : 'LIVE MT5 TICK · ') + (marketFeed.time ? new Date(marketFeed.time).toLocaleTimeString() : '—') : marketFeed.status === 'candles_only' ? 'LAST MT5 CANDLE CLOSE · NOT A LIVE QUOTE' : 'Waiting for verified MT5 data'}</small>
              {(marketFeed.status === 'connected' || marketFeed.status === 'stale') && Number.isFinite(marketFeed.roundTripMs) && <small className={marketFeed.status === 'stale' || marketFeed.roundTripMs >= 400 ? 'red' : marketFeed.roundTripMs < 150 ? 'green' : 'wait'}>Tick API RTT {marketFeed.roundTripMs} ms · Tick age {Number.isFinite(marketFeed.tickAgeMs) ? marketFeed.tickAgeMs + ' ms' : '—'}{marketFeed.status === 'stale' ? ' · FEED STALE' : ''}</small>}</div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend ({timeframe})</small><strong className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || (dashboardAnalysis.status === 'loading' ? 'CALCULATING' : 'NOT AVAILABLE')}</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>Rule-Based Sentiment</small><strong>{dashboardAnalysis.sentiment || (dashboardAnalysis.status === 'loading' ? 'Calculating…' : 'Not calculated')} <span className={dashboardAnalysis.sentiment === 'Bullish' ? 'green' : dashboardAnalysis.sentiment === 'Bearish' ? 'red' : 'wait'}>{dashboardAnalysis.rsi !== null ? 'RSI ' + dashboardAnalysis.rsi.toFixed(1) : ''}</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Indicative Forex Session</small><strong>{marketSession}</strong><span>Global FX windows · broker hours may differ</span></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' ? 'MT5 LIVE TICK' : marketFeed.status === 'stale' ? 'MT5 TICK STALE' : marketFeed.status === 'candles_only' ? 'MT5 CANDLES ONLY' : 'NOT CONNECTED'}</strong><span>{marketFeed.source || dashboardAnalysis.message || 'Waiting for verified market feed'}</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>XAUUSD · {timeframe} · {marketFeed.status === 'connected' || marketFeed.status === 'stale' || marketFeed.status === 'candles_only' ? 'MT5 CANDLE DATA' : 'FEED UNAVAILABLE'}</strong><span>{hasVerifiedCandlePrice ? 'Last candle close: ' + formattedGoldPrice + ' · Source: ' + (marketFeed.source || 'MT5') + (marketFeed.status === 'connected' ? ' · Live tick verified' : ' · Live tick not currently verified') : 'Waiting for verified MT5 candle data'}</span></div>
              <GoldChart timeframe={timeframe} onFeedUpdate={handleFeedUpdate} />
              <div className="rsi-block"><div className="rsi-label"><b>RSI (14)</b> <span>Not shown on dashboard yet</span></div><small>Use Live Chart technical indicators for the calculated MT5 RSI value. No simulated RSI is displayed here.</small></div>
            </div>
            <SignalCard timeframe={timeframe} />
            <BotsPanel timeframe={timeframe} />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Technical Snapshot</div><span className="muted">MT5-derived</span></div>
              <div className="data-row"><span>EMA trend</span><b className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || 'Not available'}</b></div>
              <div className="data-row"><span>RSI (14)</span><b>{dashboardAnalysis.rsi !== null ? dashboardAnalysis.rsi.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>ATR (14)</span><b>{dashboardAnalysis.atr !== null ? dashboardAnalysis.atr.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>Market structure</span><b>Not calculated</b></div>
              <div className="data-row"><span>Support / Resistance</span><b>Not calculated</b></div>
            </div>
            <MultiTimeframePanel />
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">SQLite history</span></div>
              <div className="empty-state">Performance metrics are not loaded yet. Open Performance to view persisted signal outcomes. No sample P/L is displayed.</div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> Rule-Based Sentiment</div></div>
              <div className="data-row"><span>EMA 9 / EMA 21 + RSI 14</span><b>{dashboardAnalysis.sentiment || 'Not calculated'}</b></div>
              <div className="data-row"><span>News sentiment</span><b>Not connected</b></div>
              <div className="data-row"><span>Liquidity score</span><b>Not calculated</b></div>
              <div className="data-row"><span>Predictive AI probability</span><b>Not available</b></div>
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
          </Suspense>
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Economic Calendar</div>
        <span className="muted">Live calendar provider not connected — event times and impact are unavailable.</span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
 + Number(marketFeed.price).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '—'
  const [dashboardAnalysis, setDashboardAnalysis] = useState({ status: 'loading', sentiment: null, trend: null, rsi: null, atr: null, message: null, timestamp: null })
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshDashboardAnalysis = async () => {
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '200' })
        const response = await fetch(apiBase + '/api/v1/market-data/indicators?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Indicator request failed.')
        if (cancelled) return
        const latest = data.latest || data.indicators?.[data.indicators.length - 1] || null
        const ema9 = Number(latest?.ema_9)
        const ema21 = Number(latest?.ema_21)
        const rsi = Number(latest?.rsi_14)
        const validEma = Number.isFinite(ema9) && Number.isFinite(ema21)
        const sentiment = validEma && Number.isFinite(rsi)
          ? (ema9 > ema21 && rsi >= 55 ? 'Bullish' : ema9 < ema21 && rsi <= 45 ? 'Bearish' : 'Neutral')
          : null
        const candleTime = data.latest_candle?.time || latest?.time || null
        setDashboardAnalysis({
          status: data.status === 'ok' && latest ? 'connected' : 'unavailable',
          sentiment, trend: validEma ? (ema9 > ema21 ? 'BULLISH' : ema9 < ema21 ? 'BEARISH' : 'NEUTRAL') : null,
          rsi: Number.isFinite(rsi) ? rsi : null,
          atr: Number.isFinite(Number(latest?.atr_14)) ? Number(latest.atr_14) : null,
          message: data.message || null, timestamp: candleTime,
        })
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setDashboardAnalysis({
          status: 'offline', sentiment: null, trend: null, rsi: null, atr: null, message: error.message, timestamp: null,
        })
      }
    }
    refreshDashboardAnalysis()
    const timer = setInterval(refreshDashboardAnalysis, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [timeframe])
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)
  const [showProfile, setShowProfile] = useState(false)

  return (
    <div className={'app-shell ' + (savedAppSettings.compact ? 'compact-ui' : '')}>
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle navigation" aria-expanded={mobileMenu}><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> TRADING INTELLIGENCE WORKSPACE</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> UI Preview</div>
        <div className="top-chip"><Activity size={15} /> {marketFeed.status === 'connected' ? 'MT5 Live Feed' : 'Feed unavailable'}</div>
        <div className="top-chip broker-chip"><Wallet size={15} /> {marketFeed.status === 'connected' ? 'MT5 Connected' : marketFeed.status === 'checking' ? 'MT5 Checking' : 'MT5 Offline'} {marketFeed.status !== 'connected' && <AlertTriangle size={14} className="red" />}</div>
        <button className="icon-button notification-button" aria-label="Notifications" aria-pressed={showNotifications} onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} />{savedAppSettings.notifications && <i />}</button>
        <button className="icon-button" aria-label="User profile" onClick={() => { setShowProfile(!showProfile); setShowNotifications(false) }}><UserRound size={18} /></button>
        {showProfile && <div className="notification-popover profile-popover"><strong>Demo Operator</strong><p>Gold AI workspace</p><small>Profile service is not connected.</small><button className="text-action" onClick={() => { setActiveNav("Settings"); setShowProfile(false) }}>Open settings</button></div> }
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong>{savedAppSettings.notifications ? <><p>No live alerts connected yet.</p><small>Notification preference is enabled; live alert delivery is not connected.</small></> : <><p>Notifications are turned off.</p><small>Enable Signal notifications in Settings to show alert status here.</small></>}</div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} aria-current={activeNav === label ? 'page' : undefined} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.2 · Demo</small>
          </div>
        </aside>
        {mobileMenu && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMobileMenu(false)} />}

        <main className="main-content">
          <Suspense fallback={<div className="panel" role="status" style={{ padding: 24 }}>Loading workspace…</div>}>
          {activeNav === 'Dashboard' ? (
          <>
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> {marketFeed.status === 'connected' ? 'MT5 LIVE MARKET DATA' : 'DEMO / FEED UNAVAILABLE'}</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' || marketFeed.status === 'stale' ? (marketFeed.status === 'stale' ? 'STALE MT5 QUOTE · ' : 'MT5 quote · ') + (marketFeed.time ? new Date(marketFeed.time).toLocaleTimeString() : '—') : 'Waiting for MT5 quote'}</small>
              {(marketFeed.status === 'connected' || marketFeed.status === 'stale') && Number.isFinite(marketFeed.roundTripMs) && <small className={marketFeed.status === 'stale' || marketFeed.roundTripMs >= 400 ? 'red' : marketFeed.roundTripMs < 150 ? 'green' : 'wait'}>Tick API RTT {marketFeed.roundTripMs} ms · Tick age {Number.isFinite(marketFeed.tickAgeMs) ? marketFeed.tickAgeMs + ' ms' : '—'}{marketFeed.status === 'stale' ? ' · FEED STALE' : ''}</small>}</div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend ({timeframe})</small><strong className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || (dashboardAnalysis.status === 'loading' ? 'CALCULATING' : 'NOT AVAILABLE')}</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>Rule-Based Sentiment</small><strong>{dashboardAnalysis.sentiment || (dashboardAnalysis.status === 'loading' ? 'Calculating…' : 'Not calculated')} <span className={dashboardAnalysis.sentiment === 'Bullish' ? 'green' : dashboardAnalysis.sentiment === 'Bearish' ? 'red' : 'wait'}>{dashboardAnalysis.rsi !== null ? 'RSI ' + dashboardAnalysis.rsi.toFixed(1) : ''}</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Indicative Forex Session</small><strong>{marketSession}</strong><span>Global FX windows · broker hours may differ</span></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' || dashboardAnalysis.status === 'connected' ? 'METATRADER 5' : marketFeed.status === 'stale' ? 'MT5 FEED STALE' : 'NOT CONNECTED'}</strong><span>{marketFeed.source || (dashboardAnalysis.status === 'connected' ? 'MetaTrader 5 terminal' : dashboardAnalysis.message || 'Waiting for market feed')}</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>XAUUSD · {timeframe} · {marketFeed.status === 'connected' ? 'MT5 FEED' : 'FEED UNAVAILABLE'}</strong><span>{marketFeed.status === 'connected' ? 'Latest close: ' + formattedGoldPrice + ' · Source: ' + (marketFeed.source || 'MT5') : 'Waiting for verified MT5 candle data'}</span></div>
              <GoldChart timeframe={timeframe} onFeedUpdate={handleFeedUpdate} />
              <div className="rsi-block"><div className="rsi-label"><b>RSI (14)</b> <span>Not shown on dashboard yet</span></div><small>Use Live Chart technical indicators for the calculated MT5 RSI value. No simulated RSI is displayed here.</small></div>
            </div>
            <SignalCard timeframe={timeframe} />
            <BotsPanel />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Technical Snapshot</div><span className="muted">MT5-derived</span></div>
              <div className="data-row"><span>EMA trend</span><b className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || 'Not available'}</b></div>
              <div className="data-row"><span>RSI (14)</span><b>{dashboardAnalysis.rsi !== null ? dashboardAnalysis.rsi.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>ATR (14)</span><b>{dashboardAnalysis.atr !== null ? dashboardAnalysis.atr.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>Market structure</span><b>Not calculated</b></div>
              <div className="data-row"><span>Support / Resistance</span><b>Not calculated</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div></div>
              {['H4','H1','M15','M5','M1'].map(tf => <div className="tf-row" key={tf}><b>{tf}</b><span className="wait">Not loaded</span></div>)}
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">SQLite history</span></div>
              <div className="empty-state">Performance metrics are not loaded yet. Open Performance to view persisted signal outcomes. No sample P/L is displayed.</div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> Rule-Based Sentiment</div></div>
              <div className="data-row"><span>EMA 9 / EMA 21 + RSI 14</span><b>{dashboardAnalysis.sentiment || 'Not calculated'}</b></div>
              <div className="data-row"><span>News sentiment</span><b>Not connected</b></div>
              <div className="data-row"><span>Liquidity score</span><b>Not calculated</b></div>
              <div className="data-row"><span>Predictive AI probability</span><b>Not available</b></div>
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
          </Suspense>
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Economic Calendar</div>
        <span className="muted">Live calendar provider not connected — event times and impact are unavailable.</span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
 + Number(marketFeed.price).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '—'
  const [dashboardAnalysis, setDashboardAnalysis] = useState({ status: 'loading', sentiment: null, trend: null, rsi: null, atr: null, message: null, timestamp: null })
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshDashboardAnalysis = async () => {
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '200' })
        const response = await fetch(apiBase + '/api/v1/market-data/indicators?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Indicator request failed.')
        if (cancelled) return
        const latest = data.latest || data.indicators?.[data.indicators.length - 1] || null
        const ema9 = Number(latest?.ema_9)
        const ema21 = Number(latest?.ema_21)
        const rsi = Number(latest?.rsi_14)
        const validEma = Number.isFinite(ema9) && Number.isFinite(ema21)
        const sentiment = validEma && Number.isFinite(rsi)
          ? (ema9 > ema21 && rsi >= 55 ? 'Bullish' : ema9 < ema21 && rsi <= 45 ? 'Bearish' : 'Neutral')
          : null
        const candleTime = data.latest_candle?.time || latest?.time || null
        setDashboardAnalysis({
          status: data.status === 'ok' && latest ? 'connected' : 'unavailable',
          sentiment, trend: validEma ? (ema9 > ema21 ? 'BULLISH' : ema9 < ema21 ? 'BEARISH' : 'NEUTRAL') : null,
          rsi: Number.isFinite(rsi) ? rsi : null,
          atr: Number.isFinite(Number(latest?.atr_14)) ? Number(latest.atr_14) : null,
          message: data.message || null, timestamp: candleTime,
        })
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setDashboardAnalysis({
          status: 'offline', sentiment: null, trend: null, rsi: null, atr: null, message: error.message, timestamp: null,
        })
      }
    }
    refreshDashboardAnalysis()
    const timer = setInterval(refreshDashboardAnalysis, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [timeframe])
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)
  const [showProfile, setShowProfile] = useState(false)

  return (
    <div className={'app-shell ' + (savedAppSettings.compact ? 'compact-ui' : '')}>
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle navigation" aria-expanded={mobileMenu}><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> TRADING INTELLIGENCE WORKSPACE</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> UI Preview</div>
        <div className="top-chip"><Activity size={15} /> {marketFeed.status === 'connected' ? 'Live quote' : marketFeed.status === 'stale' ? 'Quote stale' : marketFeed.status === 'candles_only' ? 'Candles only · no live tick' : marketFeed.status === 'checking' ? 'Checking quote' : 'Quote unavailable'}</div>
        <div className="top-chip broker-chip"><Wallet size={15} /> {terminalStatus === 'connected' || terminalStatus === 'terminal_ready' ? 'MT5 Connected' : terminalStatus === 'checking' ? 'MT5 Checking' : 'MT5 Offline'} {terminalStatus !== 'connected' && terminalStatus !== 'terminal_ready' && <AlertTriangle size={14} className="red" />}</div>
        <button className="icon-button notification-button" aria-label="Notifications" aria-pressed={showNotifications} onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} />{savedAppSettings.notifications && <i />}</button>
        <button className="icon-button" aria-label="User profile" onClick={() => { setShowProfile(!showProfile); setShowNotifications(false) }}><UserRound size={18} /></button>
        {showProfile && <div className="notification-popover profile-popover"><strong>Demo Operator</strong><p>Gold AI workspace</p><small>Profile service is not connected.</small><button className="text-action" onClick={() => { setActiveNav("Settings"); setShowProfile(false) }}>Open settings</button></div> }
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong>{savedAppSettings.notifications ? <><p>No live alerts connected yet.</p><small>Notification preference is enabled; live alert delivery is not connected.</small></> : <><p>Notifications are turned off.</p><small>Enable Signal notifications in Settings to show alert status here.</small></>}</div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} aria-current={activeNav === label ? 'page' : undefined} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.2 · Demo</small>
          </div>
        </aside>
        {mobileMenu && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMobileMenu(false)} />}

        <main className="main-content">
          <Suspense fallback={<div className="panel" role="status" style={{ padding: 24 }}>Loading workspace…</div>}>
          {activeNav === 'Dashboard' ? (
          <>
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> {marketFeed.status === 'connected' ? 'MT5 LIVE MARKET DATA' : 'DEMO / FEED UNAVAILABLE'}</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' || marketFeed.status === 'stale' ? (marketFeed.status === 'stale' ? 'STALE MT5 TICK · ' : 'LIVE MT5 TICK · ') + (marketFeed.time ? new Date(marketFeed.time).toLocaleTimeString() : '—') : marketFeed.status === 'candles_only' ? 'LAST MT5 CANDLE CLOSE · NOT A LIVE QUOTE' : 'Waiting for verified MT5 data'}</small>
              {(marketFeed.status === 'connected' || marketFeed.status === 'stale') && Number.isFinite(marketFeed.roundTripMs) && <small className={marketFeed.status === 'stale' || marketFeed.roundTripMs >= 400 ? 'red' : marketFeed.roundTripMs < 150 ? 'green' : 'wait'}>Tick API RTT {marketFeed.roundTripMs} ms · Tick age {Number.isFinite(marketFeed.tickAgeMs) ? marketFeed.tickAgeMs + ' ms' : '—'}{marketFeed.status === 'stale' ? ' · FEED STALE' : ''}</small>}</div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend ({timeframe})</small><strong className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || (dashboardAnalysis.status === 'loading' ? 'CALCULATING' : 'NOT AVAILABLE')}</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>Rule-Based Sentiment</small><strong>{dashboardAnalysis.sentiment || (dashboardAnalysis.status === 'loading' ? 'Calculating…' : 'Not calculated')} <span className={dashboardAnalysis.sentiment === 'Bullish' ? 'green' : dashboardAnalysis.sentiment === 'Bearish' ? 'red' : 'wait'}>{dashboardAnalysis.rsi !== null ? 'RSI ' + dashboardAnalysis.rsi.toFixed(1) : ''}</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Indicative Forex Session</small><strong>{marketSession}</strong><span>Global FX windows · broker hours may differ</span></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' ? 'MT5 LIVE TICK' : marketFeed.status === 'stale' ? 'MT5 TICK STALE' : marketFeed.status === 'candles_only' ? 'MT5 CANDLES ONLY' : 'NOT CONNECTED'}</strong><span>{marketFeed.source || dashboardAnalysis.message || 'Waiting for verified market feed'}</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>XAUUSD · {timeframe} · {marketFeed.status === 'connected' || marketFeed.status === 'stale' || marketFeed.status === 'candles_only' ? 'MT5 CANDLE DATA' : 'FEED UNAVAILABLE'}</strong><span>{hasVerifiedCandlePrice ? 'Last candle close: ' + formattedGoldPrice + ' · Source: ' + (marketFeed.source || 'MT5') + (marketFeed.status === 'connected' ? ' · Live tick verified' : ' · Live tick not currently verified') : 'Waiting for verified MT5 candle data'}</span></div>
              <GoldChart timeframe={timeframe} onFeedUpdate={handleFeedUpdate} />
              <div className="rsi-block"><div className="rsi-label"><b>RSI (14)</b> <span>Not shown on dashboard yet</span></div><small>Use Live Chart technical indicators for the calculated MT5 RSI value. No simulated RSI is displayed here.</small></div>
            </div>
            <SignalCard timeframe={timeframe} />
            <BotsPanel timeframe={timeframe} />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Technical Snapshot</div><span className="muted">MT5-derived</span></div>
              <div className="data-row"><span>EMA trend</span><b className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || 'Not available'}</b></div>
              <div className="data-row"><span>RSI (14)</span><b>{dashboardAnalysis.rsi !== null ? dashboardAnalysis.rsi.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>ATR (14)</span><b>{dashboardAnalysis.atr !== null ? dashboardAnalysis.atr.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>Market structure</span><b>Not calculated</b></div>
              <div className="data-row"><span>Support / Resistance</span><b>Not calculated</b></div>
            </div>
            <MultiTimeframePanel />
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">SQLite history</span></div>
              <div className="empty-state">Performance metrics are not loaded yet. Open Performance to view persisted signal outcomes. No sample P/L is displayed.</div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> Rule-Based Sentiment</div></div>
              <div className="data-row"><span>EMA 9 / EMA 21 + RSI 14</span><b>{dashboardAnalysis.sentiment || 'Not calculated'}</b></div>
              <div className="data-row"><span>News sentiment</span><b>Not connected</b></div>
              <div className="data-row"><span>Liquidity score</span><b>Not calculated</b></div>
              <div className="data-row"><span>Predictive AI probability</span><b>Not available</b></div>
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
          </Suspense>
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Economic Calendar</div>
        <span className="muted">Live calendar provider not connected — event times and impact are unavailable.</span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
 + Number(marketFeed.price).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '—'
  const [dashboardAnalysis, setDashboardAnalysis] = useState({ status: 'loading', sentiment: null, trend: null, rsi: null, atr: null, message: null, timestamp: null })
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshDashboardAnalysis = async () => {
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '200' })
        const response = await fetch(apiBase + '/api/v1/market-data/indicators?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Indicator request failed.')
        if (cancelled) return
        const latest = data.latest || data.indicators?.[data.indicators.length - 1] || null
        const ema9 = Number(latest?.ema_9)
        const ema21 = Number(latest?.ema_21)
        const rsi = Number(latest?.rsi_14)
        const validEma = Number.isFinite(ema9) && Number.isFinite(ema21)
        const sentiment = validEma && Number.isFinite(rsi)
          ? (ema9 > ema21 && rsi >= 55 ? 'Bullish' : ema9 < ema21 && rsi <= 45 ? 'Bearish' : 'Neutral')
          : null
        const candleTime = data.latest_candle?.time || latest?.time || null
        setDashboardAnalysis({
          status: data.status === 'ok' && latest ? 'connected' : 'unavailable',
          sentiment, trend: validEma ? (ema9 > ema21 ? 'BULLISH' : ema9 < ema21 ? 'BEARISH' : 'NEUTRAL') : null,
          rsi: Number.isFinite(rsi) ? rsi : null,
          atr: Number.isFinite(Number(latest?.atr_14)) ? Number(latest.atr_14) : null,
          message: data.message || null, timestamp: candleTime,
        })
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setDashboardAnalysis({
          status: 'offline', sentiment: null, trend: null, rsi: null, atr: null, message: error.message, timestamp: null,
        })
      }
    }
    refreshDashboardAnalysis()
    const timer = setInterval(refreshDashboardAnalysis, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [timeframe])
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)
  const [showProfile, setShowProfile] = useState(false)

  return (
    <div className={'app-shell ' + (savedAppSettings.compact ? 'compact-ui' : '')}>
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle navigation" aria-expanded={mobileMenu}><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> TRADING INTELLIGENCE WORKSPACE</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> UI Preview</div>
        <div className="top-chip"><Activity size={15} /> {marketFeed.status === 'connected' ? 'MT5 Live Feed' : 'Feed unavailable'}</div>
        <div className="top-chip broker-chip"><Wallet size={15} /> {marketFeed.status === 'connected' ? 'MT5 Connected' : marketFeed.status === 'checking' ? 'MT5 Checking' : 'MT5 Offline'} {marketFeed.status !== 'connected' && <AlertTriangle size={14} className="red" />}</div>
        <button className="icon-button notification-button" aria-label="Notifications" aria-pressed={showNotifications} onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} />{savedAppSettings.notifications && <i />}</button>
        <button className="icon-button" aria-label="User profile" onClick={() => { setShowProfile(!showProfile); setShowNotifications(false) }}><UserRound size={18} /></button>
        {showProfile && <div className="notification-popover profile-popover"><strong>Demo Operator</strong><p>Gold AI workspace</p><small>Profile service is not connected.</small><button className="text-action" onClick={() => { setActiveNav("Settings"); setShowProfile(false) }}>Open settings</button></div> }
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong>{savedAppSettings.notifications ? <><p>No live alerts connected yet.</p><small>Notification preference is enabled; live alert delivery is not connected.</small></> : <><p>Notifications are turned off.</p><small>Enable Signal notifications in Settings to show alert status here.</small></>}</div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} aria-current={activeNav === label ? 'page' : undefined} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.2 · Demo</small>
          </div>
        </aside>
        {mobileMenu && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMobileMenu(false)} />}

        <main className="main-content">
          <Suspense fallback={<div className="panel" role="status" style={{ padding: 24 }}>Loading workspace…</div>}>
          {activeNav === 'Dashboard' ? (
          <>
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> {marketFeed.status === 'connected' ? 'MT5 LIVE MARKET DATA' : 'DEMO / FEED UNAVAILABLE'}</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' || marketFeed.status === 'stale' ? (marketFeed.status === 'stale' ? 'STALE MT5 QUOTE · ' : 'MT5 quote · ') + (marketFeed.time ? new Date(marketFeed.time).toLocaleTimeString() : '—') : 'Waiting for MT5 quote'}</small>
              {(marketFeed.status === 'connected' || marketFeed.status === 'stale') && Number.isFinite(marketFeed.roundTripMs) && <small className={marketFeed.status === 'stale' || marketFeed.roundTripMs >= 400 ? 'red' : marketFeed.roundTripMs < 150 ? 'green' : 'wait'}>Tick API RTT {marketFeed.roundTripMs} ms · Tick age {Number.isFinite(marketFeed.tickAgeMs) ? marketFeed.tickAgeMs + ' ms' : '—'}{marketFeed.status === 'stale' ? ' · FEED STALE' : ''}</small>}</div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend ({timeframe})</small><strong className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || (dashboardAnalysis.status === 'loading' ? 'CALCULATING' : 'NOT AVAILABLE')}</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>Rule-Based Sentiment</small><strong>{dashboardAnalysis.sentiment || (dashboardAnalysis.status === 'loading' ? 'Calculating…' : 'Not calculated')} <span className={dashboardAnalysis.sentiment === 'Bullish' ? 'green' : dashboardAnalysis.sentiment === 'Bearish' ? 'red' : 'wait'}>{dashboardAnalysis.rsi !== null ? 'RSI ' + dashboardAnalysis.rsi.toFixed(1) : ''}</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Indicative Forex Session</small><strong>{marketSession}</strong><span>Global FX windows · broker hours may differ</span></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' || dashboardAnalysis.status === 'connected' ? 'METATRADER 5' : marketFeed.status === 'stale' ? 'MT5 FEED STALE' : 'NOT CONNECTED'}</strong><span>{marketFeed.source || (dashboardAnalysis.status === 'connected' ? 'MetaTrader 5 terminal' : dashboardAnalysis.message || 'Waiting for market feed')}</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>XAUUSD · {timeframe} · {marketFeed.status === 'connected' ? 'MT5 FEED' : 'FEED UNAVAILABLE'}</strong><span>{marketFeed.status === 'connected' ? 'Latest close: ' + formattedGoldPrice + ' · Source: ' + (marketFeed.source || 'MT5') : 'Waiting for verified MT5 candle data'}</span></div>
              <GoldChart timeframe={timeframe} onFeedUpdate={handleFeedUpdate} />
              <div className="rsi-block"><div className="rsi-label"><b>RSI (14)</b> <span>Not shown on dashboard yet</span></div><small>Use Live Chart technical indicators for the calculated MT5 RSI value. No simulated RSI is displayed here.</small></div>
            </div>
            <SignalCard timeframe={timeframe} />
            <BotsPanel />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Technical Snapshot</div><span className="muted">MT5-derived</span></div>
              <div className="data-row"><span>EMA trend</span><b className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || 'Not available'}</b></div>
              <div className="data-row"><span>RSI (14)</span><b>{dashboardAnalysis.rsi !== null ? dashboardAnalysis.rsi.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>ATR (14)</span><b>{dashboardAnalysis.atr !== null ? dashboardAnalysis.atr.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>Market structure</span><b>Not calculated</b></div>
              <div className="data-row"><span>Support / Resistance</span><b>Not calculated</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div></div>
              {['H4','H1','M15','M5','M1'].map(tf => <div className="tf-row" key={tf}><b>{tf}</b><span className="wait">Not loaded</span></div>)}
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">SQLite history</span></div>
              <div className="empty-state">Performance metrics are not loaded yet. Open Performance to view persisted signal outcomes. No sample P/L is displayed.</div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> Rule-Based Sentiment</div></div>
              <div className="data-row"><span>EMA 9 / EMA 21 + RSI 14</span><b>{dashboardAnalysis.sentiment || 'Not calculated'}</b></div>
              <div className="data-row"><span>News sentiment</span><b>Not connected</b></div>
              <div className="data-row"><span>Liquidity score</span><b>Not calculated</b></div>
              <div className="data-row"><span>Predictive AI probability</span><b>Not available</b></div>
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
          </Suspense>
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Economic Calendar</div>
        <span className="muted">Live calendar provider not connected — event times and impact are unavailable.</span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
