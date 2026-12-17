import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, ArrowDownRight, BarChart3, Bell, Bot, Brain, CalendarDays, CandlestickChart,
  Clock3, Crosshair, Gauge, Globe2, Home, Layers3,
  LineChart, Menu, MessageSquare, Settings, ShieldCheck, SlidersHorizontal,
  Sparkles, Target, TrendingUp, UserRound, Wallet, Zap
} from 'lucide-react'
const AISignalsPage = lazy(() => import('./AISignalsPage'))
const AdditionalPages = lazy(() => import('./AdditionalPages'))
const PaperTradingPage = lazy(() => import('./PaperTradingPage'))
import './App.css'

const navItems = [
  { label: 'Dashboard', icon: Home },
  { label: 'AI Signals', icon: Crosshair },
  { label: 'Live Chart', icon: CandlestickChart },
  { label: 'AI Analysis', icon: Brain },
  { label: 'AI Intelligence', icon: Sparkles },
  { label: 'AI Bots Control', icon: Bot },
  { label: 'Signal History', icon: Clock3 },
  { label: 'Paper Trading', icon: Wallet },
  { label: 'Performance', icon: Activity },
  { label: 'Backtesting', icon: BarChart3 },
  { label: 'News & Calendar', icon: CalendarDays },
  { label: 'Risk Management', icon: ShieldCheck },
  { label: 'AI Assistant', icon: MessageSquare },
  { label: 'Settings', icon: Settings },
]

