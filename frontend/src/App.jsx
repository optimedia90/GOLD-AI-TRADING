import { useEffect, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, Bell, Bot, Brain, CalendarDays, CandlestickChart,
  Check, ChevronDown, Clock3, Crosshair, Gauge, Globe2, Home, Layers3,
  LineChart, Menu, MessageSquare, Settings, ShieldCheck, SlidersHorizontal,
  Sparkles, Target, TrendingUp, UserRound, Wallet, Zap, Newspaper
} from 'lucide-react'
import { createChart, CandlestickSeries, HistogramSeries, LineSeries } from 'lightweight-charts'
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

const candles = [
  { time: '2025-01-17', open: 2631, high: 2638, low: 2628, close: 2636 },
  { time: '2025-01-18', open: 2636, high: 2640, low: 2630, close: 2633 },
  { time: '2025-01-19', open: 2633, high: 2648, low: 2632, close: 2645 },
  { time: '2025-01-20', open: 2645, high: 2658, low: 2641, close: 2654 },
  { time: '2025-01-21', open: 2654, high: 2657, low: 2638, close: 2642 },
  { time: '2025-01-22', open: 2642, high: 2651, low: 2639, close: 2648 },
  { time: '2025-01-23', open: 2648, high: 2660, low: 2644, close: 2656 },
  { time: '2025-01-24', open: 2656, high: 2663, low: 2647, close: 2650 },
  { time: '2025-01-25', open: 2650, high: 2654, low: 2637, close: 2640 },
  { time: '2025-01-26', open: 2640, high: 2648, low: 2632, close: 2636 },
  { time: '2025-01-27', open: 2636, high: 2647, low: 2634, close: 2644 },
  { time: '2025-01-28', open: 2644, high: 2652, low: 2640, close: 2649 },
]

