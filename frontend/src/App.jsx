import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, Bell, Bot, Brain, CalendarDays, CandlestickChart,
  Clock3, Crosshair, Gauge, Globe2, Home, Layers3,
  LineChart, Menu, MessageSquare, Settings, ShieldCheck, SlidersHorizontal,
  Sparkles, Target, TrendingUp, UserRound, Wallet, Zap
} from 'lucide-react'
import { createChart, CandlestickSeries, HistogramSeries, LineSeries } from 'lightweight-charts'
import AISignalsPage from './AISignalsPage'
import AdditionalPages from './AdditionalPages'
import './App.css'

const botRows = [
  ['Trend Analysis Bot', 88], ['Price Action Bot', 84], ['SMC Analysis Bot', 81],
  ['Liquidity Bot', 83], ['Support & Resistance Bot', 85], ['Indicator Bot', 86],
  ['Multi-Timeframe Bot', 87], ['News Intelligence Bot', 80], ['Volatility Bot', 82],
  ['Entry & Exit Bot', 90], ['Risk Management Bot', 94], ['Signal Validation Bot', 92],
]

const navItems = [
  { label: 'Dashboard', icon: Home },
  { label: 'AI Signals', icon: Crosshair },
  { label: 'Live Chart', icon: CandlestickChart },
  { label: 'AI Analysis', icon: Brain },
  { label: 'AI Bots Control', icon: Bot },
  { label: 'Signal History', icon: Clock3 },
  { label: 'Performance', icon: Activity },
  { label: 'News & Calendar', icon: CalendarDays },
  { label: 'Risk Management', icon: ShieldCheck },
  { label: 'AI Assistant', icon: MessageSquare },
  { label: 'Settings', icon: Settings },
]