function GoldChart({ timeframe, symbol, onFeedUpdate }) {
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
    // Preserve a recently verified quote when a candle snapshot refresh completes.
    let lastSuccessfulTickAt = 0
    let indicatorRequestInFlight = false
    let initialized = false
    let chartLoadFailed = false
    let chartLibrary = null
    let candleSeries
    let volumeSeries
    let ema9Series
    let ema21Series
    let latestBar = null
    let loadedCandleRows = []
    let loadedVolumeRows = []
    let lastTickTimeMsc = 0
    let lastIndicatorRefresh = 0
    const controller = new AbortController()
    const timeframeSeconds = { M1: 60, M5: 300, M15: 900, H1: 3600, H4: 14400, D1: 86400 }
    const periodSeconds = timeframeSeconds[timeframe] || 60
    const toChartTime = value => Math.floor(new Date(value).getTime() / 1000)
    const candleParams = count => new URLSearchParams({ symbol, timeframe, count: String(count) })
    const volumeRows = items => items.map(item => ({
      time: toChartTime(item.time), value: Number(item.tick_volume) || 0,
      color: Number(item.close) >= Number(item.open) ? 'rgba(25,200,137,.38)' : 'rgba(240,94,104,.38)',
    })).filter(item => Number.isFinite(item.time))
    const fetchJson = async url => {
      const response = await fetch(url, { signal: controller.signal, headers: { Accept: 'application/json' } })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || data.message || 'Market-data request failed.')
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

    let historyRequestInFlight = false
    let hasMoreHistory = true
    let historyScrollHandler = null
    const loadOlderHistory = async () => {
      if (symbol === 'BTCUSDT') { hasMoreHistory = false; return }
      if (!initialized || historyRequestInFlight || cancelled || !hasMoreHistory || !latestBar) return
      const currentRows = loadedCandleRows
      if (!currentRows.length) return
      historyRequestInFlight = true
      try {
        const earliest = currentRows[0].time
        const historyCutoff = (latestBar?.time || Math.floor(Date.now() / 1000)) - Math.floor(10 * 365.25 * 86400)
        if (earliest <= historyCutoff) {
          hasMoreHistory = false
          return
        }
        const endSeconds = earliest - 1
        const startSeconds = Math.max(historyCutoff, endSeconds - periodSeconds * 500)
        const params = new URLSearchParams({
          symbol, timeframe,
          start: new Date(startSeconds * 1000).toISOString(),
          end: new Date(endSeconds * 1000).toISOString(),
        })
        const data = await fetchJson(apiBase + '/api/v1/market-data/candles/history?' + params)
        const olderRows = validRows(Array.isArray(data.candles) ? data.candles : [])
          .filter(row => row.time < earliest)
        if (!olderRows.length) {
          hasMoreHistory = false
          return
        }
        const previousRange = chart.timeScale().getVisibleLogicalRange()
        loadedCandleRows = [...olderRows, ...currentRows]
        candleSeries.setData(loadedCandleRows)
        const mergedVolumes = [...volumeRows(data.candles || []), ...loadedVolumeRows]
          .sort((a, b) => a.time - b.time)
          .filter((row, index, rows) => index === 0 || row.time !== rows[index - 1].time)
        loadedVolumeRows = mergedVolumes
        volumeSeries.setData(loadedVolumeRows)
        if (previousRange) {
          chart.timeScale().setVisibleLogicalRange({
            from: previousRange.from + olderRows.length,
            to: previousRange.to + olderRows.length,
          })
        }
        // Keep paging even when MT5 returns fewer than 450 bars because of weekends,
        // broker history gaps, or terminal max-bars limits. Stop only at the 10-year
        // boundary or when the broker returns no earlier candles.
        hasMoreHistory = olderRows.length > 0 && olderRows[0].time > historyCutoff
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') console.warn('Earlier chart history could not be loaded:', error)
      } finally {
        historyRequestInFlight = false
      }
    }

    const loadChart = async () => {
      if (candleRequestInFlight || cancelled) return
      candleRequestInFlight = true
      try {
        const count = initialized ? 2 : 500
        const candleData = await fetchJson(apiBase + '/api/v1/market-data/candles?' + candleParams(count))
        if (candleData.status !== 'ok' || !Array.isArray(candleData.candles) || !candleData.candles.length) {
          throw new Error(candleData.message || 'Market candle feed is unavailable.')
        }
        if (cancelled) return
        chartLoadFailed = false
        const rows = validRows(candleData.candles)
        if (!rows.length) throw new Error('Market provider returned invalid candle data.')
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
          loadedCandleRows = rows
          candleSeries.setData(loadedCandleRows)
          volumeSeries = chart.addSeries(HistogramSeries, {
            priceFormat: { type: 'volume' }, priceScaleId: '', color: 'rgba(25,200,137,.45)',
          })
          loadedVolumeRows = volumeRows(candleData.candles)
          volumeSeries.setData(loadedVolumeRows)
          ema9Series = chart.addSeries(LineSeries, { color: '#26a7ff', lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
          ema21Series = chart.addSeries(LineSeries, { color: '#e6b84f', lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
          latestBar = { ...latestRow }
          chart.timeScale().fitContent()
          resizeObserver = new ResizeObserver(() => chart?.applyOptions({ width: chartRef.current?.clientWidth || 700 }))
          resizeObserver.observe(chartRef.current)
          initialized = true
          historyScrollHandler = logicalRange => {
            if (logicalRange && logicalRange.from < 25) void loadOlderHistory()
          }
          chart.timeScale().subscribeVisibleLogicalRangeChange(historyScrollHandler)
          try { await updateIndicators() } catch (error) {
            if (error.name !== 'AbortError') console.warn('Initial indicator load failed:', error)
          }
        } else {
          // Refresh candle/volume history less often; the tick endpoint updates price between snapshots.
          candleSeries.update(latestRow)
          if (loadedCandleRows.length && loadedCandleRows[loadedCandleRows.length - 1].time === latestRow.time) loadedCandleRows[loadedCandleRows.length - 1] = latestRow
          else loadedCandleRows.push(latestRow)
          volumeSeries.update({
            time: latestRow.time,
            value: Number(latestCandle.tick_volume) || 0,
            color: Number(latestCandle.close) >= Number(latestCandle.open) ? 'rgba(25,200,137,.38)' : 'rgba(240,94,104,.38)',
          })
          const volumeUpdate = volumeRows([latestCandle])[0]
          if (volumeUpdate) {
            if (loadedVolumeRows.length && loadedVolumeRows[loadedVolumeRows.length - 1].time === volumeUpdate.time) loadedVolumeRows[loadedVolumeRows.length - 1] = volumeUpdate
            else loadedVolumeRows.push(volumeUpdate)
          }
          latestBar = { ...latestRow }
        }
        // Candle history refreshes must not overwrite a recently verified live quote.
        // Fall back to the candle close only after no successful quote has been seen for 120s.
        if (!lastSuccessfulTickAt || Date.now() - lastSuccessfulTickAt > 120000) {
          onFeedUpdate({ status: 'candles_only', price: Number(latestCandle.close), time: latestCandle.time, source: candleData.source || 'MetaTrader 5 terminal' })
        }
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
        const tick = await fetchJson(apiBase + '/api/v1/market-data/tick?symbol=' + encodeURIComponent(symbol))
        const requestRttMs = Math.round(performance.now() - requestStartedAt)
        if (cancelled) return
        if (tick.status !== 'ok') {
          onFeedUpdate({ status: 'candles_only', price: latestBar.close, time: new Date(latestBar.time * 1000).toISOString(), source: symbol === 'BTCUSDT' ? 'Binance Spot candles' : 'MetaTrader 5 historical candles', error: tick.message || 'MT5 live tick is unavailable.', roundTripMs: requestRttMs })
          return
        }
        if (symbol === 'BTCUSDT') {
          const price = Number(tick.price)
          if (!Number.isFinite(price) || price <= 0) throw new Error('Binance returned an invalid BTC price.')
          // Binance ticker has no exchange event timestamp. Apply the latest observed
          // quote to the active chart candle immediately; OHLC history remains kline-derived.
          const observedAt = Date.now()
          lastSuccessfulTickAt = observedAt
          onFeedUpdate({ status: 'connected', price, time: new Date(observedAt).toISOString(), source: tick.source || 'Binance Spot public API', roundTripMs: requestRttMs, tickAgeMs: null })
          const activeBarTime = Math.floor(Math.floor(observedAt / 1000) / periodSeconds) * periodSeconds
          if (activeBarTime > latestBar.time) {
            // A new candle interval has begun. Pull the provider's authoritative OHLC snapshot.
            void loadChart()
          } else if (activeBarTime === latestBar.time) {
            latestBar = { ...latestBar, high: Math.max(latestBar.high, price), low: Math.min(latestBar.low, price), close: price }
            candleSeries.update(latestBar)
            if (loadedCandleRows.length && loadedCandleRows[loadedCandleRows.length - 1].time === latestBar.time) {
              loadedCandleRows[loadedCandleRows.length - 1] = { ...latestBar }
            }
          }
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
        lastSuccessfulTickAt = Date.now()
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
        if (loadedCandleRows.length && loadedCandleRows[loadedCandleRows.length - 1].time === latestBar.time) loadedCandleRows[loadedCandleRows.length - 1] = { ...latestBar }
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
    // Poll at 1s rather than 4 requests/second; MT5 calls are serialized in the backend.
    // This keeps the quote responsive without saturating the terminal/API with redundant requests.
    const tickTimer = setInterval(loadTick, 1000)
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
      if (historyScrollHandler && chart) chart.timeScale().unsubscribeVisibleLogicalRangeChange(historyScrollHandler)
      chart?.remove()
    }
  }, [timeframe, symbol, apiBase, onFeedUpdate])

  return <div className="chart-canvas" ref={chartRef} />
}

function SignalCard({ timeframe, symbol }) {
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
        const params = new URLSearchParams({ symbol, timeframe })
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
  }, [timeframe, symbol, apiBase])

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
        <span className="confidence-pill"><span /> {feedState === 'connected' ? (symbol === 'BTCUSDT' ? 'BINANCE LIVE ANALYSIS' : 'MT5 LIVE ANALYSIS') : feedState === 'loading' ? 'LOADING' : 'NO LIVE SIGNAL'}</span>
      </div>
      <div className="signal-direction"><DirectionIcon size={28} /> <span>{direction} {symbol === 'BTCUSDT' ? 'BTCUSD' : 'XAUUSD'}</span></div>
      <div className="signal-levels">
        <div><span><Wallet size={15} /> Entry Price</span><strong>{formatPrice(signal?.entry)}</strong></div>
        <div><span><ShieldCheck size={15} /> Stop Loss (SL)</span><strong className="red">{formatPrice(signal?.stop_loss)}</strong></div>
        {[0, 1, 2].map(index => <div key={index}><span><Target size={15} /> Take Profit {index + 1} (TP{index + 1})</span><strong className="green">{formatPrice(takeProfits[index]?.price)}</strong></div>)}
      </div>
      <div className="signal-meta"><span>Risk : Reward</span><b>{isSetup ? signal?.risk_reward || 'ATR-based' : '—'}</b></div>
      <div className="signal-meta"><span>Rule checklist score</span><b>{isSetup ? (signal?.confidence ?? 0) + '%' : '—'}</b></div>
      <div className="meter"><span style={{ width: (isSetup ? signal?.confidence || 0 : 0) + '%' }} /></div>
      <div className="signal-validity"><span>Signal status</span><b><Clock3 size={14} /> {feedState === 'connected' ? signal?.status?.toUpperCase().replace('_', ' ') : feedState.toUpperCase()}</b></div>
      <p className="demo-note"><AlertTriangle size={13} /> {signal?.reason || (feedState === 'offline' ? 'Backend unavailable. Start the FastAPI server.' : feedState === 'unsupported' ? 'D1 is not enabled for the MT5 signal engine.' : 'Waiting for market signal data.')} No broker orders are enabled.</p>
      {payload?.source && <p className="demo-note">Source: {payload.source} · {timeframe} · Completed candle analysis</p>}
    </section>
  )
}

