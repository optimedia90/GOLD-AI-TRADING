import { useMemo, useState } from 'react'
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Brain, CalendarClock, CheckCircle2, ChevronRight, Download, Filter, Gauge, Radio, Search, ShieldCheck, Sparkles } from 'lucide-react'

const demoSignals = [
 {id:'#SIG-1048',time:'11:22 AM',asset:'XAUUSD',tf:'M15',side:'BUY',entry:'2,646.50',sl:'2,640.20',tp:'2,655.50',result:'TP',pnl:'+$90.00',confidence:92,status:'Closed'},
 {id:'#SIG-1047',time:'10:37 AM',asset:'XAUUSD',tf:'H1',side:'SELL',entry:'2,658.20',sl:'2,664.00',tp:'2,648.00',result:'SL',pnl:'-$58.00',confidence:84,status:'Closed'},
 {id:'#SIG-1046',time:'09:50 AM',asset:'XAGUSD',tf:'M15',side:'BUY',entry:'31.420',sl:'31.100',tp:'32.050',result:'TP',pnl:'+$62.40',confidence:78,status:'Closed'},
 {id:'#SIG-1045',time:'09:12 AM',asset:'XAUUSD',tf:'M5',side:'BUY',entry:'2,639.10',sl:'2,635.00',tp:'2,648.00',result:'Open',pnl:'—',confidence:90,status:'Open'},
 {id:'#SIG-1044',time:'08:40 AM',asset:'XAUUSD',tf:'H4',side:'SELL',entry:'2,651.60',sl:'2,656.20',tp:'2,642.00',result:'TP',pnl:'+$85.00',confidence:88,status:'Closed'},
]
const setups = [
 {asset:'XAUUSD',name:'Gold / US Dollar',tf:'M15',side:'BUY',entry:'2,646.50',sl:'2,640.20',tp:'2,655.50',confidence:92,age:'2 min ago',rr:'1 : 1.43',why:['H1 and M15 trend aligned','Price holding above EMA 21','RSI momentum supportive']},
 {asset:'XAUUSD',name:'Gold / US Dollar',tf:'H1',side:'SELL',entry:'2,658.20',sl:'2,664.00',tp:'2,648.00',confidence:84,age:'8 min ago',rr:'1 : 1.76',why:['Resistance rejection observed','M15 momentum weakening','Wait for candle close confirmation']},
 {asset:'XAGUSD',name:'Silver / US Dollar',tf:'M15',side:'BUY',entry:'31.420',sl:'31.100',tp:'32.050',confidence:78,age:'12 min ago',rr:'1 : 1.97',why:['Short-term structure positive','Volatility within normal range','USD news filter required']},
]
function Metric({label,value,detail}) { return <div className="panel workspace-metric"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div> }
export default function AISignalsPage() {
 const [asset,setAsset]=useState('XAUUSD')
 const [timeframe,setTimeframe]=useState('M15')
 const [type,setType]=useState('All Signals')
 const [status,setStatus]=useState('All')
 const [tab,setTab]=useState('Signal History')
 const [query,setQuery]=useState('')
 const [expanded,setExpanded]=useState(-1)
 const filtered=useMemo(()=>demoSignals.filter(s=>(timeframe==='All'||s.tf===timeframe)&&(tab==='Open Signals'?s.status==='Open':tab==='Closed Signals'?s.status==='Closed':true)&&(asset==='All Assets'||s.asset===asset)&&(type==='All Signals'||s.side===type)&&(status==='All'||s.status===status)&&(!query||Object.values(s).join(' ').toLowerCase().includes(query.toLowerCase()))),[asset,type,status,tab,query,timeframe])
 const exportCSV=()=>{const cols=['Signal ID','Time','Asset','Timeframe','Type','Entry','SL','TP','Result','P/L','Confidence','Status'];const data=filtered.map(s=>[s.id,s.time,s.asset,s.tf,s.side,s.entry,s.sl,s.tp,s.result,s.pnl,s.confidence+'%',s.status]);const csv=[cols,...data].map(r=>r.join(',')).join('\n');const blob=new Blob([csv],{type:'text/csv;charset=utf-8;'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='gold-ai-signals-demo.csv';a.click();URL.revokeObjectURL(url)}
 return <div className="workspace-page signals-page">
  <div className="workspace-page-heading"><div><span className="eyebrow"><Radio size={13}/> SIGNAL INTELLIGENCE CENTER <i className="live-dot"/> DEMO MODE</span><h2>AI Signals</h2><p>AI-powered trading setups, multi-timeframe confirmation and risk-aware signal monitoring</p></div><span className="page-demo-tag"><ShieldCheck size={14}/> SIGNAL ONLY · DEMO</span></div>
  <div className="signal-kpi-grid"><Metric label="Total Signals" value="248" detail="Sample records · 24h"/><Metric label="Win Signals" value="186" detail="Illustrative · 75.0%"/><Metric label="Loss Signals" value="62" detail="Illustrative · 25.0%"/><Metric label="Accuracy" value="75.0%" detail="Sample calculation"/><Metric label="Net P/L" value="+$1,482.40" detail="Simulated only"/></div>
  <section className="panel signal-filterbar">
   <div className="signal-assets"><span>ASSET</span>{['XAUUSD','XAGUSD','USOIL','All Assets'].map(x=><button key={x} className={asset===x?'active':''} onClick={()=>setAsset(x)}>{x}</button>)}</div>
   <label>TIMEFRAME<select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['All','M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label>
   <label>SIGNAL TYPE<select value={type} onChange={e=>setType(e.target.value)}><option>All Signals</option><option>BUY</option><option>SELL</option></select></label>
   <label>STATUS<select value={status} onChange={e=>setStatus(e.target.value)}><option>All</option><option>Open</option><option>Closed</option></select></label>
   <button className="signal-filter-reset" onClick={()=>{setAsset('XAUUSD');setTimeframe('All');setType('All Signals');setStatus('All');setQuery('')}}><Filter size={14}/> Reset</button>
  </section>
  <div className="signals-main-grid">
   <section className="panel signal-cards-panel"><div className="panel-heading"><div className="heading-label"><span className="gold-icon"><Sparkles size={16}/></span> Live AI Signals <span className="signal-count">SAMPLE SETUPS</span></div><span className="auto-refresh"><i/> Demo feed</span></div>
    <div className="signal-cards-grid">{setups.filter(s=>(asset==='All Assets'||s.asset===asset)&&(timeframe==='All'||s.tf===timeframe)&&(type==='All Signals'||s.side===type)).map((s,i)=><article className="signal-detail-card" key={s.asset+s.tf+s.side}>
     <div className="signal-card-top"><div className="signal-asset-icon">{s.asset==='XAUUSD'?'Au':'Ag'}</div><div><strong>{s.asset}</strong><small>{s.name} · {s.tf}</small></div><span className="signal-age"><i/>{s.age}</span></div>
     <div className={'signal-side '+s.side.toLowerCase()}>{s.side==='BUY'?<ArrowUpRight size={21}/>:<ArrowDownRight size={21}/>}<strong>{s.side} {s.asset}</strong><span className="signal-confidence-tag">{s.confidence>=85?'High':'Medium'} confidence</span></div>
     <div className="signal-price-levels"><div><span>Entry Price</span><b>{s.entry}</b></div><div><span>Stop Loss</span><b className="red">{s.sl}</b></div><div><span>Take Profit</span><b className="green">{s.tp}</b></div></div>
     <div className="signal-confidence-row"><span>AI Confidence</span><b>{s.confidence}%</b></div><div className="signal-confidence-track"><i style={{width:s.confidence+'%'}}/></div>
     <div className="signal-card-footer"><span>Risk : Reward <b>{s.rr}</b></span><button onClick={()=>setExpanded(expanded===i?-1:i)}>{expanded===i?'Hide setup':'View setup'} <ChevronRight size={13}/></button></div>
     {expanded===i&&<div className="signal-reasons"><strong>Signal validation checklist</strong>{s.why.map(x=><span key={x}><CheckCircle2 size={13}/>{x}</span>)}<small>Sample rationale only. Live validation engine is not connected.</small></div>}
    </article>)}</div>
    <p className="signals-note"><AlertTriangle size={13}/> Sample setups only, not live recommendations. No orders are sent to MT5.</p>
   </section>
   <aside className="signals-side-stack">
    <section className="panel signal-radar-panel"><div className="panel-heading"><div className="heading-label"><Gauge size={16} className="gold-text"/> Signal Radar</div><span className="muted">DEMO</span></div><div className="radar-content"><div className="radar-gauge"><div><strong>75%</strong><small>Signal quality</small></div></div><div className="radar-checks"><span><CheckCircle2/>Trend aligned</span><span><CheckCircle2/>Multi-TF checked</span><span><CheckCircle2/>Volatility checked</span><span><AlertTriangle/>News risk review</span></div></div></section>
    <section className="panel signal-insights-panel"><div className="panel-heading"><div className="heading-label"><Brain size={16} className="gold-text"/> AI Signal Insights</div></div><div className="data-row"><span>Current Trend</span><b className="green">Bullish</b></div><div className="data-row"><span>Market Structure</span><b>HH · HL</b></div><div className="data-row"><span>Momentum</span><b>Strong</b></div><div className="data-row"><span>Volatility</span><b>Moderate</b></div><div className="data-row"><span>News Context</span><b className="wait">Review required</b></div></section>
   </aside>
  </div>
  <section className="panel signal-history-panel"><div className="signal-history-toolbar"><div className="signal-tabs">{['Signal History','Open Signals','Closed Signals','Performance'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>setTab(x)}>{x}{x==='Open Signals'?' (1)':''}</button>)}</div><div className="signal-history-actions"><label className="signal-search"><Search size={14}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search signals"/></label><button className="signal-export" onClick={exportCSV}><Download size={14}/> Export CSV</button></div></div>
   {tab==='Performance'?<div className="signal-performance-strip"><div><span>Sample win rate</span><strong>75.0%</strong></div><div><span>Sample profit factor</span><strong>2.14</strong></div><div><span>Average confidence</span><strong>86.4%</strong></div><div><span>Closed sample trades</span><strong>04</strong></div></div>:<div className="table-scroll"><table className="workspace-table"><thead><tr>{['Signal ID','Time','Asset','TF','Type','Entry','SL','TP','Result','P/L','Confidence','Status'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{filtered.map(s=><tr key={s.id}><td>{s.id}</td><td>{s.time}</td><td>{s.asset}</td><td>{s.tf}</td><td><span className={'table-pill '+s.side.toLowerCase()}>{s.side}</span></td><td>{s.entry}</td><td className="red">{s.sl}</td><td className="green">{s.tp}</td><td>{s.result}</td><td>{s.pnl}</td><td>{s.confidence}%</td><td>{s.status}</td></tr>)}</tbody></table></div>}
   {tab!=='Performance'&&filtered.length===0&&<div className="empty-state"><Search size={23}/><strong>No matching sample signals</strong><p>Change the asset, type, status or search filters.</p></div>}
  </section>
  <div className="signal-bottom-note"><CalendarClock size={14}/> Signal expiry and economic-event checks require backend integration. <span>Frontend preview · v0.2</span></div>
 </div>
}