function GoldChart({ timeframe, onFeedUpdate }) {
  const chartRef = useRef(null)
  const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

  useEffect(() => {
    if (!chartRef.current) return
    let chart
    let resizeObserver
    let cancelled = false
    const controller = new AbortController()

    const loadChart = async () => {
      try {
        const params = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '120' })
        const indicatorParams = new URLSearchParams({ symbol: 'XAUUSD', timeframe, count: '200' })
        const [candleResponse, indicatorResponse] = await Promise.all([
          fetch(apiBase + '/api/v1/market-data/candles?' + params, { signal: controller.signal, headers: { Accept: 'application/json' } }),
          fetch(apiBase + '/api/v1/market-data/indicators?' + indicatorParams, { signal: controller.signal, headers: { Accept: 'application/json' } }),
        ])
        const candleData = await candleResponse.json()
        const indicatorData = await indicatorResponse.json()
        if (!candleResponse.ok || candleData.status !== 'ok' || !Array.isArray(candleData.candles) || !candleData.candles.length) {
          throw new Error(candleData.message || 'MT5 candle feed is unavailable.')
        }
        if (cancelled) return
        const toChartTime = value => Math.floor(new Date(value).getTime() / 1000)
        const rows = candleData.candles.map(item => ({
          time: toChartTime(item.time), open: Number(item.open), high: Number(item.high),
          low: Number(item.low), close: Number(item.close),
        })).filter(item => Number.isFinite(item.time) && [item.open, item.high, item.low, item.close].every(Number.isFinite))
        if (!rows.length) throw new Error('MT5 returned candles with invalid time or price data.')
        const latestCandle = candleData.candles[candleData.candles.length - 1]
        onFeedUpdate({ status: 'connected', price: Number(latestCandle.close), time: latestCandle.time, source: candleData.source || 'MetaTrader 5 terminal' })

        resizeObserver?.disconnect()
        chart?.remove()
        chart = createChart(chartRef.current, {
          width: chartRef.current.clientWidth, height: 340,
          layout: { background: { color: '#07111d' }, textColor: '#9aa9bb', fontFamily: 'Inter, Segoe UI, sans-serif' },
          grid: { vertLines: { color: 'rgba(111,139,166,.10)' }, horzLines: { color: 'rgba(111,139,166,.10)' } },
          rightPriceScale: { borderColor: 'rgba(129,155,180,.18)' },
          timeScale: { borderColor: 'rgba(129,155,180,.18)', timeVisible: true },
          crosshair: { vertLine: { color: '#d5ad50', labelBackgroundColor: '#8a6724' }, horzLine: { color: '#d5ad50', labelBackgroundColor: '#8a6724' } },
          handleScroll: true, handleScale: true,
        })
        const candleSeries = chart.addSeries(CandlestickSeries, {
          upColor: '#19c889', downColor: '#f05e68', borderUpColor: '#19c889',
          borderDownColor: '#f05e68', wickUpColor: '#19c889', wickDownColor: '#f05e68',
        })
        candleSeries.setData(rows)
        const volume = chart.addSeries(HistogramSeries, {
          priceFormat: { type: 'volume' }, priceScaleId: '', color: 'rgba(25,200,137,.45)',
        })
        volume.setData(candleData.candles.map((item, index) => ({
          time: rows[index]?.time, value: Number(item.tick_volume) || 0,
          color: Number(item.close) >= Number(item.open) ? 'rgba(25,200,137,.38)' : 'rgba(240,94,104,.38)',
        })).filter(item => item.time !== undefined))

        const indicators = Array.isArray(indicatorData.indicators) ? indicatorData.indicators : []
        const ema9 = indicators.filter(item => Number.isFinite(item.ema_9)).map(item => ({ time: toChartTime(item.time), value: item.ema_9 }))
        const ema21 = indicators.filter(item => Number.isFinite(item.ema_21)).map(item => ({ time: toChartTime(item.time), value: item.ema_21 }))
        if (ema9.length) chart.addSeries(LineSeries, { color: '#26a7ff', lineWidth: 2, priceLineVisible: false, lastValueVisible: false }).setData(ema9)
        if (ema21.length) chart.addSeries(LineSeries, { color: '#e6b84f', lineWidth: 2, priceLineVisible: false, lastValueVisible: false }).setData(ema21)
        chart.timeScale().fitContent()
        resizeObserver = new ResizeObserver(() => chart?.applyOptions({ width: chartRef.current?.clientWidth || 700 }))
        resizeObserver.observe(chartRef.current)
      } catch (error) {
        if (!cancelled && error.name !== 'AbortError') {
          onFeedUpdate({ status: 'offline', error: error.message })
          chartRef.current?.setAttribute('data-feed-status', 'offline')
          chartRef.current?.setAttribute('aria-label', error.message)
        }
      }
    }

    chartRef.current.setAttribute('data-feed-status', 'loading')
    loadChart()
    const refreshTimer = setInterval(loadChart, 15000)
    return () => {
      cancelled = true
      controller.abort()
      clearInterval(refreshTimer)
      resizeObserver?.disconnect()
      chart?.remove()
    }
  }, [timeframe, apiBase, onFeedUpdate])

  return <div className="chart-canvas" ref={chartRef} />
}

function SignalCard() {
  return (
    <section className="panel signal-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Sparkles size={17} /></span> AI Trading Signal</div>
        <span className="confidence-pill"><span /> DEMO SIGNAL</span>
      </div>
      <div className="signal-direction"><TrendingUp size={28} /> <span>BUY XAUUSD</span></div>
      <div className="signal-levels">
        <div><span><Wallet size={15} /> Entry Price</span><strong>2,646.50</strong></div>
        <div><span><ShieldCheck size={15} /> Stop Loss (SL)</span><strong className="red">2,640.20</strong></div>
        <div><span><Target size={15} /> Take Profit 1 (TP1)</span><strong className="green">2,650.80</strong></div>
        <div><span><Target size={15} /> Take Profit 2 (TP2)</span><strong className="green">2,655.50</strong></div>
        <div><span><Target size={15} /> Take Profit 3 (TP3)</span><strong className="green">2,660.00</strong></div>
      </div>
      <div className="signal-meta"><span>Risk : Reward</span><b>1 : 2.3</b></div>
      <div className="signal-meta"><span>Model confidence score</span><b>82%</b></div>
      <div className="meter"><span style={{ width: '82%' }} /></div>
      <div className="signal-validity"><span>Signal status</span><b><Clock3 size={14} /> SIMULATED</b></div>
      <p className="demo-note"><AlertTriangle size={13} /> Illustrative UI data only — not a live trading recommendation.</p>
    </section>
  )
}