function formatAgentEvidence(value) {
  if (value === null || value === undefined || value === '') return 'Not available'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'number') return Number.isFinite(value) ? value.toLocaleString('en-US', { maximumFractionDigits: 3 }) : 'Not available'
  if (typeof value === 'string') return value.replaceAll('_', ' ')
  if (Array.isArray(value)) {
    if (!value.length) return 'None detected'
    if (value.every(item => item && typeof item === 'object')) {
      return value.slice(-4).map(item => {
        const price = item.price ?? item.level ?? null
        const low = item.low ?? null
        const high = item.high ?? null
        if (price !== null) return Number(price).toLocaleString('en-US', { maximumFractionDigits: 2 })
        if (low !== null || high !== null) return (low ?? '—') + ' – ' + (high ?? '—')
        return Object.entries(item).slice(0, 3).map(([key, entry]) => key + ': ' + formatAgentEvidence(entry)).join(' · ')
      }).join(' | ')
    }
    return value.map(item => formatAgentEvidence(item)).join(', ')
  }
  if (typeof value === 'object') {
    return Object.entries(value).slice(0, 8).map(([key, entry]) => key.replaceAll('_', ' ') + ': ' + formatAgentEvidence(entry)).join(' · ')
  }
  return String(value)
}

function BotsPanel({ timeframe, symbol }) {
  const agentNames = ['Trend Analysis', 'Price Action', 'SMC Analysis', 'Liquidity', 'Support & Resistance', 'Indicator Analysis', 'Multi-Timeframe', 'News Intelligence', 'Volatility', 'Entry & Exit Planning', 'Risk Management', 'Signal Validation']
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const load = async () => {
      try {
        const params = new URLSearchParams({ symbol, timeframe })
        const response = await fetch(apiBase + '/api/v1/agents/analysis?' + params, { signal: controller.signal, headers: { Accept: 'application/json' } })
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
  }, [timeframe, symbol])
  const activeReport = report?.timeframe === timeframe && report?.symbol === symbol ? report : null
  const loading = !activeReport && !error
  const agents = Array.isArray(activeReport?.agents) ? activeReport.agents : []
  const statusLabel = status => ({ ok: 'Evaluated', planned: 'Plan ready', no_setup: 'No setup', advisory: 'Advisory', unknown: 'Unknown', unavailable: 'Unavailable' }[status] || 'Not evaluated')
  const statusClass = status => status === 'ok' ? 'is-ok' : ['planned', 'no_setup', 'advisory'].includes(status) ? 'is-neutral' : 'is-wait'
  const summary = activeReport?.summary
  const master = activeReport?.master_controller
  const masterLabel = master?.status === 'completed' ? 'PIPELINE READY' : loading ? 'CHECKING' : 'WAITING FOR DATA'
  return (
    <section className="panel bots-panel">
      <div className="panel-heading"><div className="heading-label"><span className="gold-icon"><Bot size={18} /></span> Specialist Analysis</div><span className="muted">{summary ? summary.evaluated + '/' + summary.total + ' evaluated' : '12 modules'}</span></div>
      {activeReport && <div className="agent-report-meta">{activeReport.symbol} · {activeReport.timeframe} · {activeReport.completed_candles ?? '—'} completed candles · {activeReport.historical_only ? 'Historical analysis only' : 'Source not verified'} · {(activeReport.candle_time || activeReport.latest_completed_candle_time) ? new Date(activeReport.candle_time || activeReport.latest_completed_candle_time).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) + ' IST' : 'Candle time unavailable'}</div>}
      <div className="bot-list">
        {agentNames.map((name, index) => {
          const agent = agents.find(item => item.name === name)
          const status = agent?.status || (loading ? 'checking' : 'unavailable')
          const label = agent ? statusLabel(status) : loading ? 'Checking' : 'Waiting for market data'
          const evidence = agent?.evidence && typeof agent.evidence === 'object' ? Object.entries(agent.evidence) : []
          return (
            <details className="agent-detail" key={name}>
              <summary className="bot-row" title={agent?.summary || error || ''}>
                <span className="bot-number">{index + 1}</span><span className="bot-name">{name}</span><span className={'bot-state ' + statusClass(status)}><i /> {label}</span>
              </summary>
              {agent && <div className="agent-evidence">
                <p>{agent.summary}</p>
                {evidence.length > 0 && <dl>{evidence.map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{formatAgentEvidence(value)}</dd></div>)}</dl>}
              </div>}
            </details>
          )
        })}
      </div>
      <div className="master-controller"><div className="master-icon"><Bot size={25} /></div><div><strong>Deterministic Analysis Pipeline</strong><small>{master?.type || error || 'Runs on verified MT5 candles; not autonomous AI workers.'}</small></div><span className="running"><i /> {masterLabel}</span></div>
      {activeReport?.limitations?.map((limitation, index) => <p className="demo-note" key={index}>{limitation}</p>)}
      {activeReport?.broker_execution && <p className="demo-note">Broker execution: {activeReport.broker_execution.enabled ? 'Enabled' : 'Disabled'} · Orders: {activeReport.broker_execution.orders_enabled ? 'Enabled' : 'Disabled'} · {activeReport.trade_ready ? 'Trade-ready' : 'Analysis only'}</p>}
      {error && <p className="demo-note">{error}</p>}
    </section>
  )
}

