import { useMemo, useState } from 'react'
import {
 Activity, AlertTriangle, ArrowUpRight, BarChart3, BellRing,
 Bot, Brain, CalendarDays, CheckCircle2, Clock3, Download,
 Gauge, LineChart, Newspaper, Pause, Play, RefreshCw, Search, Settings2,
 ShieldAlert, ShieldCheck, SlidersHorizontal, Sparkles, Target,
 TrendingUp, Zap
} from 'lucide-react'

const agents = [
 ['Trend Analysis Bot','Trend structure and directional bias',88,'Technical'],
 ['Price Action Bot','Candles, patterns and rejection zones',84,'Technical'],
 ['SMC Analysis Bot','Order blocks, BOS and CHoCH',81,'Structure'],
 ['Liquidity Bot','Liquidity pools and stop runs',83,'Structure'],
 ['Support & Resistance Bot','Key levels and supply-demand zones',85,'Levels'],
 ['Indicator Bot','RSI, MACD, EMA and ATR signals',86,'Technical'],
 ['Multi-Timeframe Bot','Higher/lower timeframe alignment',87,'Validation'],
 ['News Intelligence Bot','Macro headlines and event risk',80,'News'],
 ['Volatility Bot','ATR regime and volatility spikes',82,'Risk'],
 ['Entry & Exit Bot','Entry trigger and target planning',90,'Execution'],
 ['Risk Management Bot','Position sizing and exposure checks',94,'Risk'],
 ['Signal Validation Bot','Confluence and duplicate-signal checks',92,'Validation'],
]
const journal = [
 {id:'SIG-1048',time:'11:22',date:'Today',asset:'XAUUSD',tf:'M15',side:'BUY',entry:2646.5,sl:2640.2,tp:2655.5,outcome:'TP HIT',pnl:90,confidence:92},
 {id:'SIG-1047',time:'10:37',date:'Today',asset:'XAUUSD',tf:'H1',side:'SELL',entry:2658.2,sl:2664,tp:2648,outcome:'SL HIT',pnl:-58,confidence:84},
 {id:'SIG-1046',time:'09:50',date:'Today',asset:'XAGUSD',tf:'M15',side:'BUY',entry:31.42,sl:31.1,tp:32.05,outcome:'TP HIT',pnl:62.4,confidence:78},
 {id:'SIG-1045',time:'09:12',date:'Today',asset:'XAUUSD',tf:'M5',side:'BUY',entry:2639.1,sl:2635,tp:2648,outcome:'OPEN',pnl:0,confidence:90},
 {id:'SIG-1044',time:'08:40',date:'Today',asset:'XAUUSD',tf:'H4',side:'SELL',entry:2651.6,sl:2656.2,tp:2642,outcome:'TP HIT',pnl:85,confidence:88},
 {id:'SIG-1043',time:'Yesterday',date:'Yesterday',asset:'USOIL',tf:'M15',side:'SELL',entry:72.85,sl:73.3,tp:71.9,outcome:'EXPIRED',pnl:0,confidence:71},
]
const events = [
 {time:'09:30',currency:'USD',event:'ADP Employment Change',impact:'High',actual:'—',forecast:'+0.1%',previous:'+0.2%'},
 {time:'11:00',currency:'USD',event:'Existing Home Sales',impact:'Medium',actual:'—',forecast:'4.10M',previous:'4.06M'},
 {time:'14:00',currency:'USD',event:'FOMC Meeting Minutes',impact:'High',actual:'—',forecast:'—',previous:'—'},
 {time:'16:30',currency:'USD',event:'Crude Oil Inventories',impact:'Medium',actual:'—',forecast:'-1.2M',previous:'+0.8M'},
]
function PageHeading({eyebrow,title,description,tag='DEMO MODE'}) {
 return <div className="workspace-page-heading"><div><span className="eyebrow">{eyebrow}<i className="live-dot"/> {tag}</span><h2>{title}</h2><p>{description}</p></div><span className="page-demo-tag"><ShieldCheck size={14}/>{tag==='DEMO MODE'?'SIMULATION':tag}</span></div>
}
function Metric({label,value,detail,accent=''}) {
 return <div className="workspace-metric panel"><span>{label}</span><strong className={accent}>{value}</strong><small>{detail}</small></div>
}
function Metrics({items}) { return <div className="workspace-metrics">{items.map((m,i)=><Metric key={i} label={m[0]} value={m[1]} detail={m[2]} accent={m[3]||''}/>)}</div> }
function Panel({title,icon:Icon=Activity,action,children,className=''}) {
 return <section className={'panel page-panel '+className}><div className="panel-heading"><b>{Icon&&<Icon size={15} className="gold-text"/>}{title}</b>{action}</div>{children}</section>
}
function Disclaimer({children}) { return <div className="signal-disclaimer"><AlertTriangle size={15}/>{children}</div> }
function ExportButton({rows,filename='gold-ai-export.csv'}) {
 const exportRows=()=>{const csv=rows.map(r=>r.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\n');const blob=new Blob([csv],{type:'text/csv;charset=utf-8;'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=filename;a.click();URL.revokeObjectURL(url)}
 return <button className="signal-export" onClick={exportRows}><Download size={14}/> Export CSV</button>
}
function DataTable({headers,rows}) {
 return <div className="table-scroll"><table className="workspace-table"><thead><tr>{headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}>{r.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table></div>
}
function Progress({label,value,color='green'}) {
 return <div className="factor-row"><span>{label}</span><i><b style={{width:value+'%',background:color==='gold'?'linear-gradient(90deg,#b98b35,#f0d27b)':undefined}}/></i><strong>{value}%</strong></div>
}
function Switch({value,onChange,label}) { return <button type="button" role="switch" aria-checked={value} aria-label={label} className={'switch '+(value?'on':'')} onClick={()=>onChange(!value)}><i/></button> }

function LiveChartPage({timeframe,setTimeframe}) {
 const [asset,setAsset]=useState('XAUUSD')
 const [indicators,setIndicators]=useState({ema:true,volume:true,rsi:true,bb:false})
 const [showSettings,setShowSettings]=useState(false)
 const [feed,setFeed]=useState('DEMO')
 const sample=[{time:'2025-01-17',open:2631,high:2638,low:2628,close:2636},{time:'2025-01-18',open:2636,high:2640,low:2630,close:2633},{time:'2025-01-19',open:2633,high:2648,low:2632,close:2645},{time:'2025-01-20',open:2645,high:2658,low:2641,close:2654},{time:'2025-01-21',open:2654,high:2657,low:2638,close:2642},{time:'2025-01-22',open:2642,high:2651,low:2639,close:2648},{time:'2025-01-23',open:2648,high:2660,low:2644,close:2656},{time:'2025-01-24',open:2656,high:2663,low:2647,close:2650},{time:'2025-01-25',open:2650,high:2654,low:2637,close:2640},{time:'2025-01-26',open:2640,high:2648,low:2632,close:2636},{time:'2025-01-27',open:2636,high:2647,low:2634,close:2644},{time:'2025-01-28',open:2644,high:2652,low:2640,close:2649}]
 const max=Math.max(...sample.map(x=>x.high)),min=Math.min(...sample.map(x=>x.low))
 return <div className="workspace-page live-chart-page">
  <PageHeading eyebrow="MARKET CHART TERMINAL" title="Live Chart" description="Multi-timeframe chart workspace, technical overlays and market feed status"/>
  <Metrics items={[[ 'Instrument',asset,asset==='XAUUSD'?'Gold / US Dollar':asset==='XAGUSD'?'Silver / US Dollar':'Crude Oil'],['Market Feed',feed,'Sample OHLC · not live'],['Timeframe',timeframe,'Selected interval'],['Indicators',Object.values(indicators).filter(Boolean).length,'Enabled overlays']]}/>
  <Panel title="Advanced Chart Workspace" icon={LineChart} action={<button className="signal-filter-reset" onClick={()=>setShowSettings(v=>!v)}><SlidersHorizontal size={14}/> Chart settings</button>}>
   <div className="chart-page-toolbar"><div className="signal-assets"><span>SYMBOL</span>{['XAUUSD','XAGUSD','USOIL'].map(x=><button key={x} className={asset===x?'active':''} onClick={()=>setAsset(x)}>{x}</button>)}</div><div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(t=><button key={t} className={timeframe===t?'selected':''} onClick={()=>setTimeframe(t)}>{t}</button>)}</div><span className="feed-state"><i/> DEMO FEED</span></div>
   <div className="chart-caption"><strong>{asset} · {timeframe} · DEMO FEED</strong><span>Sample OHLC candles · chart data is illustrative</span></div>
   <div className="chart-placeholder"><div className="chart-y-axis"><span>{max.toFixed(2)}</span><span>{((max+min)/2).toFixed(2)}</span><span>{min.toFixed(2)}</span></div><svg viewBox="0 0 900 330" preserveAspectRatio="none" role="img" aria-label="Illustrative candlestick chart"><defs><pattern id="chartGrid" width="90" height="55" patternUnits="userSpaceOnUse"><path d="M 90 0 L 0 0 0 55" fill="none" stroke="rgba(128,153,178,.17)" strokeWidth="1"/></pattern></defs><rect width="900" height="330" fill="url(#chartGrid)"/>{sample.map((c,i)=>{const x=38+i*72;const y=v=>300-(v-min)/(max-min)*260;const up=c.close>=c.open;return <g key={c.time} stroke={up?'#20ce8a':'#f16d76'}><line x1={x+12} x2={x+12} y1={y(c.high)} y2={y(c.low)} strokeWidth="2"/><rect x={x} y={Math.min(y(c.open),y(c.close))} width="24" height={Math.max(4,Math.abs(y(c.open)-y(c.close)))} fill={up?'#20ce8a':'#f16d76'} opacity=".9"/></g>})}{indicators.ema&&<><path d="M35 215 C130 185 180 210 260 170 S410 195 490 140 S650 150 850 95" fill="none" stroke="#3ca9ff" strokeWidth="2.5"/><path d="M35 245 C130 225 180 232 260 205 S410 218 490 185 S650 184 850 145" fill="none" stroke="#e4bb58" strokeWidth="2"/></>}</svg><div className="chart-x-axis"><span>17</span><span>19</span><span>21</span><span>23</span><span>25</span><span>28</span></div></div>
   {indicators.volume&&<div className="volume-bars"><span>VOLUME · SAMPLE</span>{sample.map((c,i)=><i key={c.time} style={{height:(22+(i*19)%48)+'px',background:c.close>=c.open?'#20b982':'#b75c65'}}/>)}</div>}
   {indicators.rsi&&<div className="chart-indicator-row"><span>RSI (14)</span><b>62.35</b><div><i/></div><small>Neutral to bullish · sample</small></div>}
   {showSettings&&<div className="chart-settings-grid">{Object.entries({ema:'EMA 9 / EMA 21',volume:'Volume',rsi:'RSI (14)',bb:'Bollinger Bands'}).map(([key,label])=><div className="setting-row" key={key}><strong>{label}</strong><Switch label={label} value={indicators[key]} onChange={v=>setIndicators(old=>({...old,[key]:v}))}/></div>)}</div>}
  </Panel>
  <div className="page-two-col"><Panel title="Market Watch" icon={Activity}><DataTable headers={['Symbol','Bid (sample)','Ask (sample)','Change']} rows={[[ 'XAUUSD','2,648.72','2,649.02','+0.49%'],['XAGUSD','31.420','31.445','+0.31%'],['USOIL','72.850','72.880','-0.12%']]}/></Panel><Panel title="Chart Feed & Connection" icon={Zap}><div className="connection-row"><span>Chart data source</span><b className="wait">Demo candles</b></div><div className="connection-row"><span>MT5 terminal</span><b className="red">Not connected</b></div><div className="connection-row"><span>Auto refresh</span><b>Unavailable</b></div><button className="gold-action" onClick={()=>setFeed('DEMO')}><RefreshCw size={14}/> Reset demo feed</button></Panel></div>
  <Disclaimer>Chart and quotes are sample-only. Connect the MT5 market-data service before using this as a live terminal.</Disclaimer>
 </div>
}

function AnalysisPage() {
 const [tf,setTf]=useState('M15')
 const [factor,setFactor]=useState('All Factors')
 const scores=[['Trend & Structure',86,'gold'],['Momentum',79],['Liquidity',82],['Volatility',68],['Volume Profile',74],['News Context',55,'gold'],['Multi-timeframe',88]]
 return <div className="workspace-page">
  <PageHeading eyebrow="MARKET INTELLIGENCE ENGINE" title="AI Analysis" description="Explainable technical, structure, liquidity and macro context in one analysis workspace"/>
  <Metrics items={[[ 'Market Bias','BULLISH','Sample composite view','green'],['Trend Strength','82 / 100','Illustrative score'],['Volatility','MODERATE','ATR sample'],['Confluence','5 / 7','Demo factor checks']]}/>
  <section className="panel page-panel"><div className="analysis-toolbar"><div className="timeframes">{['M1','M5','M15','H1','H4','D1'].map(x=><button key={x} className={tf===x?'selected':''} onClick={()=>setTf(x)}>{x}</button>)}</div><select className="dark-select" value={factor} onChange={e=>setFactor(e.target.value)}><option>All Factors</option><option>Technical</option><option>Structure</option><option>Risk</option></select><span className="muted">Analysis timeframe: {tf}</span></div></section>
  <div className="page-two-col"><Panel title="Technical Breakdown" icon={Activity}><div className="data-row"><span>Trend direction</span><b className="green">Bullish</b></div><div className="data-row"><span>Market structure</span><b>Higher High · Higher Low</b></div><div className="data-row"><span>RSI (14)</span><b>62.35 · Bullish momentum</b></div><div className="data-row"><span>MACD</span><b className="green">Positive crossover</b></div><div className="data-row"><span>EMA 9 / 21</span><b className="green">Bullish alignment</b></div><div className="data-row"><span>ATR</span><b>8.42 · Moderate</b></div></Panel><Panel title="AI Factor Scores" icon={Brain}>{scores.filter(x=>factor==='All Factors'||(factor==='Technical'&&['Trend & Structure','Momentum','Volume Profile','Multi-timeframe'].includes(x[0]))||(factor==='Structure'&&['Trend & Structure','Liquidity','Multi-timeframe'].includes(x[0]))||(factor==='Risk'&&['Volatility','News Context'].includes(x[0]))).map(x=><Progress key={x[0]} label={x[0]} value={x[1]} color={x[2]}/>)}</Panel></div>
  <div className="page-two-col"><Panel title="Key Price Zones" icon={Target}><div className="zone-row support"><span>Major Support</span><b>2,640.00</b><small>Sample demand zone</small></div><div className="zone-row support"><span>Intraday Support</span><b>2,644.20</b><small>Illustrative level</small></div><div className="zone-row resistance"><span>Intraday Resistance</span><b>2,655.50</b><small>Illustrative level</small></div><div className="zone-row resistance"><span>Major Resistance</span><b>2,662.00</b><small>Sample supply zone</small></div></Panel><Panel title="Multi-Timeframe Confirmation" icon={BarChart3}><DataTable headers={['Timeframe','Trend','Momentum','Bias']} rows={[['H4','Bullish','Strong','BUY'],['H1','Bullish','Positive','BUY'],['M15','Bullish','Positive','BUY'],['M5','Neutral','Mixed','WAIT'],['M1','Neutral','Weak','WAIT']]}/></Panel></div>
  <Panel title="AI Reasoning & Validation" icon={Sparkles}><div className="reasoning-list"><div><CheckCircle2/><span><b>Trend confluence</b><small>Higher timeframes show a bullish structure in this sample.</small></span></div><div><CheckCircle2/><span><b>Momentum support</b><small>Illustrative RSI and EMA states agree with the directional bias.</small></span></div><div><AlertTriangle/><span><b>Event risk needs review</b><small>Macro calendar and live feed are not connected.</small></span></div></div></Panel>
  <Disclaimer>All analysis values are illustrative UI data. The AI inference and live market-data services are not connected.</Disclaimer>
 </div>
}

function BotsPage() {
 const [enabled,setEnabled]=useState(agents.map(()=>true))
 const [master,setMaster]=useState(false)
 const [category,setCategory]=useState('All')
 const [mode,setMode]=useState('Signal Only')
 const [selected,setSelected]=useState(-1)
 const categories=['All','Technical','Structure','Levels','Validation','News','Risk','Execution']
 const active=enabled.filter(Boolean).length
 return <div className="workspace-page">
  <PageHeading eyebrow="AUTONOMOUS AGENT CONTROL" title="AI Bots Control" description="Manage specialist analysis agents, review health and inspect their responsibilities" tag="LOCAL DEMO CONTROLS"/>
  <Metrics items={[[ 'Configured Agents','12','Specialist modules'],['Enabled',active+'/12','Local UI toggles'],['Master Controller',master?'PAUSED':'STANDBY','Not connected'],['Operating Mode',mode,'No broker orders']]}/>
  <Panel title="Master Controller" icon={Bot}><div className="master-control-wide"><div><strong>Gold AI Orchestrator</strong><p>Coordinates analysis modules and validates signal confluence. This interface does not start background agents.</p></div><div className="master-control-actions"><span className={master?'red':'green'}>{master?'PAUSED':'STANDBY'}</span><button className="gold-action" onClick={()=>setMaster(v=>!v)}>{master?<Play size={14}/>:<Pause size={14}/>} {master?'Resume UI':'Pause UI'}</button></div></div><div className="bot-mode-row"><label>Operating mode<select className="dark-select" value={mode} onChange={e=>setMode(e.target.value)}><option>Signal Only</option><option>Analysis Only</option><option>Backtest</option></select></label><button className="signal-filter-reset" onClick={()=>setEnabled(agents.map(()=>true))}><RefreshCw size={14}/> Enable all (UI)</button><button className="signal-filter-reset" onClick={()=>setEnabled(agents.map(()=>false))}><Pause size={14}/> Disable all (UI)</button></div></Panel>
  <section className="panel page-panel"><div className="panel-heading"><b><Bot size={15} className="gold-text"/> Specialist Agent Registry</b><span className="muted">{active} enabled · UI state only</span></div><div className="bot-category-tabs">{categories.map(c=><button key={c} className={category===c?'active':''} onClick={()=>setCategory(c)}>{c}</button>)}</div><div className="agent-grid">{agents.map(([name,desc,score,group],i)=>({name,desc,score,group,i})).filter(x=>category==='All'||x.group===category).map(x=><article className="agent-card rich-agent" key={x.name}><div className="agent-card-top"><span className="agent-index">{String(x.i+1).padStart(2,'0')}</span><span className={enabled[x.i]?'green':'red'}>{enabled[x.i]?'ENABLED':'DISABLED'}</span></div><strong>{x.name}</strong><p>{x.desc}</p><Progress label="Demo health score" value={x.score}/><div className="agent-card-bottom"><button className="text-action" onClick={()=>setSelected(selected===x.i?-1:x.i)}> {selected===x.i?'Hide details':'Agent details'} </button><Switch label={'Toggle '+x.name} value={enabled[x.i]} onChange={v=>setEnabled(old=>old.map((a,j)=>j===x.i?v:a))}/></div>{selected===x.i&&<div className="agent-detail">Role: {x.group}<br/>Input: Market candles and derived features<br/>Output: Structured analysis contribution</div>}</article>)}</div></section>
  <Panel title="Agent Activity Log" icon={Clock3}><DataTable headers={['Time','Agent','Activity','State']} rows={agents.slice(0,5).map((a,i)=>[['11:2'+i,'10:5'+i,'10:3'+i,'09:4'+i,'09:1'+i][i],a[0],'Last sample evaluation','Demo / idle'])}/></Panel>
  <Disclaimer>Agent switches change frontend state only. No Python worker, autonomous process or MT5 execution is started by these controls.</Disclaimer>
 </div>
}

function HistoryPage() {
 const [asset,setAsset]=useState('All')
 const [side,setSide]=useState('All')
 const [outcome,setOutcome]=useState('All')
 const [q,setQ]=useState('')
 const [selected,setSelected]=useState(null)
 const filtered=useMemo(()=>journal.filter(s=>(asset==='All'||s.asset===asset)&&(side==='All'||s.side===side)&&(outcome==='All'||s.outcome===outcome)&&(!q||Object.values(s).join(' ').toLowerCase().includes(q.toLowerCase()))),[asset,side,outcome,q])
 const rows=filtered.map(s=>[s.id,s.date+' '+s.time,s.asset,s.tf,s.side,s.entry.toLocaleString('en-US'),s.sl.toLocaleString('en-US'),s.tp.toLocaleString('en-US'),s.outcome,(s.pnl>0?'+':'')+'$'+s.pnl.toFixed(2),s.confidence+'%'])
 return <div className="workspace-page">
  <PageHeading eyebrow="SIGNAL AUDIT TRAIL" title="Signal History" description="Search, filter and inspect previously generated signal records"/>
  <Metrics items={[[ 'Total Records',journal.length,'Sample journal'],['Targets Hit','3','Illustrative outcomes'],['Stops Hit','1','Illustrative outcomes'],['Sample Net P/L','+$179.40','Not account P/L','green']]}/>
  <section className="panel page-panel"><div className="history-filters"><label><span>ASSET</span><select className="dark-select" value={asset} onChange={e=>setAsset(e.target.value)}>{['All','XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label><span>DIRECTION</span><select className="dark-select" value={side} onChange={e=>setSide(e.target.value)}>{['All','BUY','SELL'].map(x=><option key={x}>{x}</option>)}</select></label><label><span>OUTCOME</span><select className="dark-select" value={outcome} onChange={e=>setOutcome(e.target.value)}>{['All','TP HIT','SL HIT','OPEN','EXPIRED'].map(x=><option key={x}>{x}</option>)}</select></label><label className="history-search"><span>SEARCH RECORDS</span><div><Search size={14}/><input value={q} onChange={e=>setQ(e.target.value)} placeholder="Signal ID, symbol..."/></div></label><ExportButton rows={[['ID','Date','Asset','TF','Side','Entry','SL','TP','Outcome','P/L','Confidence'],...rows]} filename="gold-ai-signal-history-demo.csv"/></div><div className="history-result-count">Showing {filtered.length} of {journal.length} sample records</div><DataTable headers={['Signal ID','Date / Time','Asset','TF','Side','Entry','SL','TP','Outcome','P/L','Confidence']} rows={rows.map((r,i)=>[<button className="table-link" onClick={()=>setSelected(filtered[i])}>{r[0]}</button>,...r.slice(1)])}/>{filtered.length===0&&<div className="empty-state"><Search/><strong>No matching signals</strong><p>Adjust your filters to see more records.</p></div>}</section>
  {selected&&<Panel title={'Signal details · '+selected.id} icon={Target} action={<button className="text-action" onClick={()=>setSelected(null)}>Close</button>}><div className="detail-grid">{[['Asset',selected.asset],['Direction',selected.side],['Timeframe',selected.tf],['Entry',selected.entry],['Stop Loss',selected.sl],['Take Profit',selected.tp],['Outcome',selected.outcome],['Confidence',selected.confidence+'%']].map(x=><div key={x[0]}><span>{x[0]}</span><b>{x[1]}</b></div>)}</div></Panel>}
  <Disclaimer>History is seeded sample data. Real signal records and outcomes must come from the signal logging service.</Disclaimer>
 </div>
}

function PerformancePage() {
 const [period,setPeriod]=useState('7D')
 const [asset,setAsset]=useState('All Assets')
 const periodRows=journal.filter(s=>period!=='24H'||s.date==='Today')
 const filtered=periodRows.filter(s=>asset==='All Assets'||s.asset===asset)
 const closed=filtered.filter(s=>s.outcome==='TP HIT'||s.outcome==='SL HIT')
 const wins=closed.filter(s=>s.pnl>0)
 const losses=closed.filter(s=>s.pnl<0)
 const net=closed.reduce((sum,s)=>sum+s.pnl,0)
 const grossProfit=wins.reduce((sum,s)=>sum+s.pnl,0)
 const grossLoss=Math.abs(losses.reduce((sum,s)=>sum+s.pnl,0))
 const winRate=closed.length?(wins.length/closed.length)*100:0
 const profitFactor=grossLoss?grossProfit/grossLoss:(grossProfit?null:0)
 const chronological=[...closed].reverse()
 let running=0
 const equity=chronological.map(s=>(running+=s.pnl))
 let peak=0
 const maxDrawdown=equity.reduce((max,value)=>{peak=Math.max(peak,value);return Math.max(max,peak-value)},0)
 const chartValues=[0,...equity]
 const minValue=Math.min(...chartValues),maxValue=Math.max(...chartValues)
 const span=Math.max(1,maxValue-minValue)
 const path=chartValues.map((v,i)=>(i?'L':'M')+(i*600/Math.max(1,chartValues.length-1))+' '+(165-((v-minValue)/span)*130)).join(' ')
 const fmt=value=>(value<0?'-$':'$')+Math.abs(value).toFixed(2)

function NewsPage() {
 const [tab,setTab]=useState('Economic Calendar')
 const [impact,setImpact]=useState('All Impact')
 const [currency,setCurrency]=useState('All')
 const [query,setQuery]=useState('')
 const filtered=events.filter(e=>(impact==='All Impact'||e.impact===impact)&&(currency==='All'||e.currency===currency)&&(!query||e.event.toLowerCase().includes(query.toLowerCase())))
 return <div className="workspace-page">
  <PageHeading eyebrow="MACRO & EVENT INTELLIGENCE" title="News & Calendar" description="Monitor scheduled macro releases and review market context before signal decisions"/>
  <Metrics items={[[ 'Events Listed','04','Sample calendar'],['High Impact','02','Illustrative'],['Medium Impact','02','Illustrative'],['News Provider','OFFLINE','Connect a source']]}/>
  <div className="news-page-tabs">{['Economic Calendar','Market News','Event Risk Settings'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>setTab(x)}>{x}</button>)}</div>
  {tab==='Economic Calendar'&&<Panel title="Economic Event Schedule" icon={CalendarDays}><div className="history-filters"><label><span>IMPACT</span><select className="dark-select" value={impact} onChange={e=>setImpact(e.target.value)}>{['All Impact','High','Medium','Low'].map(x=><option key={x}>{x}</option>)}</select></label><label><span>CURRENCY</span><select className="dark-select" value={currency} onChange={e=>setCurrency(e.target.value)}>{['All','USD','EUR','GBP','JPY'].map(x=><option key={x}>{x}</option>)}</select></label><label className="history-search"><span>SEARCH EVENTS</span><div><Search size={14}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Event name..."/></div></label></div><DataTable headers={['Time','Currency','Event','Impact','Actual','Forecast','Previous']} rows={filtered.map(e=>[e.time,e.currency,e.event,<span className={'impact-tag '+e.impact.toLowerCase()}>{e.impact}</span>,e.actual,e.forecast,e.previous])}/>{filtered.length===0&&<div className="empty-state">No events match these filters.</div>}</Panel>}
  {tab==='Market News'&&<Panel title="Market News Feed" icon={Newspaper}><div className="empty-state"><Newspaper size={28}/><strong>News provider not connected</strong><p>Connect a trusted news API to show verified headlines, source links and publication times.</p></div></Panel>}
  {tab==='Event Risk Settings'&&<Panel title="Pre-event Risk Controls" icon={ShieldAlert}><SettingLine title="Flag high-impact USD events" detail="Mark affected signal windows for manual review" initial/><SettingLine title="Pause new signals before major releases" detail="Requires signal-engine integration" initial={false}/><SettingLine title="Show post-event volatility warning" detail="Display ATR expansion warning after releases" initial/><SettingLine title="Require manual confirmation after news" detail="UI preference only until backend integration" initial/></Panel>}
  <Disclaimer>Calendar entries are illustrative examples, not today's verified economic schedule. Live news and calendar provider are not connected.</Disclaimer>
 </div>
}

function SettingLine({title,detail,initial=false,value,onChange}) {
 const [localValue,setLocalValue]=useState(initial)
 const active=value===undefined?localValue:value
 const change=onChange||setLocalValue
 return <div className="setting-row"><div><strong>{title}</strong><small>{detail}</small></div><Switch value={active} onChange={change} label={title}/></div>
}

function RiskPage() {
 const [balance,setBalance]=useState('1000')
 const [currency,setCurrency]=useState('USD')
 const [risk,setRisk]=useState('1')
 const [stop,setStop]=useState('6.3')
 const [tickValue,setTickValue]=useState('1')
 const [dailyLimit,setDailyLimit]=useState('3')
 const [maxPositions,setMaxPositions]=useState('2')
 const [saved,setSaved]=useState(false)
 const numericBalance=Math.max(0,Number(balance)||0),riskPct=Math.max(0,Math.min(100,Number(risk)||0)),riskCash=numericBalance*riskPct/100
 const stopDistance=Math.max(0,Number(stop)||0),perLotRisk=stopDistance*(Number(tickValue)||0),lots=perLotRisk>0?riskCash/perLotRisk:0
 return <div className="workspace-page">
  <PageHeading eyebrow="CAPITAL PRESERVATION CENTER" title="Risk Management" description="Calculate planned risk, configure guardrails and keep execution controls transparent"/>
  <Metrics items={[[ 'Account Balance',currency+' '+numericBalance.toFixed(2),'Manual demo input'],['Risk Per Trade',riskPct.toFixed(2)+'%','Selected risk'],['Risk Budget',currency+' '+riskCash.toFixed(2),'Maximum planned loss'],['Indicative Position',lots.toFixed(2)+' lots','Requires verified contract specs']]}/>
  <div className="page-two-col"><Panel title="Position Size Calculator" icon={Gauge}><div className="calculator-grid"><label className="field-label">Account balance<input type="number" min="0" value={balance} onChange={e=>{setBalance(e.target.value);setSaved(false)}}/></label><label className="field-label">Account currency<select value={currency} onChange={e=>{setCurrency(e.target.value);setSaved(false)}}><option>USD</option><option>USDT</option><option>EUR</option></select></label><label className="field-label">Risk per trade (%)<input type="number" min="0" max="100" step=".1" value={risk} onChange={e=>{setRisk(e.target.value);setSaved(false)}}/></label><label className="field-label">Stop distance (points)<input type="number" min="0" step=".1" value={stop} onChange={e=>setStop(e.target.value)}/></label><label className="field-label">Value per point per lot<input type="number" min="0" step=".01" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label></div><div className="risk-result"><span>Maximum planned loss</span><strong>{currency} {riskCash.toFixed(2)}</strong></div><div className="risk-result"><span>Indicative lot size</span><strong>{lots.toFixed(3)}</strong></div><p className="muted-paragraph">Formula: risk budget ÷ (stop distance × point value per lot). Enter the correct broker contract specification manually. This is not an MT5-calibrated order size.</p><button className="gold-action" onClick={()=>setSaved(true)}><CheckCircle2 size={14}/> Save calculator inputs</button>{saved&&<span className="save-confirm">Saved in this page session only.</span>}</Panel>
   <Panel title="Account Protection Rules" icon={ShieldCheck}><label className="field-label">Daily loss limit (%)<input type="number" min="0" max="100" value={dailyLimit} onChange={e=>setDailyLimit(e.target.value)}/></label><label className="field-label">Maximum simultaneous positions<input type="number" min="1" max="20" value={maxPositions} onChange={e=>setMaxPositions(e.target.value)}/></label><SettingLine title="Daily loss lockout" detail="Block new signals after daily threshold" initial/><SettingLine title="Maximum exposure check" detail="Check combined open-position risk" initial/><SettingLine title="High-impact news filter" detail="Flag event windows for manual review" initial/><SettingLine title="Signal-only mode" detail="Broker execution remains disabled" initial/></Panel></div>
  <Panel title="Risk Checklist" icon={ShieldAlert}><div className="reasoning-list"><div><CheckCircle2/><span><b>Define invalidation before entry</b><small>Stop level must be set before considering a setup.</small></span></div><div><CheckCircle2/><span><b>Confirm lot size with broker contract details</b><small>Tick value, contract size, account currency and symbol suffix can change the result.</small></span></div><div><AlertTriangle/><span><b>Do not rely on UI toggles as enforcement</b><small>Hard risk limits must be validated by the backend execution service.</small></span></div></div></Panel>
  <Disclaimer>Calculator is educational and frontend-only. No broker order is placed, no account balance is fetched and no hard risk lockout is active.</Disclaimer>
 </div>
}

function AssistantPage() {
 const [input,setInput]=useState('')
 const [messages,setMessages]=useState([{role:'assistant',text:'Welcome to Gold AI Assistant. The chat interface is ready, but the AI inference service is not connected yet. I cannot access live market data in this preview.'}])
 const prompts=['Explain the current market structure','How do I calculate position risk?','What confirms a high-quality setup?','Summarize the multi-timeframe checklist']
 const send=(text=input)=>{if(!text.trim())return;setMessages(old=>[...old,{role:'user',text:text.trim()},{role:'assistant',text:'Your question has been added to this UI preview. Connect the AI inference backend to generate a real, market-aware response. No trading decision has been made.'}]);setInput('')}
 return <div className="workspace-page">
  <PageHeading eyebrow="GOLD AI COPILOT" title="AI Assistant" description="A workspace for market questions, signal explanations and risk education" tag="AI SERVICE OFFLINE"/>
  <div className="assistant-layout"><section className="panel assistant-shell"><div className="assistant-top"><div className="assistant-avatar"><Bot size={23}/></div><div><strong>Gold AI Copilot</strong><small><i className="offline-dot"/> AI inference disconnected · preview mode</small></div></div><div className="assistant-prompt-row">{prompts.map(p=><button key={p} onClick={()=>send(p)}>{p}</button>)}</div><div className="chat-messages">{messages.map((m,i)=><div className={'chat-message '+m.role} key={i}><span>{m.role==='assistant'?'GOLD AI':'YOU'}</span><p>{m.text}</p></div>)}</div><div className="chat-composer"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="Ask about indicators, market structure or risk..."/><button onClick={()=>send()} disabled={!input.trim()}>Send <ArrowUpRight size={15}/></button></div><p className="muted-paragraph assistant-footnote">Preview only. Do not submit confidential account credentials or treat generated content as financial advice.</p></section><aside className="assistant-context"><Panel title="Assistant Capabilities" icon={Sparkles}><div className="data-row"><span>Market data access</span><b className="red">Offline</b></div><div className="data-row"><span>Signal explanations</span><b className="wait">Preview only</b></div><div className="data-row"><span>Risk education</span><b className="wait">Preview only</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">A connected assistant should receive the selected symbol, timeframe, current candle context, active signal and risk settings — with explicit data freshness indicators.</p></Panel></aside></div>
 </div>
}

function SettingsPage() {
 const [settings,setSettings]=useState({asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true})
 const [saved,setSaved]=useState(false)
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaved(false)}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}><div className="connection-grid"><div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div><div><span>MT5 market data</span><b className="red">Not connected</b><small>Terminal bridge required</small></div><div><span>AI inference</span><b className="red">Not connected</b><small>Model service required</small></div><div><span>News provider</span><b className="red">Not connected</b><small>Calendar API required</small></div><div><span>Broker execution</span><b className="wait">Disabled</b><small>Signal-only development mode</small></div><div><span>Database</span><b className="wait">Not verified</b><small>Backend health check required</small></div></div></Panel>
  <div className="settings-actions"><button className="gold-action" onClick={()=>setSaved(true)}>Save preferences</button><button className="signal-filter-reset" onClick={()=>{setSettings({asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true});setSaved(false)}}>Reset defaults</button>{saved&&<span className="save-confirm">Preferences saved in this page session. Persistent storage is not connected.</span>}</div>
  <Disclaimer>Settings are local UI state in this preview. They are not yet persisted to a user profile or backend configuration.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
:'

function NewsPage() {
 const [tab,setTab]=useState('Economic Calendar')
 const [impact,setImpact]=useState('All Impact')
 const [currency,setCurrency]=useState('All')
 const [query,setQuery]=useState('')
 const filtered=events.filter(e=>(impact==='All Impact'||e.impact===impact)&&(currency==='All'||e.currency===currency)&&(!query||e.event.toLowerCase().includes(query.toLowerCase())))
 return <div className="workspace-page">
  <PageHeading eyebrow="MACRO & EVENT INTELLIGENCE" title="News & Calendar" description="Monitor scheduled macro releases and review market context before signal decisions"/>
  <Metrics items={[[ 'Events Listed','04','Sample calendar'],['High Impact','02','Illustrative'],['Medium Impact','02','Illustrative'],['News Provider','OFFLINE','Connect a source']]}/>
  <div className="news-page-tabs">{['Economic Calendar','Market News','Event Risk Settings'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>setTab(x)}>{x}</button>)}</div>
  {tab==='Economic Calendar'&&<Panel title="Economic Event Schedule" icon={CalendarDays}><div className="history-filters"><label><span>IMPACT</span><select className="dark-select" value={impact} onChange={e=>setImpact(e.target.value)}>{['All Impact','High','Medium','Low'].map(x=><option key={x}>{x}</option>)}</select></label><label><span>CURRENCY</span><select className="dark-select" value={currency} onChange={e=>setCurrency(e.target.value)}>{['All','USD','EUR','GBP','JPY'].map(x=><option key={x}>{x}</option>)}</select></label><label className="history-search"><span>SEARCH EVENTS</span><div><Search size={14}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Event name..."/></div></label></div><DataTable headers={['Time','Currency','Event','Impact','Actual','Forecast','Previous']} rows={filtered.map(e=>[e.time,e.currency,e.event,<span className={'impact-tag '+e.impact.toLowerCase()}>{e.impact}</span>,e.actual,e.forecast,e.previous])}/>{filtered.length===0&&<div className="empty-state">No events match these filters.</div>}</Panel>}
  {tab==='Market News'&&<Panel title="Market News Feed" icon={Newspaper}><div className="empty-state"><Newspaper size={28}/><strong>News provider not connected</strong><p>Connect a trusted news API to show verified headlines, source links and publication times.</p></div></Panel>}
  {tab==='Event Risk Settings'&&<Panel title="Pre-event Risk Controls" icon={ShieldAlert}><SettingLine title="Flag high-impact USD events" detail="Mark affected signal windows for manual review" initial/><SettingLine title="Pause new signals before major releases" detail="Requires signal-engine integration" initial={false}/><SettingLine title="Show post-event volatility warning" detail="Display ATR expansion warning after releases" initial/><SettingLine title="Require manual confirmation after news" detail="UI preference only until backend integration" initial/></Panel>}
  <Disclaimer>Calendar entries are illustrative examples, not today's verified economic schedule. Live news and calendar provider are not connected.</Disclaimer>
 </div>
}

function SettingLine({title,detail,initial=false,value,onChange}) {
 const [localValue,setLocalValue]=useState(initial)
 const active=value===undefined?localValue:value
 const change=onChange||setLocalValue
 return <div className="setting-row"><div><strong>{title}</strong><small>{detail}</small></div><Switch value={active} onChange={change} label={title}/></div>
}

function RiskPage() {
 const [balance,setBalance]=useState('1000')
 const [currency,setCurrency]=useState('USD')
 const [risk,setRisk]=useState('1')
 const [stop,setStop]=useState('6.3')
 const [tickValue,setTickValue]=useState('1')
 const [dailyLimit,setDailyLimit]=useState('3')
 const [maxPositions,setMaxPositions]=useState('2')
 const [saved,setSaved]=useState(false)
 const numericBalance=Math.max(0,Number(balance)||0),riskPct=Math.max(0,Math.min(100,Number(risk)||0)),riskCash=numericBalance*riskPct/100
 const stopDistance=Math.max(0,Number(stop)||0),perLotRisk=stopDistance*(Number(tickValue)||0),lots=perLotRisk>0?riskCash/perLotRisk:0
 return <div className="workspace-page">
  <PageHeading eyebrow="CAPITAL PRESERVATION CENTER" title="Risk Management" description="Calculate planned risk, configure guardrails and keep execution controls transparent"/>
  <Metrics items={[[ 'Account Balance',currency+' '+numericBalance.toFixed(2),'Manual demo input'],['Risk Per Trade',riskPct.toFixed(2)+'%','Selected risk'],['Risk Budget',currency+' '+riskCash.toFixed(2),'Maximum planned loss'],['Indicative Position',lots.toFixed(2)+' lots','Requires verified contract specs']]}/>
  <div className="page-two-col"><Panel title="Position Size Calculator" icon={Gauge}><div className="calculator-grid"><label className="field-label">Account balance<input type="number" min="0" value={balance} onChange={e=>{setBalance(e.target.value);setSaved(false)}}/></label><label className="field-label">Account currency<select value={currency} onChange={e=>{setCurrency(e.target.value);setSaved(false)}}><option>USD</option><option>USDT</option><option>EUR</option></select></label><label className="field-label">Risk per trade (%)<input type="number" min="0" max="100" step=".1" value={risk} onChange={e=>{setRisk(e.target.value);setSaved(false)}}/></label><label className="field-label">Stop distance (points)<input type="number" min="0" step=".1" value={stop} onChange={e=>setStop(e.target.value)}/></label><label className="field-label">Value per point per lot<input type="number" min="0" step=".01" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label></div><div className="risk-result"><span>Maximum planned loss</span><strong>{currency} {riskCash.toFixed(2)}</strong></div><div className="risk-result"><span>Indicative lot size</span><strong>{lots.toFixed(3)}</strong></div><p className="muted-paragraph">Formula: risk budget ÷ (stop distance × point value per lot). Enter the correct broker contract specification manually. This is not an MT5-calibrated order size.</p><button className="gold-action" onClick={()=>setSaved(true)}><CheckCircle2 size={14}/> Save calculator inputs</button>{saved&&<span className="save-confirm">Saved in this page session only.</span>}</Panel>
   <Panel title="Account Protection Rules" icon={ShieldCheck}><label className="field-label">Daily loss limit (%)<input type="number" min="0" max="100" value={dailyLimit} onChange={e=>setDailyLimit(e.target.value)}/></label><label className="field-label">Maximum simultaneous positions<input type="number" min="1" max="20" value={maxPositions} onChange={e=>setMaxPositions(e.target.value)}/></label><SettingLine title="Daily loss lockout" detail="Block new signals after daily threshold" initial/><SettingLine title="Maximum exposure check" detail="Check combined open-position risk" initial/><SettingLine title="High-impact news filter" detail="Flag event windows for manual review" initial/><SettingLine title="Signal-only mode" detail="Broker execution remains disabled" initial/></Panel></div>
  <Panel title="Risk Checklist" icon={ShieldAlert}><div className="reasoning-list"><div><CheckCircle2/><span><b>Define invalidation before entry</b><small>Stop level must be set before considering a setup.</small></span></div><div><CheckCircle2/><span><b>Confirm lot size with broker contract details</b><small>Tick value, contract size, account currency and symbol suffix can change the result.</small></span></div><div><AlertTriangle/><span><b>Do not rely on UI toggles as enforcement</b><small>Hard risk limits must be validated by the backend execution service.</small></span></div></div></Panel>
  <Disclaimer>Calculator is educational and frontend-only. No broker order is placed, no account balance is fetched and no hard risk lockout is active.</Disclaimer>
 </div>
}

function AssistantPage() {
 const [input,setInput]=useState('')
 const [messages,setMessages]=useState([{role:'assistant',text:'Welcome to Gold AI Assistant. The chat interface is ready, but the AI inference service is not connected yet. I cannot access live market data in this preview.'}])
 const prompts=['Explain the current market structure','How do I calculate position risk?','What confirms a high-quality setup?','Summarize the multi-timeframe checklist']
 const send=(text=input)=>{if(!text.trim())return;setMessages(old=>[...old,{role:'user',text:text.trim()},{role:'assistant',text:'Your question has been added to this UI preview. Connect the AI inference backend to generate a real, market-aware response. No trading decision has been made.'}]);setInput('')}
 return <div className="workspace-page">
  <PageHeading eyebrow="GOLD AI COPILOT" title="AI Assistant" description="A workspace for market questions, signal explanations and risk education" tag="AI SERVICE OFFLINE"/>
  <div className="assistant-layout"><section className="panel assistant-shell"><div className="assistant-top"><div className="assistant-avatar"><Bot size={23}/></div><div><strong>Gold AI Copilot</strong><small><i className="offline-dot"/> AI inference disconnected · preview mode</small></div></div><div className="assistant-prompt-row">{prompts.map(p=><button key={p} onClick={()=>send(p)}>{p}</button>)}</div><div className="chat-messages">{messages.map((m,i)=><div className={'chat-message '+m.role} key={i}><span>{m.role==='assistant'?'GOLD AI':'YOU'}</span><p>{m.text}</p></div>)}</div><div className="chat-composer"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="Ask about indicators, market structure or risk..."/><button onClick={()=>send()} disabled={!input.trim()}>Send <ArrowUpRight size={15}/></button></div><p className="muted-paragraph assistant-footnote">Preview only. Do not submit confidential account credentials or treat generated content as financial advice.</p></section><aside className="assistant-context"><Panel title="Assistant Capabilities" icon={Sparkles}><div className="data-row"><span>Market data access</span><b className="red">Offline</b></div><div className="data-row"><span>Signal explanations</span><b className="wait">Preview only</b></div><div className="data-row"><span>Risk education</span><b className="wait">Preview only</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">A connected assistant should receive the selected symbol, timeframe, current candle context, active signal and risk settings — with explicit data freshness indicators.</p></Panel></aside></div>
 </div>
}

function SettingsPage() {
 const [settings,setSettings]=useState({asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true})
 const [saved,setSaved]=useState(false)
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaved(false)}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}><div className="connection-grid"><div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div><div><span>MT5 market data</span><b className="red">Not connected</b><small>Terminal bridge required</small></div><div><span>AI inference</span><b className="red">Not connected</b><small>Model service required</small></div><div><span>News provider</span><b className="red">Not connected</b><small>Calendar API required</small></div><div><span>Broker execution</span><b className="wait">Disabled</b><small>Signal-only development mode</small></div><div><span>Database</span><b className="wait">Not verified</b><small>Backend health check required</small></div></div></Panel>
  <div className="settings-actions"><button className="gold-action" onClick={()=>setSaved(true)}>Save preferences</button><button className="signal-filter-reset" onClick={()=>{setSettings({asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true});setSaved(false)}}>Reset defaults</button>{saved&&<span className="save-confirm">Preferences saved in this page session. Persistent storage is not connected.</span>}</div>
  <Disclaimer>Settings are local UI state in this preview. They are not yet persisted to a user profile or backend configuration.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
)+Math.abs(value).toFixed(2)
 const assetRows=['XAUUSD','XAGUSD','USOIL'].filter(x=>asset==='All Assets'||asset===x).map(symbol=>{
  const rows=filtered.filter(s=>s.asset===symbol)
  const done=rows.filter(s=>s.outcome==='TP HIT'||s.outcome==='SL HIT')
  const won=done.filter(s=>s.pnl>0).length
  const pnl=done.reduce((sum,s)=>sum+s.pnl,0)
  return [symbol,String(rows.length),done.length?((won/done.length)*100).toFixed(1)+'%':'—',fmt(pnl)]
 })
 return <div className="workspace-page">
  <PageHeading eyebrow="TRADING PERFORMANCE LAB" title="Performance" description="Review signal outcomes, consistency, drawdown and asset-level statistics"/>
  <div className="performance-toolbar"><div className="segmented-pills">{['24H','7D','30D','90D','ALL'].map(x=><button key={x} className={period===x?'active':''} onClick={()=>setPeriod(x)}>{x}</button>)}</div><select className="dark-select" value={asset} onChange={e=>setAsset(e.target.value)}><option>All Assets</option><option>XAUUSD</option><option>XAGUSD</option><option>USOIL</option></select><span className="muted">Showing available demo journal rows · {period}</span></div>
  <Metrics items={[[ 'Win Rate',winRate.toFixed(1)+'%',wins.length+' wins / '+losses.length+' losses',winRate>=50?'green':''],['Profit Factor',profitFactor===null?'—':profitFactor.toFixed(2),'Gross profit ÷ gross loss'],['Net P/L',fmt(net),'Closed sample outcomes',net>=0?'green':'red'],['Max Drawdown',fmt(-maxDrawdown),'From sample closed outcomes'],['Avg R Multiple','N/A','R-multiple data not stored'],['Total Trades',String(filtered.length),closed.length+' closed · '+(filtered.length-closed.length)+' open/expired']]}/>
  <div className="page-two-col"><Panel title="Equity Curve · Sample Journal" icon={TrendingUp}><div className="performance-chart">{closed.length?<svg viewBox="0 0 620 190" preserveAspectRatio="none"><defs><linearGradient id="equityFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#20d18d" stopOpacity=".22"/><stop offset="1" stopColor="#20d18d" stopOpacity="0"/></linearGradient></defs><path d={path+' L600 190 L0 190 Z'} fill="url(#equityFill)"/><path d={path} fill="none" stroke="#2cdb98" strokeWidth="3" vectorEffect="non-scaling-stroke"/></svg>:<div className="empty-state"><Activity size={22}/><strong>No closed outcomes for this filter</strong><p>Choose another asset or period.</p></div>}</div><div className="chart-legend"><span>● Cumulative sample P/L</span><span>● Not broker account equity</span></div></Panel><Panel title="Win / Loss Distribution" icon={BarChart3}>{closed.length?<><div className="winloss-bar"><i style={{width:winRate+'%'}}/><i style={{width:(100-winRate)+'%'}}/></div><div className="data-row"><span>Winning outcomes</span><b className="green">{wins.length} · {winRate.toFixed(1)}%</b></div><div className="data-row"><span>Losing outcomes</span><b className="red">{losses.length} · {(100-winRate).toFixed(1)}%</b></div></>:<div className="empty-state"><strong>No closed outcomes</strong><p>Distribution will appear when closed records exist.</p></div>}<div className="data-row"><span>Open / expired records</span><b>{filtered.length-closed.length}</b></div></Panel></div>
  <div className="page-two-col"><Panel title="Performance by Asset" icon={Activity}><DataTable headers={['Asset','Signals','Win Rate','Net P/L']} rows={assetRows}/></Panel><Panel title="Risk & Consistency" icon={ShieldCheck}><div className="data-row"><span>Average winning outcome</span><b className="green">{wins.length?fmt(grossProfit/wins.length):'—'}</b></div><div className="data-row"><span>Average losing outcome</span><b className="red">{losses.length?fmt(-grossLoss/losses.length):'—'}</b></div><div className="data-row"><span>Largest win</span><b>{wins.length?fmt(Math.max(...wins.map(s=>s.pnl))):'—'}</b></div><div className="data-row"><span>Largest loss</span><b>{losses.length?fmt(Math.min(...losses.map(s=>s.pnl))):'—'}</b></div><div className="data-row"><span>Consecutive wins</span><b>N/A · sequence not tracked</b></div></Panel></div>
  <Disclaimer>Calculated from the small seeded demo journal only. Period filtering is limited to available sample dates (Today / Yesterday); longer ranges currently show all available sample rows. These are not live strategy statistics or broker P/L.</Disclaimer>
 </div>
}

function NewsPage() {
 const [tab,setTab]=useState('Economic Calendar')
 const [impact,setImpact]=useState('All Impact')
 const [currency,setCurrency]=useState('All')
 const [query,setQuery]=useState('')
 const filtered=events.filter(e=>(impact==='All Impact'||e.impact===impact)&&(currency==='All'||e.currency===currency)&&(!query||e.event.toLowerCase().includes(query.toLowerCase())))
 return <div className="workspace-page">
  <PageHeading eyebrow="MACRO & EVENT INTELLIGENCE" title="News & Calendar" description="Monitor scheduled macro releases and review market context before signal decisions"/>
  <Metrics items={[[ 'Events Listed','04','Sample calendar'],['High Impact','02','Illustrative'],['Medium Impact','02','Illustrative'],['News Provider','OFFLINE','Connect a source']]}/>
  <div className="news-page-tabs">{['Economic Calendar','Market News','Event Risk Settings'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>setTab(x)}>{x}</button>)}</div>
  {tab==='Economic Calendar'&&<Panel title="Economic Event Schedule" icon={CalendarDays}><div className="history-filters"><label><span>IMPACT</span><select className="dark-select" value={impact} onChange={e=>setImpact(e.target.value)}>{['All Impact','High','Medium','Low'].map(x=><option key={x}>{x}</option>)}</select></label><label><span>CURRENCY</span><select className="dark-select" value={currency} onChange={e=>setCurrency(e.target.value)}>{['All','USD','EUR','GBP','JPY'].map(x=><option key={x}>{x}</option>)}</select></label><label className="history-search"><span>SEARCH EVENTS</span><div><Search size={14}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Event name..."/></div></label></div><DataTable headers={['Time','Currency','Event','Impact','Actual','Forecast','Previous']} rows={filtered.map(e=>[e.time,e.currency,e.event,<span className={'impact-tag '+e.impact.toLowerCase()}>{e.impact}</span>,e.actual,e.forecast,e.previous])}/>{filtered.length===0&&<div className="empty-state">No events match these filters.</div>}</Panel>}
  {tab==='Market News'&&<Panel title="Market News Feed" icon={Newspaper}><div className="empty-state"><Newspaper size={28}/><strong>News provider not connected</strong><p>Connect a trusted news API to show verified headlines, source links and publication times.</p></div></Panel>}
  {tab==='Event Risk Settings'&&<Panel title="Pre-event Risk Controls" icon={ShieldAlert}><SettingLine title="Flag high-impact USD events" detail="Mark affected signal windows for manual review" initial/><SettingLine title="Pause new signals before major releases" detail="Requires signal-engine integration" initial={false}/><SettingLine title="Show post-event volatility warning" detail="Display ATR expansion warning after releases" initial/><SettingLine title="Require manual confirmation after news" detail="UI preference only until backend integration" initial/></Panel>}
  <Disclaimer>Calendar entries are illustrative examples, not today's verified economic schedule. Live news and calendar provider are not connected.</Disclaimer>
 </div>
}

function SettingLine({title,detail,initial=false,value,onChange}) {
 const [localValue,setLocalValue]=useState(initial)
 const active=value===undefined?localValue:value
 const change=onChange||setLocalValue
 return <div className="setting-row"><div><strong>{title}</strong><small>{detail}</small></div><Switch value={active} onChange={change} label={title}/></div>
}

function RiskPage() {
 const [balance,setBalance]=useState('1000')
 const [currency,setCurrency]=useState('USD')
 const [risk,setRisk]=useState('1')
 const [stop,setStop]=useState('6.3')
 const [tickValue,setTickValue]=useState('1')
 const [dailyLimit,setDailyLimit]=useState('3')
 const [maxPositions,setMaxPositions]=useState('2')
 const [saved,setSaved]=useState(false)
 const numericBalance=Math.max(0,Number(balance)||0),riskPct=Math.max(0,Math.min(100,Number(risk)||0)),riskCash=numericBalance*riskPct/100
 const stopDistance=Math.max(0,Number(stop)||0),perLotRisk=stopDistance*(Number(tickValue)||0),lots=perLotRisk>0?riskCash/perLotRisk:0
 return <div className="workspace-page">
  <PageHeading eyebrow="CAPITAL PRESERVATION CENTER" title="Risk Management" description="Calculate planned risk, configure guardrails and keep execution controls transparent"/>
  <Metrics items={[[ 'Account Balance',currency+' '+numericBalance.toFixed(2),'Manual demo input'],['Risk Per Trade',riskPct.toFixed(2)+'%','Selected risk'],['Risk Budget',currency+' '+riskCash.toFixed(2),'Maximum planned loss'],['Indicative Position',lots.toFixed(2)+' lots','Requires verified contract specs']]}/>
  <div className="page-two-col"><Panel title="Position Size Calculator" icon={Gauge}><div className="calculator-grid"><label className="field-label">Account balance<input type="number" min="0" value={balance} onChange={e=>{setBalance(e.target.value);setSaved(false)}}/></label><label className="field-label">Account currency<select value={currency} onChange={e=>{setCurrency(e.target.value);setSaved(false)}}><option>USD</option><option>USDT</option><option>EUR</option></select></label><label className="field-label">Risk per trade (%)<input type="number" min="0" max="100" step=".1" value={risk} onChange={e=>{setRisk(e.target.value);setSaved(false)}}/></label><label className="field-label">Stop distance (points)<input type="number" min="0" step=".1" value={stop} onChange={e=>setStop(e.target.value)}/></label><label className="field-label">Value per point per lot<input type="number" min="0" step=".01" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label></div><div className="risk-result"><span>Maximum planned loss</span><strong>{currency} {riskCash.toFixed(2)}</strong></div><div className="risk-result"><span>Indicative lot size</span><strong>{lots.toFixed(3)}</strong></div><p className="muted-paragraph">Formula: risk budget ÷ (stop distance × point value per lot). Enter the correct broker contract specification manually. This is not an MT5-calibrated order size.</p><button className="gold-action" onClick={()=>setSaved(true)}><CheckCircle2 size={14}/> Save calculator inputs</button>{saved&&<span className="save-confirm">Saved in this page session only.</span>}</Panel>
   <Panel title="Account Protection Rules" icon={ShieldCheck}><label className="field-label">Daily loss limit (%)<input type="number" min="0" max="100" value={dailyLimit} onChange={e=>setDailyLimit(e.target.value)}/></label><label className="field-label">Maximum simultaneous positions<input type="number" min="1" max="20" value={maxPositions} onChange={e=>setMaxPositions(e.target.value)}/></label><SettingLine title="Daily loss lockout" detail="Block new signals after daily threshold" initial/><SettingLine title="Maximum exposure check" detail="Check combined open-position risk" initial/><SettingLine title="High-impact news filter" detail="Flag event windows for manual review" initial/><SettingLine title="Signal-only mode" detail="Broker execution remains disabled" initial/></Panel></div>
  <Panel title="Risk Checklist" icon={ShieldAlert}><div className="reasoning-list"><div><CheckCircle2/><span><b>Define invalidation before entry</b><small>Stop level must be set before considering a setup.</small></span></div><div><CheckCircle2/><span><b>Confirm lot size with broker contract details</b><small>Tick value, contract size, account currency and symbol suffix can change the result.</small></span></div><div><AlertTriangle/><span><b>Do not rely on UI toggles as enforcement</b><small>Hard risk limits must be validated by the backend execution service.</small></span></div></div></Panel>
  <Disclaimer>Calculator is educational and frontend-only. No broker order is placed, no account balance is fetched and no hard risk lockout is active.</Disclaimer>
 </div>
}

function AssistantPage() {
 const [input,setInput]=useState('')
 const [messages,setMessages]=useState([{role:'assistant',text:'Welcome to Gold AI Assistant. The chat interface is ready, but the AI inference service is not connected yet. I cannot access live market data in this preview.'}])
 const prompts=['Explain the current market structure','How do I calculate position risk?','What confirms a high-quality setup?','Summarize the multi-timeframe checklist']
 const send=(text=input)=>{if(!text.trim())return;setMessages(old=>[...old,{role:'user',text:text.trim()},{role:'assistant',text:'Your question has been added to this UI preview. Connect the AI inference backend to generate a real, market-aware response. No trading decision has been made.'}]);setInput('')}
 return <div className="workspace-page">
  <PageHeading eyebrow="GOLD AI COPILOT" title="AI Assistant" description="A workspace for market questions, signal explanations and risk education" tag="AI SERVICE OFFLINE"/>
  <div className="assistant-layout"><section className="panel assistant-shell"><div className="assistant-top"><div className="assistant-avatar"><Bot size={23}/></div><div><strong>Gold AI Copilot</strong><small><i className="offline-dot"/> AI inference disconnected · preview mode</small></div></div><div className="assistant-prompt-row">{prompts.map(p=><button key={p} onClick={()=>send(p)}>{p}</button>)}</div><div className="chat-messages">{messages.map((m,i)=><div className={'chat-message '+m.role} key={i}><span>{m.role==='assistant'?'GOLD AI':'YOU'}</span><p>{m.text}</p></div>)}</div><div className="chat-composer"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="Ask about indicators, market structure or risk..."/><button onClick={()=>send()} disabled={!input.trim()}>Send <ArrowUpRight size={15}/></button></div><p className="muted-paragraph assistant-footnote">Preview only. Do not submit confidential account credentials or treat generated content as financial advice.</p></section><aside className="assistant-context"><Panel title="Assistant Capabilities" icon={Sparkles}><div className="data-row"><span>Market data access</span><b className="red">Offline</b></div><div className="data-row"><span>Signal explanations</span><b className="wait">Preview only</b></div><div className="data-row"><span>Risk education</span><b className="wait">Preview only</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">A connected assistant should receive the selected symbol, timeframe, current candle context, active signal and risk settings — with explicit data freshness indicators.</p></Panel></aside></div>
 </div>
}

function SettingsPage() {
 const [settings,setSettings]=useState({asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true})
 const [saved,setSaved]=useState(false)
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaved(false)}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}><div className="connection-grid"><div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div><div><span>MT5 market data</span><b className="red">Not connected</b><small>Terminal bridge required</small></div><div><span>AI inference</span><b className="red">Not connected</b><small>Model service required</small></div><div><span>News provider</span><b className="red">Not connected</b><small>Calendar API required</small></div><div><span>Broker execution</span><b className="wait">Disabled</b><small>Signal-only development mode</small></div><div><span>Database</span><b className="wait">Not verified</b><small>Backend health check required</small></div></div></Panel>
  <div className="settings-actions"><button className="gold-action" onClick={()=>setSaved(true)}>Save preferences</button><button className="signal-filter-reset" onClick={()=>{setSettings({asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true});setSaved(false)}}>Reset defaults</button>{saved&&<span className="save-confirm">Preferences saved in this page session. Persistent storage is not connected.</span>}</div>
  <Disclaimer>Settings are local UI state in this preview. They are not yet persisted to a user profile or backend configuration.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