function BotsPanel() {
  return (
    <section className="panel bots-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Bot size={18} /></span> AI Bots Control Room</div>
        <span className="muted">12 Bots</span>
      </div>
      <div className="bot-list">
        {botRows.map(([name, score], index) => (
          <div className="bot-row" key={name}>
            <span className="bot-number">{index + 1}</span>
            <span className="bot-name">{name}</span>
            <span className="bot-state"><i /> Configured</span>
            <span className="bot-score"><i><b style={{ width: score + '%' }} /></i>{score}%</span>
          </div>
        ))}
      </div>
      <div className="master-controller">
        <div className="master-icon"><Bot size={25} /></div>
        <div><strong>Master AI Controller</strong><small>Orchestrates analysis and validates decisions</small></div>
        <span className="running"><i /> UI DEMO</span>
      </div>
    </section>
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
  const [marketFeed, setMarketFeed] = useState({ status: 'checking', price: null, time: null, source: null })
  const handleFeedUpdate = useCallback((update) => setMarketFeed(update), [])
  const formattedGoldPrice = Number.isFinite(marketFeed.price) ? '$' + marketFeed.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'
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
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' ? 'MT5 quote · ' + new Date(marketFeed.time).toLocaleTimeString() : 'Waiting for MT5 quote'}</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong>Session sample</strong></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' ? 'METATRADER 5' : 'NOT CONNECTED'}</strong><span>{marketFeed.source || 'Waiting for market feed'}</span></div>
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
            <SignalCard />
            <BotsPanel />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Market Analysis (AI)</div><span className="muted">Preview</span></div>
              <div className="data-row"><span>Market Structure</span><b className="green">Bullish (HH, HL)</b></div>
              <div className="data-row"><span>Key Support</span><b>2,640.00</b></div>
              <div className="data-row"><span>Key Resistance</span><b>2,655.50</b></div>
              <div className="data-row"><span>Volatility (ATR)</span><b>8.42 <small>(Medium)</small></b></div>
              <div className="data-row"><span>Overall Bias</span><b className="green"><TrendingUp size={14} /> BULLISH</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div></div>
              {['H4','H1','M15','M5','M1'].map((tf, i) => <div className="tf-row" key={tf}><b>{tf}</b><span className={i === 4 ? 'wait' : 'green'}>{i === 4 ? 'Ⅱ WAIT' : '↗ BULLISH'}</span></div>)}
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">Sample</span></div>
              <div className="data-row"><span>Total Signals</span><b>8</b></div>
              <div className="data-row"><span>Win Trades</span><b className="green">6</b></div>
              <div className="data-row"><span>Loss Trades</span><b className="red">2</b></div>
              <div className="data-row"><span>Win Rate</span><b>75.0%</b></div>
              <div className="data-row"><span>Net P/L</span><b className="green">+$182.40</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> AI Sentiment & Factors</div></div>
              {[['Technical Analysis',85],['Market Structure',86],['Liquidity',82],['News Impact',78],['Overall Sentiment',82]].map(([name, value]) => <div className="factor-row" key={name}><span>{name}</span><i><b style={{ width: value + '%' }} /></i><strong>{value}%</strong></div>)}
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Demo Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Sample event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
 + marketFeed.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'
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
        <div className="top-chip"><Activity size={15} /> Demo Feed</div>
        <div className="top-chip broker-chip"><Wallet size={15} /> MT5 Offline <AlertTriangle size={14} className="red" /></div>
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
          {activeNav === 'Dashboard' ? (
          <>
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> DEMO MODE</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>$2,648.72</strong><small>Sample quote · not live</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong>Session sample</strong></div></div>
            <div className="stat-card clock-card"><small>LOCAL WORKSPACE</small><strong>DEMO DATA</strong><span>Live feed not connected</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>XAUUSD · {timeframe} · DEMO FEED</strong><span>O 2,646.10&nbsp;&nbsp; H 2,649.35&nbsp;&nbsp; L 2,644.82&nbsp;&nbsp; C 2,648.72&nbsp; <b className="green">+2.62 (+0.10%)</b></span></div>
              <GoldChart timeframe={timeframe} />
              <div className="rsi-block">
                <div className="rsi-label"><b>RSI (14)</b> <span>62.35</span></div>
                <svg viewBox="0 0 700 70" preserveAspectRatio="none" aria-label="Illustrative RSI line">
                  <path d="M0 43 C20 40 20 18 45 28 S75 52 98 35 S130 24 148 39 S170 55 190 42 S215 15 235 29 S260 50 282 35 S310 25 330 42 S360 57 380 44 S410 12 432 25 S460 46 480 34 S510 23 530 41 S560 57 580 39 S610 21 630 31 S670 15 700 20" fill="none" stroke="#b47bff" strokeWidth="2.5" />
                </svg>
                <div className="rsi-scale"><span>75</span><span>50</span><span>25</span></div>
              </div>
            </div>
            <SignalCard />
            <BotsPanel />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Market Analysis (AI)</div><span className="muted">Preview</span></div>
              <div className="data-row"><span>Market Structure</span><b className="green">Bullish (HH, HL)</b></div>
              <div className="data-row"><span>Key Support</span><b>2,640.00</b></div>
              <div className="data-row"><span>Key Resistance</span><b>2,655.50</b></div>
              <div className="data-row"><span>Volatility (ATR)</span><b>8.42 <small>(Medium)</small></b></div>
              <div className="data-row"><span>Overall Bias</span><b className="green"><TrendingUp size={14} /> BULLISH</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div></div>
              {['H4','H1','M15','M5','M1'].map((tf, i) => <div className="tf-row" key={tf}><b>{tf}</b><span className={i === 4 ? 'wait' : 'green'}>{i === 4 ? 'Ⅱ WAIT' : '↗ BULLISH'}</span></div>)}
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">Sample</span></div>
              <div className="data-row"><span>Total Signals</span><b>8</b></div>
              <div className="data-row"><span>Win Trades</span><b className="green">6</b></div>
              <div className="data-row"><span>Loss Trades</span><b className="red">2</b></div>
              <div className="data-row"><span>Win Rate</span><b>75.0%</b></div>
              <div className="data-row"><span>Net P/L</span><b className="green">+$182.40</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> AI Sentiment & Factors</div></div>
              {[['Technical Analysis',85],['Market Structure',86],['Liquidity',82],['News Impact',78],['Overall Sentiment',82]].map(([name, value]) => <div className="factor-row" key={name}><span>{name}</span><i><b style={{ width: value + '%' }} /></i><strong>{value}%</strong></div>)}
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Demo Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Sample event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
 + marketFeed.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'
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
              <div className="price-value"><strong>{formattedGoldPrice}</strong><small>{marketFeed.status === 'connected' ? 'MT5 quote · ' + new Date(marketFeed.time).toLocaleTimeString() : 'Waiting for MT5 quote'}</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong>Session sample</strong></div></div>
            <div className="stat-card clock-card"><small>MARKET DATA SOURCE</small><strong>{marketFeed.status === 'connected' ? 'METATRADER 5' : 'NOT CONNECTED'}</strong><span>{marketFeed.source || 'Waiting for market feed'}</span></div>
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
            <SignalCard />
            <BotsPanel />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Market Analysis (AI)</div><span className="muted">Preview</span></div>
              <div className="data-row"><span>Market Structure</span><b className="green">Bullish (HH, HL)</b></div>
              <div className="data-row"><span>Key Support</span><b>2,640.00</b></div>
              <div className="data-row"><span>Key Resistance</span><b>2,655.50</b></div>
              <div className="data-row"><span>Volatility (ATR)</span><b>8.42 <small>(Medium)</small></b></div>
              <div className="data-row"><span>Overall Bias</span><b className="green"><TrendingUp size={14} /> BULLISH</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div></div>
              {['H4','H1','M15','M5','M1'].map((tf, i) => <div className="tf-row" key={tf}><b>{tf}</b><span className={i === 4 ? 'wait' : 'green'}>{i === 4 ? 'Ⅱ WAIT' : '↗ BULLISH'}</span></div>)}
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">Sample</span></div>
              <div className="data-row"><span>Total Signals</span><b>8</b></div>
              <div className="data-row"><span>Win Trades</span><b className="green">6</b></div>
              <div className="data-row"><span>Loss Trades</span><b className="red">2</b></div>
              <div className="data-row"><span>Win Rate</span><b>75.0%</b></div>
              <div className="data-row"><span>Net P/L</span><b className="green">+$182.40</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> AI Sentiment & Factors</div></div>
              {[['Technical Analysis',85],['Market Structure',86],['Liquidity',82],['News Impact',78],['Overall Sentiment',82]].map(([name, value]) => <div className="factor-row" key={name}><span>{name}</span><i><b style={{ width: value + '%' }} /></i><strong>{value}%</strong></div>)}
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Demo Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Sample event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
 + marketFeed.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'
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
        <div className="top-chip"><Activity size={15} /> Demo Feed</div>
        <div className="top-chip broker-chip"><Wallet size={15} /> MT5 Offline <AlertTriangle size={14} className="red" /></div>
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
          {activeNav === 'Dashboard' ? (
          <>
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> DEMO MODE</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Demo workspace</div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>$2,648.72</strong><small>Sample quote · not live</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong>Session sample</strong></div></div>
            <div className="stat-card clock-card"><small>LOCAL WORKSPACE</small><strong>DEMO DATA</strong><span>Live feed not connected</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool" onClick={() => setActiveNav("Live Chart")}><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Open full chart" title="Open full chart" onClick={() => setActiveNav("Live Chart")}><LineChart size={16} /></button>
              </div>
              <div className="chart-caption"><strong>XAUUSD · {timeframe} · DEMO FEED</strong><span>O 2,646.10&nbsp;&nbsp; H 2,649.35&nbsp;&nbsp; L 2,644.82&nbsp;&nbsp; C 2,648.72&nbsp; <b className="green">+2.62 (+0.10%)</b></span></div>
              <GoldChart timeframe={timeframe} />
              <div className="rsi-block">
                <div className="rsi-label"><b>RSI (14)</b> <span>62.35</span></div>
                <svg viewBox="0 0 700 70" preserveAspectRatio="none" aria-label="Illustrative RSI line">
                  <path d="M0 43 C20 40 20 18 45 28 S75 52 98 35 S130 24 148 39 S170 55 190 42 S215 15 235 29 S260 50 282 35 S310 25 330 42 S360 57 380 44 S410 12 432 25 S460 46 480 34 S510 23 530 41 S560 57 580 39 S610 21 630 31 S670 15 700 20" fill="none" stroke="#b47bff" strokeWidth="2.5" />
                </svg>
                <div className="rsi-scale"><span>75</span><span>50</span><span>25</span></div>
              </div>
            </div>
            <SignalCard />
            <BotsPanel />
          </section>

          <section className="lower-grid">
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Brain size={17} className="gold-text" /> Market Analysis (AI)</div><span className="muted">Preview</span></div>
              <div className="data-row"><span>Market Structure</span><b className="green">Bullish (HH, HL)</b></div>
              <div className="data-row"><span>Key Support</span><b>2,640.00</b></div>
              <div className="data-row"><span>Key Resistance</span><b>2,655.50</b></div>
              <div className="data-row"><span>Volatility (ATR)</span><b>8.42 <small>(Medium)</small></b></div>
              <div className="data-row"><span>Overall Bias</span><b className="green"><TrendingUp size={14} /> BULLISH</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Layers3 size={17} className="gold-text" /> Multi-Timeframe Outlook</div></div>
              {['H4','H1','M15','M5','M1'].map((tf, i) => <div className="tf-row" key={tf}><b>{tf}</b><span className={i === 4 ? 'wait' : 'green'}>{i === 4 ? 'Ⅱ WAIT' : '↗ BULLISH'}</span></div>)}
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Activity size={17} className="gold-text" /> Today's Performance</div><span className="muted">Sample</span></div>
              <div className="data-row"><span>Total Signals</span><b>8</b></div>
              <div className="data-row"><span>Win Trades</span><b className="green">6</b></div>
              <div className="data-row"><span>Loss Trades</span><b className="red">2</b></div>
              <div className="data-row"><span>Win Rate</span><b>75.0%</b></div>
              <div className="data-row"><span>Net P/L</span><b className="green">+$182.40</b></div>
            </div>
            <div className="panel lower-panel">
              <div className="panel-heading"><div className="heading-label"><Target size={17} className="gold-text" /> AI Sentiment & Factors</div></div>
              {[['Technical Analysis',85],['Market Structure',86],['Liquidity',82],['News Impact',78],['Overall Sentiment',82]].map(([name, value]) => <div className="factor-row" key={name}><span>{name}</span><i><b style={{ width: value + '%' }} /></i><strong>{value}%</strong></div>)}
            </div>
          </section>
          </>
          ) : activeNav === 'AI Signals' ? <AISignalsPage /> : <AdditionalPages page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Demo Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Sample event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button onClick={() => setActiveNav("News & Calendar")}><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