function EntryConfirmationPanel({ symbol, onOpenPaperTrading }) {
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const load = async () => {
      try {
        const response = await fetch(apiBase + '/api/v1/setups/entry-confirmation?symbol=' + encodeURIComponent(symbol), {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Entry confirmation request failed.')
        if (!cancelled) { setReport(data); setError(''); setLoading(false) }
      } catch (err) {
        if (!cancelled && err.name !== 'AbortError') { setError(err.message); setReport(null); setLoading(false) }
      }
    }
    load()
    const timer = setInterval(load, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [symbol])
  const checks = report?.checks || {}
  const checkLabels = {
    confirmed_bos: 'Confirmed BOS',
    directional_liquidity_sweep: 'Directional liquidity sweep',
    order_block_or_fvg_retest: 'OB / FVG retest',
    multi_timeframe_alignment: 'M5 / M15 / H1 / H4 alignment',
    risk_guard_clear: 'Risk guard',
    risk_policy_within_limits: 'Risk policy limits',
    paper_account_ready: 'Paper account capacity',
    fresh_h1_candle: 'Fresh completed H1 candle',
    valid_stop_distance: 'Valid stop distance',
  }
  const eligible = report?.paper_setup_eligible === true
  return (
    <section className="panel entry-confirmation-panel">
      <div className="panel-heading">
        <div className="heading-label"><Crosshair size={17} className="gold-text" /> SMC Entry Confirmation</div>
        <span className={'entry-status ' + (eligible ? 'eligible' : 'waiting')}>{eligible ? 'PAPER SETUP ELIGIBLE' : 'WAIT · NO SETUP'}</span>
      </div>
      <div className="entry-summary">
        <div><small>{symbol} · H1 · Historical candles only</small><strong className={eligible ? (report.direction === 'BUY' ? 'green' : 'red') : 'wait'}>{report?.direction || (loading ? 'CHECKING' : 'UNAVAILABLE')}</strong><span>{report?.reason || error || 'Checking completed candles and risk gates…'}</span></div>
        <div className="entry-freshness"><small>H1 DATA FRESHNESS</small><b className={report?.data_freshness?.status === 'fresh' ? 'green' : 'wait'}>{report?.data_freshness?.status === 'fresh' ? 'FRESH' : report?.data_freshness?.status === 'stale_or_invalid' ? 'STALE' : 'NOT VERIFIED'}</b><span>{Number.isFinite(report?.data_freshness?.age_seconds) ? Math.round(report.data_freshness.age_seconds / 3600) + 'h old' : '—'}</span></div>
      </div>
      <div className="entry-check-grid">
        {Object.entries(checkLabels).map(([key, label]) => {
          const value = checks[key]
          if (value === undefined) return null
          return <div key={key}><i className={value ? 'passed' : 'blocked'} /> <span>{label}</span><b>{value ? 'PASS' : 'WAIT'}</b></div>
        })}
      </div>
      {eligible && <div className="entry-plan-grid">
        <div><small>ENTRY REFERENCE</small><b>{report.plan?.entry_reference ?? '—'}</b></div>
        <div><small>STOP LOSS</small><b>{report.plan?.stop_loss ?? '—'}</b></div>
        {(report.plan?.take_profits || []).map((target, index) => <div key={index}><small>TP{index + 1}</small><b>{target}</b></div>)}
      </div>}
      <div className="entry-footer">
        <span>Risk {report?.risk?.risk_per_trade_percent ?? '—'}% · Daily limit {report?.risk?.daily_loss_limit_percent ?? '—'}% · Broker orders OFF</span>
        <button type="button" className="text-action" onClick={onOpenPaperTrading}>Open Paper Trading</button>
      </div>
      <p className="entry-disclaimer">Analysis only. Historical candle references are not executable quotes. This panel never opens a paper trade automatically.</p>
    </section>
  )
}

function MultiTimeframePanel({ symbol }) {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const load = async () => {
      try {
        const response = await fetch(apiBase + '/api/v1/market-data/multi-timeframe?symbol=' + encodeURIComponent(symbol), { signal: controller.signal, headers: { Accept: 'application/json' } })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Multi-timeframe request failed.')
        if (!cancelled) { setReport(data); setLoading(false) }
      } catch (err) {
        if (!cancelled && err.name !== 'AbortError') { setReport(null); setLoading(false) }
      }
    }
    load()
    const timer = setInterval(load, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [symbol])
  const timeframes = ['H4', 'H1', 'M15', 'M5']
  const values = report?.timeframes || {}
  const label = trend => trend && trend !== 'unknown' ? trend.toUpperCase() : 'INSUFFICIENT DATA'
  const tone = trend => trend === 'bullish' ? 'green' : trend === 'bearish' ? 'red' : 'wait'
  return <div className="panel lower-panel"><div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div><span className="muted">{report?.status === 'ok' ? report.alignment : loading ? 'Checking' : 'No data'}</span></div>{timeframes.map(tf => { const item = values[tf]; return <div className="tf-row" key={tf}><b>{tf}</b><span className={tone(item?.trend)}>{item?.status === 'ok' ? label(item.trend) : loading ? 'Loading…' : 'Not loaded'}</span></div> })}<p className="demo-note">{report?.status === 'ok' ? 'Higher: ' + label(report.higher_timeframe_bias) + ' · Lower: ' + label(report.lower_timeframe_bias) + ' · Agreement count, not probability.' : 'Live MT5 candles are required. No sample timeframe bias is displayed.'}</p></div>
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
  const [selectedSymbol, setSelectedSymbol] = useState('XAUUSD')
  const symbolLabel = selectedSymbol === 'BTCUSDT' ? 'BTCUSD' : 'XAUUSD'
  const instrumentName = selectedSymbol === 'BTCUSDT' ? 'Bitcoin' : 'Gold'
  const dataProviderLabel = selectedSymbol === 'BTCUSDT' ? 'Binance Spot' : 'MT5'
  const [activeNav, setActiveNav] = useState('Dashboard')
  const [savedAppSettings] = useState(getSavedAppSettings)
  const [timeframe, setTimeframe] = useState(savedAppSettings.timeframe)
  const [storedMarketFeed, setStoredMarketFeed] = useState({ status: 'checking', price: null, time: null, source: null, roundTripMs: null, tickAgeMs: null, symbol: 'XAUUSD' })
  const marketFeed = storedMarketFeed.symbol === selectedSymbol ? storedMarketFeed : {
    status: 'checking', price: null, time: null,
    source: selectedSymbol === 'BTCUSDT' ? 'Binance Spot public API' : 'MetaTrader 5 terminal',
    roundTripMs: null, tickAgeMs: null, symbol: selectedSymbol,
  }
  const [terminalStatus, setTerminalStatus] = useState('checking')
  const [marketDiagnostics, setMarketDiagnostics] = useState({ status: 'checking', historical_candles: { status: 'checking', freshness: 'checking' }, live_quote: { status: 'checking' } })
  const [calendarSummary, setCalendarSummary] = useState({ status: 'loading', message: 'Checking configured calendar…', nextEvent: null, eventCount: 0 })
  const [marketSession, setMarketSession] = useState({ status: 'loading', session: 'Loading…', active_sessions: [], local_session_times: {} })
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
        if (!cancelled) setMarketSession(data)
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setMarketSession({ status: 'unavailable', session: 'Unavailable', active_sessions: [], local_session_times: {}, message: error.message })
      }
    }
    refreshSession()
    const timer = setInterval(refreshSession, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [])
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshCalendarSummary = async () => {
      try {
        const response = await fetch(apiBase + '/api/v1/news/calendar?days=7', {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Calendar status request failed.')
        if (cancelled) return
        const now = Date.now()
        const nextEvent = (Array.isArray(data.events) ? data.events : [])
          .filter(event => Number.isFinite(Date.parse(event.time)) && Date.parse(event.time) >= now)
          .sort((a, b) => Date.parse(a.time) - Date.parse(b.time))[0] || null
        const status = data.status || 'unavailable'
        const message = status === 'ok'
          ? (nextEvent ? 'Next: ' + nextEvent.currency + ' ' + nextEvent.title + ' · ' + new Date(nextEvent.time).toLocaleString() : 'No upcoming events listed in configured file; completeness is unverified.')
          : status === 'stale' ? 'Calendar file is stale · event risk unknown'
          : status === 'not_configured' ? 'Calendar not configured · event risk unknown'
          : data.message || 'Calendar unavailable · event risk unknown'
        setCalendarSummary({ status, message, nextEvent, eventCount: Number(data.count) || 0 })
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') {
          setCalendarSummary({ status: 'error', message: error.message || 'Calendar unavailable · event risk unknown', nextEvent: null, eventCount: 0 })
        }
      }
    }
    refreshCalendarSummary()
    const timer = setInterval(refreshCalendarSummary, 300000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [])
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshDiagnostics = async () => {
      try {
        const params = new URLSearchParams({ symbol: selectedSymbol, timeframe })
        const response = await fetch(apiBase + '/api/v1/market-data/diagnostics?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Market diagnostics request failed.')
        if (!cancelled) setMarketDiagnostics(data)
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setMarketDiagnostics({
          status: 'unavailable',
          historical_candles: { status: 'unavailable', freshness: 'unavailable', message: error.message },
          live_quote: { status: 'unavailable', message: error.message },
        })
      }
    }
    refreshDiagnostics()
    const timer = setInterval(refreshDiagnostics, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [selectedSymbol, timeframe])
  const lastFeedUiUpdateRef = useRef(0)
  const lastFeedStatusRef = useRef('checking')
  const lastFeedSymbolRef = useRef(selectedSymbol)
  const handleFeedUpdate = useCallback((update) => {
    const now = performance.now()
    // Keep this callback identity stable so quote status changes never remount
    // the chart. Chart ticks continue independently; dashboard metrics refresh
    // at most twice/second, with status transitions applied immediately.
    if (now - lastFeedUiUpdateRef.current < 500 && update.status === lastFeedStatusRef.current && selectedSymbol === lastFeedSymbolRef.current) return
    lastFeedUiUpdateRef.current = now
    lastFeedStatusRef.current = update.status
    lastFeedSymbolRef.current = selectedSymbol
    setStoredMarketFeed({ ...update, symbol: selectedSymbol })
  }, [selectedSymbol])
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
  const marketOverviewStatus = marketFeed.status === 'connected'
    ? dataProviderLabel.toUpperCase() + ' LIVE QUOTE VERIFIED'
    : marketFeed.status === 'stale'
      ? dataProviderLabel.toUpperCase() + ' LIVE QUOTE STALE · HISTORICAL CANDLES AVAILABLE'
      : marketFeed.status === 'candles_only'
        ? dataProviderLabel.toUpperCase() + ' HISTORICAL CANDLES · LIVE QUOTE UNAVAILABLE'
        : marketFeed.status === 'checking'
          ? 'CHECKING ' + dataProviderLabel.toUpperCase() + ' MARKET FEED'
          : terminalStatus === 'connected' || terminalStatus === 'terminal_ready'
            ? dataProviderLabel.toUpperCase() + ' TERMINAL CONNECTED · QUOTE UNAVAILABLE'
            : dataProviderLabel.toUpperCase() + ' MARKET FEED OFFLINE'
  const [dashboardAnalysis, setDashboardAnalysis] = useState({ status: 'loading', sentiment: null, trend: null, rsi: null, atr: null, message: null, timestamp: null })
  const [dashboardStructure, setDashboardStructure] = useState({ status: 'loading', structure: null, liquidity: null, message: null, completedCandles: 0, timestamp: null })
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshStructure = async () => {
      try {
        const params = new URLSearchParams({ symbol: selectedSymbol, timeframe, count: '200' })
        const response = await fetch(apiBase + '/api/v1/market-data/structure?' + params, {
          signal: controller.signal, headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Market structure request failed.')
        if (cancelled) return
        setDashboardStructure({
          status: data.status === 'ok' ? 'connected' : data.status || 'unavailable',
          structure: data.structure || null, liquidity: data.liquidity || null,
          message: data.message || null, completedCandles: Number(data.completed_candles) || 0,
          timestamp: data.latest_completed_candle_time || null,
        })
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') setDashboardStructure({
          status: 'offline', structure: null, liquidity: null, message: error.message,
          completedCandles: 0, timestamp: null,
        })
      }
    }
    refreshStructure()
    const timer = setInterval(refreshStructure, 30000)
    return () => { cancelled = true; controller.abort(); clearInterval(timer) }
  }, [timeframe, selectedSymbol])
  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
    const refreshDashboardAnalysis = async () => {
      try {
        const params = new URLSearchParams({ symbol: selectedSymbol, timeframe, count: '200' })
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
  }, [timeframe, selectedSymbol])
  const liquidityContext = (() => {
    if (dashboardStructure.status === 'loading') return 'Calculating…'
    if (dashboardStructure.status !== 'connected' || !dashboardStructure.liquidity) {
      return dashboardStructure.status === 'insufficient_data' ? 'Insufficient candle history' : 'Not available'
    }
    const liquidity = dashboardStructure.liquidity
    const sweep = liquidity.liquidity_sweep
    const sweepStatus = liquidity.sweep_validation?.status
    const sweepLabel = sweep
      ? (sweep.type === 'buy_side' ? 'Buy-side sweep' : 'Sell-side sweep') + (sweepStatus === 'confirmed' ? ' · Confirmed' : ' · Weak')
      : 'No confirmed sweep'
    const poolCounts = 'EQH ' + (liquidity.equal_highs?.length || 0) + ' · EQL ' + (liquidity.equal_lows?.length || 0)
    return sweepLabel + ' · ' + poolCounts
  })()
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
        <div className="top-chip broker-chip"><Wallet size={15} /> {terminalStatus === 'connected' || terminalStatus === 'terminal_ready' ? 'MT5 Terminal Connected' : terminalStatus === 'checking' ? 'MT5 Checking' : 'MT5 Offline'} {terminalStatus !== 'connected' && terminalStatus !== 'terminal_ready' && <AlertTriangle size={14} className="red" />}</div>
        <div className="top-chip"><Activity size={15} /> {marketDiagnostics.historical_candles?.freshness === 'fresh' ? 'Candles Fresh' : marketDiagnostics.historical_candles?.freshness === 'stale' ? 'Candles Stale' : marketDiagnostics.historical_candles?.status === 'available' ? 'Candles Available' : marketDiagnostics.status === 'checking' ? 'Checking Candles' : 'Candles Unavailable'}</div>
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
            <div><div className="eyebrow">MARKET OVERVIEW <span className={'live-dot ' + (marketFeed.status === 'connected' ? 'is-live' : marketFeed.status === 'stale' ? 'is-stale' : 'is-muted')} /> {marketOverviewStatus}</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>{symbolLabel} <span>({instrumentName})</span></strong><small>{selectedSymbol === 'BTCUSDT' ? 'Bitcoin / US Dollar · Binance Spot' : 'Spot Gold vs US Dollar'}</small></div>
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' || marketFeed.status === 'stale' ? (marketFeed.status === 'stale' ? 'STALE MT5 TICK · ' : (selectedSymbol === 'BTCUSDT' ? 'LIVE BINANCE PRICE · ' : 'LIVE MT5 TICK · ')) + (marketFeed.time ? new Date(marketFeed.time).toLocaleTimeString() : '—') : marketFeed.status === 'candles_only' ? selectedSymbol === 'BTCUSDT' ? 'LAST BINANCE CANDLE CLOSE' : 'LAST MT5 CANDLE CLOSE · NOT A LIVE QUOTE' : 'Waiting for verified ' + dataProviderLabel + ' data'}</small>
              {(marketFeed.status === 'connected' || marketFeed.status === 'stale') && Number.isFinite(marketFeed.roundTripMs) && <small className={marketFeed.status === 'stale' || marketFeed.roundTripMs >= 400 ? 'red' : marketFeed.roundTripMs < 150 ? 'green' : 'wait'}>Tick API RTT {marketFeed.roundTripMs} ms · Tick age {Number.isFinite(marketFeed.tickAgeMs) ? marketFeed.tickAgeMs + ' ms' : '—'}{marketFeed.status === 'stale' ? ' · FEED STALE' : ''}</small>}</div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend ({timeframe})</small><strong className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || (dashboardAnalysis.status === 'loading' ? 'CALCULATING' : 'NOT AVAILABLE')}</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>Rule-Based Sentiment</small><strong>{dashboardAnalysis.sentiment || (dashboardAnalysis.status === 'loading' ? 'Calculating…' : 'Not calculated')} <span className={dashboardAnalysis.sentiment === 'Bullish' ? 'green' : dashboardAnalysis.sentiment === 'Bearish' ? 'red' : 'wait'}>{dashboardAnalysis.rsi !== null ? 'RSI ' + dashboardAnalysis.rsi.toFixed(1) : ''}</span></strong></div></div>
            <div className="stat-card session-card" title={Object.entries(marketSession.local_session_times || {}).map(([name, value]) => name + ': ' + new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })).join(' · ')}><Globe2 size={26} /><div><small>{selectedSymbol === 'BTCUSDT' ? 'CRYPTO MARKET SESSION' : 'Indicative Forex Session · ' + (marketSession.market_status_label || (marketSession.status === 'loading' ? 'Checking…' : 'Status unavailable'))}</small><strong>{selectedSymbol === 'BTCUSDT' ? '24/7 Market' : marketSession.session || 'Not available'}</strong><span>{selectedSymbol === 'BTCUSDT' ? 'Bitcoin Spot trades continuously · Binance Spot' : marketSession.active_sessions?.length ? 'Active: ' + marketSession.active_sessions.join(', ') : marketSession.status === 'closed' ? 'No active session · FX weekend close' : marketSession.session_state === 'transition' ? 'Between major session windows' : 'Global FX windows · broker hours may differ'}</span></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' ? (selectedSymbol === 'BTCUSDT' ? 'BINANCE SPOT PRICE' : 'MT5 LIVE TICK') : marketFeed.status === 'stale' ? 'MT5 TICK STALE' : marketFeed.status === 'candles_only' ? (selectedSymbol === 'BTCUSDT' ? 'BINANCE SPOT CANDLES ONLY' : 'MT5 CANDLES ONLY') : 'NOT CONNECTED'}</strong><span>{marketFeed.source || dashboardAnalysis.message || 'Waiting for verified market feed'}</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="signal-assets"><span>ASSET</span><button className={selectedSymbol === 'XAUUSD' ? 'active' : ''} onClick={() => setSelectedSymbol('XAUUSD')}>XAUUSD · Gold</button><button className={selectedSymbol === 'BTCUSDT' ? 'active' : ''} onClick={() => setSelectedSymbol('BTCUSDT')}>BTCUSD · Bitcoin</button></div>
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>{symbolLabel} · {timeframe} · {hasVerifiedCandlePrice ? dataProviderLabel.toUpperCase() + ' HISTORICAL CANDLES' : 'CANDLE FEED UNAVAILABLE'}</strong><span>{marketFeed.status === 'connected' ? 'Chart: historical candles · Current quote: ' + formattedGoldPrice + ' · Live tick verified' : marketFeed.status === 'stale' ? 'Chart: historical candles · Last received tick: ' + formattedGoldPrice + ' · Quote stale; not a live price' : marketFeed.status === 'candles_only' ? 'Last candle close: ' + formattedGoldPrice + ' · Source: ' + (marketFeed.source || dataProviderLabel) + ' · Live quote unavailable' : 'Waiting for verified market candle data'}</span></div>
              <GoldChart timeframe={timeframe} symbol={selectedSymbol} onFeedUpdate={handleFeedUpdate} />
              <div className="rsi-block"><div className="rsi-label"><b>RSI (14)</b> <strong>{dashboardAnalysis.rsi !== null ? dashboardAnalysis.rsi.toFixed(2) : dashboardAnalysis.status === 'loading' ? 'Calculating…' : 'Not available'}</strong></div><small>{dashboardAnalysis.rsi !== null ? 'Calculated from ' + dataProviderLabel + ' historical candles for ' + timeframe + (dashboardAnalysis.timestamp ? ' · Candle: ' + new Date(dashboardAnalysis.timestamp).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) + ' IST' : '') : dashboardAnalysis.message || 'RSI requires sufficient verified candle history. No simulated value is displayed.'}</small></div>
            </div>
            <SignalCard timeframe={timeframe} symbol={selectedSymbol} />
            <BotsPanel timeframe={timeframe} symbol={selectedSymbol} />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Technical Snapshot</div><span className="muted">{dataProviderLabel}-derived</span></div>
              <div className="data-row"><span>EMA trend</span><b className={dashboardAnalysis.trend === 'BULLISH' ? 'green' : dashboardAnalysis.trend === 'BEARISH' ? 'red' : 'wait'}>{dashboardAnalysis.trend || 'Not available'}</b></div>
              <div className="data-row"><span>RSI (14)</span><b>{dashboardAnalysis.rsi !== null ? dashboardAnalysis.rsi.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>ATR (14)</span><b>{dashboardAnalysis.atr !== null ? dashboardAnalysis.atr.toFixed(2) : 'Not available'}</b></div>
              <div className="data-row"><span>Market structure</span><b className={dashboardStructure.structure?.trend === 'bullish' ? 'green' : dashboardStructure.structure?.trend === 'bearish' ? 'red' : 'wait'}>{dashboardStructure.status === 'connected' ? dashboardStructure.structure?.trend?.toUpperCase() + ' · ' + (dashboardStructure.structure?.high_structure || '—') + ' / ' + (dashboardStructure.structure?.low_structure || '—') : dashboardStructure.status === 'loading' ? 'Calculating…' : 'Not available'}</b></div>
              <div className="data-row"><span>Support / Resistance</span><b>{dashboardStructure.status === 'connected' ? 'S ' + (dashboardStructure.liquidity?.support?.slice(-1)[0]?.price ?? '—') + ' / R ' + (dashboardStructure.liquidity?.resistance?.slice(-1)[0]?.price ?? '—') : dashboardStructure.status === 'loading' ? 'Calculating…' : 'Not available'}</b></div>
              <div className="data-row"><span>BOS / CHoCH</span><b>{dashboardStructure.structure?.bos ? dashboardStructure.structure.bos.direction.toUpperCase() + (dashboardStructure.structure.bos_validation?.status === 'confirmed' ? ' · CONFIRMED' : ' · WEAK') : 'No confirmed break'}</b></div>
              <div className="data-row"><span>Completed candles</span><b>{dashboardStructure.completedCandles || '—'}</b></div>
            </div>
            <MultiTimeframePanel symbol={selectedSymbol} />
            <EntryConfirmationPanel symbol={selectedSymbol} onOpenPaperTrading={() => setActiveNav('Paper Trading')} />
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">SQLite history</span></div>
              <div className="empty-state">Performance metrics are not loaded yet. Open Performance to view persisted signal outcomes. No sample P/L is displayed.</div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> Rule-Based Sentiment</div></div>
              <div className="data-row"><span>EMA 9 / EMA 21 + RSI 14</span><b>{dashboardAnalysis.sentiment || 'Not calculated'}</b></div>
              <div className="data-row"><span>News sentiment</span><b>Not connected</b></div>
              <div className="data-row"><span>Liquidity context</span><b>{liquidityContext}</b></div>
              <div className="data-row"><span>Predictive AI probability</span><b>Not available</b></div>
            </div>
          </section>
          </>
           ) : activeNav === 'AI Signals' ? <AISignalsPage /> : activeNav === 'Paper Trading' ? <PaperTradingPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
          </Suspense>
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Economic Calendar · {calendarSummary.status.toUpperCase()}</div>
        <span className="muted">{calendarSummary.message}</span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> View Calendar ({calendarSummary.eventCount})</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App