function GoldChart({ timeframe }) {
  const chartRef = useRef(null)

  useEffect(() => {
    if (!chartRef.current) return
    const chart = createChart(chartRef.current, {
      width: chartRef.current.clientWidth,
      height: 340,
      layout: { background: { color: '#07111d' }, textColor: '#9aa9bb', fontFamily: 'Inter, Segoe UI, sans-serif' },
      grid: { vertLines: { color: 'rgba(111,139,166,.10)' }, horzLines: { color: 'rgba(111,139,166,.10)' } },
      rightPriceScale: { borderColor: 'rgba(129,155,180,.18)' },
      timeScale: { borderColor: 'rgba(129,155,180,.18)', timeVisible: false },
      crosshair: { vertLine: { color: '#d5ad50', labelBackgroundColor: '#8a6724' }, horzLine: { color: '#d5ad50', labelBackgroundColor: '#8a6724' } },
      handleScroll: true,
      handleScale: true,
    })
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#19c889', downColor: '#f05e68', borderUpColor: '#19c889',
      borderDownColor: '#f05e68', wickUpColor: '#19c889', wickDownColor: '#f05e68',
    })
    candleSeries.setData(candles)
    const volume = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' }, priceScaleId: '',
      color: 'rgba(25,200,137,.45)',
    })
    volume.setData(candles.map((c, i) => ({
      time: c.time, value: 40 + ((i * 23) % 70),
      color: c.close >= c.open ? 'rgba(25,200,137,.38)' : 'rgba(240,94,104,.38)',
    })))
    const fast = chart.addSeries(LineSeries, { color: '#26a7ff', lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
    fast.setData(candles.map((c, i) => ({ time: c.time, value: c.close - 2 + Math.sin(i) * 2 })))
    const slow = chart.addSeries(LineSeries, { color: '#e6b84f', lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
    slow.setData(candles.map((c, i) => ({ time: c.time, value: c.close - 5 + Math.cos(i / 2) * 1.5 })))
    chart.timeScale().fitContent()
    const resize = () => chart.applyOptions({ width: chartRef.current?.clientWidth || 700 })
    const observer = new ResizeObserver(resize)
    observer.observe(chartRef.current)
    return () => { observer.disconnect(); chart.remove() }
  }, [timeframe])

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
            <span className="bot-state"><i /> Active</span>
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


const pageInfo={
'AI Signals':['SIGNAL CENTER','AI-generated setups, entry zones and risk levels.'],
'Live Chart':['CHART TERMINAL','Technical chart workspace with timeframes and indicators.'],
'AI Analysis':['INTELLIGENCE ENGINE','Multi-factor market intelligence and technical breakdown.'],
'AI Bots Control':['AGENT MANAGEMENT','Monitor specialist agents and manage their operating modes.'],
'Signal History':['TRADE JOURNAL','Review previously generated signals and their outcomes.'],
'Performance':['PERFORMANCE ANALYTICS','Measure signal quality, win rate and simulated returns.'],
'News & Calendar':['MACRO INTELLIGENCE','Economic events and market-moving headlines workspace.'],
'Risk Management':['CAPITAL PROTECTION','Configure account risk limits and position sizing rules.'],
'AI Assistant':['AI COPILOT','Ask questions about market structure and your signal workflow.'],
'Settings':['PLATFORM CONFIGURATION','Manage platform preferences and connection configuration.']
}
const sampleSignals=[['XAUUSD','BUY','2,646.50','2,640.20','2,655.50','82%','Valid'],['XAUUSD','SELL','2,658.20','2,664.00','2,648.00','78%','Expired'],['XAGUSD','BUY','31.420','31.100','32.050','74%','Valid'],['USOIL','WAIT','72.850','—','—','61%','Waiting']]
const sampleHistory=[['#SIG-1048','XAUUSD','BUY','2,646.50','2,655.50','TP HIT','+$90.00'],['#SIG-1047','XAUUSD','SELL','2,658.20','2,664.00','SL HIT','-$58.00'],['#SIG-1046','XAGUSD','BUY','31.420','32.050','TP HIT','+$63.00']]
function PageTitle({page}){return <div className="workspace-page-heading"><div><span className="eyebrow">{pageInfo[page][0]} <i className="live-dot"/> DEMO MODE</span><h2>{page}</h2><p>{pageInfo[page][1]}</p></div><span className="page-demo-tag"><ShieldCheck size={14}/> SIMULATION</span></div>}
function Metric({label,value,detail}){return <div className="workspace-metric panel"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>}
function Table({headers,rows}){return <div className="table-scroll"><table className="workspace-table"><thead><tr>{headers.map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}>{r.map((x,j)=><td key={j}>{['BUY','SELL','WAIT'].includes(x)?<span className={'table-pill '+x.toLowerCase()}>{x}</span>:x}</td>)}</tr>)}</tbody></table></div>}
function LocalToggle({name,desc,initial=true}){const [on,setOn]=useState(initial);return <div className="setting-row"><div><strong>{name}</strong><small>{desc}</small></div><button className={'switch '+(on?'on':'')} onClick={()=>setOn(!on)}><i/></button></div>}
function WorkspacePage({page,timeframe,setTimeframe}){
 const [filter,setFilter]=useState('All'),[risk,setRisk]=useState('1'),[balance,setBalance]=useState('293'),[botStates,setBotStates]=useState(botRows.map(()=>true)),[chat,setChat]=useState(''),[messages,setMessages]=useState([{role:'assistant',text:'Welcome to Gold AI Assistant. Connect the AI service to enable live, market-aware answers.'}]),[saved,setSaved]=useState(false)
 const send=()=>{if(!chat.trim())return;setMessages(old=>[...old,{role:'user',text:chat},{role:'assistant',text:'Message received. The AI inference service is not connected yet.'}]);setChat('')}
 const metrics=(items)=><div className="workspace-metrics">{items.map((m,i)=><Metric key={i} label={m[0]} value={m[1]} detail={m[2]}/>)}</div>
 const panel=(name,body)=><section className="panel page-panel"><div className="panel-heading"><b>{name}</b></div>{body}</section>
 if(page==='AI Signals')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Signals Today','08','Sample session'],['Buy Setups','05','Illustrative signals'],['Sell Setups','02','Illustrative signals'],['Avg Confidence','78.7%','Demo calculation']])}<section className="panel page-panel"><div className="panel-heading"><b>Generated Signals</b><select className="dark-select" value={filter} onChange={e=>setFilter(e.target.value)}><option>All</option><option>BUY</option><option>SELL</option><option>WAIT</option></select></div><Table headers={['Instrument','Side','Entry','Stop Loss','Target','Confidence','Status']} rows={sampleSignals.filter(r=>filter==='All'||r[1]===filter)}/></section><p className="signal-disclaimer"><AlertTriangle size={15}/> Sample signals only. No live signal engine or broker execution is connected.</p></div>
 if(page==='Live Chart')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Instrument','XAUUSD','Gold / US Dollar'],['Feed','DEMO','Sample OHLC candles'],['Timeframe',timeframe,'Selected interval'],['Indicators','3','Volume · EMA · RSI']])}<section className="panel page-panel live-chart-page"><div className="chart-toolbar"><div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t=><button key={t} className={timeframe===t?'selected':''} onClick={()=>setTimeframe(t)}>{t}</button>)}</div><span className="muted">XAUUSD · {timeframe} · SAMPLE DATA</span></div><GoldChart timeframe={timeframe}/><p className="muted-paragraph">Chart uses illustrative candles. Live MT5 market data is not connected.</p></section><div className="page-two-col">{panel('Indicator Settings',<><LocalToggle name="EMA 9 / EMA 21" desc="Moving average overlays"/><LocalToggle name="Volume" desc="Volume histogram"/><LocalToggle name="RSI (14)" desc="Momentum oscillator"/></>)}{panel('Chart Feed',<p className="muted-paragraph">Connect the market-data service to display live prices and candles.</p>)}</div></div>
 if(page==='AI Analysis')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Market Bias','BULLISH','Illustrative'],['Trend Strength','82 / 100','Demo score'],['Volatility ATR','8.42','Sample value'],['Structure','HH · HL','Higher highs / lows']])}<div className="page-two-col">{panel('Technical Breakdown',[['Trend','Bullish'],['Structure','Higher High / Higher Low'],['Support','2,640.00'],['Resistance','2,655.50'],['RSI (14)','62.35'],['Volatility','Medium']].map(x=><div className="data-row" key={x[0]}><span>{x[0]}</span><b>{x[1]}</b></div>))}{panel('AI Factor Scores',[['Technical',85],['Structure',86],['Liquidity',82],['News context',78],['Multi-timeframe',87]].map(x=><div className="factor-row large-factor" key={x[0]}><span>{x[0]}</span><i><b style={{width:x[1]+'%'}}/></i><strong>{x[1]}%</strong></div>))}</div>{panel('Analysis Summary',<p className="muted-paragraph">Example dataset indicates a bullish structure. Verify all observations against connected live data before making decisions.</p>)}</div>
 if(page==='AI Bots Control')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Total Agents','12','Configured bots'],['Enabled',String(botStates.filter(Boolean).length),'Local UI state'],['Controller','Standby','Service not connected'],['Execution','Signal Only','No order placement']])}<section className="panel page-panel"><div className="panel-heading"><b>Specialist Agents</b><span className="muted">UI switches only</span></div><div className="agent-grid">{botRows.map(([name,score],i)=><div className="agent-card" key={name}><div className="agent-card-top"><span className="bot-number">{i+1}</span><span>{score}%</span></div><strong>{name}</strong><div className="agent-progress"><i style={{width:score+'%'}}/></div><div className="agent-card-bottom"><span>{botStates[i]?'Enabled':'Disabled'}</span><button className={'switch '+(botStates[i]?'on':'')} onClick={()=>setBotStates(old=>old.map((v,j)=>i===j?!v:v))}><i/></button></div></div>)}</div></section><p className="signal-disclaimer"><AlertTriangle size={15}/> Bot toggles are frontend-only until agent services are connected.</p></div>
 if(page==='Signal History')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Records','03','Sample history'],['Targets Hit','02','Illustrative'],['Stops Hit','01','Illustrative'],['Net P/L','+$95.00','Not real account P/L']])}<section className="panel page-panel"><div className="panel-heading"><b>Signal Journal</b><select className="dark-select" value={filter} onChange={e=>setFilter(e.target.value)}><option>All</option><option>BUY</option><option>SELL</option></select></div><Table headers={['Signal ID','Instrument','Side','Entry','Exit','Outcome','P/L']} rows={sampleHistory.filter(r=>filter==='All'||r[2]===filter)}/></section><p className="signal-disclaimer">Sample journal only. Real records require signal logging integration.</p></div>
 if(page==='Performance')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Total Signals','08','Sample period'],['Win Rate','75.0%','6 wins / 2 losses'],['Profit Factor','2.14','Illustrative'],['Net P/L','+$182.40','Simulated only']])}<div className="page-two-col">{panel('Equity Curve · Demo',<div className="equity-chart"><svg viewBox="0 0 600 190" preserveAspectRatio="none"><path d="M0 150 L70 135 L130 145 L190 105 L250 118 L310 78 L370 92 L430 55 L490 70 L550 28 L600 35 L600 190 L0 190Z" fill="rgba(32,207,140,.12)"/><path d="M0 150 L70 135 L130 145 L190 105 L250 118 L310 78 L370 92 L430 55 L490 70 L550 28 L600 35" fill="none" stroke="#2cdb98" strokeWidth="3"/></svg></div>)}{panel('Trade Statistics',[['Winning trades','6 / 8'],['Losing trades','2 / 8'],['Average win','+$64.00'],['Average loss','-$51.00'],['Largest win','+$90.00']].map(x=><div className="data-row" key={x[0]}><span>{x[0]}</span><b>{x[1]}</b></div>))}</div><p className="signal-disclaimer">Mock values only; not connected to Vantage account or verified trade history.</p></div>
 if(page==='News & Calendar')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Events Today','04','Sample calendar'],['High Impact','02','Illustrative'],['Medium Impact','02','Illustrative'],['News Feed','Offline','Provider not connected']])}{panel('Economic Calendar · Sample',<Table headers={['Time','Currency','Event','Impact','Forecast']} rows={ [['09:30','USD','ADP Employment Change','High','+0.1%'],['11:00','USD','Existing Home Sales','Medium','—'],['14:00','USD','FOMC Meeting Minutes','High','—'],['16:30','USD','Crude Oil Inventories','Medium','—']]}/>)}{panel('Market News Feed',<div className="empty-state"><Newspaper size={28}/><strong>News provider not connected</strong><p>Connect a trusted news API for current headlines and source links.</p></div>)}</div>
 if(page==='Risk Management')return <div className="workspace-page"><PageTitle page={page}/>{metrics([['Balance','
  const [activeNav, setActiveNav] = useState('Dashboard')
  const [timeframe, setTimeframe] = useState('H1')
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle menu"><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> AI POWERED TRADING SYSTEM</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> System Online</div>
        <div className="top-chip"><Activity size={15} /> Live Market <b className="tiny-live" /></div>
        <div className="top-chip broker-chip"><Wallet size={15} /> MT5 (Vantage) <Check size={15} className="green" /></div>
        <button className="icon-button notification-button" aria-label="Notifications" onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} /><i /></button>
        <button className="icon-button" aria-label="User profile"><UserRound size={18} /></button>
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong><p>No live alerts connected yet.</p><small>Notification service will be added in a later phase.</small></div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.1</small>
          </div>
        </aside>

        <main className="main-content">
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> DEMO MODE</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Market workspace <ChevronDown size={14} /></div>
          </div>

          {activeNav === 'Dashboard' ? (
            <>
                        <section className="market-strip">
                          <div className="market-price-card">
                            <div className="gold-stack">▰<br/>▰</div>
                            <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
                            <div className="price-value"><strong>$2,648.72</strong><small>+12.86 (+0.49%)</small></div>
                          </div>
                          <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
                          <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
                          <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong><i className="live-dot" /> London Session</strong></div></div>
                          <div className="stat-card clock-card"><small>LOCAL WORKSPACE</small><strong>DEMO DATA</strong><span>Live feed not connected</span></div>
                        </section>
              
                        <section className="primary-grid">
                          <div className="panel chart-panel">
                            <div className="chart-toolbar">
                              <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                              <button className="chart-tool"><SlidersHorizontal size={15} /> Indicators</button>
                              <button className="square-tool" aria-label="Chart tools"><LineChart size={16} /></button>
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
          ) : <WorkspacePage page={activeNav} timeframe={timeframe} setTimeframe={setTimeframe} />}
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Demo event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
+(Number(balance)||0).toFixed(2),'Editable example'],['Risk Per Trade',risk+'%','Selected risk'],['Risk Amount','
  const [activeNav, setActiveNav] = useState('Dashboard')
  const [timeframe, setTimeframe] = useState('H1')
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle menu"><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> AI POWERED TRADING SYSTEM</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> System Online</div>
        <div className="top-chip"><Activity size={15} /> Live Market <b className="tiny-live" /></div>
        <div className="top-chip broker-chip"><Wallet size={15} /> MT5 (Vantage) <Check size={15} className="green" /></div>
        <button className="icon-button notification-button" aria-label="Notifications" onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} /><i /></button>
        <button className="icon-button" aria-label="User profile"><UserRound size={18} /></button>
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong><p>No live alerts connected yet.</p><small>Notification service will be added in a later phase.</small></div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.1</small>
          </div>
        </aside>

        <main className="main-content">
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> DEMO MODE</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Market workspace <ChevronDown size={14} /></div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>$2,648.72</strong><small>+12.86 (+0.49%)</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong><i className="live-dot" /> London Session</strong></div></div>
            <div className="stat-card clock-card"><small>LOCAL WORKSPACE</small><strong>DEMO DATA</strong><span>Live feed not connected</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool"><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Chart tools"><LineChart size={16} /></button>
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
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Demo event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
+((Number(balance)||0)*(Number(risk)||0)/100).toFixed(2),'Estimated risk budget'],['Execution','Disabled','Signal-only mode']])}<div className="page-two-col">{panel('Risk Parameters',<><label className="field-label">Account balance (USD)<input type="number" min="0" value={balance} onChange={e=>setBalance(e.target.value)}/></label><label className="field-label">Risk per trade<select value={risk} onChange={e=>setRisk(e.target.value)}><option value="0.5">0.5%</option><option value="1">1%</option><option value="1.5">1.5%</option><option value="2">2%</option></select></label><div className="risk-result"><span>Maximum planned loss</span><strong>{'
  const [activeNav, setActiveNav] = useState('Dashboard')
  const [timeframe, setTimeframe] = useState('H1')
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle menu"><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> AI POWERED TRADING SYSTEM</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> System Online</div>
        <div className="top-chip"><Activity size={15} /> Live Market <b className="tiny-live" /></div>
        <div className="top-chip broker-chip"><Wallet size={15} /> MT5 (Vantage) <Check size={15} className="green" /></div>
        <button className="icon-button notification-button" aria-label="Notifications" onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} /><i /></button>
        <button className="icon-button" aria-label="User profile"><UserRound size={18} /></button>
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong><p>No live alerts connected yet.</p><small>Notification service will be added in a later phase.</small></div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.1</small>
          </div>
        </aside>

        <main className="main-content">
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> DEMO MODE</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Market workspace <ChevronDown size={14} /></div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>$2,648.72</strong><small>+12.86 (+0.49%)</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong><i className="live-dot" /> London Session</strong></div></div>
            <div className="stat-card clock-card"><small>LOCAL WORKSPACE</small><strong>DEMO DATA</strong><span>Live feed not connected</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool"><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Chart tools"><LineChart size={16} /></button>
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
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Demo event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
+((Number(balance)||0)*(Number(risk)||0)/100).toFixed(2)}</strong></div><p className="muted-paragraph">Estimate only, not a lot-size calculation. Sizing also requires contract specs, tick value, stop distance and account currency.</p></>)}{panel('Safety Controls',<><LocalToggle name="Daily loss limit" desc="Monitor configured daily loss"/><LocalToggle name="Maximum open risk" desc="Monitor combined planned risk"/><LocalToggle name="News event filter" desc="Flag high-impact event windows"/><LocalToggle name="Signal-only mode" desc="Keep broker execution disabled"/></>)}</div></div>
 if(page==='AI Assistant')return <div className="workspace-page"><PageTitle page={page}/><section className="panel assistant-shell"><div className="assistant-top"><div className="assistant-avatar"><Bot size={23}/></div><div><strong>Gold AI Assistant</strong><small><i className="live-dot"/> UI ready · AI service not connected</small></div></div><div className="chat-messages">{messages.map((m,i)=><div className={'chat-message '+m.role} key={i}><span>{m.role==='assistant'?'GOLD AI':'YOU'}</span><p>{m.text}</p></div>)}</div><div className="chat-composer"><input value={chat} onChange={e=>setChat(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="Ask about indicators, market structure or risk..."/><button onClick={send}><MessageSquare size={16}/> Send</button></div><p className="muted-paragraph">Live analysis is not connected. Do not treat responses as financial advice.</p></section></div>
 if(page==='Settings')return <div className="workspace-page"><PageTitle page={page}/><div className="page-two-col">{panel('General Preferences',<><label className="field-label">Default instrument<select defaultValue="XAUUSD"><option>XAUUSD</option><option>XAGUSD</option><option>USOIL</option></select></label><label className="field-label">Default timeframe<select defaultValue="M15"><option>M1</option><option>M5</option><option>M15</option><option>H1</option><option>H4</option></select></label><label className="field-label">Display currency<select defaultValue="USD"><option>USD</option><option>USDT</option></select></label><button className="gold-action" onClick={()=>setSaved(true)}><Check size={15}/> Save preferences</button>{saved&&<span className="save-confirm">Saved for this page session.</span>}</>)}{panel('System Connections',<><div className="connection-row"><span>Frontend</span><b className="green">Running</b></div><div className="connection-row"><span>MT5 market data</span><b className="red">Not connected</b></div><div className="connection-row"><span>AI inference</span><b className="red">Not connected</b></div><div className="connection-row"><span>News provider</span><b className="red">Not connected</b></div><div className="connection-row"><span>Broker execution</span><b>Disabled</b></div></>)}</div>{panel('Notifications & Interface',<><LocalToggle name="Signal notifications" desc="Show alerts for generated signals"/><LocalToggle name="Sound alerts" desc="Sound for priority notifications" initial={false}/><LocalToggle name="Compact cards" desc="Use denser dashboard spacing" initial={false}/></>)}</div>
 return <div className="workspace-page"><PageTitle page={page}/></div>
}

function App() {
  const [activeNav, setActiveNav] = useState('Dashboard')
  const [timeframe, setTimeframe] = useState('H1')
  const [mobileMenu, setMobileMenu] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="mobile-menu" onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle menu"><Menu size={20} /></button>
        <div className="brand">
          <div className="brand-mark">♞</div>
          <div><div className="brand-name">GOLD <em>AI</em></div><div className="brand-subtitle">TRADING PLATFORM</div></div>
        </div>
        <div className="system-tag"><CpuIcon /> AI POWERED TRADING SYSTEM</div>
        <div className="topbar-spacer" />
        <div className="system-online"><i /> System Online</div>
        <div className="top-chip"><Activity size={15} /> Live Market <b className="tiny-live" /></div>
        <div className="top-chip broker-chip"><Wallet size={15} /> MT5 (Vantage) <Check size={15} className="green" /></div>
        <button className="icon-button notification-button" aria-label="Notifications" onClick={() => setShowNotifications(!showNotifications)}><Bell size={18} /><i /></button>
        <button className="icon-button" aria-label="User profile"><UserRound size={18} /></button>
        {showNotifications && <div className="notification-popover"><strong>Notifications</strong><p>No live alerts connected yet.</p><small>Notification service will be added in a later phase.</small></div>}
      </header>

      <div className="workspace">
        <aside className={'sidebar ' + (mobileMenu ? 'sidebar-open' : '')}>
          <nav>
            {navItems.map(({ label, icon: Icon }) => (
              <button key={label} className={'nav-item ' + (activeNav === label ? 'active' : '')} onClick={() => { setActiveNav(label); setMobileMenu(false) }}>
                <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <div className="gold-bars">▰ ▰ ▰</div>
            <span>GOLD AI <b>INTELLIGENCE</b></span>
            <small>Signal platform preview v0.1</small>
          </div>
        </aside>

        <main className="main-content">
          <div className="page-title-row">
            <div><div className="eyebrow">MARKET OVERVIEW <span className="live-dot" /> DEMO MODE</div><h1>{activeNav === 'Dashboard' ? 'Trading Dashboard' : activeNav}</h1></div>
            <div className="date-chip"><CalendarDays size={15} /> Market workspace <ChevronDown size={14} /></div>
          </div>

          <section className="market-strip">
            <div className="market-price-card">
              <div className="gold-stack">▰<br/>▰</div>
              <div><strong>XAUUSD <span>(Gold)</span></strong><small>Spot Gold vs US Dollar</small></div>
              <div className="price-value"><strong>$2,648.72</strong><small>+12.86 (+0.49%)</small></div>
            </div>
            <div className="stat-card trend-card"><TrendingUp size={28} /><div><small>Trend</small><strong className="green">BULLISH</strong></div></div>
            <div className="stat-card sentiment-card"><Gauge size={29} /><div><small>AI Sentiment</small><strong>82% <span className="green">Bullish</span></strong></div></div>
            <div className="stat-card session-card"><Globe2 size={26} /><div><small>Market Session</small><strong><i className="live-dot" /> London Session</strong></div></div>
            <div className="stat-card clock-card"><small>LOCAL WORKSPACE</small><strong>DEMO DATA</strong><span>Live feed not connected</span></div>
          </section>

          <section className="primary-grid">
            <div className="panel chart-panel">
              <div className="chart-toolbar">
                <div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t => <button key={t} className={timeframe === t ? 'selected' : ''} onClick={() => setTimeframe(t)}>{t}</button>)}</div>
                <button className="chart-tool"><SlidersHorizontal size={15} /> Indicators</button>
                <button className="square-tool" aria-label="Chart tools"><LineChart size={16} /></button>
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
        </main>
      </div>
      <footer className="news-ticker">
        <div className="ticker-label"><Activity size={16} /> Market Watch</div>
        <span className="impact high">HIGH</span><span>USD · FOMC member speech <b>Demo event</b></span>
        <span className="impact medium">MEDIUM</span><span>USD · Existing home sales <b>Demo event</b></span>
        <span className="impact low">LOW</span><span>USD · Bond auction <b>Demo event</b></span>
        <button><CalendarDays size={15} /> Economic Calendar</button>
      </footer>
    </div>
  )
}

function CpuIcon() {
  return <span className="cpu-mark"><Zap size={17} /></span>
}

export default App
