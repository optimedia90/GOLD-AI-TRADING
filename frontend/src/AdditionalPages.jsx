import { useCallback, useEffect, useMemo, useState } from 'react'
import {
 Activity, AlertTriangle, ArrowUpRight, BarChart3, BellRing, BookOpen,
 Bot, Brain, CalendarDays, CheckCircle2, Clock3, Download,
 Gauge, LineChart, Newspaper, Pause, Play, RefreshCw, Search, Settings2,
 ShieldAlert, ShieldCheck, SlidersHorizontal, Sparkles, Target,
 TrendingUp, Zap
} from 'lucide-react'

const MT5_SUPPORTED_TIMEFRAMES = ['M1','M5','M15','H1','H4']

const agents = [
 ['Trend Analysis Module','Trend structure and directional bias','Technical'],
 ['Price Action Module','Candles, patterns and rejection zones','Technical'],
 ['SMC Analysis Module','Order blocks, BOS and CHoCH','Structure'],
 ['Liquidity Module','Liquidity pools and stop runs','Structure'],
 ['Support & Resistance Module','Key levels and supply-demand zones','Levels'],
 ['Indicator Module','RSI, MACD, EMA and ATR signals','Technical'],
 ['Multi-Timeframe Module','Higher/lower timeframe alignment','Validation'],
 ['News Intelligence Module','Macro headlines and event risk','News'],
 ['Volatility Module','ATR regime and volatility spikes','Risk'],
 ['Entry & Exit Planning Module','Entry trigger and target planning','Execution'],
 ['Risk Management Module','Position sizing and exposure checks','Risk'],
 ['Signal Validation Module','Confluence and duplicate-signal checks','Validation'],
 ['Portfolio Module','Open exposure and recorded performance','Risk'],
]
function PageHeading({eyebrow,title,description,tag='READ-ONLY WORKSPACE'}) {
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
 const [indicators,setIndicators]=useState({ema:false,volume:true,rsi:false,bb:false,macd:false,adx:false,vwap:false})
 const [showSettings,setShowSettings]=useState(false)
 const [candles,setCandles]=useState([])
 const [indicatorRows,setIndicatorRows]=useState([])
 const [indicatorStatus,setIndicatorStatus]=useState('loading')
 const [feedStatus,setFeedStatus]=useState('loading')
 const [feedMessage,setFeedMessage]=useState('Connecting to local MT5 bridge…')
 const [lastUpdated,setLastUpdated]=useState(null)
 const [refreshNonce,setRefreshNonce]=useState(0)
 const [quote,setQuote]=useState(null)
 const [signalOverlay,setSignalOverlay]=useState(null)
 const [advancedOverlay,setAdvancedOverlay]=useState(null)
 const [historicalLoading,setHistoricalLoading]=useState(false)
 const [historyMessage,setHistoryMessage]=useState('')
 const [crosshair,setCrosshair]=useState(null)
 const [visibleBars,setVisibleBars]=useState(120)
 const [chartOffset,setChartOffset]=useState(0)
 const apiBase=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 useEffect(()=>{
  const controller=new AbortController()
  let requestInFlight=false
  let initialLoad=true
  const loadCandles=async()=>{
   if(requestInFlight||controller.signal.aborted)return
   requestInFlight=true
   try{
    const params=new URLSearchParams({symbol:asset,timeframe,count:initialLoad?'200':'1'})
    const response=await fetch(apiBase+'/api/v1/market-data/candles?'+params.toString(),{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok) throw new Error(data.detail||'Market data request failed (HTTP '+response.status+').')
    if(data.status!=='ok'||!Array.isArray(data.candles)||!data.candles.length) throw new Error(data.message||'No candles returned by MT5.')
    setCandles(previous=>{
     if(initialLoad||!previous.length)return data.candles
     const latest=data.candles[data.candles.length-1]
     const oldLast=previous[previous.length-1]
     if(!oldLast||latest.time>oldLast.time)return [...previous.slice(-499),latest]
     if(latest.time===oldLast.time){
      if(latest.close===oldLast.close&&latest.high===oldLast.high&&latest.low===oldLast.low&&latest.tick_volume===oldLast.tick_volume)return previous
      return [...previous.slice(0,-1),latest]
     }
     return previous
    })
    if(initialLoad){
     const indicatorParams=new URLSearchParams({symbol:asset,timeframe,count:'200'})
     const indicatorResponse=await fetch(apiBase+'/api/v1/market-data/indicators?'+indicatorParams.toString(),{signal:controller.signal,headers:{Accept:'application/json'}})
     const indicatorData=await indicatorResponse.json()
     if(indicatorResponse.ok&&Array.isArray(indicatorData.indicators)){
      setIndicatorRows(indicatorData.indicators)
      setIndicatorStatus(indicatorData.status||'insufficient_data')
     }else{
      setIndicatorRows([])
      setIndicatorStatus('unavailable')
     }
     initialLoad=false
    }
    setFeedStatus(data.candle_feed_status==='stale'?'stale':'live')
    setFeedMessage((data.candle_feed_status==='stale'?'Latest MT5 candle is stale · ':'Live forming candles from ')+(data.source||'MetaTrader 5 terminal'))
    setHistoryMessage((data.gap_count||0)+' detected time gaps · '+(data.duplicate_count_removed||0)+' duplicate candles removed (market closures may explain gaps).')
    setLastUpdated(new Date().toLocaleTimeString())
   }catch(error){
    if(error.name!=='AbortError'&&initialLoad){
     setIndicatorRows([])
     setIndicatorStatus('unavailable')
     setFeedStatus('offline')
     setFeedMessage(error.message||'Could not read MT5 candles.')
    }
   }finally{
    requestInFlight=false
   }
  }
  loadCandles()
  const interval=setInterval(loadCandles,500)
  let quoteInFlight=false
  const loadQuote=async()=>{
   if(quoteInFlight||controller.signal.aborted)return
   quoteInFlight=true
   try{
    const response=await fetch(apiBase+'/api/v1/market-data/tick?symbol='+encodeURIComponent(asset),{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(response.ok&&data.status==='ok'&&!data.is_stale)setQuote(data)
    else if(!response.ok||data.status!=='ok'||data.is_stale)setQuote(null)
   }catch(error){if(error.name!=='AbortError')setQuote(null)}finally{quoteInFlight=false}
  }
  const loadSignal=async()=>{
   try{
    const params=new URLSearchParams({symbol:asset,timeframe})
    const response=await fetch(apiBase+'/api/v1/signals/latest?'+params,{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(response.ok&&data.signal?.status!=='blocked')setSignalOverlay(data.signal||null)
    else setSignalOverlay(null)
   }catch(error){if(error.name!=='AbortError')setSignalOverlay(null)}
  }
  const loadStructure=async()=>{
   try{
    const params=new URLSearchParams({symbol:asset,timeframe})
    const response=await fetch(apiBase+'/api/v1/strategy/advanced?'+params,{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(response.ok&&data.components)setAdvancedOverlay(data)
    else setAdvancedOverlay(null)
   }catch(error){if(error.name!=='AbortError')setAdvancedOverlay(null)}
  }
  loadQuote();loadSignal();loadStructure()
  const refreshFullSnapshot=async()=>{
   try{
    const params=new URLSearchParams({symbol:asset,timeframe,count:'200'})
    const response=await fetch(apiBase+'/api/v1/market-data/candles?'+params,{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(response.ok&&data.status==='ok'&&Array.isArray(data.candles)){
     setCandles(previous=>{
      const byTime=new Map(previous.map(candle=>[candle.time,candle]))
      data.candles.forEach(candle=>byTime.set(candle.time,candle))
      return [...byTime.values()].sort((a,b)=>a.time.localeCompare(b.time)).slice(-500)
     })
     setFeedStatus(data.candle_feed_status==='stale'?'stale':'live')
     setHistoryMessage((data.gap_count||0)+' detected time gaps in recent history (may include market closures).')
    }
    const indicatorParams=new URLSearchParams({symbol:asset,timeframe,count:'200'})
    const indicatorResponse=await fetch(apiBase+'/api/v1/market-data/indicators?'+indicatorParams,{signal:controller.signal,headers:{Accept:'application/json'}})
    const indicatorData=await indicatorResponse.json()
    if(indicatorResponse.ok&&Array.isArray(indicatorData.indicators)){
     setIndicatorRows(indicatorData.indicators)
     setIndicatorStatus(indicatorData.status||'insufficient_data')
    }
   }catch(error){if(error.name!=='AbortError')setFeedMessage(error.message||'Market snapshot refresh failed.')}
  }
  const quoteInterval=setInterval(loadQuote,500)
  const signalInterval=setInterval(loadSignal,30000)
  const structureInterval=setInterval(loadStructure,30000)
  const snapshotInterval=setInterval(refreshFullSnapshot,15000)
  return ()=>{controller.abort();clearInterval(interval);clearInterval(quoteInterval);clearInterval(signalInterval);clearInterval(structureInterval);clearInterval(snapshotInterval)}
 },[asset,timeframe,apiBase,refreshNonce])
 const endIndex=Math.max(0,candles.length-chartOffset)
 const startIndex=Math.max(0,endIndex-visibleBars)
 const values=candles.slice(startIndex,endIndex)
 const structure=advancedOverlay?.components||{}
 const zones=structure.order_blocks_fvg||{}
 const liquidity=structure.liquidity||{}
 const marketStructure=structure.market_structure||{}
 const zonePrices=['bullish_order_blocks','bearish_order_blocks','bullish_fvgs','bearish_fvgs'].flatMap(key=>(zones[key]||[]).flatMap(zone=>[zone.low,zone.high]))
 const levelPrices=[...(liquidity.support||[]).map(item=>item.price),...(liquidity.resistance||[]).map(item=>item.price),marketStructure.bos?.level,marketStructure.choch?.level]
 const overlayPrices=[quote?.bid,quote?.ask,signalOverlay?.entry,signalOverlay?.stop_loss,...(signalOverlay?.take_profits||[]).map(item=>item.price),...zonePrices,...levelPrices].filter(Number.isFinite)
 const max=values.length?Math.max(...values.map(x=>x.high),...overlayPrices):1
 const min=values.length?Math.min(...values.map(x=>x.low),...overlayPrices):0
 const range=Math.max(max-min,0.00001)
 const latest=values[values.length-1]
 const latestIndicators=indicatorRows[indicatorRows.length-1]
 const indicatorPath=key=>indicatorRows.map(row=>({value:row[key],index:values.findIndex(candle=>candle.time===row.time)})).filter(point=>Number.isFinite(point.value)&&point.index>=0).map(point=>{const step=840/Math.max(values.length,1);return (30+point.index*step+step/2)+','+(300-(point.value-min)/range*260)}).join(' ')
 const y=v=>300-(v-min)/range*260
 const price=v=>Number(v).toFixed(2)
 const barStep=840/Math.max(values.length,1)
 const timeX=time=>{const index=values.findIndex(item=>item.time===time);return index<0?null:30+index*barStep}
 const loadHistoricalRange=async()=>{
  if(historicalLoading)return
  setHistoricalLoading(true);setHistoryMessage('')
  try{
   const end=new Date()
   const start=new Date(end.getTime()-24*60*60*1000)
   const params=new URLSearchParams({symbol:asset,timeframe,start:start.toISOString(),end:end.toISOString()})
   const response=await fetch(apiBase+'/api/v1/market-data/candles/range?'+params,{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!Array.isArray(data.candles))throw new Error(data.detail||data.message||'Historical candles unavailable.')
   setCandles(data.candles.slice(-500))
   const indicatorParams=new URLSearchParams({symbol:asset,timeframe,count:'500'})
   const indicatorResponse=await fetch(apiBase+'/api/v1/market-data/indicators?'+indicatorParams,{headers:{Accept:'application/json'}})
   const indicatorData=await indicatorResponse.json()
   if(indicatorResponse.ok&&Array.isArray(indicatorData.indicators)){setIndicatorRows(indicatorData.indicators);setIndicatorStatus(indicatorData.status||'insufficient_data')}
   setHistoryMessage(data.count+' historical bars loaded · '+(data.gap_count||0)+' detected time gaps (may include market closures).')
  }catch(error){setHistoryMessage(error.message||'Historical data request failed.')}
  finally{setHistoricalLoading(false)}
 }
 return <div className="workspace-page live-chart-page">
  <PageHeading eyebrow="MARKET CHART TERMINAL" title="Live Chart" description="Read-only market candles streamed from your local MetaTrader 5 terminal"/>
  <Metrics items={[[ 'Instrument',asset,asset==='XAUUSD'?'Gold / US Dollar':asset==='XAGUSD'?'Silver / US Dollar':'Crude Oil'],['Market Feed',feedStatus==='live'?'MT5 LIVE':feedStatus==='stale'?'CANDLE FEED STALE':feedStatus.toUpperCase(),feedStatus==='live'?'Real terminal candles':'Waiting for terminal data'],['Timeframe',timeframe,'Selected interval'],['Candles',values.length,'Historical bars loaded']]}/>
  <Panel title="Advanced Chart Workspace" icon={LineChart} action={<button className="signal-filter-reset" onClick={()=>setShowSettings(v=>!v)}><SlidersHorizontal size={14}/> Chart settings</button>}>
   <div className="chart-page-toolbar"><div className="signal-assets"><span>SYMBOL</span>{['XAUUSD','XAGUSD','USOIL'].map(x=><button key={x} className={asset===x?'active':''} onClick={()=>setAsset(x)}>{x}</button>)}</div><div className="timeframes">{MT5_SUPPORTED_TIMEFRAMES.map(t=><button key={t} className={timeframe===t?'selected':''} onClick={()=>setTimeframe(t)}>{t}</button>)}</div><button className="signal-filter-reset" onClick={()=>setVisibleBars(value=>Math.max(30,value-20))} disabled={visibleBars<=30}>− Zoom</button><button className="signal-filter-reset" onClick={()=>setVisibleBars(value=>Math.min(500,value+20))} disabled={visibleBars>=500}>+ Zoom</button><button className="signal-filter-reset" onClick={()=>setChartOffset(value=>Math.min(Math.max(0,candles.length-visibleBars),value+Math.max(10,Math.floor(visibleBars/2))))} disabled={chartOffset>=Math.max(0,candles.length-visibleBars)}>← Pan</button><button className="signal-filter-reset" onClick={()=>setChartOffset(value=>Math.max(0,value-Math.max(10,Math.floor(visibleBars/2))))} disabled={chartOffset===0}>Pan →</button><button className="signal-filter-reset" onClick={loadHistoricalRange} disabled={historicalLoading}>{historicalLoading?'Loading history…':'Load 24h history'}</button><span className="feed-state"><i/> {feedStatus==='live'?'MT5 LIVE':feedStatus==='loading'?'CONNECTING':'MT5 OFFLINE'}</span></div>
   <div className="chart-caption"><strong>{asset} · {timeframe} · {feedStatus==='live'?'LIVE MT5':feedStatus==='stale'?'STALE MT5':'NO LIVE FEED'}</strong><span>{feedMessage}{lastUpdated?' · Updated '+lastUpdated:''}</span></div>{historyMessage&&<p className="muted" role="status">{historyMessage}</p>}
   <div className="chart-placeholder"><div className="chart-y-axis">{values.length? <><span>{price(max)}</span><span>{price((max+min)/2)}</span><span>{price(min)}</span></>:<span>Waiting for MT5 data</span>}</div><svg viewBox="0 0 900 330" preserveAspectRatio="none" role="img" aria-label={feedStatus==='live'?'Live MetaTrader 5 candlestick chart':'No live market data available'} onMouseMove={event=>{const rect=event.currentTarget.getBoundingClientRect();const x=(event.clientX-rect.left)/rect.width*900;const yCoord=(event.clientY-rect.top)/rect.height*330;const index=Math.max(0,Math.min(values.length-1,Math.floor((x-30)/(840/Math.max(values.length,1)))));setCrosshair({x,y:yCoord,price:min+(300-yCoord)/260*range,index})}} onMouseLeave={()=>setCrosshair(null)}><defs><pattern id="chartGridLive" width="90" height="55" patternUnits="userSpaceOnUse"><path d="M 90 0 L 0 0 0 55" fill="none" stroke="rgba(128,153,178,.17)" strokeWidth="1"/></pattern></defs><rect width="900" height="330" fill="url(#chartGridLive)"/>{values.map((c,i)=>{const step=840/Math.max(values.length,1);const x=30+i*step;const up=c.close>=c.open;return <g key={c.time} stroke={up?'#20ce8a':'#f16d76'}><line x1={x+step/2} x2={x+step/2} y1={y(c.high)} y2={y(c.low)} strokeWidth="1.5"/><rect x={x+step*.2} y={Math.min(y(c.open),y(c.close))} width={Math.max(3,step*.6)} height={Math.max(2,Math.abs(y(c.open)-y(c.close)))} fill={up?'#20ce8a':'#f16d76'} opacity=".9"/></g>})}{['bullish_order_blocks','bearish_order_blocks','bullish_fvgs','bearish_fvgs'].flatMap(key=>(zones[key]||[]).filter(zone=>!zone.invalidated&&!zone.mitigated).slice(-4).map((zone,index)=>{const x=timeX(zone.time);return x==null?null:<rect key={key+'-'+zone.time+'-'+index} x={x} y={y(zone.high)} width={Math.max(2,870-x)} height={Math.max(1,y(zone.low)-y(zone.high))} fill={key.startsWith('bullish')?'rgba(32,206,138,.10)':'rgba(241,109,118,.10)'} stroke={key.startsWith('bullish')?'rgba(32,206,138,.55)':'rgba(241,109,118,.55)'} strokeDasharray={key.includes('fvg')?'4 3':undefined}/>}))}{(liquidity.support||[]).map((item,index)=><line key={'support-'+index} x1="30" x2="870" y1={y(item.price)} y2={y(item.price)} stroke="#32b8a0" strokeDasharray="2 5" opacity=".8"/>)}{(liquidity.resistance||[]).map((item,index)=><line key={'resistance-'+index} x1="30" x2="870" y1={y(item.price)} y2={y(item.price)} stroke="#d98d62" strokeDasharray="2 5" opacity=".8"/>)}{(liquidity.equal_highs||[]).map((item,index)=><line key={'eqh-'+index} x1="30" x2="870" y1={y(item.level)} y2={y(item.level)} stroke="#e5a84b" strokeDasharray="7 5" opacity=".85"/>)}{(liquidity.equal_lows||[]).map((item,index)=><line key={'eql-'+index} x1="30" x2="870" y1={y(item.level)} y2={y(item.level)} stroke="#4fb6b0" strokeDasharray="7 5" opacity=".85"/>)}{liquidity.liquidity_sweep&&<line x1="30" x2="870" y1={y(liquidity.liquidity_sweep.level)} y2={y(liquidity.liquidity_sweep.level)} stroke="#f5f0a5" strokeWidth="2" strokeDasharray="1 4"/>}{marketStructure.bos&&<><line x1="30" x2="870" y1={y(marketStructure.bos.level)} y2={y(marketStructure.bos.level)} stroke="#e8c15c" strokeWidth="1.8" strokeDasharray="8 3"/><text x="36" y={y(marketStructure.bos.level)-5} fill="#e8c15c" fontSize="11">BOS {marketStructure.bos.direction}</text></>}{marketStructure.choch&&<><line x1="30" x2="870" y1={y(marketStructure.choch.level)} y2={y(marketStructure.choch.level)} stroke="#bc8cff" strokeWidth="1.8" strokeDasharray="3 3"/><text x="36" y={y(marketStructure.choch.level)-5} fill="#bc8cff" fontSize="11">CHoCH {marketStructure.choch.direction}</text></>}{crosshair&&<g pointerEvents="none"><line x1={crosshair.x} x2={crosshair.x} y1="0" y2="330" stroke="#e5edf5" strokeDasharray="3 3" opacity=".8"/><line x1="0" x2="900" y1={crosshair.y} y2={crosshair.y} stroke="#e5edf5" strokeDasharray="3 3" opacity=".8"/><text x={Math.min(760,Math.max(35,crosshair.x+8))} y="18" fill="#e5edf5" fontSize="12">{values[crosshair.index]?.time?new Date(values[crosshair.index].time).toLocaleString('en-GB',{timeZone:'UTC'}):'—'} · {price(crosshair.price)}</text></g>}{quote&&<><line x1="30" x2="870" y1={y(quote.bid)} y2={y(quote.bid)} stroke="#42a5f5" strokeWidth="1.2" strokeDasharray="6 4"/><line x1="30" x2="870" y1={y(quote.ask)} y2={y(quote.ask)} stroke="#f2b84b" strokeWidth="1.2" strokeDasharray="6 4"/><line x1="30" x2="870" y1={y(quote.price)} y2={y(quote.price)} stroke="#ffffff" strokeWidth="1" strokeDasharray="2 4"/></>}{signalOverlay&&<>{Number.isFinite(signalOverlay.entry)&&<line x1="30" x2="870" y1={y(signalOverlay.entry)} y2={y(signalOverlay.entry)} stroke="#e6bd58" strokeWidth="1.5"/>}{Number.isFinite(signalOverlay.stop_loss)&&<line x1="30" x2="870" y1={y(signalOverlay.stop_loss)} y2={y(signalOverlay.stop_loss)} stroke="#f16d76" strokeWidth="1.5" strokeDasharray="5 3"/>}{(signalOverlay.take_profits||[]).slice(0,3).map((tp,index)=>Number.isFinite(tp.price)&&<line key={'tp-'+index} x1="30" x2="870" y1={y(tp.price)} y2={y(tp.price)} stroke="#20ce8a" strokeWidth="1.2" strokeDasharray="5 3"/>)}</>}{indicators.ema&&<>{[['ema_9','#f3c969'],['ema_20','#61b9ff'],['ema_50','#d78cff'],['ema_100','#ff9666'],['ema_200','#dce6ef']].map(([key,color])=><polyline key={key} points={indicatorPath(key)} fill="none" stroke={color} strokeWidth={key==='ema_200'?2.4:1.5}/>)}</>}{indicators.bb&&<><polyline points={indicatorPath('bb_upper')} fill="none" stroke="#ad8bdb" strokeWidth="1.3" strokeDasharray="4 3"/><polyline points={indicatorPath('bb_middle')} fill="none" stroke="#ad8bdb" strokeWidth="1" opacity=".65"/><polyline points={indicatorPath('bb_lower')} fill="none" stroke="#ad8bdb" strokeWidth="1.3" strokeDasharray="4 3"/></>}</svg><div className="chart-x-axis">{values.length? [values[0],values[Math.floor(values.length*.25)],values[Math.floor(values.length*.5)],values[Math.floor(values.length*.75)],values[values.length-1]].filter(Boolean).map((c,i)=><span key={c.time+'-'+i}>{new Date(c.time).toLocaleTimeString('en-GB', {timeZone:'UTC',hour:'2-digit',minute:'2-digit'})}</span>):<span>Chart will appear when MT5 data is available</span>}</div></div>
   {indicators.volume&&values.length>0&&<div className="volume-bars"><span>TICK VOLUME · MT5</span>{values.slice(-40).map(c=><i key={c.time} style={{height:(12+Math.min(58,c.tick_volume/Math.max(...values.slice(-40).map(x=>x.tick_volume),1)*58))+'px',background:c.close>=c.open?'#20b982':'#b75c65'}}/>)}</div>}
   {indicators.rsi&&<div className="chart-indicator-row"><span>RSI (14)</span><b>{Number.isFinite(latestIndicators?.rsi_14)?latestIndicators.rsi_14.toFixed(2):'Warming up / unavailable'}</b><div><i style={{width:(Number.isFinite(latestIndicators?.rsi_14)?latestIndicators.rsi_14:0)+'%'}}/></div><small>{indicatorStatus==='ok'?'Calculated from MT5 candles · Wilder RSI':'Waiting for sufficient MT5 history'}</small></div>}{indicators.macd&&<div className="chart-indicator-row"><span>MACD (12 / 26 / 9)</span><b>{Number.isFinite(latestIndicators?.macd)?price(latestIndicators.macd):'—'} · Signal {Number.isFinite(latestIndicators?.macd_signal)?price(latestIndicators.macd_signal):'—'}</b><small>Histogram: {Number.isFinite(latestIndicators?.macd_histogram)?price(latestIndicators.macd_histogram):'Insufficient history'}</small></div>}{indicators.adx&&<div className="chart-indicator-row"><span>ADX (14)</span><b>{Number.isFinite(latestIndicators?.adx_14)?latestIndicators.adx_14.toFixed(2):'Warming up / unavailable'}</b><small>+DI {Number.isFinite(latestIndicators?.plus_di_14)?latestIndicators.plus_di_14.toFixed(2):'—'} · −DI {Number.isFinite(latestIndicators?.minus_di_14)?latestIndicators.minus_di_14.toFixed(2):'—'}</small></div>}{indicators.vwap&&<div className="chart-indicator-row"><span>VWAP</span><b>{Number.isFinite(latestIndicators?.vwap)?price(latestIndicators.vwap):'Unavailable'}</b><small>{latestIndicators?.vwap!=null?'Broker real-volume VWAP':'VWAP hidden: reliable real_volume is not available from this broker feed.'}</small></div>}
   {(indicators.ema||indicators.bb)&&<div className="chart-indicator-row"><span>Latest technical values</span><b>{indicatorStatus==='ok'?'MT5 calculated':'Indicators warming up'}</b><small>EMA 9: {Number.isFinite(latestIndicators?.ema_9)?price(latestIndicators.ema_9):'—'} · EMA 20: {Number.isFinite(latestIndicators?.ema_20)?price(latestIndicators.ema_20):'—'}</small><small>ATR 14: {Number.isFinite(latestIndicators?.atr_14)?price(latestIndicators.atr_14):'—'} · BB upper/lower: {Number.isFinite(latestIndicators?.bb_upper)?price(latestIndicators.bb_upper)+' / '+price(latestIndicators.bb_lower):'—'}</small></div>}
   {showSettings&&<div className="chart-settings-grid">{Object.entries({ema:'EMA 9 / 20 / 50 / 100 / 200',volume:'Tick Volume',rsi:'RSI (14)',bb:'Bollinger Bands',macd:'MACD (12 / 26 / 9)',adx:'ADX (14)',vwap:'VWAP (real volume only)'}).map(([key,label])=><div className="setting-row" key={key}><strong>{label}</strong><Switch label={label} value={indicators[key]} onChange={v=>setIndicators(old=>({...old,[key]:v}))}/></div>)}</div>}
  </Panel>
  <div className="page-two-col"><Panel title="Latest MT5 Candle" icon={Activity}>{latest?<><div className="connection-row"><span>Time (UTC)</span><b>{new Date(latest.time).toLocaleString('en-GB',{timeZone:'UTC'})}</b></div><div className="connection-row"><span>Open / Close</span><b>{price(latest.open)} / {price(latest.close)}</b></div><div className="connection-row"><span>High / Low</span><b>{price(latest.high)} / {price(latest.low)}</b></div><div className="connection-row"><span>Tick volume / Spread</span><b>{latest.tick_volume} / {latest.spread}</b></div><div className="connection-row"><span>Candle close</span><b>{latest.is_closed?'Confirmed close':'Forming · not closed'}</b></div><div className="connection-row"><span>Bid / Ask / Spread</span><b>{quote?price(quote.bid)+' / '+price(quote.ask)+' / '+price(quote.spread):'Quote unavailable'}</b></div><div className="connection-row"><span>Tick timestamp (UTC)</span><b>{quote?.time?new Date(quote.time).toLocaleString('en-GB',{timeZone:'UTC'}):'—'}</b></div></>:<p className="muted">{feedMessage}</p>}</Panel><Panel title="Chart Feed & Connection" icon={Zap}><div className="connection-row"><span>Chart data source</span><b className={feedStatus==='live'?'green':'wait'}>{feedStatus==='live'?'MetaTrader 5':feedStatus==='stale'?'Stale candles':'Unavailable'}</b></div><div className="connection-row"><span>MT5 terminal</span><b className={feedStatus==='live'?'green':'red'}>{feedStatus==='live'?'Connected':'Not connected'}</b></div><div className="connection-row"><span>Auto refresh</span><b>Every 500 ms (polling target)</b></div><button className="gold-action" onClick={()=>{setLastUpdated(null);setRefreshNonce(value=>value+1)}}><RefreshCw size={14}/> Refresh feed</button></Panel></div>
  <Disclaimer>Read-only MT5 historical candles. No broker orders are sent. The chart polls the latest MT5 candle every 500 ms when the terminal responds; actual price changes still depend on incoming broker ticks. EMA, RSI, MACD, ATR, ADX, Bollinger Bands and VWAP are calculated from MT5 candle history; VWAP is shown only when broker real-volume data is available. Entry, SL and TP lines are read-only signal overlays.</Disclaimer>
 </div>
}

function AnalysisPage() {
 const [tf,setTf]=useState('M15')
 const [factor,setFactor]=useState('All Factors')
 const [payload,setPayload]=useState(null)
 const [advanced,setAdvanced]=useState(null)
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const apiBase=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 useEffect(()=>{
  const controller=new AbortController()
  let cancelled=false
  const load=async()=>{
   setLoading(true);setError('')
   try{
    const params=new URLSearchParams({symbol:'XAUUSD',timeframe:tf})
    const [signalResponse,advancedResponse]=await Promise.all([
     fetch(apiBase+'/api/v1/signals/latest?'+params,{signal:controller.signal,headers:{Accept:'application/json'}}),
     fetch(apiBase+'/api/v1/strategy/advanced?'+params,{signal:controller.signal,headers:{Accept:'application/json'}}),
    ])
    const [signalData,advancedData]=await Promise.all([signalResponse.json(),advancedResponse.json()])
    if(!signalResponse.ok)throw new Error(signalData.detail||signalData.message||'Signal analysis is unavailable.')
    if(!cancelled){setPayload(signalData);setAdvanced(advancedResponse.ok?advancedData:null);setError(advancedResponse.ok?'':advancedData.detail||advancedData.message||'Advanced strategy context is unavailable.')}
   }catch(e){if(!cancelled&&e.name!=='AbortError'){setPayload(null);setAdvanced(null);setError(e.message||'Backend unavailable.')}}
   finally{if(!cancelled)setLoading(false)}
  }
  load()
  return()=>{cancelled=true;controller.abort()}
 },[tf,apiBase])
 const signal=payload?.signal||{}
 const context=signal.strategy_context||{}
 const indicators=signal.indicators||{}
 const structure=signal.market_structure||{}
 const zones=signal.support_resistance_liquidity||{}
 const mtf=signal.multi_timeframe||{}
 const confluence=signal.confluence||{}
 const price=value=>value==null||value===''||!Number.isFinite(Number(value))?'—':Number(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
 const activeFactors=[
  ['Trend & Structure',structure.trend||structure.direction||'Unavailable'],
  ['Momentum',indicators.rsi_14==null?'Unavailable':'RSI '+Number(indicators.rsi_14).toFixed(2)],
  ['Liquidity',zones.status||'Unavailable'],
  ['Volatility',context.volatility_regime?.label||'Unavailable'],
  ['News Context',context.news_risk?.risk||'Unknown'],
  ['Multi-timeframe',mtf.alignment||'Unknown'],
  ['Weighted Confluence',confluence.direction||'Unknown'],
 ]
 const shown=activeFactors.filter(([name])=>factor==='All Factors'||(factor==='Technical'&&['Trend & Structure','Momentum','Volatility'].includes(name))||(factor==='Structure'&&['Trend & Structure','Liquidity','Multi-timeframe','Weighted Confluence'].includes(name))||(factor==='Risk'&&['Volatility','News Context'].includes(name)))
 return <div className="workspace-page">
  <PageHeading eyebrow="MARKET INTELLIGENCE ENGINE" title="AI Analysis" description="Live, explainable analysis from completed MetaTrader 5 candles" tag={payload?.status==='ok'?'LIVE MT5':'WAITING FOR DATA'}/>
  <Metrics items={[[ 'Market Bias',signal.direction||'WAIT',signal.reason||'No completed-candle assessment','gold'],['Trend Strength',context.trend_strength?.adx_14??'—','ADX 14'],['Volatility',context.volatility_regime?.label||'Unknown','ATR-based regime'],['Confluence',confluence.direction||'Unknown','Weighted technical checklist']]}/>
  <section className="panel page-panel"><div className="analysis-toolbar"><div className="timeframes">{['M1','M5','M15','H1','H4'].map(x=><button key={x} className={tf===x?'selected':''} onClick={()=>setTf(x)}>{x}</button>)}</div><select className="dark-select" value={factor} onChange={e=>setFactor(e.target.value)}><option>All Factors</option><option>Technical</option><option>Structure</option><option>Risk</option></select><span className="muted">XAUUSD · {tf} · {loading?'Refreshing…':'Completed candle'}</span></div></section>
  {error&&<div className="risk-warning">{error}</div>}
  {loading&&!payload?<div className="empty-state">Loading live MT5 analysis…</div>:!payload?<div className="empty-state"><AlertTriangle/><strong>Live analysis unavailable</strong><p>Start the backend and confirm the MT5 terminal and broker feed.</p></div>:<>
   <div className="page-two-col"><Panel title="Technical Breakdown" icon={Activity}><div className="data-row"><span>Direction</span><b>{signal.direction||'WAIT'}</b></div><div className="data-row"><span>Market structure</span><b>{structure.trend||structure.direction||'—'}</b></div><div className="data-row"><span>RSI (14)</span><b>{indicators.rsi_14??'—'}</b></div><div className="data-row"><span>EMA 9 / 21</span><b>{price(indicators.ema_9)} / {price(indicators.ema_21)}</b></div><div className="data-row"><span>ATR 14</span><b>{price(indicators.atr_14)}</b></div><div className="data-row"><span>Entry / SL</span><b>{price(signal.entry)} / {price(signal.stop_loss)}</b></div></Panel><Panel title="Live Analysis Factors" icon={Brain}>{shown.map(([name,value])=><div className="data-row" key={name}><span>{name}</span><b>{String(value).replaceAll('_',' ')}</b></div>)}</Panel></div>
   <div className="page-two-col"><Panel title="Liquidity & Price Zones" icon={Target}><div className="data-row"><span>Support / demand</span><b>{price(zones.support)}</b></div><div className="data-row"><span>Resistance / supply</span><b>{price(zones.resistance)}</b></div><div className="data-row"><span>Liquidity sweep</span><b>{zones.liquidity_sweep?.status||zones.sweep?.status||'Not detected / unavailable'}</b></div><div className="data-row"><span>Premium / Discount</span><b>{signal.premium_discount?.zone||signal.premium_discount?.position||'—'}</b></div></Panel><Panel title="Multi-Timeframe Confirmation" icon={BarChart3}>{['M5','M15','H1','H4'].map(frame=>{const item=mtf.timeframes?.[frame];return <div className="data-row" key={frame}><span>{frame}</span><b>{item?.trend||item?.bias||'Unavailable'} · {item?.ema_bias||'—'}</b></div>})}<div className="data-row"><span>Alignment</span><b>{mtf.alignment||'Unknown'}</b></div></Panel></div>
   <Panel title="Advanced Readiness & Validation" icon={Sparkles}><div className="data-row"><span>Readiness</span><b>{advanced?.readiness?.status||advanced?.status||'Unavailable'}</b></div><div className="data-row"><span>Decision</span><b>{advanced?.readiness?.decision||'WAIT'}</b></div><div className="data-row"><span>News risk</span><b>{context.news_risk?.risk||'Unknown'} · {context.news_risk?.status||'unavailable'}</b></div><p className="muted-paragraph">{advanced?.readiness?.summary||advanced?.message||signal.reason||'No validated assessment available.'}</p><p className="muted-paragraph">Analysis is deterministic and based on broker-provided market data. No AI prediction or broker orders are enabled.</p></Panel>
  </>}
  <Disclaimer>All displayed values come from the local FastAPI analysis endpoints. Missing MT5 or calendar data is shown as unavailable; no sample market values are substituted.</Disclaimer>
 </div>
}
function BotsPage({timeframe='M15'}) {
 const [category,setCategory]=useState('All')
 const [health,setHealth]=useState(null)
 const [result,setResult]=useState(null)
 const [audit,setAudit]=useState([])
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [symbol,setSymbol]=useState('XAUUSD')
 const [tf,setTf]=useState(timeframe)
 const categories=['All','Technical','Structure','Levels','Validation','News','Risk','Execution']
 const loadMeta=useCallback(async()=>{
  try{
   const [h,a]=await Promise.all([fetch(API_BASE_URL+'/api/v1/orchestration/health'),fetch(API_BASE_URL+'/api/v1/orchestration/audit?limit=20')])
   if(h.ok)setHealth(await h.json())
   if(a.ok){const data=await a.json();setAudit(data.items||[])}
  }catch(e){setError('Orchestration API unavailable: '+(e.message||'connection error'))}
 },[])
 useEffect(()=>{loadMeta()},[loadMeta])
 const run=async()=>{
  if(loading)return
  setLoading(true);setError('')
  try{
   const query=new URLSearchParams({symbol,timeframe:tf,strategy_profile:'balanced',timeout_seconds:'1.5'})
   const response=await fetch(API_BASE_URL+'/api/v1/orchestration/run?'+query.toString())
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.message||'Orchestration run failed')
   setResult(data);setAudit(old=>[data,...old.filter(x=>x.run_id!==data.run_id)].slice(0,20))
  }catch(e){setError(e.message||'Unable to run orchestration')}
  finally{setLoading(false)}
 }
 const bots=result?.bots||[]
 const voteColor=v=>v==='BUY'?'green':v==='SELL'?'red':'wait'
 return <div className="workspace-page">
  <PageHeading eyebrow="PHASE 14 · MULTI-BOT INTELLIGENCE" title="Multi-Bot Orchestration" description="Independent analytical workers, weighted evidence, conflict handling and auditable signal-only decisions" tag="READ-ONLY ORCHESTRATION"/>
  <Metrics items={[
   ['Analytical Bots',String(health?.bots?.length??13),'Independent request workers'],
   ['Bot Health',result?bots.filter(x=>x.status==='ok').length+'/'+bots.length:'Not run','Per-run worker status'],
   ['Decision',result?.decision||'—','Conservative consensus'],
   ['Broker Execution','Disabled','No order tools']
  ]}/>
  <Panel title="Run orchestration" icon={Bot} action={<button className="primary-button" onClick={run} disabled={loading}>{loading?'Running 13 bots…':'Run all analytical bots'} <ArrowUpRight size={14}/></button>}>
   <div className="toolbar-row">
    <label>Symbol <select value={symbol} onChange={e=>setSymbol(e.target.value)}><option>XAUUSD</option><option>XAGUSD</option><option>USOIL</option></select></label>
    <label>Timeframe <select value={tf} onChange={e=>setTf(e.target.value)}>{MT5_SUPPORTED_TIMEFRAMES.map(x=><option key={x}>{x}</option>)}</select></label>
    <span className="muted">Balanced profile · 1.5s per-worker deadline</span>
   </div>
   {error&&<p className="risk-warning">{error}</p>}
   {result&&<div className="master-control-wide"><div><strong>Final decision: <span className={voteColor(result.decision)}>{result.decision}</span></strong><p>{result.warnings?.join(' · ')||'No orchestration warnings reported.'}</p><small>Run {result.run_id} · {result.audit?.total_duration_ms??'—'} ms · confidence agreement {result.confidence}%</small></div><div className="master-control-actions"><span className={result.decision==='WAIT'?'wait':'live'}>{result.decision==='WAIT'?'NO TRADE':'CONSENSUS'}</span></div></div>}
  </Panel>
  <Panel title="Independent bot results" icon={Brain}>
   {!result?<p className="muted-paragraph">Run orchestration to inspect each worker's vote, evidence, warnings, execution time and health. Health registry reports configured workers, not background daemons.</p>:
   <div className="agent-grid">{bots.map(bot=><article className="agent-card rich-agent" key={bot.bot_id}>
    <div className="agent-card-top"><span className="agent-index">{String(bot.bot_id).toUpperCase()}</span><span className={bot.status==='ok'?'green':bot.status==='timeout'||bot.status==='error'?'red':'wait'}>{bot.status}</span></div>
    <strong>{bot.bot_name}</strong><p>Vote: <b className={voteColor(bot.vote)}>{bot.vote}</b> · {bot.confidence}% · weight {bot.weight}</p>
    <div className="agent-detail"><b>Evidence</b><br/>{(bot.evidence||[]).join(' · ')||'No evidence'}<br/><br/><b>Warnings</b><br/>{(bot.warnings||[]).join(' · ')||'None'}<br/><br/>Execution: {bot.duration_ms} ms</div>
   </article>)}</div>}
  </Panel>
  {result&&<Panel title="Conflicting opinions & weighted aggregation" icon={SlidersHorizontal}>
   <Metrics items={[
    ['BUY weighted vote',Number(result.audit?.weighted_votes?.BUY||0).toFixed(2),'Weight × confidence'],
    ['SELL weighted vote',Number(result.audit?.weighted_votes?.SELL||0).toFixed(2),'Weight × confidence'],
    ['Directional bots',String(result.audit?.eligible_directional_bots?.length||0),'Minimum 4 required'],
    ['Vote margin',Math.abs((result.audit?.weighted_votes?.BUY||0)-(result.audit?.weighted_votes?.SELL||0)).toFixed(2),'Minimum normalized margin 15%']
   ]}/>
   <p className="muted-paragraph">Decision policy: baseline WAIT cannot be upgraded; measured risk or validation veto suppresses directional output; at least four independent directional votes, 60% winner share and 15% normalized margin are required.</p>
   <pre className="agent-detail">{JSON.stringify(result.audit,null,2)}</pre>
  </Panel>}
  <Panel title="Orchestration audit trail" icon={Clock3}>
   {audit.length===0?<p className="muted-paragraph">No orchestration runs recorded yet.</p>:<div className="table-scroll"><table className="data-table"><thead><tr><th>Time (UTC)</th><th>Symbol</th><th>TF</th><th>Decision</th><th>Confidence</th><th>Run ID</th></tr></thead><tbody>{audit.map(x=><tr key={x.run_id}><td>{x.created_at}</td><td>{x.symbol}</td><td>{x.timeframe}</td><td className={voteColor(x.decision)}>{x.decision}</td><td>{x.confidence}%</td><td>{x.run_id}</td></tr>)}</tbody></table></div>}
  </Panel>
  <section className="panel page-panel"><div className="panel-heading"><b><Bot size={15} className="gold-text"/> Bot registry</b><span className="muted">Configured workers · not persistent daemons</span></div><div className="bot-category-tabs">{categories.map(c=><button key={c} className={category===c?'active':''} onClick={()=>setCategory(c)}>{c}</button>)}</div><div className="agent-grid">{(health?.bots||[]).filter(x=>category==='All'||(category==='Technical'&&['trend','indicator','volatility'].includes(x.bot_id))||(category==='Structure'&&['structure','liquidity','ob_fvg'].includes(x.bot_id))||(category==='Levels'&&['entry_exit'].includes(x.bot_id))||(category==='Validation'&&['mtf','validation'].includes(x.bot_id))||(category==='News'&&x.bot_id==='news')||(category==='Risk'&&['risk','portfolio'].includes(x.bot_id))||(category==='Execution'&&x.bot_id==='entry_exit')).map((bot,i)=><article className="agent-card rich-agent" key={bot.bot_id}><div className="agent-card-top"><span className="agent-index">{String(i+1).padStart(2,'0')}</span><span className="green">REGISTERED</span></div><strong>{bot.name}</strong><p>Weight: {bot.weight} · {bot.worker} worker</p><div className="agent-detail">Independent analysis · isolated errors · deadline controlled</div></article>)}</div></section>
  <Disclaimer>Bot outputs are deterministic analytical opinions, not independent AI models or autonomous trading agents. Weighted confidence is evidence agreement, not a win probability. Missing broker risk measurements force WAIT. All decisions are advisory; broker order execution remains disabled.</Disclaimer>
 </div>
}
function HistoryPage() {
 const [asset,setAsset]=useState('All')
 const [timeframe,setTimeframe]=useState('All')
 const [period,setPeriod]=useState('ALL')
 const [side,setSide]=useState('All')
 const [outcome,setOutcome]=useState('All')
 const [q,setQ]=useState('')
 const [now,setNow]=useState(0)
 const [selected,setSelected]=useState(null)
 const [journalNotes,setJournalNotes]=useState('')
 const [setupQuality,setSetupQuality]=useState('')
 const [entryReview,setEntryReview]=useState('')
 const [exitReview,setExitReview]=useState('')
 const [journalSaving,setJournalSaving]=useState(false)
 const [journalMessage,setJournalMessage]=useState('')
 const [journalError,setJournalError]=useState('')
 const [items,setItems]=useState([])
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const apiBase=API_BASE_URL
 useEffect(()=>{
  const controller=new AbortController()
  const load=async()=>{
   try{
    setLoading(true)
    const response=await fetch(apiBase+'/api/v1/signals/history?limit=500',{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok) throw new Error(data.detail||'Signal history request failed.')
    setItems(Array.isArray(data.items)?data.items:[])
    setNow(Date.now())
    setError('')
   }catch(err){if(err.name!=='AbortError')setError(err.message||'Could not load signal history.')}
   finally{if(!controller.signal.aborted)setLoading(false)}
  }
  load()
  const timer=setInterval(load,30000)
  return ()=>{controller.abort();clearInterval(timer)}
 },[apiBase])
 const openSignal=signal=>{
  setSelected(signal)
  setJournalNotes(signal.journal_notes||'')
  setSetupQuality(signal.setup_quality==null?'':String(signal.setup_quality))
  setEntryReview(signal.entry_review||'')
  setExitReview(signal.exit_review||'')
  setJournalMessage('')
  setJournalError('')
 }
 const saveJournal=async()=>{
  if(!selected)return
  setJournalSaving(true);setJournalMessage('');setJournalError('')
  try{
   const response=await fetch(apiBase+'/api/v1/signals/history/'+selected.id+'/journal',{
    method:'PATCH',
    headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({
     journal_notes:journalNotes,
     setup_quality:setupQuality===''?null:Number(setupQuality),
     entry_review:entryReview,
     exit_review:exitReview
    })
   })
   const data=await response.json()
   if(!response.ok)throw new Error(data.detail||'Could not save journal entry.')
   setSelected(data.item)
   setItems(previous=>previous.map(item=>item.id===data.item.id?data.item:item))
   setJournalMessage('Journal entry saved successfully.')
  }catch(err){setJournalError(err.message||'Journal save failed.')}
  finally{setJournalSaving(false)}
 }
 const cutoff=period==='24H'?now-86400000:period==='7D'?now-7*86400000:period==='30D'?now-30*86400000:period==='90D'?now-90*86400000:0
 const filtered=useMemo(()=>items.filter(s=>{
  const direction=s.direction||'WAIT'
  const status=s.outcome||'no_trade'
  const stamp=Date.parse(s.candle_time)
  const matchesPeriod=!cutoff||(Number.isFinite(stamp)&&stamp>=cutoff)
  const matchesOutcome=outcome==='All'||status===outcome
  return matchesPeriod&&(asset==='All'||s.symbol===asset)&&(timeframe==='All'||s.timeframe===timeframe)&&(side==='All'||direction===side)&&matchesOutcome&&(!q||[s.id,s.symbol,s.timeframe,direction,status,s.reason].join(' ').toLowerCase().includes(q.toLowerCase()))
 }),[items,asset,timeframe,cutoff,side,outcome,q])
 const fmt=value=>value===null||value===undefined?'—':Number(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
 const rows=filtered.map(s=>[s.id,new Date(s.candle_time).toLocaleString(),s.symbol,s.timeframe,s.direction,fmt(s.entry),fmt(s.stop_loss),fmt(s.take_profit_1),s.outcome.toUpperCase(),s.pnl_points===null?'—':(s.pnl_points>0?'+':'')+fmt(s.pnl_points)+' pts',String(s.confidence)+'%'])
 const wins=filtered.filter(s=>s.outcome==='win').length
 const losses=filtered.filter(s=>s.outcome==='loss').length
 const ratedItems=filtered.filter(s=>Number.isInteger(s.setup_quality)&&s.setup_quality>=1&&s.setup_quality<=5)
 const averageSetupQuality=ratedItems.length? ratedItems.reduce((sum,s)=>sum+s.setup_quality,0)/ratedItems.length:null
 const exportRows=[['ID','Candle time','Symbol','Timeframe','Direction','Entry','Stop loss','TP1','Outcome','P/L points','Checklist score','Setup quality','Journal notes','Entry review','Exit review'],...filtered.map(s=>[s.id,s.candle_time,s.symbol,s.timeframe,s.direction,s.entry??'',s.stop_loss??'',s.take_profit_1??'',s.outcome,s.pnl_points??'',s.confidence??'',s.setup_quality??'',s.journal_notes||'',s.entry_review||'',s.exit_review||''])]
 const journalExportRows=[['Signal ID','Candle time','Symbol','Timeframe','Direction','Outcome','Setup quality','Journal notes','Entry review','Exit review'],...filtered.filter(s=>s.journal_notes||s.entry_review||s.exit_review||s.setup_quality!=null).map(s=>[s.id,s.candle_time,s.symbol,s.timeframe,s.direction,s.outcome,s.setup_quality??'',s.journal_notes||'',s.entry_review||'',s.exit_review||''])]
 const qualityRows=[1,2,3,4,5].map(rating=>{
  const group=ratedItems.filter(s=>s.setup_quality===rating)
  const done=group.filter(s=>s.outcome==='win'||s.outcome==='loss')
  const won=done.filter(s=>s.outcome==='win').length
  const netPoints=done.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
  const rs=done.map(s=>{const risk=Math.abs(Number(s.entry)-Number(s.stop_loss));return risk>0?Number(s.pnl_points)/risk:null}).filter(value=>value!==null&&Number.isFinite(value))
  return [rating+'/5',String(group.length),String(done.length),done.length?(won/done.length*100).toFixed(1)+'%':'—',fmt(netPoints),rs.length?(rs.reduce((sum,value)=>sum+value,0)).toFixed(2)+'R':'—']
 })
 const bestQuality=[...qualityRows].filter(row=>Number(row[2])>0).sort((a,b)=>Number(b[3].replace('%','')||0)-Number(a[3].replace('%','')||0))
 const qualityBest=bestQuality.length?bestQuality[0][0]:'—'
 return <div className="workspace-page">
  <PageHeading eyebrow="SIGNAL AUDIT TRAIL" title="Signal History" description="Persisted rule-based assessments and TP1/SL outcomes from the backend" tag="LIVE DATABASE"/>
  <Metrics items={[[ 'Filtered Assessments',String(filtered.length),'Matching saved records'],['TP1 Wins',String(wins),'Resolved outcomes'],['SL Losses',String(losses),'Resolved outcomes'],['Pending Setups',String(filtered.filter(s=>s.outcome==='pending').length),'Awaiting TP1 or SL'],['Rated Setups',String(ratedItems.length),'Journal quality ratings'],['Average Setup Quality',averageSetupQuality===null?'—':averageSetupQuality.toFixed(2)+'/5','Rated signals only']]}/>
  <Panel title="Setup Quality Analysis" icon={BarChart3}>
   <p className="muted-paragraph">Compares manually rated setups with their recorded TP1/SL outcomes. Descriptive only; small samples can be misleading.</p>
   <div className="data-row"><span>Highest win-rate rating (closed outcomes)</span><b>{qualityBest}</b></div>
   <DataTable headers={['Rating','Rated','Closed','Win Rate','Net P/L','Net R']} rows={qualityRows}/>
   {ratedItems.length===0&&<div className="empty-state">Rate setups in the journal editor to build this analysis.</div>}
  </Panel>
  <section className="panel page-panel">
   <div className="history-filters">
    <label><span>PERIOD</span><select className="dark-select" value={period} onChange={e=>setPeriod(e.target.value)}>{['24H','7D','30D','90D','ALL'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label><span>TIMEFRAME</span><select className="dark-select" value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['All','M1','M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label><span>ASSET</span><select className="dark-select" value={asset} onChange={e=>setAsset(e.target.value)}>{['All','XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label><span>DIRECTION</span><select className="dark-select" value={side} onChange={e=>setSide(e.target.value)}>{['All','BUY','SELL','WAIT'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label><span>OUTCOME</span><select className="dark-select" value={outcome} onChange={e=>setOutcome(e.target.value)}>{['All','pending','win','loss','no_trade'].map(x=><option key={x} value={x}>{x==='All'?'All':x.replace('_',' ').toUpperCase()}</option>)}</select></label>
    <label className="history-search"><span>SEARCH RECORDS</span><div><Search size={14}/><input value={q} onChange={e=>setQ(e.target.value)} placeholder="ID, symbol, reason..."/></div></label>
    <ExportButton rows={exportRows} filename="gold-ai-signal-history.csv"/>
    <ExportButton rows={journalExportRows} filename="gold-ai-trade-journal.csv"/>
   </div>
   <div className="history-result-count">{loading?'Loading saved records…':error?'History unavailable': 'Showing '+filtered.length+' of '+items.length+' saved records'}</div>
   {error&&<div className="risk-warning">{error} Check that the FastAPI backend is running.</div>}
   {!loading&&!error&&<><DataTable headers={['Signal ID','Candle Time','Asset','TF','Side','Entry','SL','TP1','Outcome','P/L','Score']} rows={rows.map((r,i)=>[<button key={filtered[i].id} className="table-link" onClick={()=>openSignal(filtered[i])}>{r[0]}</button>,...r.slice(1)])}/>{filtered.length===0&&<div className="empty-state"><Search/><strong>No saved signals match</strong><p>Generate a backend assessment or change your filters.</p></div>}</>}
  </section>
  {selected&&<Panel title={'Signal details · #'+selected.id} icon={Target} action={<button className="text-action" onClick={()=>setSelected(null)}>Close</button>}><div className="detail-grid">{[['Asset',selected.symbol],['Direction',selected.direction],['Timeframe',selected.timeframe],['Candle time',new Date(selected.candle_time).toLocaleString()],['Entry',fmt(selected.entry)],['Stop Loss',fmt(selected.stop_loss)],['Take Profit 1',fmt(selected.take_profit_1)],['Exit price',fmt(selected.exit_price)],['Resolved candle',selected.resolved_candle_time?new Date(selected.resolved_candle_time).toLocaleString():'—'],['Outcome',selected.outcome],['P/L points',selected.pnl_points===null?'—':fmt(selected.pnl_points)],['R multiple',selected.entry!=null&&selected.stop_loss!=null&&Number(selected.entry)!==Number(selected.stop_loss)&&selected.pnl_points!=null?(Number(selected.pnl_points)/Math.abs(Number(selected.entry)-Number(selected.stop_loss))).toFixed(2)+'R':'—'],['Checklist score',selected.confidence+'%'],['Reason',selected.reason||'—'],['Method',selected.method||'—'],['Indicators',JSON.stringify(selected.indicators||{})]].map(x=><div key={x[0]}><span>{x[0]}</span><b>{x[1]}</b></div>)}</div></Panel>}
  {selected&&<Panel title="Trade Journal · Personal Review" icon={Target}>
   <p className="muted-paragraph">Record your observations for this signal. These notes do not change the recorded TP1/SL outcome or place broker orders.</p>
   <div className="backtest-controls">
    <label className="field-label">Setup quality<select className="dark-select" value={setupQuality} onChange={e=>setSetupQuality(e.target.value)}><option value="">Not rated</option>{[1,2,3,4,5].map(value=><option key={value} value={value}>{value} / 5</option>)}</select></label>
   </div>
   <label className="field-label">Journal notes<textarea className="journal-textarea" rows="3" maxLength="2000" value={journalNotes} onChange={e=>setJournalNotes(e.target.value)} placeholder="What did you observe before and during this setup?"/></label>
   <div className="page-two-col">
    <label className="field-label">Entry review<textarea className="journal-textarea" rows="3" maxLength="1000" value={entryReview} onChange={e=>setEntryReview(e.target.value)} placeholder="Was the entry aligned with your plan?"/></label>
    <label className="field-label">Exit review<textarea className="journal-textarea" rows="3" maxLength="1000" value={exitReview} onChange={e=>setExitReview(e.target.value)} placeholder="What went well or what would you improve?"/></label>
   </div>
   <div className="panel-heading"><span className="muted">{journalNotes.length}/2000 notes · entry/exit reviews up to 1000 characters each</span><button className="gold-action" onClick={saveJournal} disabled={journalSaving}>{journalSaving?'Saving…':'Save journal entry'}</button></div>
   {journalError&&<div className="risk-warning">{journalError}</div>}
   {journalMessage&&<div className="risk-success">{journalMessage}</div>}
  </Panel>}
  <Disclaimer>Records are read from the local SQLite signal-history database. BUY/SELL setups are technical assessments only; no broker order is placed. P/L is price points, not account-currency money.</Disclaimer>
 </div>
}

function PerformancePage() {
 const [period,setPeriod]=useState('7D')
 const [asset,setAsset]=useState('All Assets')
 const [timeframe,setTimeframe]=useState('All')
 const [items,setItems]=useState([])
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const [now,setNow]=useState(0)
 const apiBase=API_BASE_URL
 useEffect(()=>{
  const controller=new AbortController()
  const load=async()=>{
   try{
    setLoading(true)
    const response=await fetch(apiBase+'/api/v1/signals/history?limit=500',{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok) throw new Error(data.detail||'Performance history request failed.')
    setItems(Array.isArray(data.items)?data.items:[])
    setNow(Date.now())
    setError('')
   }catch(err){if(err.name!=='AbortError')setError(err.message||'Could not load performance data.')}
   finally{if(!controller.signal.aborted)setLoading(false)}
  }
  load()
  const timer=setInterval(load,30000)
  return ()=>{controller.abort();clearInterval(timer)}
 },[apiBase])
 const cutoff=period==='24H'?now-86400000:period==='7D'?now-7*86400000:period==='30D'?now-30*86400000:period==='90D'?now-90*86400000:0
 const periodRows=items.filter(s=>{const time=Date.parse(s.candle_time);return !cutoff||(Number.isFinite(time)&&time>=cutoff)})
 const filtered=periodRows.filter(s=>(asset==='All Assets'||s.symbol===asset)&&(timeframe==='All'||s.timeframe===timeframe))
 const closed=filtered.filter(s=>s.outcome==='win'||s.outcome==='loss')
 const wins=closed.filter(s=>s.outcome==='win')
 const losses=closed.filter(s=>s.outcome==='loss')
 const net=closed.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
 const grossProfit=wins.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
 const grossLoss=Math.abs(losses.reduce((sum,s)=>sum+Number(s.pnl_points||0),0))
 const winRate=closed.length?(wins.length/closed.length)*100:0
 const profitFactor=grossLoss?grossProfit/grossLoss:(grossProfit?null:0)
 const chronological=[...closed].sort((a,b)=>Date.parse(a.candle_time)-Date.parse(b.candle_time))
 const equity=chronological.reduce((values,s)=>[...values,(values.length?values[values.length-1]:0)+Number(s.pnl_points||0)],[])
 const maxDrawdown=equity.reduce((state,value)=>{const peak=Math.max(state.peak,value);return {peak,drawdown:Math.max(state.drawdown,peak-value)}},{peak:0,drawdown:0}).drawdown
 const rTrades=chronological.map(s=>{
  const risk=Math.abs(Number(s.entry)-Number(s.stop_loss))
  return {direction:s.direction,risk,r:Number(s.pnl_points)/risk}
 }).filter(t=>Number.isFinite(t.r)&&Number.isFinite(t.risk)&&t.risk>0)
 const rValues=rTrades.map(t=>t.r)
 const avgR=rValues.length?rValues.reduce((sum,value)=>sum+value,0)/rValues.length:null
 const grossProfitR=rValues.filter(value=>value>0).reduce((sum,value)=>sum+value,0)
 const grossLossR=Math.abs(rValues.filter(value=>value<0).reduce((sum,value)=>sum+value,0))
 const profitFactorR=grossLossR?grossProfitR/grossLossR:(grossProfitR?null:0)
 const maxDrawdownR=rValues.reduce((state,value)=>{
  const cumulative=state.cumulative+value
  const peak=Math.max(state.peak,cumulative)
  return {cumulative,peak,drawdown:Math.max(state.drawdown,peak-cumulative)}
 },{cumulative:0,peak:0,drawdown:0}).drawdown
 const buyR=rTrades.filter(t=>t.direction==='BUY')
 const sellR=rTrades.filter(t=>t.direction==='SELL')
 const rWinRate=trades=>trades.length?trades.filter(t=>t.r>0).length/trades.length*100:null
 const monthlyMap=new Map()
 filtered.forEach(s=>{
  const stamp=Date.parse(s.candle_time)
  if(!Number.isFinite(stamp))return
  const month=new Date(stamp).toISOString().slice(0,7)
  if(!monthlyMap.has(month))monthlyMap.set(month,{assessments:0,closed:0,wins:0,net:0,netR:0,rCount:0})
  const row=monthlyMap.get(month)
  row.assessments+=1
  if(s.outcome==='win'||s.outcome==='loss'){
   row.closed+=1
   if(s.outcome==='win')row.wins+=1
   row.net+=Number(s.pnl_points||0)
   const risk=Math.abs(Number(s.entry)-Number(s.stop_loss))
   const r=Number(s.pnl_points)/risk
   if(Number.isFinite(r)&&risk>0){row.netR+=r;row.rCount+=1}
  }
 })
 const fmt=value=>(value<0?'-':'')+Math.abs(value).toFixed(2)+' pts'
 const monthlyRows=[...monthlyMap.entries()].sort((a,b)=>b[0].localeCompare(a[0])).map(([month,row])=>[month,String(row.assessments),String(row.closed),row.closed?(row.wins/row.closed*100).toFixed(1)+'%':'—',fmt(row.net),row.rCount?row.netR.toFixed(2)+'R':'—'])
 const sideRows=['BUY','SELL'].map(direction=>{
  const trades=rTrades.filter(t=>t.direction===direction)
  const outcomes=closed.filter(s=>s.direction===direction)
  const sideWins=outcomes.filter(s=>s.outcome==='win').length
  const sideNet=outcomes.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
  const sideR=trades.reduce((sum,t)=>sum+t.r,0)
  return [direction,String(outcomes.length),outcomes.length?(sideWins/outcomes.length*100).toFixed(1)+'%':'—',trades.length?(sideR/trades.length).toFixed(2)+'R':'—',fmt(sideNet)]
 })
 const chartValues=[0,...equity]
 const minValue=Math.min(...chartValues),maxValue=Math.max(...chartValues)
 const span=Math.max(1,maxValue-minValue)
 const path=chartValues.map((v,i)=>(i?'L':'M')+(i*600/Math.max(1,chartValues.length-1))+' '+(165-((v-minValue)/span)*130)).join(' ')
 const assetRows=['XAUUSD','XAGUSD','USOIL'].filter(x=>asset==='All Assets'||asset===x).map(symbol=>{
  const rows=filtered.filter(s=>s.symbol===symbol)
  const done=rows.filter(s=>s.outcome==='win'||s.outcome==='loss')
  const won=done.filter(s=>s.outcome==='win').length
  const pnl=done.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
  return [symbol,String(rows.length),done.length?((won/done.length)*100).toFixed(1)+'%':'—',fmt(pnl)]
 })
 return <div className="workspace-page">
  <PageHeading eyebrow="TRADING PERFORMANCE LAB" title="Performance" description="Measured TP1/SL outcomes from persisted backend signal assessments" tag="LIVE DATABASE"/>
  <div className="performance-toolbar"><div className="segmented-pills">{['24H','7D','30D','90D','ALL'].map(x=><button key={x} className={period===x?'active':''} onClick={()=>setPeriod(x)}>{x}</button>)}</div><select className="dark-select" value={asset} onChange={e=>setAsset(e.target.value)}><option>All Assets</option><option>XAUUSD</option><option>XAGUSD</option><option>USOIL</option></select><select className="dark-select" value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['All','M1','M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select><span className="muted">{loading?'Loading backend records…':error?'Backend unavailable':filtered.length+' assessments · '+period+' · '+timeframe}</span></div>
  {error&&<div className="risk-warning">{error} Check that the FastAPI backend is running.</div>}
  <Metrics items={[[ 'Win Rate',closed.length?winRate.toFixed(1)+'%':'—',wins.length+' wins / '+losses.length+' losses',winRate>=50&&closed.length?'green':''],['Profit Factor',profitFactor===null?'—':profitFactor.toFixed(2),'Gross profit ÷ gross loss · points'],['Net P/L',fmt(net),'Closed outcomes · price points',net>=0?'green':'red'],['Max Drawdown',fmt(maxDrawdown),'Maximum peak-to-trough decline · price points'],['Avg R Multiple',avgR===null?'—':avgR.toFixed(2)+'R',rTrades.length+' valid closed trades'],['Profit Factor (R)',grossLossR?profitFactorR.toFixed(2):grossProfitR?'∞':'—','Calculated in R multiples'],['Max Drawdown (R)',maxDrawdownR.toFixed(2)+'R','Chronological peak-to-trough R decline'],['Total Assessments',String(filtered.length),closed.length+' closed · '+filtered.filter(s=>s.outcome==='pending').length+' pending']]}/>
  <div className="page-two-col"><Panel title="Cumulative Outcome Curve · Price Points" icon={TrendingUp}><div className="performance-chart">{closed.length?<svg viewBox="0 0 620 190" preserveAspectRatio="none"><defs><linearGradient id="equityFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#20d18d" stopOpacity=".22"/><stop offset="1" stopColor="#20d18d" stopOpacity="0"/></linearGradient></defs><path d={path+' L600 190 L0 190 Z'} fill="url(#equityFill)"/><path d={path} fill="none" stroke="#2cdb98" strokeWidth="3" vectorEffect="non-scaling-stroke"/></svg>:<div className="empty-state"><Activity size={22}/><strong>{loading?'Loading outcomes':'No closed outcomes yet'}</strong><p>Curve appears after later completed MT5 candles hit TP1 or SL.</p></div>}</div><div className="chart-legend"><span>● Cumulative measured price points</span><span>● Not broker account equity</span></div></Panel><Panel title="Win / Loss Distribution" icon={BarChart3}>{closed.length?<><div className="winloss-bar"><i style={{width:winRate+'%'}}/><i style={{width:(100-winRate)+'%'}}/></div><div className="data-row"><span>Winning outcomes</span><b className="green">{wins.length} · {winRate.toFixed(1)}%</b></div><div className="data-row"><span>Losing outcomes</span><b className="red">{losses.length} · {(100-winRate).toFixed(1)}%</b></div></>:<div className="empty-state"><strong>No closed outcomes yet</strong><p>Distribution will appear after TP1 or SL is reached.</p></div>}<div className="data-row"><span>Pending setups</span><b>{filtered.filter(s=>s.outcome==='pending').length}</b></div><div className="data-row"><span>No-trade assessments</span><b>{filtered.filter(s=>s.outcome==='no_trade').length}</b></div></Panel></div>
  <div className="page-two-col"><Panel title="Performance by Asset" icon={Activity}><DataTable headers={['Asset','Assessments','Win Rate','Net P/L']} rows={assetRows}/></Panel><Panel title="Risk & Consistency" icon={ShieldCheck}><div className="data-row"><span>Average winning outcome</span><b className="green">{wins.length?fmt(grossProfit/wins.length):'—'}</b></div><div className="data-row"><span>Average losing outcome</span><b className="red">{losses.length?fmt(-grossLoss/losses.length):'—'}</b></div><div className="data-row"><span>Largest win</span><b>{wins.length?fmt(Math.max(...wins.map(s=>Number(s.pnl_points||0)))):'—'}</b></div><div className="data-row"><span>Largest loss</span><b>{losses.length?fmt(Math.min(...losses.map(s=>Number(s.pnl_points||0)))):'—'}</b></div><div className="data-row"><span>Net R</span><b>{rValues.length?(rValues.reduce((sum,value)=>sum+value,0)).toFixed(2)+'R':'—'}</b></div><div className="data-row"><span>BUY win rate (R)</span><b>{rWinRate(buyR)===null?'—':rWinRate(buyR).toFixed(1)+'%'}</b></div><div className="data-row"><span>SELL win rate (R)</span><b>{rWinRate(sellR)===null?'—':rWinRate(sellR).toFixed(1)+'%'}</b></div><div className="data-row"><span>Consecutive wins</span><b>N/A · sequence not tracked</b></div></Panel></div>
  <div className="page-two-col"><Panel title="BUY vs SELL Performance" icon={BarChart3}><div className="panel-heading"><span className="muted">Filtered closed signal outcomes</span><ExportButton rows={[['Side','Closed','Win Rate','Average R','Net P/L'],...sideRows]} filename="gold-ai-buy-sell-performance.csv"/></div><DataTable headers={['Side','Closed','Win Rate','Average R','Net P/L']} rows={sideRows}/></Panel><Panel title="Monthly Performance Report · UTC" icon={CalendarDays}><div className="panel-heading"><span className="muted">Grouped by UTC candle month</span><ExportButton rows={[['Month','Assessments','Closed','Win Rate','Net P/L points','Net R'],...monthlyRows]} filename="gold-ai-monthly-performance.csv"/></div><DataTable headers={['Month','Assessments','Closed','Win Rate','Net P/L','Net R']} rows={monthlyRows}/>{monthlyRows.length===0&&<div className="empty-state">No monthly records for the selected filters.</div>}</Panel></div>
  <Disclaimer>{error?'Performance data could not be loaded from the backend.':'Metrics use persisted TP1/SL outcomes from the local SQLite database. P/L is price points, not USD/USDT or broker account equity. No sample trades are included.'}</Disclaimer>
 </div>
}
function NewsPage() {
 const [tab,setTab]=useState('Economic Calendar')
 const [impact,setImpact]=useState('All Impact')
 const [currency,setCurrency]=useState('USD')
 const [query,setQuery]=useState('')
 const [calendar,setCalendar]=useState(null)
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const apiBase=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 useEffect(()=>{
  const controller=new AbortController()
  const load=async()=>{
   setLoading(true)
   try{
    const response=await fetch(apiBase+'/api/v1/news/calendar?window_minutes=10080',{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok)throw new Error(data.detail||data.message||'Economic calendar request failed.')
    setCalendar(data)
    setError(data.risk==='unknown'?(data.reason||'Calendar status is unknown; do not assume there is no event.'):'')
   }catch(e){
    if(e.name!=='AbortError'){setCalendar(null);setError(e.message||'Economic calendar is unavailable.')}
   }finally{if(!controller.signal.aborted)setLoading(false)}
  }
  load()
  return ()=>controller.abort()
 },[apiBase])
 const events=calendar?.events||[]
 const filtered=events.filter(e=>(impact==='All Impact'||String(e.impact).toLowerCase()===impact.toLowerCase())&&(currency==='All'||e.currency===currency)&&(!query||String(e.title||'').toLowerCase().includes(query.toLowerCase())))
 const countImpact=level=>events.filter(e=>String(e.impact).toLowerCase()===level).length
 const feedLabel=loading?'LOADING':calendar?.status==='ok'?'CONNECTED':calendar?.status?.toUpperCase()||'UNKNOWN'
 const eventTime=value=>{const date=new Date(value);return Number.isNaN(date.getTime())?String(value||'—'):date.toLocaleString()}
 const refreshCalendar=async()=>{
  setLoading(true);setCalendar(null);setError('')
  try{
   const response=await fetch(apiBase+'/api/v1/news/calendar?window_minutes=10080',{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok)throw new Error(data.detail||data.message||'Economic calendar refresh failed.')
   setCalendar(data)
   setError(data.risk==='unknown'?(data.reason||'Calendar status is unknown; do not assume there is no event.'):'')
  }catch(e){setCalendar(null);setError(e.message||'Economic calendar is unavailable.')}
  finally{setLoading(false)}
 }
 return <div className="workspace-page">
  <PageHeading eyebrow="MACRO & EVENT INTELLIGENCE" title="News & Calendar" description="Verified USD macro releases from the free official-source calendar adapter" tag="SHADOW ANALYSIS"/>
  <Metrics items={[[ 'Events Listed',loading?'—':String(events.length),'Next 7 days'],['High Impact',loading?'—':String(countImpact('high')),'Calendar feed'],['Medium Impact',loading?'—':String(countImpact('medium')),'Calendar feed'],['News Provider',feedLabel,calendar?.provider_health||calendar?.source||'No verified feed response']]}/>
  {events.some(e=>e.impact==='high'&&e.phase!=='after'&&e.minutes_from_candle<=Number(calendar?.pre_event_minutes??30))&&<div className="advanced-error" role="alert"><AlertTriangle size={16}/>High-impact USD event is approaching. Review XAUUSD risk; this warning does not place or block orders.</div>}
  {events.some(e=>e.phase==='after')&&<div className="advanced-subtitle">Post-event monitoring active: recent USD releases are inside the configured post-event window. Review the live ATR volatility regime on the AI Signals page before treating conditions as normal.</div>}
  {calendar?.provider_health&&<p className="advanced-subtitle">Provider health: {calendar.provider_health} · Data freshness: {calendar.age_hours==null?'not supplied':calendar.age_hours+' hours'} · Time basis: UTC · Pre-event window: {calendar.pre_event_minutes??30} min · Post-event window: {calendar.post_event_minutes??30} min</p>}
  <div className="news-page-tabs">{['Economic Calendar','Market News','Event Risk Settings'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>setTab(x)}>{x}</button>)}</div>
  {tab==='Economic Calendar'&&<Panel title="Economic Event Schedule" icon={CalendarDays} action={<button className="chart-tool" onClick={refreshCalendar} disabled={loading}><RefreshCw size={14}/> Refresh</button>}>
   <div className="history-filters"><label><span>IMPACT</span><select className="dark-select" value={impact} onChange={e=>setImpact(e.target.value)}>{['All Impact','High','Medium','Low'].map(x=><option key={x}>{x}</option>)}</select></label><label><span>CURRENCY</span><select className="dark-select" value={currency} onChange={e=>setCurrency(e.target.value)}>{['All','USD'].map(x=><option key={x}>{x}</option>)}</select></label><label className="history-search"><span>SEARCH EVENTS</span><div><Search size={14}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Event name..."/></div></label></div>
   {loading&&<div className="empty-state">Loading verified economic calendar…</div>}
   {error&&<div className="advanced-error" role="alert"><AlertTriangle size={16}/>{error}</div>}
   {!loading&&calendar?.updated_at&&<p className="advanced-subtitle">Feed updated: {eventTime(calendar.updated_at)} · Age: {calendar.age_hours??'—'} hours · Source: <a href={calendar.attribution_url} target="_blank" rel="noreferrer">provider attribution</a></p>}
   <DataTable headers={['Event Time','Countdown / Phase','Country','Currency','Event','Impact','Previous','Forecast','Actual','Source']} rows={filtered.map(e=>[eventTime(e.time),e.phase==='before'?(e.countdown_minutes+' min'):(e.phase==='after'?(Math.abs(e.minutes_from_candle)+' min after'):'At event'),e.country||'US',e.currency,e.title+' · '+(e.event_type||'OTHER'),<span className={'impact-tag '+String(e.impact).toLowerCase()}>{e.impact}</span>,e.previous??'—',e.forecast??'—',e.actual??'—',<a href={e.source_url} target="_blank" rel="noreferrer">{e.agency||'Source'}</a>])}/>
   {!loading&&filtered.length===0&&<div className="empty-state">{calendar?.risk==='unknown'?'No verified event list is available. Unknown does not mean clear.':'No upcoming events match these filters.'}</div>}
  </Panel>}
  {tab==='Market News'&&<Panel title="Market News Feed" icon={Newspaper}><div className="empty-state"><Newspaper size={28}/><strong>Headlines feed not connected</strong><p>The configured calendar provider supplies scheduled macro releases. Live news headlines are a separate feed and are not fabricated when no headline provider is configured.</p></div></Panel>}
  {tab==='Event Risk Settings'&&<Panel title="Pre-event Risk Controls" icon={ShieldAlert}><SettingLine title="Flag high-impact USD events" detail="The Phase 12 event-risk engine flags high-impact USD releases in the configured pre-event window" initial/><SettingLine title="Pause new signals before major releases" detail="Signal engine remains shadow-only; no automatic execution" initial={false}/><SettingLine title="Show post-event volatility warning" detail="Post-event window is surfaced from the calendar; ATR expansion remains a separate completed-candle volatility measurement" initial/><SettingLine title="Require manual confirmation after news" detail="Unknown and medium news risk require manual review" initial/></Panel>}
  <Disclaimer>Calendar events are provider-sourced when the feed is fresh. Stale, unavailable or incomplete data is shown as unknown, never as a clear trading window. Consensus forecasts are not supplied by this integration.</Disclaimer>
 </div>
}
function SettingLine({title,detail,initial=false,value,onChange}) {
 const [localValue,setLocalValue]=useState(initial)
 const active=value===undefined?localValue:value
 const change=onChange||setLocalValue
 return <div className="setting-row"><div><strong>{title}</strong><small>{detail}</small></div><Switch value={active} onChange={change} label={title}/></div>
}

const RISK_STORAGE_KEY = 'gold-ai-risk-calculator-v1'
const DEFAULT_RISK_INPUTS = {balance:'1000',currency:'USD',risk:'1',stop:'6.3',tickValue:'1',dailyLimit:'3',maxDrawdownR:'10',maxPositions:'2'}

function loadRiskInputs() {
 try {
  const saved=JSON.parse(window.localStorage.getItem(RISK_STORAGE_KEY)||'null')
  if(!saved||typeof saved!=='object') return DEFAULT_RISK_INPUTS
  return Object.fromEntries(Object.keys(DEFAULT_RISK_INPUTS).map(key=>[key,typeof saved[key]==='string'?saved[key]:DEFAULT_RISK_INPUTS[key]]))
 } catch { return DEFAULT_RISK_INPUTS }
}

function RiskPage() {
 const [inputs,setInputs]=useState(loadRiskInputs)
 const [saved,setSaved]=useState(false)
 const [symbolSpec,setSymbolSpec]=useState(null)
 const [specLoading,setSpecLoading]=useState(false)
 const [specError,setSpecError]=useState('')
 const [riskMonitor,setRiskMonitor]=useState(null)
 const [monitorLoading,setMonitorLoading]=useState(false)
 const [monitorError,setMonitorError]=useState('')
 const [accountSnapshot,setAccountSnapshot]=useState(null)
 const [accountLoading,setAccountLoading]=useState(false)
 const [accountError,setAccountError]=useState('')
 const [riskAssessment,setRiskAssessment]=useState(null)
 const [assessmentLoading,setAssessmentLoading]=useState(false)
 const [assessmentError,setAssessmentError]=useState('')
 const loadAccountSnapshot=async()=>{
  setAccountLoading(true);setAccountError('')
  try{
   const curve=analytics?.equity_curve||[]
 const curveValues=curve.map(x=>Number(x.cumulative_r)).filter(Number.isFinite)
 const curveMin=Math.min(0,...curveValues),curveMax=Math.max(1,...curveValues)
 const curvePoints=curve.map((x,i)=>{const px=curve.length<2?50:i/(curve.length-1)*700+10;const py=180-((Number(x.cumulative_r)-curveMin)/(curveMax-curveMin||1))*160;return px.toFixed(1)+','+py.toFixed(1)}).join(' ')
 const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
   const response=await fetch(base+'/api/v1/account/snapshot',{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||'Account snapshot request failed.')
   if(data.status!=='ok') throw new Error(data.message||'MT5 account data is unavailable.')
   setAccountSnapshot(data)
  }catch(error){setAccountError(error.message||'Could not load MT5 account snapshot.')}
  finally{setAccountLoading(false)}
 }
 const loadRiskMonitor=async()=>{
  setMonitorLoading(true);setMonitorError('')
  try{
   const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
   const query=new URLSearchParams({risk_per_trade_percent:String(inputs.risk),daily_loss_limit_percent:String(inputs.dailyLimit),max_drawdown_limit_r:String(inputs.maxDrawdownR),max_consecutive_losses:'3'})
   const response=await fetch(base+'/api/v1/risk/monitor?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Risk monitor request failed.')
   setRiskMonitor(data)
  }catch(error){setMonitorError(error.message||'Could not load risk monitor.')}
  finally{setMonitorLoading(false)}
 }

 const loadRiskAssessment=async()=>{
  setAssessmentLoading(true);setAssessmentError('')
  try{
   const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
   const query=new URLSearchParams({risk_percent:String(inputs.risk),daily_limit_percent:String(inputs.dailyLimit),max_concurrent_trades:String(inputs.maxPositions)})
   if(Number(inputs.stop)>0){
    const quoteResponse=await fetch(base+'/api/v1/market-data/tick?symbol=XAUUSD',{headers:{Accept:'application/json'}})
    const quote=await quoteResponse.json()
    if(quoteResponse.ok&&quote.status==='ok'&&!quote.is_stale){
     const entry=Number(quote.price)
     query.set('entry',String(entry))
     query.set('stop_loss',String(entry-Number(inputs.stop)))
     query.set('direction','BUY')
    }
   }
   const response=await fetch(base+'/api/v1/risk/assessment?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.message||'Risk assessment unavailable.')
   setRiskAssessment(data)
  }catch(error){setAssessmentError(error.message||'Could not load risk assessment.')}
  finally{setAssessmentLoading(false)}
 }

 const update=(key,value)=>{setInputs(old=>({...old,[key]:value}));setSaved(false)}
 const loadSymbolSpec=async()=>{
  setSpecLoading(true);setSpecError('')
  try{
   const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
   const response=await fetch(base+'/api/v1/market-data/symbol-specification?symbol=XAUUSD',{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok'||!Number.isFinite(Number(data.value_per_point_per_lot))) throw new Error(data.message||'Broker contract specifications are incomplete.')
   setSymbolSpec(data)
   update('tickValue',String(data.value_per_point_per_lot))
  }catch(error){setSpecError(error.message||'Could not load MT5 contract specifications.')}
  finally{setSpecLoading(false)}
 }
 const balance=Number(inputs.balance),riskPct=Number(inputs.risk),stopDistance=Number(inputs.stop),pointValue=Number(inputs.tickValue)
 const dailyLimit=Number(inputs.dailyLimit),maxDrawdownR=Number(inputs.maxDrawdownR),maxPositions=Number(inputs.maxPositions)
 const validBalance=Number.isFinite(balance)&&balance>0
 const validRisk=Number.isFinite(riskPct)&&riskPct>0&&riskPct<=100
 const validStop=Number.isFinite(stopDistance)&&stopDistance>0
 const validPointValue=Number.isFinite(pointValue)&&pointValue>0
 const validDaily=Number.isFinite(dailyLimit)&&dailyLimit>0&&dailyLimit<=100
 const validMaxDrawdown=Number.isFinite(maxDrawdownR)&&maxDrawdownR>0&&maxDrawdownR<=10000
 const validPositions=Number.isInteger(maxPositions)&&maxPositions>=1&&maxPositions<=20
 const riskCash=validBalance&&validRisk?balance*riskPct/100:0
 const pointSize=Number(symbolSpec?.point)||1
 const stopPoints=symbolSpec?stopDistance/pointSize:stopDistance
 const perLotRisk=validStop&&validPointValue?stopPoints*pointValue:0
 const lots=perLotRisk>0?riskCash/perLotRisk:0
 const volumeStep=Number(symbolSpec?.volume_step)||0
 const volumeMin=Number(symbolSpec?.volume_min)||0
 const volumeMax=Number(symbolSpec?.volume_max)||0
 const brokerLots=volumeStep>0?Math.floor((lots+1e-10)/volumeStep)*volumeStep:0
 const lotDigits=volumeStep>0?Math.min(8,Math.max(0,(String(volumeStep).split('.')[1]||'').length)):2
 const brokerLotValid=Boolean(symbolSpec)&&brokerLots>=volumeMin&&(!volumeMax||brokerLots<=volumeMax)
 const estimatedRoundedRisk=brokerLotValid?brokerLots*perLotRisk:0
 const fmt=value=>inputs.currency+' '+value.toFixed(2)
 const saveInputs=()=>{
  try {window.localStorage.setItem(RISK_STORAGE_KEY,JSON.stringify(inputs));setSaved(true)}
  catch {setSaved(false)}
 }
 return <div className="workspace-page">
  <PageHeading eyebrow="CAPITAL PRESERVATION CENTER" title="Risk Management" description="Calculate planned risk, configure guardrails and keep execution controls transparent"/>
  <Metrics items={[[ 'Account Balance',validBalance?fmt(balance):'Invalid input','User-entered planning value'],['Risk Per Trade',validRisk?riskPct.toFixed(2)+'%':'Invalid input','Must be above 0 and at most 100%'],['Risk Budget',validBalance&&validRisk?fmt(riskCash):'—','Maximum planned loss'],['Indicative Position',validBalance&&validRisk&&validStop&&validPointValue?lots.toFixed(3)+' lots':'—','Requires verified contract specs']]}/>
  <div className="page-two-col"><Panel title="Position Size Calculator" icon={Gauge}><div className="calculator-grid">
   <label className="field-label">Account balance<input type="number" min="0.01" step="any" value={inputs.balance} onChange={e=>update('balance',e.target.value)}/></label>
   <label className="field-label">Account currency<select value={inputs.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label>
   <label className="field-label">Risk per trade (%)<input type="number" min="0.01" max="100" step=".1" value={inputs.risk} onChange={e=>update('risk',e.target.value)}/></label>
   <label className="field-label">Stop distance (price units)<input type="number" min="0.01" step="any" value={inputs.stop} onChange={e=>update('stop',e.target.value)}/></label>
   <label className="field-label">Value per point per lot<input type="number" min="0.000001" step="any" value={inputs.tickValue} onChange={e=>update('tickValue',e.target.value)}/></label>
  </div>
  <div className="backtest-validation-controls"><button className="gold-action" onClick={loadSymbolSpec} disabled={specLoading}>{specLoading?<RefreshCw size={14} className="spin"/>:<RefreshCw size={14}/>} {specLoading?'Reading MT5 specs…':'Load XAUUSD contract specs from MT5'}</button>{symbolSpec&&<span className="muted">MT5 specs loaded · {symbolSpec.currency_profit||'profit currency'} · volume step {symbolSpec.volume_step}</span>}</div>
  {specError&&<p className="risk-warning">{specError}</p>}
  {symbolSpec&&<p className="muted-paragraph">Broker specification: point {symbolSpec.point} · tick size {symbolSpec.trade_tick_size} · tick value {symbolSpec.trade_tick_value} · contract {symbolSpec.contract_size} · volume {symbolSpec.volume_min}–{symbolSpec.volume_max} step {symbolSpec.volume_step}. Profit currency: {symbolSpec.currency_profit||'not supplied'}.</p>}
  {(!validBalance||!validRisk||!validStop||!validPointValue)&&<p className="risk-warning">Enter a positive balance, risk percentage (up to 100%), stop distance and point value to calculate a position size.</p>}
  <div className="risk-result"><span>Maximum planned loss</span><strong>{validBalance&&validRisk?fmt(riskCash):'—'}</strong></div>
  <div className="risk-result"><span>Indicative lot size (unrounded)</span><strong>{validBalance&&validRisk&&validStop&&validPointValue?lots.toFixed(4):'—'}</strong></div>
  {symbolSpec&&<><div className="risk-result"><span>Broker-step lot size (rounded down)</span><strong>{brokerLotValid?brokerLots.toFixed(lotDigits)+' lots':'Below broker minimum / invalid'}</strong></div><div className="risk-result"><span>Estimated risk at broker-step size</span><strong>{brokerLotValid?fmt(estimatedRoundedRisk):'—'}</strong></div></>}
  <p className="muted-paragraph">Formula: risk budget ÷ ((stop distance in price units ÷ MT5 point size) × value per point per lot). When MT5 specifications are loaded, the calculator rounds volume down to the broker step so planned risk is not increased by rounding. Check that account currency matches the broker's profit-currency conversion; the calculator does not fetch your account balance or convert currencies.</p>
  <button className="gold-action" onClick={saveInputs}><CheckCircle2 size={14}/> Save calculator inputs</button>{saved&&<span className="save-confirm">Inputs saved in this browser on this device.</span>}
  </Panel>
   <Panel title="Account Protection Rules" icon={ShieldCheck}>
    <label className="field-label">Daily loss limit (%)<input type="number" min="0.01" max="100" step=".1" value={inputs.dailyLimit} onChange={e=>update('dailyLimit',e.target.value)}/></label>
    <label className="field-label">Maximum historical drawdown (R)<input type="number" min="0.1" max="10000" step=".1" value={inputs.maxDrawdownR} onChange={e=>update('maxDrawdownR',e.target.value)}/></label>
    <label className="field-label">Maximum simultaneous positions<input type="number" min="1" max="20" step="1" value={inputs.maxPositions} onChange={e=>update('maxPositions',e.target.value)}/></label>
    {(!validDaily||!validMaxDrawdown||!validPositions)&&<p className="risk-warning">Daily loss limit must be between 0 and 100%, maximum drawdown must be above 0R, and positions must be a whole number from 1 to 20.</p>}
    <SettingLine title="Daily loss lockout" detail="UI preference only; does not block signals" initial/>
    <SettingLine title="Maximum exposure check" detail="UI preference only; open-position risk is not connected" initial/>
    <SettingLine title="High-impact news filter" detail="Flag event windows for manual review" initial/>
    <SettingLine title="Signal-only mode" detail="Broker execution remains disabled" initial/>
   </Panel></div>
  <Panel title="Live MT5 Account Snapshot · Read Only" icon={Activity}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Fetch balance, equity, floating P/L and margin directly from the currently connected MetaTrader 5 account.</p><button className="gold-action" onClick={loadAccountSnapshot} disabled={accountLoading}>{accountLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {accountLoading?'Reading MT5…':'Refresh live account'}</button></div>
   {accountError&&<p className="risk-warning">{accountError}</p>}
   {accountSnapshot&&<>
    {['balance','equity','floating_profit','daily_realized_pnl','daily_total_pnl'].map((key,index)=>{const labels=['Account balance','Account equity','Floating P/L',"Today's realized P/L (UTC)","Today's realized + floating P/L"];const value=accountSnapshot[key];const formatted=value==null||!Number.isFinite(Number(value))?'Unavailable':(accountSnapshot.currency||'')+' '+Number(value).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});return <div className="risk-result" key={key}><span>{labels[index]}</span><strong>{formatted}</strong></div>})}
    <div className="risk-result"><span>Estimated daily loss %</span><strong>{accountSnapshot.daily_loss_percent_estimate==null?'Unavailable':Number(accountSnapshot.daily_loss_percent_estimate).toFixed(2)+'%'}</strong></div>
    <div className="risk-result"><span>Used / free margin</span><strong>{[accountSnapshot.margin_used,accountSnapshot.free_margin].map(value=>value==null||!Number.isFinite(Number(value))?'Unavailable':Number(value).toFixed(2)).join(' / ')} {accountSnapshot.currency||''}</strong></div>
    <div className="risk-result"><span>Margin level / leverage</span><strong>{accountSnapshot.margin_level_percent==null?'—':Number(accountSnapshot.margin_level_percent).toFixed(2)+'%'} / {accountSnapshot.leverage?('1:'+accountSnapshot.leverage):'—'}</strong></div>
    <p className="muted-paragraph">Server: {accountSnapshot.server||'Not supplied'} · Snapshot: {accountSnapshot.snapshot_time?new Date(accountSnapshot.snapshot_time).toLocaleString():'Not supplied'} · Daily P/L is calculated from MT5 deal history since UTC midnight plus current floating P/L. Starting balance is estimated as current balance minus today's net realized deals. {accountSnapshot.daily_pnl_error?'Deal history warning: '+accountSnapshot.daily_pnl_error:''}</p>
   </>}
   <p className="muted-paragraph">Read-only account information. This panel does not expose account login identifiers and cannot place, modify or close orders.</p>
  </Panel>
  <Panel title="Risk Monitor · Closed Signal Outcomes" icon={ShieldCheck}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Estimate daily loss and historical drawdown from resolved signal outcomes using your configured risk assumptions.</p><button className="gold-action" onClick={loadRiskMonitor} disabled={monitorLoading}>{monitorLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {monitorLoading?'Checking…':'Refresh risk monitor'}</button></div>
   {monitorError&&<p className="risk-warning">{monitorError}</p>}
   {riskMonitor&&<>
    <div className="risk-result"><span>Guardrail status</span><strong className={riskMonitor.guardrail_status==='review_required'?'red':'green'}>{riskMonitor.guardrail_status==='review_required'?'Review required':'Within configured thresholds'}</strong></div>
    <div className="risk-result"><span>Today net outcome</span><strong>{Number(riskMonitor.today?.net_r||0).toFixed(2)}R · estimated loss {Number(riskMonitor.today?.estimated_loss_percent||0).toFixed(2)}%</strong></div>
    <div className="risk-result"><span>Daily loss threshold</span><strong>{riskMonitor.daily_loss_limit_percent}% · {riskMonitor.today?.daily_loss_limit_reached?'Reached':'Not reached'}</strong></div>
    <div className="risk-result"><span>Historical max drawdown</span><strong>{Number(riskMonitor.all_time?.max_drawdown_r||0).toFixed(2)}R / {riskMonitor.max_drawdown_limit_r}R</strong></div>
    <div className="risk-result"><span>Longest loss streak</span><strong>{riskMonitor.all_time?.max_loss_streak??0}</strong></div>
    <div className="risk-result"><span>Current consecutive losses</span><strong className={riskMonitor.all_time?.loss_streak_limit_reached?'red':'green'}>{riskMonitor.all_time?.current_loss_streak??0} / {riskMonitor.max_consecutive_losses_limit} · {riskMonitor.all_time?.loss_streak_limit_reached?'Review threshold reached':'Below threshold'}</strong></div>
    <p className="muted-paragraph">Basis: {riskMonitor.basis}. This is a signal-history estimate, not broker account equity or actual filled trades. Enforcement: {riskMonitor.enforcement}. No signal is blocked and no order lockout is active.</p>
   </>}
  </Panel>
  {(accountSnapshot||riskMonitor)&&<Panel title="Risk Limit Alerts" icon={BellRing}>
   {accountSnapshot?.daily_loss_percent_estimate!=null&&Number.isFinite(Number(accountSnapshot.daily_loss_percent_estimate))?<div className="risk-result"><span>MT5 account daily loss alert (UTC)</span><strong className={Number(accountSnapshot.daily_loss_percent_estimate)>=dailyLimit?'red':'green'}>{Number(accountSnapshot.daily_loss_percent_estimate)>=dailyLimit?'LIMIT REACHED — REVIEW REQUIRED':'Within limit'} · {Number(accountSnapshot.daily_loss_percent_estimate).toFixed(2)}% / {dailyLimit}%</strong></div>:<p className="muted-paragraph">Daily loss alert unavailable until a valid MT5 account snapshot with deal history is loaded.</p>}
   {riskMonitor?.all_time&&<div className="risk-result"><span>Signal-history maximum drawdown alert</span><strong className={Number(riskMonitor.all_time.max_drawdown_r)>=maxDrawdownR?'red':'green'}>{Number(riskMonitor.all_time.max_drawdown_r)>=maxDrawdownR?'LIMIT REACHED — REVIEW REQUIRED':'Within limit'} · {Number(riskMonitor.all_time.max_drawdown_r).toFixed(2)}R / {maxDrawdownR}R</strong></div>}
   <p className="muted-paragraph">Alerts are monitoring-only. Daily loss uses the estimated MT5 account P/L for the UTC day; maximum drawdown uses closed signal-history R multiples, not broker equity. Refresh the account snapshot and risk monitor to update alerts. No signals are blocked and no orders are locked out.</p>
  </Panel>}

  <Panel title="Phase 10 · Live Exposure & Risk Diagnostics" icon={ShieldCheck}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Read-only MT5 open positions, actual gross lots, symbol exposure and account-aware risk guardrails.</p><button className="gold-action" onClick={loadRiskAssessment} disabled={assessmentLoading}>{assessmentLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {assessmentLoading?'Assessing…':'Refresh Phase 10 assessment'}</button></div>
   {assessmentError&&<p className="risk-warning">{assessmentError}</p>}
   {riskAssessment&&<>
    <Metrics items={[
     ['Live balance',riskAssessment.account?.balance==null?'—':(riskAssessment.account?.currency||'')+' '+Number(riskAssessment.account.balance).toFixed(2),'MT5 account snapshot'],
     ['Live equity',riskAssessment.account?.equity==null?'—':(riskAssessment.account?.currency||'')+' '+Number(riskAssessment.account.equity).toFixed(2),'Balance plus floating P/L'],
     ['Free margin',riskAssessment.account?.free_margin==null?'—':(riskAssessment.account?.currency||'')+' '+Number(riskAssessment.account.free_margin).toFixed(2),'Available margin'],
     ['Leverage',riskAssessment.account?.leverage==null?'—':'1:'+riskAssessment.account.leverage,'Broker account leverage']
    ]}/>
    <div className="risk-result"><span>Risk limit status</span><strong className={riskAssessment.risk_limits?.status==='blocked'?'red':riskAssessment.risk_limits?.status==='caution'?'gold':'green'}>{String(riskAssessment.risk_limits?.status||'unknown').toUpperCase()}</strong></div>
    <div className="risk-result"><span>Open positions / concurrent limit</span><strong>{riskAssessment.exposure?.open_positions??'—'} / {riskAssessment.exposure?.max_concurrent_trades??'—'}</strong></div>
    <div className="risk-result"><span>Gross open lots</span><strong>{riskAssessment.exposure?.gross_lots==null?'—':Number(riskAssessment.exposure.gross_lots).toFixed(3)}</strong></div>
    <div className="risk-result"><span>Broker-aware suggested lot size (BUY, live quote)</span><strong>{riskAssessment.position_sizing?.recommended_lots==null?'Unavailable':Number(riskAssessment.position_sizing.recommended_lots).toFixed(3)+' lots'}</strong></div>
    <div className="risk-result"><span>Estimated risk at suggested size</span><strong>{riskAssessment.position_sizing?.estimated_risk_account_currency==null?'—':(riskAssessment.account?.currency||'')+' '+Number(riskAssessment.position_sizing.estimated_risk_account_currency).toFixed(2)}</strong></div>
    {riskAssessment.position_sizing_error&&<p className="muted-paragraph">{riskAssessment.position_sizing_error}</p>}
    <div className="risk-result"><span>Floating P/L + swap across positions</span><strong>{accountSnapshot?.currency||'Account currency'} {riskAssessment.exposure?.floating_pnl_plus_swap==null?'—':Number(riskAssessment.exposure.floating_pnl_plus_swap).toFixed(2)}</strong></div>
    {(riskAssessment.risk_limits?.breaches||[]).map(item=><p className="risk-warning" key={item}>Limit reached: {item.replaceAll('_',' ')}</p>)}
    {(riskAssessment.risk_limits?.warnings||[]).map(item=><p className="muted-paragraph" key={item}>Measurement warning: {item}</p>)}
    <div className="table-scroll"><table className="workspace-table"><thead><tr><th>Symbol</th><th>Positions</th><th>Buy lots</th><th>Sell lots</th><th>Floating P/L + swap</th></tr></thead><tbody>{Object.entries(riskAssessment.exposure?.by_symbol||{}).map(([symbol,row])=><tr key={symbol}><td>{symbol}</td><td>{row.positions}</td><td>{Number(row.buy_lots||0).toFixed(3)}</td><td>{Number(row.sell_lots||0).toFixed(3)}</td><td>{Number(row.floating_pnl||0).toFixed(2)}</td></tr>)}</tbody></table></div>
    <Metrics items={[
     ['Equity peak-to-current DD',riskAssessment.equity_drawdown_tracking?.drawdown_percent==null?'Unknown':Number(riskAssessment.equity_drawdown_tracking.drawdown_percent).toFixed(2)+'%','Since tracking started'],
     ['Current broker loss streak',riskAssessment.actual_closed_trade_streak?.current_consecutive_losses==null?'Unknown':String(riskAssessment.actual_closed_trade_streak.current_consecutive_losses),'Closed positions · broker net P/L'],
     ['Correlation pairs',String(riskAssessment.portfolio_correlation?.pairs?.filter(x=>x.correlation!=null).length||0),'Synchronized completed M15 returns'],
     ['Equity snapshots',String(riskAssessment.equity_drawdown_tracking?.snapshots_recorded??0),'Persisted high-water mark samples']
    ]}/>
    <p className="muted-paragraph">{riskAssessment.equity_drawdown_tracking?.note||'Equity drawdown tracking unavailable.'}</p>
    <p className="muted-paragraph">{riskAssessment.actual_closed_trade_streak?.basis||riskAssessment.actual_closed_trade_streak?.message||'Broker closed-position history unavailable.'}</p>
    <p className="muted-paragraph">Portfolio correlation · Pearson return correlation (M15)</p>
    <div className="table-scroll"><table className="workspace-table"><thead><tr><th>Symbol pair</th><th>Correlation</th><th>Samples</th><th>Risk label</th></tr></thead><tbody>{(riskAssessment.portfolio_correlation?.pairs||[]).map(pair=><tr key={pair.symbols.join('-')}><td>{pair.symbols.join(' / ')}</td><td>{pair.correlation==null?'Insufficient data':Number(pair.correlation).toFixed(3)}</td><td>{pair.observations}</td><td>{pair.risk.replaceAll('_',' ')}</td></tr>)}</tbody></table></div>
    <p className="muted-paragraph">{riskAssessment.portfolio_correlation?.note||'Correlation requires at least two open symbols and 30 aligned completed returns.'}</p>
   </>}
  </Panel>

  <Panel title="Risk Checklist" icon={ShieldAlert}><div className="reasoning-list"><div><CheckCircle2/><span><b>Define invalidation before entry</b><small>Stop level must be set before considering a setup.</small></span></div><div><CheckCircle2/><span><b>Confirm lot size with broker contract details</b><small>Tick value, contract size, account currency and symbol suffix can change the result.</small></span></div><div><AlertTriangle/><span><b>Do not rely on UI toggles as enforcement</b><small>Hard risk limits must be validated by the backend execution service.</small></span></div></div></Panel>
  <Disclaimer>Position sizing is indicative and requires verified broker tick economics and account-currency conversion. Phase 10 diagnostics are read-only; no order is placed, modified, blocked or closed.</Disclaimer>
 </div>
}
function AssistantPage({timeframe='M15'}) {
 const [input,setInput]=useState('')
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [messages,setMessages]=useState([{role:'assistant',text:'Gold AI Copilot uses completed-candle market context, local history and backtest summaries. Optional LLM mode is disabled unless configured on the backend.'}])
 const [provider,setProvider]=useState(null)
 useEffect(()=>{let active=true;fetch(API_BASE_URL+'/api/v1/assistant/provider').then(r=>r.json()).then(d=>{if(active)setProvider(d)}).catch(()=>{});return()=>{active=false}},[])
 const prompts=['Explain the current market structure','Compare strategy evidence','How do I calculate position risk?','Summarize my backtest','Why is the signal WAIT?']
 const send=async(text=input)=>{
  const question=text.trim()
  if(!question||loading)return
  setMessages(old=>[...old,{role:'user',text:question}])
  setInput('');setError('');setLoading(true)
  try{
   const response=await fetch(API_BASE_URL+'/api/v1/assistant/ask',{
    method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({question,symbol:'XAUUSD',timeframe,strategy_profile:'balanced'})
   })
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.message||'Assistant service is unavailable.')
   setMessages(old=>[...old,{role:'assistant',text:data.response}])
  }catch(e){setError(e.message||'Assistant request failed.')}
  finally{setLoading(false)}
 }
 const cost=provider?.monthly_usage?.estimated_cost_usd
 const costLabel=cost==null?'Unknown':'USD '+Number(cost).toFixed(4)
 return <div className="workspace-page">
  <PageHeading eyebrow="GOLD AI COPILOT" title="AI Assistant" description="Ask about live market context, signal explanations, strategies, backtests and risk" tag="DETERMINISTIC FALLBACK"/>
  <div className="assistant-layout">
   <section className="panel assistant-shell">
    <div className="assistant-top"><div className="assistant-avatar"><Bot size={23}/></div><div><strong>Gold AI Copilot</strong><small><i className="live-dot"/> Context service · {timeframe} · read-only</small></div></div>
    <div className="assistant-prompt-row">{prompts.map(p=><button key={p} onClick={()=>send(p)} disabled={loading}>{p}</button>)}</div>
    <div className="chat-messages">{messages.map((m,i)=><div className={'chat-message '+m.role} key={i}><span>{m.role==='assistant'?'GOLD AI':'YOU'}</span><p>{m.text}</p></div>)}{loading&&<div className="chat-message assistant"><span>GOLD AI</span><p>Reviewing the latest completed-candle context…</p></div>}</div>
    {error&&<p className="risk-warning">{error}</p>}
    <div className="chat-composer"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="Ask about signals, strategies, backtests or risk..." maxLength={1000}/><button onClick={()=>send()} disabled={!input.trim()||loading}>Send <ArrowUpRight size={15}/></button></div>
    <p className="muted-paragraph assistant-footnote">Deterministic answers are the fallback. Optional OpenAI-compatible LLM is configured on the backend only. Its output is grounded in supplied evidence and usage cost is estimated. No API key is exposed in the browser. No trade execution and no financial advice.</p>
   </section>
   <aside className="assistant-context">
    <Panel title="Assistant Capabilities" icon={Sparkles}>
     <div className="data-row"><span>Market data access</span><b className="green">Read-only MT5</b></div>
     <div className="data-row"><span>Signal explanations</span><b className="wait">Context-aware</b></div>
     <div className="data-row"><span>External LLM</span><b className={provider?.provider?.enabled?'green':'red'}>{provider?.provider?.enabled?'Configured · '+(provider.provider.model||'LLM'):'Disabled'}</b></div>
     <div className="data-row"><span>Prompt version</span><b>{provider?.provider?.prompt_version||'—'}</b></div>
     <div className="data-row"><span>Monthly AI calls</span><b>{provider?.monthly_usage?.calls??0}</b></div>
     <div className="data-row"><span>Estimated monthly cost</span><b>{costLabel}</b></div>
     <div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div>
    </Panel>
    <Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">Responses use the selected timeframe's latest completed-candle assessment, local signal history and—when requested—a historical simulator report. News risk unavailable or stale remains unknown. The optional LLM has no broker tools and can fall back to deterministic answers.</p></Panel>
   </aside>
  </div>
 </div>
}
const DEFAULT_SETTINGS = {asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true}
const SETTINGS_STORAGE_KEY = 'gold-ai-trading-settings-v1'

function loadSettings() {
 try {
  const stored=JSON.parse(window.localStorage.getItem(SETTINGS_STORAGE_KEY)||'null')
  if(!stored||typeof stored!=='object') return DEFAULT_SETTINGS
  return {
   asset:['XAUUSD','XAGUSD','USOIL'].includes(stored.asset)?stored.asset:DEFAULT_SETTINGS.asset,
   timeframe:['M1','M5','M15','H1','H4','D1'].includes(stored.timeframe)?stored.timeframe:DEFAULT_SETTINGS.timeframe,
   currency:['USD','USDT','EUR'].includes(stored.currency)?stored.currency:DEFAULT_SETTINGS.currency,
   theme:['Dark','Dark · High contrast'].includes(stored.theme)?stored.theme:DEFAULT_SETTINGS.theme,
   notifications:typeof stored.notifications==='boolean'?stored.notifications:DEFAULT_SETTINGS.notifications,
   sound:typeof stored.sound==='boolean'?stored.sound:DEFAULT_SETTINGS.sound,
   compact:typeof stored.compact==='boolean'?stored.compact:DEFAULT_SETTINGS.compact,
   confirm:typeof stored.confirm==='boolean'?stored.confirm:DEFAULT_SETTINGS.confirm
  }
 } catch { return DEFAULT_SETTINGS }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

function SettingsPage() {
 const [settings,setSettings]=useState(loadSettings)
 const [saveMessage,setSaveMessage]=useState('')
 const [systemStatus,setSystemStatus]=useState(null)
 const [readiness,setReadiness]=useState(null)
 const [apiMetrics,setApiMetrics]=useState(null)
 const [statusLoading,setStatusLoading]=useState(true)
 const [statusError,setStatusError]=useState('')
 const loadSystemStatus=async(signal)=>{
  try {
   const requests=await Promise.allSettled([
    fetch(API_BASE_URL+'/api/v1/system/status',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/health/ready',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/api/v1/system/metrics',{signal,headers:{Accept:'application/json'}}),
   ])
   const [statusResult,readyResult,metricsResult]=requests
   if(statusResult.status!=='fulfilled') throw statusResult.reason
   if(!statusResult.value.ok) throw new Error('Status API returned HTTP '+statusResult.value.status)
   setSystemStatus(await statusResult.value.json())
   if(readyResult.status==='fulfilled') {
    const data=await readyResult.value.json()
    setReadiness({http_status:readyResult.value.status,...data})
   } else setReadiness({status:'unavailable',message:readyResult.reason?.message||'Readiness request failed'})
   if(metricsResult.status==='fulfilled'&&metricsResult.value.ok) setApiMetrics(await metricsResult.value.json())
   else setApiMetrics(null)
   setStatusError('')
  } catch(error) {
   if(error.name!=='AbortError') {
    setSystemStatus(null);setReadiness(null);setApiMetrics(null)
    setStatusError(error.message||'Could not connect to the backend API.')
   }
  } finally {
   if(!signal?.aborted) setStatusLoading(false)
  }
 }
 const refreshSystemStatus=()=>{
  setStatusLoading(true)
  setStatusError('')
  loadSystemStatus()
 }
 useEffect(()=>{
  const controller=new AbortController()
  loadSystemStatus(controller.signal)
  return ()=>controller.abort()
 },[])
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaveMessage('')}
 const savePreferences=()=>{
  try {
   window.localStorage.setItem(SETTINGS_STORAGE_KEY,JSON.stringify(settings))
   setSaveMessage('Preferences saved on this device.')
  } catch {
   setSaveMessage('Could not save preferences. Check browser storage permissions.')
  }
 }
 const resetDefaults=()=>{setSettings({...DEFAULT_SETTINGS});setSaveMessage('Defaults restored. Click Save preferences to keep them.')}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}>
   <div className="system-status-toolbar"><span>{statusLoading?'Checking backend status…':statusError?'Backend status unavailable':'Live status from backend API'}</span><button className="signal-filter-reset" onClick={refreshSystemStatus} disabled={statusLoading}><RefreshCw size={13}/> Refresh status</button></div>
   {statusError&&<p className="risk-warning">{statusError} Check that the FastAPI server is running at {API_BASE_URL}.</p>}
   <div className="connection-grid">
    <div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div>
    <div><span>Backend API</span><b className={systemStatus?.api?.status==='online'?'green':statusLoading?'wait':'red'}>{statusLoading?'Checking':systemStatus?.api?.status||'Unavailable'}</b><small>{systemStatus?.api?.version?'Version '+systemStatus.api.version:API_BASE_URL}</small></div>
    <div><span>MT5 market data</span><b className={systemStatus?.market_data?.status==='connected'?'green':'red'}>{systemStatus?.market_data?.status||'Unknown'}</b><small>Provider: {systemStatus?.market_data?.provider||'Not configured'}</small></div>
    <div><span>AI inference</span><b className={systemStatus?.ai_inference?.status==='connected'?'green':'red'}>{systemStatus?.ai_inference?.status||'Unknown'}</b><small>Provider: {systemStatus?.ai_inference?.provider||'Not configured'}</small></div>
    <div><span>News provider</span><b className={systemStatus?.news?.status==='connected'?'green':'red'}>{systemStatus?.news?.status||'Unknown'}</b><small>Provider: {systemStatus?.news?.provider||'Not configured'}</small></div>
    <div><span>Broker execution</span><b className="wait">{systemStatus?.broker_execution?.status||'Unknown'}</b><small>{systemStatus?.broker_execution?.orders_enabled===false?'Orders disabled · Signal-only mode':'Execution state from API'}</small></div>
    <div><span>Database</span><b className={systemStatus?.database?.status==='connected'?'green':'wait'}>{systemStatus?.database?.status||'Unknown'}</b><small>SQLite · integrity {systemStatus?.database?.integrity||'not checked'} · schema v{systemStatus?.database?.schema_version??'—'}</small></div>
    <div><span>MT5 quote feed</span><b className={systemStatus?.market_data?.tick_feed?.status==='live'?'green':systemStatus?.market_data?.tick_feed?.status==='stale'?'red':'wait'}>{systemStatus?.market_data?.tick_feed?.status||'No tick yet'}</b><small>{systemStatus?.market_data?.tick_feed?.tick_age_ms==null?'Waiting for first tick':'Tick age '+systemStatus.market_data.tick_feed.tick_age_ms+' ms'} · {systemStatus?.market_data?.default_symbol||'XAUUSD'} {systemStatus?.market_data?.symbol_available===false?'symbol unavailable':''}</small></div>
    <div><span>Database readiness</span><b className={readiness?.status==='ready'?'green':'red'}>{readiness?.status||'Checking'}</b><small>HTTP {readiness?.http_status??'—'} · actual SQLite check</small></div>
    <div><span>API latency</span><b className="wait">{apiMetrics?.average_duration_ms==null?'No samples':apiMetrics.average_duration_ms+' ms avg'}</b><small>{apiMetrics?.sample_count??0} recent requests · p95 {apiMetrics?.p95_duration_ms??'—'} ms</small></div>
   </div>
  </Panel>
  <div className="settings-actions"><button className="gold-action" onClick={savePreferences}>Save preferences</button><button className="signal-filter-reset" onClick={resetDefaults}>Reset defaults</button>{saveMessage&&<span className="save-confirm">{saveMessage}</span>}</div>
  <Disclaimer>Preferences are stored in this browser on this device only. System connection indicators are fetched from the local backend API; unavailable integrations remain disconnected. These indicators do not enable broker execution.</Disclaimer>
 </div>
}


function BacktestingPage() {
 const [symbol,setSymbol]=useState('XAUUSD')
 const [timeframe,setTimeframe]=useState('M15')
 const [days,setDays]=useState('90')
 const [spread,setSpread]=useState('0')
 const [slippage,setSlippage]=useState('0')
 const [report,setReport]=useState(null)
 const [v2Report,setV2Report]=useState(null)
 const [monteCarlo,setMonteCarlo]=useState(null)
 const [monteCarloLoading,setMonteCarloLoading]=useState(false)
 const [v2Loading,setV2Loading]=useState(false)
 const [v2BreakEven,setV2BreakEven]=useState(true)
 const [v2Trailing,setV2Trailing]=useState(true)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [validationDays,setValidationDays]=useState('90')
 const [validation,setValidation]=useState(null)
 const [validationLoading,setValidationLoading]=useState(false)
 const [costReport,setCostReport]=useState(null)
 const [costLoading,setCostLoading]=useState(false)
 const [walkForward,setWalkForward]=useState(null)
 const [walkForwardLoading,setWalkForwardLoading]=useState(false)
 const [walkForwardDays,setWalkForwardDays]=useState('90')
 const [walkForwardFolds,setWalkForwardFolds]=useState('4')
 const [diagnostics,setDiagnostics]=useState(null)
 const [diagnosticsLoading,setDiagnosticsLoading]=useState(false)
 const [diagnosticsTimeframe,setDiagnosticsTimeframe]=useState('M15')
 const [comparison,setComparison]=useState(null)
 const [comparisonLoading,setComparisonLoading]=useState(false)
 const [commissionPrice,setCommissionPrice]=useState('0')
 const [walkComparison,setWalkComparison]=useState(null)
 const [walkComparisonLoading,setWalkComparisonLoading]=useState(false)
 const [phase4Grid,setPhase4Grid]=useState(null)
 const [phase4GridLoading,setPhase4GridLoading]=useState(false)
 const [phase41,setPhase41]=useState(null)
 const [phase41Loading,setPhase41Loading]=useState(false)
 const [swapLong,setSwapLong]=useState('0')
 const [swapShort,setSwapShort]=useState('0')
 const [startDate,setStartDate]=useState('')
 const [endDate,setEndDate]=useState('')
 const [startingBalance,setStartingBalance]=useState('10000')
 const [riskPercent,setRiskPercent]=useState('1')
 const [tickSize,setTickSize]=useState('0.01')
 const [tickValue,setTickValue]=useState('1')
 const [lotSize,setLotSize]=useState('0.01')
 const [maxOpenPositions,setMaxOpenPositions]=useState('1')
 const runPhase4Grid=async()=>{
  setPhase4GridLoading(true);setError('');setPhase4Grid(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,days:String(Math.max(30,Number(days)||30)),
    spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:String(lotSize),max_open_trades:String(maxOpenPositions),
    monte_carlo_simulations:'1000',
    ...(startDate?{start_date:startDate+'T00:00:00Z'}:{}),
    ...(endDate?{end_date:endDate+'T23:59:59Z'}:{}),
    starting_balance:String(startingBalance),risk_percent:String(riskPercent),
    tick_size:String(tickSize),tick_value_per_lot:String(tickValue)
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Phase 4 parameter grid failed.')
   setPhase4Grid(data)
  }catch(e){setError(e.message||'Could not run Phase 4 parameter grid.')}
  finally{setPhase4GridLoading(false)}
 }
 const runPhase41Validation=async()=>{
  setPhase41Loading(true);setError('');setPhase41(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:'0.01',max_open_trades:'1',
    monte_carlo_simulations:'1000'
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4/validation-suite?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Phase 4.1 validation failed.')
   setPhase41(data)
  }catch(e){setError(e.message||'Could not run Phase 4.1 validation.')}
  finally{setPhase41Loading(false)}
 }
 const runValidation=async()=>{
  setValidationLoading(true);setError('');setValidation(null)
  try {
   const query=new URLSearchParams({symbol,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/validation?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Strategy validation failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Insufficient historical data for validation.')
   setValidation(data)
  } catch(e) { setError(e.message||'Could not validate strategy.') }
  finally { setValidationLoading(false) }
 }
 const runCostSensitivity=async()=>{
  setCostLoading(true);setError('');setCostReport(null)
  try{
   const query=new URLSearchParams({symbol,days:String(validationDays)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/cost-sensitivity?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Cost sensitivity test failed.')
   setCostReport(data)
  }catch(e){setError(e.message||'Could not run cost sensitivity test.')}
  finally{setCostLoading(false)}
 }
 const runWalkForward=async()=>{
  setWalkForwardLoading(true);setError('');setWalkForward(null)
  try{
   const query=new URLSearchParams({symbol,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward test failed.')
   setWalkForward(data)
  }catch(e){setError(e.message||'Could not run walk-forward test.')}
  finally{setWalkForwardLoading(false)}
 }
 const runDiagnostics=async()=>{
  setDiagnosticsLoading(true);setError('');setDiagnostics(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/diagnostics?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy diagnostics failed.')
   setDiagnostics(data)
  }catch(e){setError(e.message||'Could not run strategy diagnostics.')}
  finally{setDiagnosticsLoading(false)}
 }
 const runStrategyComparison=async()=>{
  setComparisonLoading(true);setError('');setComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy comparison failed.')
   setComparison(data)
  }catch(e){setError(e.message||'Could not run strategy comparison.')}
  finally{setComparisonLoading(false)}
 }
 const runWalkForwardComparison=async()=>{
  setWalkComparisonLoading(true);setError('');setWalkComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward comparison failed.')
   setWalkComparison(data)
  }catch(e){setError(e.message||'Could not run walk-forward strategy comparison.')}
  finally{setWalkComparisonLoading(false)}
 }
 const params=()=>new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage)})
 const run=async()=>{
  setLoading(true);setError('');setReport(null)
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/run?'+params().toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Backtest request failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Historical MT5 data is unavailable.')
   setReport(data)
  } catch(e) { setError(e.message||'Could not run backtest.') }
  finally { setLoading(false) }
 }
 const runV2=async()=>{
  setV2Loading(true);setError('');setV2Report(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),break_even:String(v2BreakEven),trailing_stop:String(v2Trailing)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/v2?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Backtesting V2 failed.')
   setV2Report(data)
  }catch(e){setError(e.message||'Could not run Backtesting V2.')}
  finally{setV2Loading(false)}
 }
 const runMonteCarlo=async()=>{
  setMonteCarloLoading(true);setError('');setMonteCarlo(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),simulations:'1000'})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/monte-carlo?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Monte Carlo request failed.')
   if(data.status!=='ok') throw new Error(data.monte_carlo?.message||data.message||'Not enough closed trades for Monte Carlo.')
   setMonteCarlo(data)
  }catch(e){setError(e.message||'Could not run Monte Carlo analysis.')}
  finally{setMonteCarloLoading(false)}
 }
 const exportCsv=async()=>{
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/export?'+params().toString())
   if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||'CSV export failed.')}
   const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a')
   a.href=url;a.download='backtest_'+symbol+'_'+timeframe+'_'+days+'d.csv';a.click();URL.revokeObjectURL(url)
  } catch(e) { setError(e.message||'Could not export CSV.') }
 }
 const metrics=report?.metrics||{}
 const trades=Array.isArray(report?.trades)?report.trades:[]
 const fmt=(value,digits=2)=>Number.isFinite(Number(value))?Number(value).toFixed(digits):'—'
 const pct=value=>Number.isFinite(Number(value))?Number(value).toFixed(2)+'%':'—'
 const rCurve=trades.filter(t=>Number.isFinite(Number(t.r_multiple))).reduce((acc,t)=>{acc.push((acc[acc.length-1]||0)+Number(t.r_multiple));return acc},[])
 const minR=Math.min(0,...rCurve),maxR=Math.max(0,...rCurve),span=Math.max(maxR-minR,0.01)
 const points=rCurve.map((v,i)=>((i/Math.max(rCurve.length-1,1))*780+10)+','+(180-((v-minR)/span)*150)).join(' ')
 const phase9Equity=phase4Grid?.phase9_analytics?.equity_curve||[]
 const phase9Drawdown=phase4Grid?.phase9_analytics?.drawdown_curve||[]
 const curvePoints=(rows,key)=>{const values=rows.map(x=>Number(x[key]||0));const low=Math.min(0,...values),high=Math.max(0,...values),range=Math.max(high-low,0.01);return values.map((v,i)=>((i/Math.max(values.length-1,1))*780+10)+','+(180-((v-low)/range)*150)).join(' ')}
 return <div className="workspace-page backtesting-page">
  <PageHeading eyebrow="HISTORICAL STRATEGY LAB" title="Backtesting" description="Simulate the rule-based XAUUSD signal engine against historical MT5 candles. No broker orders are placed." tag="READ-ONLY SIMULATION"/>
  <Panel title="Backtest Configuration" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Instrument<select value={symbol} onChange={e=>setSymbol(e.target.value)}><option value="XAUUSD">XAUUSD · Gold</option></select></label>
    <label className="field-label">Timeframe<select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label className="field-label">Lookback days<input type="number" min="1" max="730" value={days} onChange={e=>setDays(e.target.value)}/></label>
    <label className="field-label">Spread (price units)<input type="number" min="0" step="0.01" value={spread} onChange={e=>setSpread(e.target.value)}/></label>
    <label className="field-label">Slippage (price units)<input type="number" min="0" step="0.01" value={slippage} onChange={e=>setSlippage(e.target.value)}/></label>
    <button className="gold-action" onClick={run} disabled={loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0}>{loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {loading?'Running simulation…':'Run backtest'}</button>
   </div>
   {error&&<p className="risk-warning">{error}</p>}
   <Disclaimer>Spread and slippage are entered in XAUUSD price units. Zero-cost settings are not realistic; use values measured from your broker before interpreting results. Historical availability depends on MT5 terminal history settings.</Disclaimer>
  </Panel>
  <Panel title="Backtesting V2 · Scaled Targets & Trade Management" icon={Target}>
   <div className="backtest-controls">
    <label className="field-label">Commission (price units / round trip)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <label className="field-label">Move stop to break-even <input type="checkbox" checked={v2BreakEven} onChange={e=>setV2BreakEven(e.target.checked)}/></label>
    <label className="field-label">ATR trailing stop <input type="checkbox" checked={v2Trailing} onChange={e=>setV2Trailing(e.target.checked)}/></label>
    <button className="gold-action" onClick={runV2} disabled={v2Loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{v2Loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {v2Loading?'Running V2…':'Run Backtesting V2'}</button>
   </div>
   {v2Report&&<>
    <Metrics items={[
     ['Closed trades',v2Report.metrics?.closed_trades??0,'Scaled TP1/TP2/TP3 simulation'],
     ['Win rate',pct(v2Report.metrics?.win_rate_percent),'Closed trades only'],
     ['Net R',fmt(v2Report.metrics?.net_r_closed)+'R','Closed trades only'],
     ['Profit factor',v2Report.metrics?.profit_factor_r??'—','R-based']
    ]}/>
    <DataTable headers={['Signal time','Side','Entry','Current SL','Targets filled','Remaining','Outcome','Net P/L','R']} rows={(v2Report.trades||[]).slice(-30).reverse().map(t=>[t.signal_time||'—',t.direction,fmt(t.entry,2),fmt(t.current_stop_loss,2),(t.target_fills||[]).map(x=>'TP'+x.target).join(', ')||'—',pct(Number(t.remaining_fraction)*100),t.outcome,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>
    <p className="muted-paragraph">TP allocation: 40% / 30% / 30%. Stop is checked before targets on each OHLC candle. ATR trailing updates after candle close and applies to the next candle. Open trades include unrealized P/L separately.</p>
   </>}
   <Disclaimer>V2 is a candle-based research simulation, not a live execution model. Commission is an approximate price-unit cost per full round trip, not a broker quote or account-currency amount. No orders are placed.</Disclaimer>
  </Panel>
  <Panel title="Monte Carlo · Trade Sequence Risk" icon={Activity}>
   <div className="panel-action-row"><p className="muted-paragraph">Resamples the V2 closed-trade R results to show a range of possible trade sequences.</p><button className="gold-action" onClick={runMonteCarlo} disabled={monteCarloLoading}>{monteCarloLoading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {monteCarloLoading?'Simulating…':'Run 1,000 simulations'}</button></div>
   {monteCarlo&&<Metrics items={[
    ['Median final R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.median)+'R','Bootstrap median'],
    ['5th percentile R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.p05)+'R','Lower-tail outcome'],
    ['95th percentile DD',fmt(monteCarlo.monte_carlo?.max_drawdown_r_percentiles?.p95)+'R','Drawdown distribution'],
    ['Negative net R',pct(monteCarlo.monte_carlo?.probability_of_negative_net_r_percent),'Simulated paths']
   ]}/>}
   {monteCarlo&&<p className="muted-paragraph">Sample: {monteCarlo.monte_carlo.sample_trades} closed trades · {monteCarlo.monte_carlo.simulations} resamples · {monteCarlo.monte_carlo.method}. {monteCarlo.monte_carlo.limitations?.join(' ')}</p>}
   <Disclaimer>Monte Carlo resamples observed outcomes; it is not a forecast, cannot model unseen market regimes, and inherits the backtest assumptions and data quality.</Disclaimer>
  </Panel>
  <Panel title="Strategy Validation · M5 / M15 / H1 / H4" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Validation period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runValidation} disabled={validationLoading}>{validationLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {validationLoading?'Validating…':'Run strategy validation'}</button>
   </div>
   {validation&&<><p className="muted-paragraph">70% chronological in-sample / 30% out-of-sample. Earlier candles are retained only for indicator warm-up. Costs use the spread and slippage values above.</p>
    <DataTable headers={['Timeframe','Candles','IS trades','IS Net R','OOS trades','OOS Net R','OOS Win rate','BUY trades','SELL trades']} rows={['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];if(!item||item.status!=='ok')return [tf,item?.candle_count??0,'—','—','Insufficient','—','—','—','—'];return [tf,item.candle_count,item.in_sample.closed_trades,fmt(item.in_sample.net_r)+'R',item.out_of_sample.closed_trades,fmt(item.out_of_sample.net_r)+'R',pct(item.out_of_sample.win_rate_percent),item.by_direction.BUY.closed_trades,item.by_direction.SELL.closed_trades]})}/>
    <div className="backtest-validation-notes">{['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];return <div key={tf}><strong>{tf}</strong><span>{item?.status==='ok'?('OOS expectancy '+fmt(item.out_of_sample.expectancy_r)+'R · PF '+fmt(item.out_of_sample.profit_factor_r)):item?.message||'No data returned'}</span></div>})}</div>
    <p className="muted-paragraph">Validation is descriptive, not an optimizer. Small out-of-sample samples are flagged and should not be treated as proof of an edge.</p>
   </>}
  </Panel>
  <Panel title="M15 Cost Sensitivity · Stress Scenarios" icon={Gauge}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Uses the selected validation period. Scenario costs are illustrative XAUUSD price-unit stress tests, not your broker's measured spread.</p><button className="gold-action" onClick={runCostSensitivity} disabled={costLoading}>{costLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {costLoading?'Testing costs…':'Run cost sensitivity'}</button></div>
   {costReport&&<><p className="muted-paragraph">{costReport.scenario_note} · {costReport.candle_count} M15 candles</p><DataTable headers={['Spread','Slippage','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(Array.isArray(costReport.scenarios)?costReport.scenarios:[]).map(s=>[fmt(s.spread_price,2),fmt(s.slippage_price,2),s.closed_trades,pct(s.win_rate_percent),fmt(s.net_r)+'R',fmt(s.expectancy_r)+'R',fmt(s.profit_factor_r),fmt(s.max_drawdown_r)+'R'])}/><p className="muted-paragraph">Monthly zero-cost breakdown</p><DataTable headers={['Month','Trades','Wins','Losses','Win rate','Net R','Net points']} rows={(Array.isArray(costReport.monthly_performance_zero_cost)?costReport.monthly_performance_zero_cost:[]).map(m=>[m.month,m.trades,m.wins,m.losses,pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.net_points)])}/></>}
  </Panel>
  <Panel title="Strategy Comparison · Fixed Filter Experiments" icon={SlidersHorizontal}>
   <div className="backtest-validation-controls">
    <label className="field-label">Commission (round-turn XAUUSD price equivalent)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <button className="gold-action" onClick={runStrategyComparison} disabled={comparisonLoading}>{comparisonLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {comparisonLoading?'Comparing…':'Run strategy comparison'}</button>
   </div>
   <p className="muted-paragraph">Compares predeclared filters only: baseline, BUY/SELL, New York session, trend-down regime and combinations. No parameter optimization and no automatic signal changes. Commission must be converted to XAUUSD price units per round-turn trade; leave zero only if you are intentionally testing without commission.</p>
   {comparison&&<>
    <div className="backtest-report-heading"><strong>{comparison.symbol} · {comparison.timeframe} · {comparison.trades_analyzed} closed trades analyzed</strong><span>{comparison.days_requested} days · {comparison.data_source?.provider||'MT5'}</span></div>
    <DataTable headers={['Scenario','Closed','Win rate','Net R after costs','Expectancy R','PF (R)','Max DD (R)','Sample']} rows={(comparison.scenarios||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.minimum_sample_met?'30+ trades':'Small sample'])}/>
    <p className="muted-paragraph">{comparison.comparison_policy} {comparison.cost_model?.commission_note}</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Strategy Comparison · Fixed Filters" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runWalkForwardComparison} disabled={walkComparisonLoading}>{walkComparisonLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkComparisonLoading?'Testing OOS folds…':'Run walk-forward comparison'}</button>
   </div>
   <p className="muted-paragraph">Runs all eight predeclared filters independently in sequential unseen folds. Uses the selected timeframe, period, fold count, spread, slippage and commission above. No strategy is changed or activated.</p>
   {walkComparison&&<>
    <div className="backtest-report-heading"><strong>{walkComparison.symbol} · {walkComparison.timeframe} · {walkComparison.days_requested} days</strong><span>{walkComparison.fold_count} folds · {walkComparison.data_source?.provider||'MT5'}</span></div>
    <p className="muted-paragraph">{walkComparison.method} · {walkComparison.interpretation_note}</p>
    <p className="muted-paragraph">Combined out-of-sample results</p>
    <DataTable headers={['Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Positive folds','Consistency']} rows={(walkComparison.combined_out_of_sample||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.positive_folds+'/'+x.tested_folds,pct(x.fold_consistency_percent)])}/>
    <p className="muted-paragraph">Per-fold breakdown</p>
    <DataTable headers={['Fold','Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)']} rows={(walkComparison.folds||[]).flatMap(f=>(f.scenarios||[]).map(x=>['Fold '+f.fold,x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—']))}/>
    <p className="muted-paragraph">Only the historical out-of-sample windows are included in combined results. Minimum 30 trades is a basic sample warning, not statistical proof. Use measured broker costs; commission is supplied in XAUUSD price-unit equivalent.</p>
   </>}
  </Panel>
  <Panel title="Phase 4 · Parameter Grid & Chronological Holdout" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Start date (optional)<input type="date" value={startDate} onChange={e=>setStartDate(e.target.value)}/></label>
    <label className="field-label">End date (optional)<input type="date" value={endDate} onChange={e=>setEndDate(e.target.value)}/></label>
    <label className="field-label">Starting balance<input type="number" min="1" step="any" value={startingBalance} onChange={e=>setStartingBalance(e.target.value)}/></label>
    <label className="field-label">Risk per trade (%)<input type="number" min="0.01" max="10" step="0.01" value={riskPercent} onChange={e=>setRiskPercent(e.target.value)}/></label>
    <label className="field-label">Tick size<input type="number" min="0.000001" step="any" value={tickSize} onChange={e=>setTickSize(e.target.value)}/></label>
    <label className="field-label">Tick value / lot (account currency)<input type="number" min="0.000001" step="any" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label>
    <label className="field-label">Simulation lot size<input type="number" min="0.0001" max="100" step="0.01" value={lotSize} onChange={e=>setLotSize(e.target.value)}/></label>
    <label className="field-label">Maximum open positions<input type="number" min="1" max="10" step="1" value={maxOpenPositions} onChange={e=>setMaxOpenPositions(e.target.value)}/></label>
   </div>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runPhase4Grid} disabled={phase4GridLoading||Number(days)<30||Number(startingBalance)<=0||Number(riskPercent)<=0||Number(tickSize)<=0||Number(tickValue)<=0||Number(lotSize)<=0||!Number.isInteger(Number(maxOpenPositions))||Number(maxOpenPositions)<1||Number(maxOpenPositions)>10||(startDate&&endDate&&startDate>=endDate)}>{phase4GridLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {phase4GridLoading?'Optimizing…':'Run parameter grid & holdout'}</button>
   </div>
   <p className="muted-paragraph">The predeclared grid compares break-even and ATR-trailing configurations. Parameters are selected on the first 70% chronological training segment, then evaluated once on the final 30% holdout. It never changes live strategy settings.</p>
   {phase4Grid&&<>
    <div className="backtest-report-heading"><strong>{phase4Grid.symbol} · {phase4Grid.timeframe} · {phase4Grid.optimization?.candidate_count??0} candidates</strong><span>{phase4Grid.optimization?.status||'Holdout report'}</span></div>
    <Metrics items={[
     ['Training trades',phase4Grid.optimization?.training_selection?.train_closed_trades??'—','Selected candidate'],
     ['Training expectancy',fmt(phase4Grid.optimization?.training_selection?.train_expectancy_r)+'R','Selection only'],
     ['OOS closed trades',phase4Grid.optimization?.out_of_sample_metrics?.closed_trades??'—','Untouched holdout'],
     ['OOS Net R',fmt(phase4Grid.optimization?.out_of_sample_metrics?.net_r)+'R','Not a forecast']
    ]}/>
    <DataTable headers={['Selected parameter','Value']} rows={Object.entries(phase4Grid.optimization?.selected_parameters||{}).map(([key,value])=>[key,String(value)])}/>
    {phase4Grid.phase9_analytics&&<>
     <Panel title="Equity & Drawdown Curves · R Multiples" icon={LineChart}>
      {phase9Equity.length>1?<><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade equity curve"><polyline points={curvePoints(phase9Equity,'equity_r')} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Equity.length}</span></div></div><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade drawdown curve"><polyline points={curvePoints(phase9Drawdown,'drawdown_r')} fill="none" stroke="#e58b8b" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Drawdown.length}</span></div></div></>:<div className="empty-state">Not enough closed trades to draw curves.</div>}
     </Panel>
     <p className="muted-paragraph">Monthly performance · UTC</p>
     <DataTable headers={['Month','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.monthly_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <Metrics items={[
      ['Average win',fmt(phase4Grid.phase9_analytics.average_win_r)+'R','Closed winners'],
      ['Average loss',fmt(phase4Grid.phase9_analytics.average_loss_r)+'R','Closed losers'],
      ['Max losing streak',phase4Grid.phase9_analytics.max_consecutive_losses??0,'Historical sequence'],
      ['Max winning streak',phase4Grid.phase9_analytics.max_consecutive_wins??0,'Historical sequence']
     ]}/>
     <p className="muted-paragraph">Daily performance · UTC</p>
     <DataTable headers={['Date','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.daily_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Session performance · UTC</p>
     <DataTable headers={['Session','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.session_performance||[]).map(x=>[x.session_utc,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Long vs short</p>
     <DataTable headers={['Direction','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.direction_performance||[]).map(x=>[x.direction,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Monte Carlo maximum losing streak · 1,000 bootstrap paths</p>
     <DataTable headers={['Median streak','75th percentile','95th percentile','Maximum observed']} rows={[[fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p50,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p75,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p95,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.maximum_observed,0)]]}/>
     <p className="muted-paragraph">{phase4Grid.phase9_analytics.analytics_basis}</p>
     <p className="muted-paragraph">Indicative risk sizing · {phase4Grid.risk_sizing_reference?.risk_percent}% risk / trade · budget {fmt(phase4Grid.risk_sizing_reference?.risk_budget_per_trade)} per trade. Lot sizes are reference estimates only; the simulation still uses the fixed lot size above.</p>
     <DataTable headers={['Entry time','Side','Stop distance','Risk budget','Indicative lots']} rows={(phase4Grid.risk_sizing_reference?.trade_estimates||[]).slice(0,30).map(x=>[x.entry_time||'—',x.direction,fmt(x.stop_distance_price,3),fmt(x.risk_budget),fmt(x.indicative_lot_size,4)])}/>
    </>}
    <p className="muted-paragraph">{phase4Grid.optimization?.policy||phase4Grid.optimization?.overfitting_controls?.join(' ')||'No parameter selection was possible with the available training sample.'}</p>
    <p className="muted-paragraph">Monte Carlo: {phase4Grid.monte_carlo?.status||'unavailable'} · {phase4Grid.monte_carlo?.sample_trades??0} closed trades · {phase4Grid.monte_carlo?.simulations??0} simulations</p>
   </>}
  </Panel>
  <Panel title="Phase 4.1 · Full Validation Suite (90 / 180 / 365 days)" icon={ShieldCheck}>
   <div className="backtest-controls">
    <label className="field-label">Long swap (price units / lot / rollover)<input type="number" step="0.001" value={swapLong} onChange={e=>setSwapLong(e.target.value)}/></label>
    <label className="field-label">Short swap (price units / lot / rollover)<input type="number" step="0.001" value={swapShort} onChange={e=>setSwapShort(e.target.value)}/></label>
    <button className="gold-action" onClick={runPhase41Validation} disabled={phase41Loading||![spread,slippage,commissionPrice,swapLong,swapShort].every(v=>Number.isFinite(Number(v)))||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{phase41Loading?<RefreshCw size={14} className="spin"/>:<ShieldCheck size={14}/>} {phase41Loading?'Running validation suite…':'Run Phase 4.1 validation suite'}</button>
   </div>
   <p className="muted-paragraph">Runs separate 90-, 180- and 365-day historical validations, compares fixed-stop / break-even / ATR-trailing management, and includes Monte Carlo and risk diagnostics. Cost values are explicit price-unit assumptions; no broker fee or swap is inferred.</p>
   {phase41&&<>
    <div className="backtest-report-heading"><strong>{phase41.symbol} · {phase41.timeframe}</strong><span>{phase41.broker_execution?.mode||'historical validation only'}</span></div>
    <DataTable headers={['Period','Status','Closed trades','Win rate','Net R','Expectancy R','Max DD R','MC status']} rows={['90','180','365'].map(period=>{const item=phase41.periods?.[period];const m=item?.baseline?.metrics||{};return [period+' days',item?.status||'unavailable',m.closed_trades??'—',pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.expectancy_r)+'R',fmt(m.max_drawdown_r)+'R',item?.baseline?.monte_carlo?.status||'—']})}/>
    {['90','180','365'].map(period=>{const item=phase41.periods?.[period];if(!item||item.status!=='ok')return <p className="muted-paragraph" key={period}>{period} days: {item?.message||'Historical data unavailable.'}</p>;return <div key={period} className="backtest-validation-notes"><strong>{period}-day management comparison</strong><DataTable headers={['Management','Closed','Net R','Expectancy R','Max DD R','Max loss streak']} rows={(item.management_comparison||[]).map(x=>[x.configuration,x.metrics?.closed_trades??0,fmt(x.metrics?.net_r)+'R',fmt(x.metrics?.expectancy_r)+'R',fmt(x.metrics?.max_drawdown_r)+'R',x.risk_diagnostics?.max_consecutive_losses??0])}/><p className="muted-paragraph">Monte Carlo: {item.baseline?.monte_carlo?.status||'unavailable'} · sample {item.baseline?.monte_carlo?.sample_trades??0} trades · {item.baseline?.monte_carlo?.simulations??0} simulations</p></div>})}
    <p className="muted-paragraph">Current broker reference is informational only. Swap triple-day rules, exact contract conversion and tick-level intrabar order are not modelled. This suite does not select a winning strategy.</p>
   </>}
  </Panel>
  <Panel title="Strategy Diagnostics · Market Behaviour Breakdown" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Timeframe<select value={diagnosticsTimeframe} onChange={e=>setDiagnosticsTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(tf=><option key={tf} value={tf}>{tf}</option>)}</select></label>
    <label className="field-label">Period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runDiagnostics} disabled={diagnosticsLoading}>{diagnosticsLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {diagnosticsLoading?'Analyzing…':'Run strategy diagnostics'}</button>
   </div>
   <p className="muted-paragraph">Breaks down historical simulated trades by BUY/SELL, approximate UTC session and EMA/ATR-based market regime. Spread and slippage values above are applied.</p>
   {diagnostics&&<>
    <div className="backtest-report-heading"><strong>{diagnostics.symbol} · {diagnostics.timeframe} · {diagnostics.trades_analyzed} trades analyzed</strong><span>Max losing streak: {diagnostics.max_consecutive_losses}</span></div>
    <p className="muted-paragraph">{diagnostics.session_note} {diagnostics.regime_note}</p>
    <p className="muted-paragraph">Direction breakdown</p>
    <DataTable headers={['Side','Closed','Wins','Losses','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Max loss streak']} rows={(diagnostics.by_direction||[]).map(x=>[x.group,x.closed_trades,x.wins,x.losses,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.max_consecutive_losses])}/>
    <p className="muted-paragraph">Session breakdown · UTC</p>
    <DataTable headers={['Session','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_session_utc||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Market regime breakdown</p>
    <DataTable headers={['Regime','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_market_regime||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Small samples are descriptive only. Regime labels use a simple EMA/ATR heuristic, not a formal market-regime classifier.</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Testing · Sequential Out-of-Sample Folds" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <label className="field-label">Historical period<select value={walkForwardDays} onChange={e=>setWalkForwardDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <label className="field-label">Test folds<select value={walkForwardFolds} onChange={e=>setWalkForwardFolds(e.target.value)}><option value="2">2 folds</option><option value="3">3 folds</option><option value="4">4 folds</option><option value="5">5 folds</option><option value="6">6 folds</option></select></label>
    <button className="gold-action" onClick={runWalkForward} disabled={walkForwardLoading}>{walkForwardLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkForwardLoading?'Running folds…':'Run walk-forward test'}</button>
   </div>
   <p className="muted-paragraph">Uses an initial 40% chronological warm-up, then tests sequential non-overlapping unseen windows. Each fold starts flat; open trades at fold boundaries are excluded. Costs use the spread and slippage above.</p>
   {walkForward&&<>
    <p className="muted-paragraph">{walkForward.method} · {walkForward.interpretation_note}</p>
    <DataTable headers={['Timeframe','Fold','Test candles','Closed','Win rate','Net R','Expectancy R','Profit factor']} rows={['M5','M15','H1','H4'].flatMap(tf=>{const item=walkForward.timeframes?.[tf];if(!item||item.status!=='ok')return [[tf,'—',item?.candle_count??0,'—','—','—','—',item?.message||'Insufficient data']];const foldRows=item.folds.map(f=>[tf,'Fold '+f.fold,f.test_candles,f.closed_trades,pct(f.win_rate_percent),fmt(f.net_r)+'R',fmt(f.expectancy_r)+'R',f.profit_factor_r??'—']);const total=item.combined_out_of_sample;return [...foldRows,[tf,'Combined',item.test_candles,total.closed_trades,pct(total.win_rate_percent),fmt(total.net_r)+'R',fmt(total.expectancy_r)+'R',total.profit_factor_r??'—']]})}/>
    <p className="muted-paragraph">A fold with fewer than 30 closed trades carries a small-sample warning. Walk-forward results are descriptive, not proof of a profitable edge.</p>
   </>}
  </Panel>
  {report&&<>
   <div className="backtest-report-heading"><div><strong>{report.symbol} · {report.timeframe} · {report.days_requested} days</strong><small>{report.data_source?.first_candle_time||'—'} to {report.data_source?.last_candle_time||'—'} · {report.data_source?.candles_received??report.candle_count??0} candles</small></div><button className="signal-export" onClick={exportCsv}><Download size={14}/> Export trade ledger</button></div>
   <Metrics items={[
    ['Signals',metrics.total_signals??report.total_signals??'—','Rule engine assessments'],
    ['Closed trades',metrics.closed_trades??report.closed_trades??'—','Completed TP1 / SL outcomes'],
    ['Open trades',metrics.open_trades??report.open_trades??'—','Still open at end of data'],
    ['Win rate',pct(metrics.win_rate_percent??report.win_rate_percent),'Closed trades only','green'],
    ['Net P/L',fmt(metrics.net_points??report.net_points)+' pts','Price points, not account currency'],
    ['Net R',fmt(metrics.net_r??report.net_r)+'R','Sum of trade R multiples'],
    ['Profit factor (R)',fmt(metrics.profit_factor_r??report.profit_factor_r),'Gross wins ÷ gross losses'],
    ['Max drawdown (R)',fmt(metrics.max_drawdown_r??report.max_drawdown_r)+'R','Peak-to-trough R decline']
   ]}/>
   <Panel title="Cumulative R-Multiple Curve" icon={LineChart}>
    {rCurve.length>1?<div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Cumulative R multiple by closed trade"><line x1="10" y1={180-(0-minR)/span*150} x2="790" y2={180-(0-minR)/span*150} stroke="rgba(145,165,190,.4)" strokeDasharray="5 5"/><polyline points={points} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {rCurve.length}</span></div></div>:<div className="empty-state">Not enough closed trades to draw the R-multiple curve.</div>}
   </Panel>
   <Panel title="Trade Ledger" icon={BarChart3} className="backtest-ledger">
    {trades.length?<DataTable headers={['#','Side','Signal time','Entry','Stop loss','TP1','Exit','Outcome','P/L pts','R']} rows={trades.slice().reverse().map((t,i)=>[trades.length-i,t.direction||'—',t.signal_time?new Date(t.signal_time).toLocaleString():'—',fmt(t.entry,2),fmt(t.stop_loss,2),fmt(t.take_profit,2),fmt(t.exit_price,2),<span className={'table-pill '+(t.outcome==='win'?'buy':t.outcome==='loss'?'sell':'wait')}>{t.outcome||'open'}</span>,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>:<div className="empty-state">No trade records were returned for this period.</div>}
   </Panel>
   <p className="muted-paragraph">Data source: {report.data_source?.provider||'MT5'} · {report.data_source?.history_note||'Broker history availability may vary.'}</p>
  </>}
  <Disclaimer>Backtesting is a historical simulation, not a forecast. It does not model account-currency conversion, lot sizing or guaranteed fills. Signal-only mode remains active and broker execution is disabled.</Disclaimer>
 </div>
}

function IntelligencePage() {
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [timeframe,setTimeframe]=useState('M15')
 const [profile,setProfile]=useState('balanced')
 const apiBaseRaw=import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000'
 const apiBase=apiBaseRaw.endsWith('/')?apiBaseRaw.slice(0,-1):apiBaseRaw
 const load=useCallback(async(signal)=>{
  setLoading(true)
  try{
   const params=new URLSearchParams({symbol:'XAUUSD',timeframe,strategy_profile:profile,history_limit:'250'})
   const response=await fetch(apiBase+'/api/v1/intelligence/insights?'+params,{signal})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Unable to load intelligence report.')
   if(data.status!=='ok') throw new Error(data.message||'Market assessment is unavailable.')
   setReport(data);setError('')
  }catch(e){if(e.name!=='AbortError'){setReport(null);setError(e.message||'Intelligence request failed.')}}
  finally{if(!signal?.aborted)setLoading(false)}
 },[apiBase,timeframe,profile])
 useEffect(()=>{const controller=new AbortController();Promise.resolve().then(()=>{if(!controller.signal.aborted)load(controller.signal)});return()=>controller.abort()},[load])
 const handleRefresh=()=>{setLoading(true);load() }
 const assessment=report?.current_assessment
 const history=report?.historical_outcomes
 return <div className="workspace-page">
  <PageHeading eyebrow="EXPLAINABLE ENGINE" title="AI Intelligence" description="Rule-by-rule market assessment with descriptive diagnostics from your recorded signal history." tag="READ ONLY"/>
  <div className="panel page-panel">
   <div className="panel-heading"><b><Brain size={15} className="gold-text"/>Assessment controls</b><button className="signal-export" onClick={handleRefresh} disabled={loading}><RefreshCw size={14}/>{loading?'Loading…':'Refresh'}</button></div>
   <div className="control-row"><label>Timeframe <select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{MT5_SUPPORTED_TIMEFRAMES.map(tf=><option key={tf}>{tf}</option>)}</select></label><label>Strategy profile <select value={profile} onChange={e=>setProfile(e.target.value)}>{['conservative','balanced','aggressive'].map(x=><option key={x}>{x}</option>)}</select></label></div>
  </div>
  {error&&<div className="empty-state">{error}</div>}
  {assessment&&<>
   <Metrics items={[
    ['Current assessment',assessment.direction,'Last completed candle'],
    ['Rule checklist',assessment.rule_score+'%','Not a probability'],
    ['Checks passed',assessment.checks_passed+'/'+assessment.checks_total,'Deterministic checks'],
    ['Historical closed',history?.closed_trades??0,'Recorded outcomes only']
   ]}/>
   <Panel title="Phase 13 · Market intelligence" icon={Brain}>
    <Metrics items={[
     ['Market regime',report.market_intelligence?.market_regime?.regime||'unknown','30 completed candles'],
     ['Trend strength',report.market_intelligence?.trend_strength?.label||'unknown','ADX context'],
     ['Momentum RSI',report.market_intelligence?.momentum?.rsi_14??'—','RSI(14)'],
     ['Volatility',report.market_intelligence?.volatility?.label||'unknown','ATR regime'],
     ['MTF alignment',report.market_intelligence?.multi_timeframe?.alignment||'unknown','Higher + lower timeframe'],
     ['Historical analogues',report.market_intelligence?.historical_analogues?.matches??0,'Descriptive matches only']
    ]}/>
    <p className="muted-paragraph">Liquidity: sweep {report.market_intelligence?.liquidity?.liquidity_sweep?.type||'not observed'} · premium/discount {report.market_intelligence?.liquidity?.premium_discount||'unknown'} · active OB {report.market_intelligence?.liquidity?.active_order_blocks??0} · active FVG {report.market_intelligence?.liquidity?.active_fvgs??0}</p>
    <DataTable headers={['Strategy family','Vote','Evidence']} rows={(report.market_intelligence?.strategy_comparison?.strategy_votes||[]).map(x=>[x.strategy,x.vote,x.evidence])}/>
    <p className="muted-paragraph">{report.market_intelligence?.strategy_comparison?.score_definition||'Strategy score unavailable.'}</p>
    <p className="muted-paragraph">Historical analogue method: {report.market_intelligence?.historical_analogues?.method||report.market_intelligence?.historical_analogues?.message||'Not available'} · {report.market_intelligence?.historical_analogues?.sample_warning||'Insufficient sample'}</p>
    <p className="muted-paragraph">Evidence source: {report.market_intelligence?.evidence_source?.market||'unknown'} · {report.market_intelligence?.evidence_source?.candle_count??0} completed candles · {report.market_intelligence?.evidence_source?.history_records??0} recorded outcomes.</p>
   </Panel>
   <Panel title="Signal explanation · conflicts and risk warnings" icon={ShieldAlert}>
    <p className="muted-paragraph">Supporting: {(report.signal_explanation?.supporting_evidence||[]).join(', ')||'None confirmed'}.</p>
    <p className="muted-paragraph">Conflicting: {(report.signal_explanation?.conflicting_evidence||[]).join(', ')||'No opposing vote recorded'}.</p>
    <p className="muted-paragraph">No-trade reasoning: {report.signal_explanation?.no_trade_reason||'No WAIT reason recorded.'}</p>
    {(report.signal_explanation?.risk_warnings||[]).length?<ul>{report.signal_explanation.risk_warnings.map((x,i)=><li key={i}>{x}</li>)}</ul>:<p className="muted-paragraph">No deterministic warning flags in this snapshot.</p>}
   </Panel>
   <Panel title="Explainable rule checks" icon={CheckCircle2}>
    <DataTable headers={['Check','Status','What it means']} rows={(assessment.checks||[]).map(x=>[x.name,<span className={'table-pill '+(x.status==='pass'||x.status==='observed'?'buy':'wait')}>{x.status}</span>,x.detail])}/>
    <p className="muted-paragraph">{assessment.reason}</p>
   </Panel>
   <Panel title="Recorded outcome diagnostics" icon={BarChart3}>
    <Metrics items={[
     ['BUY win rate',history?.BUY?.win_rate_percent==null?'—':history.BUY.win_rate_percent+'%',(history?.BUY?.closed_trades||0)+' closed BUY setups'],
     ['SELL win rate',history?.SELL?.win_rate_percent==null?'—':history.SELL.win_rate_percent+'%',(history?.SELL?.closed_trades||0)+' closed SELL setups'],
     ['Pending',history?.pending??0,'Awaiting TP1 / SL'],
     ['Historical losses',report.false_signal_diagnostics?.historical_losses??0,'Retrospective only']
    ]}/>
    <p className="muted-paragraph">{history?.basis}</p>
   </Panel>
   <Panel title="Historical RSI pattern diagnostics" icon={LineChart}>
    {report.pattern_diagnostics?.length?<DataTable headers={['Direction','RSI band','Closed','Win rate','Sample note']} rows={report.pattern_diagnostics.map(x=>[x.direction,x.rsi_bucket,x.closed_trades,x.win_rate_percent+'%',x.sample_warning])}/>:<div className="empty-state">No closed history with RSI values is available yet.</div>}
   </Panel>
   <Disclaimer>Historical pattern analysis is descriptive, not predictive. The checklist score is not model probability. The free USD macro calendar is integrated; stale or unavailable data remains unknown and cannot clear a setup. This page never places orders; broker execution is disabled.</Disclaimer>
  </>}
 </div>
}


function TradeJournalPage() {
 const [items,setItems]=useState([])
 const [analytics,setAnalytics]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [closeForm,setCloseForm]=useState({id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:'',closed_at:new Date().toISOString().slice(0,16)})
 const [signalId,setSignalId]=useState('')
 const [comparison,setComparison]=useState(null)
 const [compareDates,setCompareDates]=useState({current_start:'',current_end:'',previous_start:'',previous_end:''})
 const [form,setForm]=useState({symbol:'XAUUSD',direction:'BUY',entry:'',stop_loss:'',targets:'[]',opened_at:new Date().toISOString().slice(0,16),strategy:'',timeframe:'M15',session:'',volatility:'',market_regime:'',signal_explanation:'',notes:''})
 const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 const load=async()=>{
  setLoading(true);setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal?limit=5000',{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Trade journal unavailable.');setItems(data.items||[]);setAnalytics(data.analytics||null)}
  catch(e){setError(e.message||'Could not load journal.')}finally{setLoading(false)}
 }
 useEffect(()=>{load()},[])
 const closeTrade=async()=>{
  setError('')
  try{const payload={exit_price:Number(closeForm.exit_price),exit_reason:closeForm.exit_reason,net_r:Number(closeForm.net_r),net_pnl:closeForm.net_pnl===''?null:Number(closeForm.net_pnl),closed_at:new Date(closeForm.closed_at).toISOString()}
   const response=await fetch(base+'/api/v1/trade-journal/'+Number(closeForm.id),{method:'PATCH',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not close journal trade.')
   setCloseForm(v=>({...v,id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:''}));await load()
  }catch(e){setError(e.message||'Could not update trade.')}
 }
 const comparePeriods=async()=>{
  setError('')
  try{const query=new URLSearchParams(compareDates);const response=await fetch(base+'/api/v1/trade-journal/compare?'+query.toString(),{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Historical comparison failed.');setComparison(data)}
  catch(e){setError(e.message||'Could not compare historical periods.')}
 }
 const importSignal=async()=>{
  setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal/from-signal/'+Number(signalId),{method:'POST',headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not import signal.');setSignalId('');await load()}
  catch(e){setError(e.message||'Could not import signal.')}
 }
 const create=async()=>{
  setError('')
  try{
   const targets=JSON.parse(form.targets||'[]');if(!Array.isArray(targets))throw new Error('Targets must be a JSON array.')
   const payload={...form,entry:Number(form.entry),stop_loss:form.stop_loss===''?null:Number(form.stop_loss),targets,opened_at:new Date(form.opened_at).toISOString(),record_type:'manual_execution'}
   const response=await fetch(base+'/api/v1/trade-journal',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not save trade.')
   setForm(v=>({...v,entry:'',stop_loss:'',targets:'[]',signal_explanation:'',notes:''}));await load()
  }catch(e){setError(e.message||'Invalid journal entry.')}
 }
 return <div className="workspace-page">
  <PageHeading eyebrow="PHASE 11 · PERFORMANCE" title="Trade Journal & Analytics" description="Record verified or manually entered trades, review performance in R, and export historical reports."/>
  <Panel title="Add journal record" icon={BookOpen}>
   <div className="form-grid">
    {['symbol','direction','entry','stop_loss','opened_at','strategy','timeframe','session','volatility','market_regime','targets','signal_explanation','notes'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={form[key]} onChange={e=>setForm(v=>({...v,[key]:e.target.value}))} placeholder={key==='targets'?'[{"level":"TP1","price":...}]':''}/></label>)}
   </div>
   <p className="muted-paragraph">To close a trade, update its record with exit price, exit reason, closed_at, net_r and net_pnl using the journal API. Net R must reflect the actual recorded result; it is not inferred from signal targets.</p>
   <button className="gold-action" onClick={create} disabled={loading||!form.entry||!form.opened_at}>Save journal record</button>
   {error&&<p className="error-text">{error}</p>}
  </Panel>
  <Panel title="Close or import a record" icon={CheckCircle2}>
   <div className="form-grid">
    {['id','exit_price','exit_reason','net_r','net_pnl','closed_at'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={closeForm[key]} onChange={e=>setCloseForm(v=>({...v,[key]:e.target.value}))}/></label>)}
   </div>
   <button className="gold-action" onClick={closeTrade} disabled={!closeForm.id||!closeForm.exit_price||!closeForm.net_r}>Save exit details</button>
   <div className="form-grid"><label className="field"><span>Import AI signal history ID</span><input value={signalId} onChange={e=>setSignalId(e.target.value)} placeholder="Signal ID"/></label></div>
   <button className="secondary-action" onClick={importSignal} disabled={!signalId}>Import signal outcome (simulation)</button>
   <p className="muted-paragraph">Net R is entered from the verified/manual trade result. Imported AI signals are labelled as simulation and are not actual broker executions.</p>
  </Panel>
  <Panel title="Performance overview" icon={BarChart3}>
   <div className="metrics-grid">{[
    ['Closed trades',analytics?.closed_trades??0],['Win rate',analytics?.win_rate_percent==null?'—':analytics.win_rate_percent+'%'],
    ['Profit factor',analytics?.profit_factor??'—'],['Expectancy (R)',analytics?.expectancy_r??'—'],
    ['Net R',analytics?.net_r??0],['Average R',analytics?.average_r??'—'],
    ['Maximum drawdown (R)',analytics?.max_drawdown_r??0],['Win / loss streak',String(analytics?.max_consecutive_wins??0)+' / '+String(analytics?.max_consecutive_losses??0)]
   ].map(([label,value])=><div className="metric-card" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
   <div className="button-row"><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/export.csv','_blank')}>Export CSV</button><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/report.pdf','_blank')}>Download PDF report</button><button className="secondary-action" onClick={load}>Refresh</button></div>
  </Panel>
  <Panel title="Equity curve · cumulative R" icon={LineChart}>
   {analytics?.equity_curve?.length?<><svg viewBox="0 0 720 200" role="img" aria-label="Cumulative R equity curve" style={{width:'100%',height:'220px',background:'rgba(15,23,42,.35)',borderRadius:'10px'}}><line x1="10" y1="180" x2="710" y2="180" stroke="rgba(148,163,184,.35)" strokeDasharray="4 4"/><polyline points={curvePoints} fill="none" stroke="#d5ad50" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><DataTable headers={['Trade','Closed at','Cumulative R','Drawdown R']} rows={analytics.equity_curve.map(x=>[x.trade,x.closed_at,x.cumulative_r,x.drawdown_r])}/></>:<div className="empty-state">No closed journal trades with Net R are available yet.</div>}
  </Panel>
  <Panel title="Trade distribution" icon={BarChart3}>
   {analytics?.trade_distribution?<DataTable headers={['R range','Trades']} rows={Object.entries(analytics.trade_distribution).map(([k,v])=>[k,v])}/>:<div className="empty-state">No distribution data yet.</div>}
  </Panel>
  <Panel title="Monthly results" icon={CalendarDays}>
   {analytics?.monthly_heatmap&&Object.keys(analytics.monthly_heatmap).length?<div className="metrics-grid">{Object.entries(analytics.monthly_heatmap).sort((a,b)=>a[0].localeCompare(b[0])).map(([month,value])=><div className="metric-card" key={month} style={{borderColor:Number(value)>0?'#16a34a':Number(value)<0?'#dc2626':'rgba(148,163,184,.3)'}}><span>{month}</span><strong>{Number(value)>0?'+':''}{Number(value).toFixed(2)}R</strong></div>)}</div>:<div className="empty-state">Monthly results will appear after trades are closed and Net R is recorded.</div>}
  </Panel>
  <Panel title="Daily and weekly performance" icon={CalendarDays}>
   <h4>Daily Net R</h4>
   <DataTable headers={['Date (UTC)','Net R']} rows={Object.entries(analytics?.daily_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
   <h4>Weekly Net R</h4>
   <DataTable headers={['ISO week (UTC)','Net R']} rows={Object.entries(analytics?.weekly_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
  </Panel>
  <Panel title="Performance breakdowns" icon={Activity}>
   {['by_direction','by_strategy','by_timeframe','by_session','by_volatility','by_market_regime'].map(key=><div key={key}><h4>{key.replaceAll('by_','').replaceAll('_',' ')}</h4><DataTable headers={['Group','Trades','Win rate','Net R','Expectancy R']} rows={Object.entries(analytics?.[key]||{}).map(([name,v])=>[name,v.trades,v.win_rate_percent+'%',v.net_r,v.expectancy_r])}/></div>)}
  </Panel>
  <Panel title="Historical period comparison" icon={TrendingUp}>
   <div className="form-grid">{Object.keys(compareDates).map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input type="date" value={compareDates[key]} onChange={e=>setCompareDates(v=>({...v,[key]:e.target.value}))}/></label>)}</div>
   <button className="secondary-action" onClick={comparePeriods} disabled={Object.values(compareDates).some(v=>!v)}>Compare periods</button>
   {comparison&&<div className="metrics-grid">{[['Current Net R',comparison.current_period.analytics.net_r],['Previous Net R',comparison.previous_period.analytics.net_r],['Net R change',comparison.changes.net_r],['Win-rate change (pp)',comparison.changes.win_rate_percentage_points],['Trade-count change',comparison.changes.closed_trades]].map(([k,v])=><div className="metric-card" key={k}><span>{k}</span><strong>{v}</strong></div>)}</div>}
  </Panel>
  <Panel title="Journal records" icon={BookOpen}>
   {loading?<div className="empty-state">Loading journal…</div>:<DataTable headers={['ID','Signal ID','Symbol','Side','Entry','Exit','Exit reason','Time in trade','Strategy','TF','Session','Net R','Status']} rows={items.map(t=>[t.id,t.signal_id??'—',t.symbol,t.direction,t.entry,t.exit_price??'Open',t.exit_reason||'—',t.time_in_trade_seconds==null?'—':Math.round(t.time_in_trade_seconds/60)+' min',t.strategy||'—',t.timeframe||'—',t.session||'—',t.net_r??'—',t.closed_at?'Closed':'Open'])}/>}
  </Panel>
  <Disclaimer>Only journal entries with a closed_at timestamp and recorded net_r are included in performance calculations. Manual entries are not verified MT5 fills. No orders are placed.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Intelligence') return <IntelligencePage/>
 if(page==='AI Bots Control') return <BotsPage timeframe={timeframe}/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='Trade Journal') return <TradeJournalPage/>
 if(page==='Backtesting') return <BacktestingPage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage timeframe={timeframe}/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
+Number(provider.monthly_usage.estimated_cost_usd).toFixed(4)}</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">Responses use the selected timeframe's latest completed-candle assessment and locally recorded signal outcomes. News risk is taken from the configured calendar feed. If that feed is unavailable or stale, the response must retain an unknown-risk warning.</p></Panel></aside></div>
 </div>
}

const DEFAULT_SETTINGS = {asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true}
const SETTINGS_STORAGE_KEY = 'gold-ai-trading-settings-v1'

function loadSettings() {
 try {
  const stored=JSON.parse(window.localStorage.getItem(SETTINGS_STORAGE_KEY)||'null')
  if(!stored||typeof stored!=='object') return DEFAULT_SETTINGS
  return {
   asset:['XAUUSD','XAGUSD','USOIL'].includes(stored.asset)?stored.asset:DEFAULT_SETTINGS.asset,
   timeframe:['M1','M5','M15','H1','H4','D1'].includes(stored.timeframe)?stored.timeframe:DEFAULT_SETTINGS.timeframe,
   currency:['USD','USDT','EUR'].includes(stored.currency)?stored.currency:DEFAULT_SETTINGS.currency,
   theme:['Dark','Dark · High contrast'].includes(stored.theme)?stored.theme:DEFAULT_SETTINGS.theme,
   notifications:typeof stored.notifications==='boolean'?stored.notifications:DEFAULT_SETTINGS.notifications,
   sound:typeof stored.sound==='boolean'?stored.sound:DEFAULT_SETTINGS.sound,
   compact:typeof stored.compact==='boolean'?stored.compact:DEFAULT_SETTINGS.compact,
   confirm:typeof stored.confirm==='boolean'?stored.confirm:DEFAULT_SETTINGS.confirm
  }
 } catch { return DEFAULT_SETTINGS }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

function SettingsPage() {
 const [settings,setSettings]=useState(loadSettings)
 const [saveMessage,setSaveMessage]=useState('')
 const [systemStatus,setSystemStatus]=useState(null)
 const [readiness,setReadiness]=useState(null)
 const [apiMetrics,setApiMetrics]=useState(null)
 const [statusLoading,setStatusLoading]=useState(true)
 const [statusError,setStatusError]=useState('')
 const loadSystemStatus=async(signal)=>{
  try {
   const requests=await Promise.allSettled([
    fetch(API_BASE_URL+'/api/v1/system/status',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/health/ready',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/api/v1/system/metrics',{signal,headers:{Accept:'application/json'}}),
   ])
   const [statusResult,readyResult,metricsResult]=requests
   if(statusResult.status!=='fulfilled') throw statusResult.reason
   if(!statusResult.value.ok) throw new Error('Status API returned HTTP '+statusResult.value.status)
   setSystemStatus(await statusResult.value.json())
   if(readyResult.status==='fulfilled') {
    const data=await readyResult.value.json()
    setReadiness({http_status:readyResult.value.status,...data})
   } else setReadiness({status:'unavailable',message:readyResult.reason?.message||'Readiness request failed'})
   if(metricsResult.status==='fulfilled'&&metricsResult.value.ok) setApiMetrics(await metricsResult.value.json())
   else setApiMetrics(null)
   setStatusError('')
  } catch(error) {
   if(error.name!=='AbortError') {
    setSystemStatus(null);setReadiness(null);setApiMetrics(null)
    setStatusError(error.message||'Could not connect to the backend API.')
   }
  } finally {
   if(!signal?.aborted) setStatusLoading(false)
  }
 }
 const refreshSystemStatus=()=>{
  setStatusLoading(true)
  setStatusError('')
  loadSystemStatus()
 }
 useEffect(()=>{
  const controller=new AbortController()
  loadSystemStatus(controller.signal)
  return ()=>controller.abort()
 },[])
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaveMessage('')}
 const savePreferences=()=>{
  try {
   window.localStorage.setItem(SETTINGS_STORAGE_KEY,JSON.stringify(settings))
   setSaveMessage('Preferences saved on this device.')
  } catch {
   setSaveMessage('Could not save preferences. Check browser storage permissions.')
  }
 }
 const resetDefaults=()=>{setSettings({...DEFAULT_SETTINGS});setSaveMessage('Defaults restored. Click Save preferences to keep them.')}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}>
   <div className="system-status-toolbar"><span>{statusLoading?'Checking backend status…':statusError?'Backend status unavailable':'Live status from backend API'}</span><button className="signal-filter-reset" onClick={refreshSystemStatus} disabled={statusLoading}><RefreshCw size={13}/> Refresh status</button></div>
   {statusError&&<p className="risk-warning">{statusError} Check that the FastAPI server is running at {API_BASE_URL}.</p>}
   <div className="connection-grid">
    <div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div>
    <div><span>Backend API</span><b className={systemStatus?.api?.status==='online'?'green':statusLoading?'wait':'red'}>{statusLoading?'Checking':systemStatus?.api?.status||'Unavailable'}</b><small>{systemStatus?.api?.version?'Version '+systemStatus.api.version:API_BASE_URL}</small></div>
    <div><span>MT5 market data</span><b className={systemStatus?.market_data?.status==='connected'?'green':'red'}>{systemStatus?.market_data?.status||'Unknown'}</b><small>Provider: {systemStatus?.market_data?.provider||'Not configured'}</small></div>
    <div><span>AI inference</span><b className={systemStatus?.ai_inference?.status==='connected'?'green':'red'}>{systemStatus?.ai_inference?.status||'Unknown'}</b><small>Provider: {systemStatus?.ai_inference?.provider||'Not configured'}</small></div>
    <div><span>News provider</span><b className={systemStatus?.news?.status==='connected'?'green':'red'}>{systemStatus?.news?.status||'Unknown'}</b><small>Provider: {systemStatus?.news?.provider||'Not configured'}</small></div>
    <div><span>Broker execution</span><b className="wait">{systemStatus?.broker_execution?.status||'Unknown'}</b><small>{systemStatus?.broker_execution?.orders_enabled===false?'Orders disabled · Signal-only mode':'Execution state from API'}</small></div>
    <div><span>Database</span><b className={systemStatus?.database?.status==='connected'?'green':'wait'}>{systemStatus?.database?.status||'Unknown'}</b><small>SQLite · integrity {systemStatus?.database?.integrity||'not checked'} · schema v{systemStatus?.database?.schema_version??'—'}</small></div>
    <div><span>MT5 quote feed</span><b className={systemStatus?.market_data?.tick_feed?.status==='live'?'green':systemStatus?.market_data?.tick_feed?.status==='stale'?'red':'wait'}>{systemStatus?.market_data?.tick_feed?.status||'No tick yet'}</b><small>{systemStatus?.market_data?.tick_feed?.tick_age_ms==null?'Waiting for first tick':'Tick age '+systemStatus.market_data.tick_feed.tick_age_ms+' ms'} · {systemStatus?.market_data?.default_symbol||'XAUUSD'} {systemStatus?.market_data?.symbol_available===false?'symbol unavailable':''}</small></div>
    <div><span>Database readiness</span><b className={readiness?.status==='ready'?'green':'red'}>{readiness?.status||'Checking'}</b><small>HTTP {readiness?.http_status??'—'} · actual SQLite check</small></div>
    <div><span>API latency</span><b className="wait">{apiMetrics?.average_duration_ms==null?'No samples':apiMetrics.average_duration_ms+' ms avg'}</b><small>{apiMetrics?.sample_count??0} recent requests · p95 {apiMetrics?.p95_duration_ms??'—'} ms</small></div>
   </div>
  </Panel>
  <div className="settings-actions"><button className="gold-action" onClick={savePreferences}>Save preferences</button><button className="signal-filter-reset" onClick={resetDefaults}>Reset defaults</button>{saveMessage&&<span className="save-confirm">{saveMessage}</span>}</div>
  <Disclaimer>Preferences are stored in this browser on this device only. System connection indicators are fetched from the local backend API; unavailable integrations remain disconnected. These indicators do not enable broker execution.</Disclaimer>
 </div>
}


function BacktestingPage() {
 const [symbol,setSymbol]=useState('XAUUSD')
 const [timeframe,setTimeframe]=useState('M15')
 const [days,setDays]=useState('90')
 const [spread,setSpread]=useState('0')
 const [slippage,setSlippage]=useState('0')
 const [report,setReport]=useState(null)
 const [v2Report,setV2Report]=useState(null)
 const [monteCarlo,setMonteCarlo]=useState(null)
 const [monteCarloLoading,setMonteCarloLoading]=useState(false)
 const [v2Loading,setV2Loading]=useState(false)
 const [v2BreakEven,setV2BreakEven]=useState(true)
 const [v2Trailing,setV2Trailing]=useState(true)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [validationDays,setValidationDays]=useState('90')
 const [validation,setValidation]=useState(null)
 const [validationLoading,setValidationLoading]=useState(false)
 const [costReport,setCostReport]=useState(null)
 const [costLoading,setCostLoading]=useState(false)
 const [walkForward,setWalkForward]=useState(null)
 const [walkForwardLoading,setWalkForwardLoading]=useState(false)
 const [walkForwardDays,setWalkForwardDays]=useState('90')
 const [walkForwardFolds,setWalkForwardFolds]=useState('4')
 const [diagnostics,setDiagnostics]=useState(null)
 const [diagnosticsLoading,setDiagnosticsLoading]=useState(false)
 const [diagnosticsTimeframe,setDiagnosticsTimeframe]=useState('M15')
 const [comparison,setComparison]=useState(null)
 const [comparisonLoading,setComparisonLoading]=useState(false)
 const [commissionPrice,setCommissionPrice]=useState('0')
 const [walkComparison,setWalkComparison]=useState(null)
 const [walkComparisonLoading,setWalkComparisonLoading]=useState(false)
 const [phase4Grid,setPhase4Grid]=useState(null)
 const [phase4GridLoading,setPhase4GridLoading]=useState(false)
 const [phase41,setPhase41]=useState(null)
 const [phase41Loading,setPhase41Loading]=useState(false)
 const [swapLong,setSwapLong]=useState('0')
 const [swapShort,setSwapShort]=useState('0')
 const [startDate,setStartDate]=useState('')
 const [endDate,setEndDate]=useState('')
 const [startingBalance,setStartingBalance]=useState('10000')
 const [riskPercent,setRiskPercent]=useState('1')
 const [tickSize,setTickSize]=useState('0.01')
 const [tickValue,setTickValue]=useState('1')
 const [lotSize,setLotSize]=useState('0.01')
 const [maxOpenPositions,setMaxOpenPositions]=useState('1')
 const runPhase4Grid=async()=>{
  setPhase4GridLoading(true);setError('');setPhase4Grid(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,days:String(Math.max(30,Number(days)||30)),
    spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:String(lotSize),max_open_trades:String(maxOpenPositions),
    monte_carlo_simulations:'1000',
    ...(startDate?{start_date:startDate+'T00:00:00Z'}:{}),
    ...(endDate?{end_date:endDate+'T23:59:59Z'}:{}),
    starting_balance:String(startingBalance),risk_percent:String(riskPercent),
    tick_size:String(tickSize),tick_value_per_lot:String(tickValue)
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Phase 4 parameter grid failed.')
   setPhase4Grid(data)
  }catch(e){setError(e.message||'Could not run Phase 4 parameter grid.')}
  finally{setPhase4GridLoading(false)}
 }
 const runPhase41Validation=async()=>{
  setPhase41Loading(true);setError('');setPhase41(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:'0.01',max_open_trades:'1',
    monte_carlo_simulations:'1000'
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4/validation-suite?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Phase 4.1 validation failed.')
   setPhase41(data)
  }catch(e){setError(e.message||'Could not run Phase 4.1 validation.')}
  finally{setPhase41Loading(false)}
 }
 const runValidation=async()=>{
  setValidationLoading(true);setError('');setValidation(null)
  try {
   const query=new URLSearchParams({symbol,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/validation?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Strategy validation failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Insufficient historical data for validation.')
   setValidation(data)
  } catch(e) { setError(e.message||'Could not validate strategy.') }
  finally { setValidationLoading(false) }
 }
 const runCostSensitivity=async()=>{
  setCostLoading(true);setError('');setCostReport(null)
  try{
   const query=new URLSearchParams({symbol,days:String(validationDays)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/cost-sensitivity?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Cost sensitivity test failed.')
   setCostReport(data)
  }catch(e){setError(e.message||'Could not run cost sensitivity test.')}
  finally{setCostLoading(false)}
 }
 const runWalkForward=async()=>{
  setWalkForwardLoading(true);setError('');setWalkForward(null)
  try{
   const query=new URLSearchParams({symbol,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward test failed.')
   setWalkForward(data)
  }catch(e){setError(e.message||'Could not run walk-forward test.')}
  finally{setWalkForwardLoading(false)}
 }
 const runDiagnostics=async()=>{
  setDiagnosticsLoading(true);setError('');setDiagnostics(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/diagnostics?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy diagnostics failed.')
   setDiagnostics(data)
  }catch(e){setError(e.message||'Could not run strategy diagnostics.')}
  finally{setDiagnosticsLoading(false)}
 }
 const runStrategyComparison=async()=>{
  setComparisonLoading(true);setError('');setComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy comparison failed.')
   setComparison(data)
  }catch(e){setError(e.message||'Could not run strategy comparison.')}
  finally{setComparisonLoading(false)}
 }
 const runWalkForwardComparison=async()=>{
  setWalkComparisonLoading(true);setError('');setWalkComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward comparison failed.')
   setWalkComparison(data)
  }catch(e){setError(e.message||'Could not run walk-forward strategy comparison.')}
  finally{setWalkComparisonLoading(false)}
 }
 const params=()=>new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage)})
 const run=async()=>{
  setLoading(true);setError('');setReport(null)
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/run?'+params().toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Backtest request failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Historical MT5 data is unavailable.')
   setReport(data)
  } catch(e) { setError(e.message||'Could not run backtest.') }
  finally { setLoading(false) }
 }
 const runV2=async()=>{
  setV2Loading(true);setError('');setV2Report(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),break_even:String(v2BreakEven),trailing_stop:String(v2Trailing)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/v2?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Backtesting V2 failed.')
   setV2Report(data)
  }catch(e){setError(e.message||'Could not run Backtesting V2.')}
  finally{setV2Loading(false)}
 }
 const runMonteCarlo=async()=>{
  setMonteCarloLoading(true);setError('');setMonteCarlo(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),simulations:'1000'})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/monte-carlo?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Monte Carlo request failed.')
   if(data.status!=='ok') throw new Error(data.monte_carlo?.message||data.message||'Not enough closed trades for Monte Carlo.')
   setMonteCarlo(data)
  }catch(e){setError(e.message||'Could not run Monte Carlo analysis.')}
  finally{setMonteCarloLoading(false)}
 }
 const exportCsv=async()=>{
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/export?'+params().toString())
   if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||'CSV export failed.')}
   const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a')
   a.href=url;a.download='backtest_'+symbol+'_'+timeframe+'_'+days+'d.csv';a.click();URL.revokeObjectURL(url)
  } catch(e) { setError(e.message||'Could not export CSV.') }
 }
 const metrics=report?.metrics||{}
 const trades=Array.isArray(report?.trades)?report.trades:[]
 const fmt=(value,digits=2)=>Number.isFinite(Number(value))?Number(value).toFixed(digits):'—'
 const pct=value=>Number.isFinite(Number(value))?Number(value).toFixed(2)+'%':'—'
 const rCurve=trades.filter(t=>Number.isFinite(Number(t.r_multiple))).reduce((acc,t)=>{acc.push((acc[acc.length-1]||0)+Number(t.r_multiple));return acc},[])
 const minR=Math.min(0,...rCurve),maxR=Math.max(0,...rCurve),span=Math.max(maxR-minR,0.01)
 const points=rCurve.map((v,i)=>((i/Math.max(rCurve.length-1,1))*780+10)+','+(180-((v-minR)/span)*150)).join(' ')
 const phase9Equity=phase4Grid?.phase9_analytics?.equity_curve||[]
 const phase9Drawdown=phase4Grid?.phase9_analytics?.drawdown_curve||[]
 const curvePoints=(rows,key)=>{const values=rows.map(x=>Number(x[key]||0));const low=Math.min(0,...values),high=Math.max(0,...values),range=Math.max(high-low,0.01);return values.map((v,i)=>((i/Math.max(values.length-1,1))*780+10)+','+(180-((v-low)/range)*150)).join(' ')}
 return <div className="workspace-page backtesting-page">
  <PageHeading eyebrow="HISTORICAL STRATEGY LAB" title="Backtesting" description="Simulate the rule-based XAUUSD signal engine against historical MT5 candles. No broker orders are placed." tag="READ-ONLY SIMULATION"/>
  <Panel title="Backtest Configuration" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Instrument<select value={symbol} onChange={e=>setSymbol(e.target.value)}><option value="XAUUSD">XAUUSD · Gold</option></select></label>
    <label className="field-label">Timeframe<select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label className="field-label">Lookback days<input type="number" min="1" max="730" value={days} onChange={e=>setDays(e.target.value)}/></label>
    <label className="field-label">Spread (price units)<input type="number" min="0" step="0.01" value={spread} onChange={e=>setSpread(e.target.value)}/></label>
    <label className="field-label">Slippage (price units)<input type="number" min="0" step="0.01" value={slippage} onChange={e=>setSlippage(e.target.value)}/></label>
    <button className="gold-action" onClick={run} disabled={loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0}>{loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {loading?'Running simulation…':'Run backtest'}</button>
   </div>
   {error&&<p className="risk-warning">{error}</p>}
   <Disclaimer>Spread and slippage are entered in XAUUSD price units. Zero-cost settings are not realistic; use values measured from your broker before interpreting results. Historical availability depends on MT5 terminal history settings.</Disclaimer>
  </Panel>
  <Panel title="Backtesting V2 · Scaled Targets & Trade Management" icon={Target}>
   <div className="backtest-controls">
    <label className="field-label">Commission (price units / round trip)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <label className="field-label">Move stop to break-even <input type="checkbox" checked={v2BreakEven} onChange={e=>setV2BreakEven(e.target.checked)}/></label>
    <label className="field-label">ATR trailing stop <input type="checkbox" checked={v2Trailing} onChange={e=>setV2Trailing(e.target.checked)}/></label>
    <button className="gold-action" onClick={runV2} disabled={v2Loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{v2Loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {v2Loading?'Running V2…':'Run Backtesting V2'}</button>
   </div>
   {v2Report&&<>
    <Metrics items={[
     ['Closed trades',v2Report.metrics?.closed_trades??0,'Scaled TP1/TP2/TP3 simulation'],
     ['Win rate',pct(v2Report.metrics?.win_rate_percent),'Closed trades only'],
     ['Net R',fmt(v2Report.metrics?.net_r_closed)+'R','Closed trades only'],
     ['Profit factor',v2Report.metrics?.profit_factor_r??'—','R-based']
    ]}/>
    <DataTable headers={['Signal time','Side','Entry','Current SL','Targets filled','Remaining','Outcome','Net P/L','R']} rows={(v2Report.trades||[]).slice(-30).reverse().map(t=>[t.signal_time||'—',t.direction,fmt(t.entry,2),fmt(t.current_stop_loss,2),(t.target_fills||[]).map(x=>'TP'+x.target).join(', ')||'—',pct(Number(t.remaining_fraction)*100),t.outcome,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>
    <p className="muted-paragraph">TP allocation: 40% / 30% / 30%. Stop is checked before targets on each OHLC candle. ATR trailing updates after candle close and applies to the next candle. Open trades include unrealized P/L separately.</p>
   </>}
   <Disclaimer>V2 is a candle-based research simulation, not a live execution model. Commission is an approximate price-unit cost per full round trip, not a broker quote or account-currency amount. No orders are placed.</Disclaimer>
  </Panel>
  <Panel title="Monte Carlo · Trade Sequence Risk" icon={Activity}>
   <div className="panel-action-row"><p className="muted-paragraph">Resamples the V2 closed-trade R results to show a range of possible trade sequences.</p><button className="gold-action" onClick={runMonteCarlo} disabled={monteCarloLoading}>{monteCarloLoading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {monteCarloLoading?'Simulating…':'Run 1,000 simulations'}</button></div>
   {monteCarlo&&<Metrics items={[
    ['Median final R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.median)+'R','Bootstrap median'],
    ['5th percentile R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.p05)+'R','Lower-tail outcome'],
    ['95th percentile DD',fmt(monteCarlo.monte_carlo?.max_drawdown_r_percentiles?.p95)+'R','Drawdown distribution'],
    ['Negative net R',pct(monteCarlo.monte_carlo?.probability_of_negative_net_r_percent),'Simulated paths']
   ]}/>}
   {monteCarlo&&<p className="muted-paragraph">Sample: {monteCarlo.monte_carlo.sample_trades} closed trades · {monteCarlo.monte_carlo.simulations} resamples · {monteCarlo.monte_carlo.method}. {monteCarlo.monte_carlo.limitations?.join(' ')}</p>}
   <Disclaimer>Monte Carlo resamples observed outcomes; it is not a forecast, cannot model unseen market regimes, and inherits the backtest assumptions and data quality.</Disclaimer>
  </Panel>
  <Panel title="Strategy Validation · M5 / M15 / H1 / H4" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Validation period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runValidation} disabled={validationLoading}>{validationLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {validationLoading?'Validating…':'Run strategy validation'}</button>
   </div>
   {validation&&<><p className="muted-paragraph">70% chronological in-sample / 30% out-of-sample. Earlier candles are retained only for indicator warm-up. Costs use the spread and slippage values above.</p>
    <DataTable headers={['Timeframe','Candles','IS trades','IS Net R','OOS trades','OOS Net R','OOS Win rate','BUY trades','SELL trades']} rows={['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];if(!item||item.status!=='ok')return [tf,item?.candle_count??0,'—','—','Insufficient','—','—','—','—'];return [tf,item.candle_count,item.in_sample.closed_trades,fmt(item.in_sample.net_r)+'R',item.out_of_sample.closed_trades,fmt(item.out_of_sample.net_r)+'R',pct(item.out_of_sample.win_rate_percent),item.by_direction.BUY.closed_trades,item.by_direction.SELL.closed_trades]})}/>
    <div className="backtest-validation-notes">{['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];return <div key={tf}><strong>{tf}</strong><span>{item?.status==='ok'?('OOS expectancy '+fmt(item.out_of_sample.expectancy_r)+'R · PF '+fmt(item.out_of_sample.profit_factor_r)):item?.message||'No data returned'}</span></div>})}</div>
    <p className="muted-paragraph">Validation is descriptive, not an optimizer. Small out-of-sample samples are flagged and should not be treated as proof of an edge.</p>
   </>}
  </Panel>
  <Panel title="M15 Cost Sensitivity · Stress Scenarios" icon={Gauge}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Uses the selected validation period. Scenario costs are illustrative XAUUSD price-unit stress tests, not your broker's measured spread.</p><button className="gold-action" onClick={runCostSensitivity} disabled={costLoading}>{costLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {costLoading?'Testing costs…':'Run cost sensitivity'}</button></div>
   {costReport&&<><p className="muted-paragraph">{costReport.scenario_note} · {costReport.candle_count} M15 candles</p><DataTable headers={['Spread','Slippage','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(Array.isArray(costReport.scenarios)?costReport.scenarios:[]).map(s=>[fmt(s.spread_price,2),fmt(s.slippage_price,2),s.closed_trades,pct(s.win_rate_percent),fmt(s.net_r)+'R',fmt(s.expectancy_r)+'R',fmt(s.profit_factor_r),fmt(s.max_drawdown_r)+'R'])}/><p className="muted-paragraph">Monthly zero-cost breakdown</p><DataTable headers={['Month','Trades','Wins','Losses','Win rate','Net R','Net points']} rows={(Array.isArray(costReport.monthly_performance_zero_cost)?costReport.monthly_performance_zero_cost:[]).map(m=>[m.month,m.trades,m.wins,m.losses,pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.net_points)])}/></>}
  </Panel>
  <Panel title="Strategy Comparison · Fixed Filter Experiments" icon={SlidersHorizontal}>
   <div className="backtest-validation-controls">
    <label className="field-label">Commission (round-turn XAUUSD price equivalent)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <button className="gold-action" onClick={runStrategyComparison} disabled={comparisonLoading}>{comparisonLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {comparisonLoading?'Comparing…':'Run strategy comparison'}</button>
   </div>
   <p className="muted-paragraph">Compares predeclared filters only: baseline, BUY/SELL, New York session, trend-down regime and combinations. No parameter optimization and no automatic signal changes. Commission must be converted to XAUUSD price units per round-turn trade; leave zero only if you are intentionally testing without commission.</p>
   {comparison&&<>
    <div className="backtest-report-heading"><strong>{comparison.symbol} · {comparison.timeframe} · {comparison.trades_analyzed} closed trades analyzed</strong><span>{comparison.days_requested} days · {comparison.data_source?.provider||'MT5'}</span></div>
    <DataTable headers={['Scenario','Closed','Win rate','Net R after costs','Expectancy R','PF (R)','Max DD (R)','Sample']} rows={(comparison.scenarios||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.minimum_sample_met?'30+ trades':'Small sample'])}/>
    <p className="muted-paragraph">{comparison.comparison_policy} {comparison.cost_model?.commission_note}</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Strategy Comparison · Fixed Filters" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runWalkForwardComparison} disabled={walkComparisonLoading}>{walkComparisonLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkComparisonLoading?'Testing OOS folds…':'Run walk-forward comparison'}</button>
   </div>
   <p className="muted-paragraph">Runs all eight predeclared filters independently in sequential unseen folds. Uses the selected timeframe, period, fold count, spread, slippage and commission above. No strategy is changed or activated.</p>
   {walkComparison&&<>
    <div className="backtest-report-heading"><strong>{walkComparison.symbol} · {walkComparison.timeframe} · {walkComparison.days_requested} days</strong><span>{walkComparison.fold_count} folds · {walkComparison.data_source?.provider||'MT5'}</span></div>
    <p className="muted-paragraph">{walkComparison.method} · {walkComparison.interpretation_note}</p>
    <p className="muted-paragraph">Combined out-of-sample results</p>
    <DataTable headers={['Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Positive folds','Consistency']} rows={(walkComparison.combined_out_of_sample||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.positive_folds+'/'+x.tested_folds,pct(x.fold_consistency_percent)])}/>
    <p className="muted-paragraph">Per-fold breakdown</p>
    <DataTable headers={['Fold','Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)']} rows={(walkComparison.folds||[]).flatMap(f=>(f.scenarios||[]).map(x=>['Fold '+f.fold,x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—']))}/>
    <p className="muted-paragraph">Only the historical out-of-sample windows are included in combined results. Minimum 30 trades is a basic sample warning, not statistical proof. Use measured broker costs; commission is supplied in XAUUSD price-unit equivalent.</p>
   </>}
  </Panel>
  <Panel title="Phase 4 · Parameter Grid & Chronological Holdout" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Start date (optional)<input type="date" value={startDate} onChange={e=>setStartDate(e.target.value)}/></label>
    <label className="field-label">End date (optional)<input type="date" value={endDate} onChange={e=>setEndDate(e.target.value)}/></label>
    <label className="field-label">Starting balance<input type="number" min="1" step="any" value={startingBalance} onChange={e=>setStartingBalance(e.target.value)}/></label>
    <label className="field-label">Risk per trade (%)<input type="number" min="0.01" max="10" step="0.01" value={riskPercent} onChange={e=>setRiskPercent(e.target.value)}/></label>
    <label className="field-label">Tick size<input type="number" min="0.000001" step="any" value={tickSize} onChange={e=>setTickSize(e.target.value)}/></label>
    <label className="field-label">Tick value / lot (account currency)<input type="number" min="0.000001" step="any" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label>
    <label className="field-label">Simulation lot size<input type="number" min="0.0001" max="100" step="0.01" value={lotSize} onChange={e=>setLotSize(e.target.value)}/></label>
    <label className="field-label">Maximum open positions<input type="number" min="1" max="10" step="1" value={maxOpenPositions} onChange={e=>setMaxOpenPositions(e.target.value)}/></label>
   </div>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runPhase4Grid} disabled={phase4GridLoading||Number(days)<30||Number(startingBalance)<=0||Number(riskPercent)<=0||Number(tickSize)<=0||Number(tickValue)<=0||Number(lotSize)<=0||!Number.isInteger(Number(maxOpenPositions))||Number(maxOpenPositions)<1||Number(maxOpenPositions)>10||(startDate&&endDate&&startDate>=endDate)}>{phase4GridLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {phase4GridLoading?'Optimizing…':'Run parameter grid & holdout'}</button>
   </div>
   <p className="muted-paragraph">The predeclared grid compares break-even and ATR-trailing configurations. Parameters are selected on the first 70% chronological training segment, then evaluated once on the final 30% holdout. It never changes live strategy settings.</p>
   {phase4Grid&&<>
    <div className="backtest-report-heading"><strong>{phase4Grid.symbol} · {phase4Grid.timeframe} · {phase4Grid.optimization?.candidate_count??0} candidates</strong><span>{phase4Grid.optimization?.status||'Holdout report'}</span></div>
    <Metrics items={[
     ['Training trades',phase4Grid.optimization?.training_selection?.train_closed_trades??'—','Selected candidate'],
     ['Training expectancy',fmt(phase4Grid.optimization?.training_selection?.train_expectancy_r)+'R','Selection only'],
     ['OOS closed trades',phase4Grid.optimization?.out_of_sample_metrics?.closed_trades??'—','Untouched holdout'],
     ['OOS Net R',fmt(phase4Grid.optimization?.out_of_sample_metrics?.net_r)+'R','Not a forecast']
    ]}/>
    <DataTable headers={['Selected parameter','Value']} rows={Object.entries(phase4Grid.optimization?.selected_parameters||{}).map(([key,value])=>[key,String(value)])}/>
    {phase4Grid.phase9_analytics&&<>
     <Panel title="Equity & Drawdown Curves · R Multiples" icon={LineChart}>
      {phase9Equity.length>1?<><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade equity curve"><polyline points={curvePoints(phase9Equity,'equity_r')} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Equity.length}</span></div></div><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade drawdown curve"><polyline points={curvePoints(phase9Drawdown,'drawdown_r')} fill="none" stroke="#e58b8b" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Drawdown.length}</span></div></div></>:<div className="empty-state">Not enough closed trades to draw curves.</div>}
     </Panel>
     <p className="muted-paragraph">Monthly performance · UTC</p>
     <DataTable headers={['Month','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.monthly_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <Metrics items={[
      ['Average win',fmt(phase4Grid.phase9_analytics.average_win_r)+'R','Closed winners'],
      ['Average loss',fmt(phase4Grid.phase9_analytics.average_loss_r)+'R','Closed losers'],
      ['Max losing streak',phase4Grid.phase9_analytics.max_consecutive_losses??0,'Historical sequence'],
      ['Max winning streak',phase4Grid.phase9_analytics.max_consecutive_wins??0,'Historical sequence']
     ]}/>
     <p className="muted-paragraph">Daily performance · UTC</p>
     <DataTable headers={['Date','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.daily_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Session performance · UTC</p>
     <DataTable headers={['Session','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.session_performance||[]).map(x=>[x.session_utc,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Long vs short</p>
     <DataTable headers={['Direction','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.direction_performance||[]).map(x=>[x.direction,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Monte Carlo maximum losing streak · 1,000 bootstrap paths</p>
     <DataTable headers={['Median streak','75th percentile','95th percentile','Maximum observed']} rows={[[fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p50,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p75,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p95,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.maximum_observed,0)]]}/>
     <p className="muted-paragraph">{phase4Grid.phase9_analytics.analytics_basis}</p>
     <p className="muted-paragraph">Indicative risk sizing · {phase4Grid.risk_sizing_reference?.risk_percent}% risk / trade · budget {fmt(phase4Grid.risk_sizing_reference?.risk_budget_per_trade)} per trade. Lot sizes are reference estimates only; the simulation still uses the fixed lot size above.</p>
     <DataTable headers={['Entry time','Side','Stop distance','Risk budget','Indicative lots']} rows={(phase4Grid.risk_sizing_reference?.trade_estimates||[]).slice(0,30).map(x=>[x.entry_time||'—',x.direction,fmt(x.stop_distance_price,3),fmt(x.risk_budget),fmt(x.indicative_lot_size,4)])}/>
    </>}
    <p className="muted-paragraph">{phase4Grid.optimization?.policy||phase4Grid.optimization?.overfitting_controls?.join(' ')||'No parameter selection was possible with the available training sample.'}</p>
    <p className="muted-paragraph">Monte Carlo: {phase4Grid.monte_carlo?.status||'unavailable'} · {phase4Grid.monte_carlo?.sample_trades??0} closed trades · {phase4Grid.monte_carlo?.simulations??0} simulations</p>
   </>}
  </Panel>
  <Panel title="Phase 4.1 · Full Validation Suite (90 / 180 / 365 days)" icon={ShieldCheck}>
   <div className="backtest-controls">
    <label className="field-label">Long swap (price units / lot / rollover)<input type="number" step="0.001" value={swapLong} onChange={e=>setSwapLong(e.target.value)}/></label>
    <label className="field-label">Short swap (price units / lot / rollover)<input type="number" step="0.001" value={swapShort} onChange={e=>setSwapShort(e.target.value)}/></label>
    <button className="gold-action" onClick={runPhase41Validation} disabled={phase41Loading||![spread,slippage,commissionPrice,swapLong,swapShort].every(v=>Number.isFinite(Number(v)))||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{phase41Loading?<RefreshCw size={14} className="spin"/>:<ShieldCheck size={14}/>} {phase41Loading?'Running validation suite…':'Run Phase 4.1 validation suite'}</button>
   </div>
   <p className="muted-paragraph">Runs separate 90-, 180- and 365-day historical validations, compares fixed-stop / break-even / ATR-trailing management, and includes Monte Carlo and risk diagnostics. Cost values are explicit price-unit assumptions; no broker fee or swap is inferred.</p>
   {phase41&&<>
    <div className="backtest-report-heading"><strong>{phase41.symbol} · {phase41.timeframe}</strong><span>{phase41.broker_execution?.mode||'historical validation only'}</span></div>
    <DataTable headers={['Period','Status','Closed trades','Win rate','Net R','Expectancy R','Max DD R','MC status']} rows={['90','180','365'].map(period=>{const item=phase41.periods?.[period];const m=item?.baseline?.metrics||{};return [period+' days',item?.status||'unavailable',m.closed_trades??'—',pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.expectancy_r)+'R',fmt(m.max_drawdown_r)+'R',item?.baseline?.monte_carlo?.status||'—']})}/>
    {['90','180','365'].map(period=>{const item=phase41.periods?.[period];if(!item||item.status!=='ok')return <p className="muted-paragraph" key={period}>{period} days: {item?.message||'Historical data unavailable.'}</p>;return <div key={period} className="backtest-validation-notes"><strong>{period}-day management comparison</strong><DataTable headers={['Management','Closed','Net R','Expectancy R','Max DD R','Max loss streak']} rows={(item.management_comparison||[]).map(x=>[x.configuration,x.metrics?.closed_trades??0,fmt(x.metrics?.net_r)+'R',fmt(x.metrics?.expectancy_r)+'R',fmt(x.metrics?.max_drawdown_r)+'R',x.risk_diagnostics?.max_consecutive_losses??0])}/><p className="muted-paragraph">Monte Carlo: {item.baseline?.monte_carlo?.status||'unavailable'} · sample {item.baseline?.monte_carlo?.sample_trades??0} trades · {item.baseline?.monte_carlo?.simulations??0} simulations</p></div>})}
    <p className="muted-paragraph">Current broker reference is informational only. Swap triple-day rules, exact contract conversion and tick-level intrabar order are not modelled. This suite does not select a winning strategy.</p>
   </>}
  </Panel>
  <Panel title="Strategy Diagnostics · Market Behaviour Breakdown" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Timeframe<select value={diagnosticsTimeframe} onChange={e=>setDiagnosticsTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(tf=><option key={tf} value={tf}>{tf}</option>)}</select></label>
    <label className="field-label">Period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runDiagnostics} disabled={diagnosticsLoading}>{diagnosticsLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {diagnosticsLoading?'Analyzing…':'Run strategy diagnostics'}</button>
   </div>
   <p className="muted-paragraph">Breaks down historical simulated trades by BUY/SELL, approximate UTC session and EMA/ATR-based market regime. Spread and slippage values above are applied.</p>
   {diagnostics&&<>
    <div className="backtest-report-heading"><strong>{diagnostics.symbol} · {diagnostics.timeframe} · {diagnostics.trades_analyzed} trades analyzed</strong><span>Max losing streak: {diagnostics.max_consecutive_losses}</span></div>
    <p className="muted-paragraph">{diagnostics.session_note} {diagnostics.regime_note}</p>
    <p className="muted-paragraph">Direction breakdown</p>
    <DataTable headers={['Side','Closed','Wins','Losses','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Max loss streak']} rows={(diagnostics.by_direction||[]).map(x=>[x.group,x.closed_trades,x.wins,x.losses,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.max_consecutive_losses])}/>
    <p className="muted-paragraph">Session breakdown · UTC</p>
    <DataTable headers={['Session','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_session_utc||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Market regime breakdown</p>
    <DataTable headers={['Regime','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_market_regime||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Small samples are descriptive only. Regime labels use a simple EMA/ATR heuristic, not a formal market-regime classifier.</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Testing · Sequential Out-of-Sample Folds" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <label className="field-label">Historical period<select value={walkForwardDays} onChange={e=>setWalkForwardDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <label className="field-label">Test folds<select value={walkForwardFolds} onChange={e=>setWalkForwardFolds(e.target.value)}><option value="2">2 folds</option><option value="3">3 folds</option><option value="4">4 folds</option><option value="5">5 folds</option><option value="6">6 folds</option></select></label>
    <button className="gold-action" onClick={runWalkForward} disabled={walkForwardLoading}>{walkForwardLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkForwardLoading?'Running folds…':'Run walk-forward test'}</button>
   </div>
   <p className="muted-paragraph">Uses an initial 40% chronological warm-up, then tests sequential non-overlapping unseen windows. Each fold starts flat; open trades at fold boundaries are excluded. Costs use the spread and slippage above.</p>
   {walkForward&&<>
    <p className="muted-paragraph">{walkForward.method} · {walkForward.interpretation_note}</p>
    <DataTable headers={['Timeframe','Fold','Test candles','Closed','Win rate','Net R','Expectancy R','Profit factor']} rows={['M5','M15','H1','H4'].flatMap(tf=>{const item=walkForward.timeframes?.[tf];if(!item||item.status!=='ok')return [[tf,'—',item?.candle_count??0,'—','—','—','—',item?.message||'Insufficient data']];const foldRows=item.folds.map(f=>[tf,'Fold '+f.fold,f.test_candles,f.closed_trades,pct(f.win_rate_percent),fmt(f.net_r)+'R',fmt(f.expectancy_r)+'R',f.profit_factor_r??'—']);const total=item.combined_out_of_sample;return [...foldRows,[tf,'Combined',item.test_candles,total.closed_trades,pct(total.win_rate_percent),fmt(total.net_r)+'R',fmt(total.expectancy_r)+'R',total.profit_factor_r??'—']]})}/>
    <p className="muted-paragraph">A fold with fewer than 30 closed trades carries a small-sample warning. Walk-forward results are descriptive, not proof of a profitable edge.</p>
   </>}
  </Panel>
  {report&&<>
   <div className="backtest-report-heading"><div><strong>{report.symbol} · {report.timeframe} · {report.days_requested} days</strong><small>{report.data_source?.first_candle_time||'—'} to {report.data_source?.last_candle_time||'—'} · {report.data_source?.candles_received??report.candle_count??0} candles</small></div><button className="signal-export" onClick={exportCsv}><Download size={14}/> Export trade ledger</button></div>
   <Metrics items={[
    ['Signals',metrics.total_signals??report.total_signals??'—','Rule engine assessments'],
    ['Closed trades',metrics.closed_trades??report.closed_trades??'—','Completed TP1 / SL outcomes'],
    ['Open trades',metrics.open_trades??report.open_trades??'—','Still open at end of data'],
    ['Win rate',pct(metrics.win_rate_percent??report.win_rate_percent),'Closed trades only','green'],
    ['Net P/L',fmt(metrics.net_points??report.net_points)+' pts','Price points, not account currency'],
    ['Net R',fmt(metrics.net_r??report.net_r)+'R','Sum of trade R multiples'],
    ['Profit factor (R)',fmt(metrics.profit_factor_r??report.profit_factor_r),'Gross wins ÷ gross losses'],
    ['Max drawdown (R)',fmt(metrics.max_drawdown_r??report.max_drawdown_r)+'R','Peak-to-trough R decline']
   ]}/>
   <Panel title="Cumulative R-Multiple Curve" icon={LineChart}>
    {rCurve.length>1?<div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Cumulative R multiple by closed trade"><line x1="10" y1={180-(0-minR)/span*150} x2="790" y2={180-(0-minR)/span*150} stroke="rgba(145,165,190,.4)" strokeDasharray="5 5"/><polyline points={points} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {rCurve.length}</span></div></div>:<div className="empty-state">Not enough closed trades to draw the R-multiple curve.</div>}
   </Panel>
   <Panel title="Trade Ledger" icon={BarChart3} className="backtest-ledger">
    {trades.length?<DataTable headers={['#','Side','Signal time','Entry','Stop loss','TP1','Exit','Outcome','P/L pts','R']} rows={trades.slice().reverse().map((t,i)=>[trades.length-i,t.direction||'—',t.signal_time?new Date(t.signal_time).toLocaleString():'—',fmt(t.entry,2),fmt(t.stop_loss,2),fmt(t.take_profit,2),fmt(t.exit_price,2),<span className={'table-pill '+(t.outcome==='win'?'buy':t.outcome==='loss'?'sell':'wait')}>{t.outcome||'open'}</span>,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>:<div className="empty-state">No trade records were returned for this period.</div>}
   </Panel>
   <p className="muted-paragraph">Data source: {report.data_source?.provider||'MT5'} · {report.data_source?.history_note||'Broker history availability may vary.'}</p>
  </>}
  <Disclaimer>Backtesting is a historical simulation, not a forecast. It does not model account-currency conversion, lot sizing or guaranteed fills. Signal-only mode remains active and broker execution is disabled.</Disclaimer>
 </div>
}

function IntelligencePage() {
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [timeframe,setTimeframe]=useState('M15')
 const [profile,setProfile]=useState('balanced')
 const apiBaseRaw=import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000'
 const apiBase=apiBaseRaw.endsWith('/')?apiBaseRaw.slice(0,-1):apiBaseRaw
 const load=useCallback(async(signal)=>{
  setLoading(true)
  try{
   const params=new URLSearchParams({symbol:'XAUUSD',timeframe,strategy_profile:profile,history_limit:'250'})
   const response=await fetch(apiBase+'/api/v1/intelligence/insights?'+params,{signal})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Unable to load intelligence report.')
   if(data.status!=='ok') throw new Error(data.message||'Market assessment is unavailable.')
   setReport(data);setError('')
  }catch(e){if(e.name!=='AbortError'){setReport(null);setError(e.message||'Intelligence request failed.')}}
  finally{if(!signal?.aborted)setLoading(false)}
 },[apiBase,timeframe,profile])
 useEffect(()=>{const controller=new AbortController();Promise.resolve().then(()=>{if(!controller.signal.aborted)load(controller.signal)});return()=>controller.abort()},[load])
 const handleRefresh=()=>{setLoading(true);load() }
 const assessment=report?.current_assessment
 const history=report?.historical_outcomes
 return <div className="workspace-page">
  <PageHeading eyebrow="EXPLAINABLE ENGINE" title="AI Intelligence" description="Rule-by-rule market assessment with descriptive diagnostics from your recorded signal history." tag="READ ONLY"/>
  <div className="panel page-panel">
   <div className="panel-heading"><b><Brain size={15} className="gold-text"/>Assessment controls</b><button className="signal-export" onClick={handleRefresh} disabled={loading}><RefreshCw size={14}/>{loading?'Loading…':'Refresh'}</button></div>
   <div className="control-row"><label>Timeframe <select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{MT5_SUPPORTED_TIMEFRAMES.map(tf=><option key={tf}>{tf}</option>)}</select></label><label>Strategy profile <select value={profile} onChange={e=>setProfile(e.target.value)}>{['conservative','balanced','aggressive'].map(x=><option key={x}>{x}</option>)}</select></label></div>
  </div>
  {error&&<div className="empty-state">{error}</div>}
  {assessment&&<>
   <Metrics items={[
    ['Current assessment',assessment.direction,'Last completed candle'],
    ['Rule checklist',assessment.rule_score+'%','Not a probability'],
    ['Checks passed',assessment.checks_passed+'/'+assessment.checks_total,'Deterministic checks'],
    ['Historical closed',history?.closed_trades??0,'Recorded outcomes only']
   ]}/>
   <Panel title="Phase 13 · Market intelligence" icon={Brain}>
    <Metrics items={[
     ['Market regime',report.market_intelligence?.market_regime?.regime||'unknown','30 completed candles'],
     ['Trend strength',report.market_intelligence?.trend_strength?.label||'unknown','ADX context'],
     ['Momentum RSI',report.market_intelligence?.momentum?.rsi_14??'—','RSI(14)'],
     ['Volatility',report.market_intelligence?.volatility?.label||'unknown','ATR regime'],
     ['MTF alignment',report.market_intelligence?.multi_timeframe?.alignment||'unknown','Higher + lower timeframe'],
     ['Historical analogues',report.market_intelligence?.historical_analogues?.matches??0,'Descriptive matches only']
    ]}/>
    <p className="muted-paragraph">Liquidity: sweep {report.market_intelligence?.liquidity?.liquidity_sweep?.type||'not observed'} · premium/discount {report.market_intelligence?.liquidity?.premium_discount||'unknown'} · active OB {report.market_intelligence?.liquidity?.active_order_blocks??0} · active FVG {report.market_intelligence?.liquidity?.active_fvgs??0}</p>
    <DataTable headers={['Strategy family','Vote','Evidence']} rows={(report.market_intelligence?.strategy_comparison?.strategy_votes||[]).map(x=>[x.strategy,x.vote,x.evidence])}/>
    <p className="muted-paragraph">{report.market_intelligence?.strategy_comparison?.score_definition||'Strategy score unavailable.'}</p>
    <p className="muted-paragraph">Historical analogue method: {report.market_intelligence?.historical_analogues?.method||report.market_intelligence?.historical_analogues?.message||'Not available'} · {report.market_intelligence?.historical_analogues?.sample_warning||'Insufficient sample'}</p>
    <p className="muted-paragraph">Evidence source: {report.market_intelligence?.evidence_source?.market||'unknown'} · {report.market_intelligence?.market_intelligence?.evidence_source?.candle_count??report.market_intelligence?.evidence_source?.candle_count??0} completed candles · {report.market_intelligence?.evidence_source?.history_records??0} recorded outcomes.</p>
   </Panel>
   <Panel title="Signal explanation · conflicts and risk warnings" icon={ShieldAlert}>
    <p className="muted-paragraph">Supporting: {(report.signal_explanation?.supporting_evidence||[]).join(', ')||'None confirmed'}.</p>
    <p className="muted-paragraph">Conflicting: {(report.signal_explanation?.conflicting_evidence||[]).join(', ')||'No opposing vote recorded'}.</p>
    <p className="muted-paragraph">No-trade reasoning: {report.signal_explanation?.no_trade_reason||'No WAIT reason recorded.'}</p>
    {(report.signal_explanation?.risk_warnings||[]).length?<ul>{report.signal_explanation.risk_warnings.map((x,i)=><li key={i}>{x}</li>)}</ul>:<p className="muted-paragraph">No deterministic warning flags in this snapshot.</p>}
   </Panel>
   <Panel title="Explainable rule checks" icon={CheckCircle2}>
    <DataTable headers={['Check','Status','What it means']} rows={(assessment.checks||[]).map(x=>[x.name,<span className={'table-pill '+(x.status==='pass'||x.status==='observed'?'buy':'wait')}>{x.status}</span>,x.detail])}/>
    <p className="muted-paragraph">{assessment.reason}</p>
   </Panel>
   <Panel title="Recorded outcome diagnostics" icon={BarChart3}>
    <Metrics items={[
     ['BUY win rate',history?.BUY?.win_rate_percent==null?'—':history.BUY.win_rate_percent+'%',(history?.BUY?.closed_trades||0)+' closed BUY setups'],
     ['SELL win rate',history?.SELL?.win_rate_percent==null?'—':history.SELL.win_rate_percent+'%',(history?.SELL?.closed_trades||0)+' closed SELL setups'],
     ['Pending',history?.pending??0,'Awaiting TP1 / SL'],
     ['Historical losses',report.false_signal_diagnostics?.historical_losses??0,'Retrospective only']
    ]}/>
    <p className="muted-paragraph">{history?.basis}</p>
   </Panel>
   <Panel title="Historical RSI pattern diagnostics" icon={LineChart}>
    {report.pattern_diagnostics?.length?<DataTable headers={['Direction','RSI band','Closed','Win rate','Sample note']} rows={report.pattern_diagnostics.map(x=>[x.direction,x.rsi_bucket,x.closed_trades,x.win_rate_percent+'%',x.sample_warning])}/>:<div className="empty-state">No closed history with RSI values is available yet.</div>}
   </Panel>
   <Disclaimer>Historical pattern analysis is descriptive, not predictive. The checklist score is not model probability. The free USD macro calendar is integrated; stale or unavailable data remains unknown and cannot clear a setup. This page never places orders; broker execution is disabled.</Disclaimer>
  </>}
 </div>
}


function TradeJournalPage() {
 const [items,setItems]=useState([])
 const [analytics,setAnalytics]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [closeForm,setCloseForm]=useState({id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:'',closed_at:new Date().toISOString().slice(0,16)})
 const [signalId,setSignalId]=useState('')
 const [comparison,setComparison]=useState(null)
 const [compareDates,setCompareDates]=useState({current_start:'',current_end:'',previous_start:'',previous_end:''})
 const [form,setForm]=useState({symbol:'XAUUSD',direction:'BUY',entry:'',stop_loss:'',targets:'[]',opened_at:new Date().toISOString().slice(0,16),strategy:'',timeframe:'M15',session:'',volatility:'',market_regime:'',signal_explanation:'',notes:''})
 const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 const load=async()=>{
  setLoading(true);setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal?limit=5000',{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Trade journal unavailable.');setItems(data.items||[]);setAnalytics(data.analytics||null)}
  catch(e){setError(e.message||'Could not load journal.')}finally{setLoading(false)}
 }
 useEffect(()=>{load()},[])
 const closeTrade=async()=>{
  setError('')
  try{const payload={exit_price:Number(closeForm.exit_price),exit_reason:closeForm.exit_reason,net_r:Number(closeForm.net_r),net_pnl:closeForm.net_pnl===''?null:Number(closeForm.net_pnl),closed_at:new Date(closeForm.closed_at).toISOString()}
   const response=await fetch(base+'/api/v1/trade-journal/'+Number(closeForm.id),{method:'PATCH',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not close journal trade.')
   setCloseForm(v=>({...v,id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:''}));await load()
  }catch(e){setError(e.message||'Could not update trade.')}
 }
 const comparePeriods=async()=>{
  setError('')
  try{const query=new URLSearchParams(compareDates);const response=await fetch(base+'/api/v1/trade-journal/compare?'+query.toString(),{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Historical comparison failed.');setComparison(data)}
  catch(e){setError(e.message||'Could not compare historical periods.')}
 }
 const importSignal=async()=>{
  setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal/from-signal/'+Number(signalId),{method:'POST',headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not import signal.');setSignalId('');await load()}
  catch(e){setError(e.message||'Could not import signal.')}
 }
 const create=async()=>{
  setError('')
  try{
   const targets=JSON.parse(form.targets||'[]');if(!Array.isArray(targets))throw new Error('Targets must be a JSON array.')
   const payload={...form,entry:Number(form.entry),stop_loss:form.stop_loss===''?null:Number(form.stop_loss),targets,opened_at:new Date(form.opened_at).toISOString(),record_type:'manual_execution'}
   const response=await fetch(base+'/api/v1/trade-journal',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not save trade.')
   setForm(v=>({...v,entry:'',stop_loss:'',targets:'[]',signal_explanation:'',notes:''}));await load()
  }catch(e){setError(e.message||'Invalid journal entry.')}
 }
 return <div className="workspace-page">
  <PageHeading eyebrow="PHASE 11 · PERFORMANCE" title="Trade Journal & Analytics" description="Record verified or manually entered trades, review performance in R, and export historical reports."/>
  <Panel title="Add journal record" icon={BookOpen}>
   <div className="form-grid">
    {['symbol','direction','entry','stop_loss','opened_at','strategy','timeframe','session','volatility','market_regime','targets','signal_explanation','notes'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={form[key]} onChange={e=>setForm(v=>({...v,[key]:e.target.value}))} placeholder={key==='targets'?'[{"level":"TP1","price":...}]':''}/></label>)}
   </div>
   <p className="muted-paragraph">To close a trade, update its record with exit price, exit reason, closed_at, net_r and net_pnl using the journal API. Net R must reflect the actual recorded result; it is not inferred from signal targets.</p>
   <button className="gold-action" onClick={create} disabled={loading||!form.entry||!form.opened_at}>Save journal record</button>
   {error&&<p className="error-text">{error}</p>}
  </Panel>
  <Panel title="Close or import a record" icon={CheckCircle2}>
   <div className="form-grid">
    {['id','exit_price','exit_reason','net_r','net_pnl','closed_at'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={closeForm[key]} onChange={e=>setCloseForm(v=>({...v,[key]:e.target.value}))}/></label>)}
   </div>
   <button className="gold-action" onClick={closeTrade} disabled={!closeForm.id||!closeForm.exit_price||!closeForm.net_r}>Save exit details</button>
   <div className="form-grid"><label className="field"><span>Import AI signal history ID</span><input value={signalId} onChange={e=>setSignalId(e.target.value)} placeholder="Signal ID"/></label></div>
   <button className="secondary-action" onClick={importSignal} disabled={!signalId}>Import signal outcome (simulation)</button>
   <p className="muted-paragraph">Net R is entered from the verified/manual trade result. Imported AI signals are labelled as simulation and are not actual broker executions.</p>
  </Panel>
  <Panel title="Performance overview" icon={BarChart3}>
   <div className="metrics-grid">{[
    ['Closed trades',analytics?.closed_trades??0],['Win rate',analytics?.win_rate_percent==null?'—':analytics.win_rate_percent+'%'],
    ['Profit factor',analytics?.profit_factor??'—'],['Expectancy (R)',analytics?.expectancy_r??'—'],
    ['Net R',analytics?.net_r??0],['Average R',analytics?.average_r??'—'],
    ['Maximum drawdown (R)',analytics?.max_drawdown_r??0],['Win / loss streak',String(analytics?.max_consecutive_wins??0)+' / '+String(analytics?.max_consecutive_losses??0)]
   ].map(([label,value])=><div className="metric-card" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
   <div className="button-row"><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/export.csv','_blank')}>Export CSV</button><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/report.pdf','_blank')}>Download PDF report</button><button className="secondary-action" onClick={load}>Refresh</button></div>
  </Panel>
  <Panel title="Equity curve · cumulative R" icon={LineChart}>
   {analytics?.equity_curve?.length?<><svg viewBox="0 0 720 200" role="img" aria-label="Cumulative R equity curve" style={{width:'100%',height:'220px',background:'rgba(15,23,42,.35)',borderRadius:'10px'}}><line x1="10" y1="180" x2="710" y2="180" stroke="rgba(148,163,184,.35)" strokeDasharray="4 4"/><polyline points={curvePoints} fill="none" stroke="#d5ad50" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><DataTable headers={['Trade','Closed at','Cumulative R','Drawdown R']} rows={analytics.equity_curve.map(x=>[x.trade,x.closed_at,x.cumulative_r,x.drawdown_r])}/></>:<div className="empty-state">No closed journal trades with Net R are available yet.</div>}
  </Panel>
  <Panel title="Trade distribution" icon={BarChart3}>
   {analytics?.trade_distribution?<DataTable headers={['R range','Trades']} rows={Object.entries(analytics.trade_distribution).map(([k,v])=>[k,v])}/>:<div className="empty-state">No distribution data yet.</div>}
  </Panel>
  <Panel title="Monthly results" icon={CalendarDays}>
   {analytics?.monthly_heatmap&&Object.keys(analytics.monthly_heatmap).length?<div className="metrics-grid">{Object.entries(analytics.monthly_heatmap).sort((a,b)=>a[0].localeCompare(b[0])).map(([month,value])=><div className="metric-card" key={month} style={{borderColor:Number(value)>0?'#16a34a':Number(value)<0?'#dc2626':'rgba(148,163,184,.3)'}}><span>{month}</span><strong>{Number(value)>0?'+':''}{Number(value).toFixed(2)}R</strong></div>)}</div>:<div className="empty-state">Monthly results will appear after trades are closed and Net R is recorded.</div>}
  </Panel>
  <Panel title="Daily and weekly performance" icon={CalendarDays}>
   <h4>Daily Net R</h4>
   <DataTable headers={['Date (UTC)','Net R']} rows={Object.entries(analytics?.daily_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
   <h4>Weekly Net R</h4>
   <DataTable headers={['ISO week (UTC)','Net R']} rows={Object.entries(analytics?.weekly_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
  </Panel>
  <Panel title="Performance breakdowns" icon={Activity}>
   {['by_direction','by_strategy','by_timeframe','by_session','by_volatility','by_market_regime'].map(key=><div key={key}><h4>{key.replaceAll('by_','').replaceAll('_',' ')}</h4><DataTable headers={['Group','Trades','Win rate','Net R','Expectancy R']} rows={Object.entries(analytics?.[key]||{}).map(([name,v])=>[name,v.trades,v.win_rate_percent+'%',v.net_r,v.expectancy_r])}/></div>)}
  </Panel>
  <Panel title="Historical period comparison" icon={TrendingUp}>
   <div className="form-grid">{Object.keys(compareDates).map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input type="date" value={compareDates[key]} onChange={e=>setCompareDates(v=>({...v,[key]:e.target.value}))}/></label>)}</div>
   <button className="secondary-action" onClick={comparePeriods} disabled={Object.values(compareDates).some(v=>!v)}>Compare periods</button>
   {comparison&&<div className="metrics-grid">{[['Current Net R',comparison.current_period.analytics.net_r],['Previous Net R',comparison.previous_period.analytics.net_r],['Net R change',comparison.changes.net_r],['Win-rate change (pp)',comparison.changes.win_rate_percentage_points],['Trade-count change',comparison.changes.closed_trades]].map(([k,v])=><div className="metric-card" key={k}><span>{k}</span><strong>{v}</strong></div>)}</div>}
  </Panel>
  <Panel title="Journal records" icon={BookOpen}>
   {loading?<div className="empty-state">Loading journal…</div>:<DataTable headers={['ID','Signal ID','Symbol','Side','Entry','Exit','Exit reason','Time in trade','Strategy','TF','Session','Net R','Status']} rows={items.map(t=>[t.id,t.signal_id??'—',t.symbol,t.direction,t.entry,t.exit_price??'Open',t.exit_reason||'—',t.time_in_trade_seconds==null?'—':Math.round(t.time_in_trade_seconds/60)+' min',t.strategy||'—',t.timeframe||'—',t.session||'—',t.net_r??'—',t.closed_at?'Closed':'Open'])}/>}
  </Panel>
  <Disclaimer>Only journal entries with a closed_at timestamp and recorded net_r are included in performance calculations. Manual entries are not verified MT5 fills. No orders are placed.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Intelligence') return <IntelligencePage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='Trade Journal') return <TradeJournalPage/>
 if(page==='Backtesting') return <BacktestingPage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage timeframe={timeframe}/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
+Number(provider.monthly_usage.estimated_cost_usd).toFixed(4)}</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">Responses use the selected timeframe's latest completed-candle assessment and locally recorded signal outcomes. News risk is taken from the configured calendar feed. If that feed is unavailable or stale, the response must retain an unknown-risk warning.</p></Panel></aside></div>
 </div>
}

const DEFAULT_SETTINGS = {asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true}
const SETTINGS_STORAGE_KEY = 'gold-ai-trading-settings-v1'

function loadSettings() {
 try {
  const stored=JSON.parse(window.localStorage.getItem(SETTINGS_STORAGE_KEY)||'null')
  if(!stored||typeof stored!=='object') return DEFAULT_SETTINGS
  return {
   asset:['XAUUSD','XAGUSD','USOIL'].includes(stored.asset)?stored.asset:DEFAULT_SETTINGS.asset,
   timeframe:['M1','M5','M15','H1','H4','D1'].includes(stored.timeframe)?stored.timeframe:DEFAULT_SETTINGS.timeframe,
   currency:['USD','USDT','EUR'].includes(stored.currency)?stored.currency:DEFAULT_SETTINGS.currency,
   theme:['Dark','Dark · High contrast'].includes(stored.theme)?stored.theme:DEFAULT_SETTINGS.theme,
   notifications:typeof stored.notifications==='boolean'?stored.notifications:DEFAULT_SETTINGS.notifications,
   sound:typeof stored.sound==='boolean'?stored.sound:DEFAULT_SETTINGS.sound,
   compact:typeof stored.compact==='boolean'?stored.compact:DEFAULT_SETTINGS.compact,
   confirm:typeof stored.confirm==='boolean'?stored.confirm:DEFAULT_SETTINGS.confirm
  }
 } catch { return DEFAULT_SETTINGS }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

function SettingsPage() {
 const [settings,setSettings]=useState(loadSettings)
 const [saveMessage,setSaveMessage]=useState('')
 const [systemStatus,setSystemStatus]=useState(null)
 const [readiness,setReadiness]=useState(null)
 const [apiMetrics,setApiMetrics]=useState(null)
 const [statusLoading,setStatusLoading]=useState(true)
 const [statusError,setStatusError]=useState('')
 const loadSystemStatus=async(signal)=>{
  try {
   const requests=await Promise.allSettled([
    fetch(API_BASE_URL+'/api/v1/system/status',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/health/ready',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/api/v1/system/metrics',{signal,headers:{Accept:'application/json'}}),
   ])
   const [statusResult,readyResult,metricsResult]=requests
   if(statusResult.status!=='fulfilled') throw statusResult.reason
   if(!statusResult.value.ok) throw new Error('Status API returned HTTP '+statusResult.value.status)
   setSystemStatus(await statusResult.value.json())
   if(readyResult.status==='fulfilled') {
    const data=await readyResult.value.json()
    setReadiness({http_status:readyResult.value.status,...data})
   } else setReadiness({status:'unavailable',message:readyResult.reason?.message||'Readiness request failed'})
   if(metricsResult.status==='fulfilled'&&metricsResult.value.ok) setApiMetrics(await metricsResult.value.json())
   else setApiMetrics(null)
   setStatusError('')
  } catch(error) {
   if(error.name!=='AbortError') {
    setSystemStatus(null);setReadiness(null);setApiMetrics(null)
    setStatusError(error.message||'Could not connect to the backend API.')
   }
  } finally {
   if(!signal?.aborted) setStatusLoading(false)
  }
 }
 const refreshSystemStatus=()=>{
  setStatusLoading(true)
  setStatusError('')
  loadSystemStatus()
 }
 useEffect(()=>{
  const controller=new AbortController()
  loadSystemStatus(controller.signal)
  return ()=>controller.abort()
 },[])
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaveMessage('')}
 const savePreferences=()=>{
  try {
   window.localStorage.setItem(SETTINGS_STORAGE_KEY,JSON.stringify(settings))
   setSaveMessage('Preferences saved on this device.')
  } catch {
   setSaveMessage('Could not save preferences. Check browser storage permissions.')
  }
 }
 const resetDefaults=()=>{setSettings({...DEFAULT_SETTINGS});setSaveMessage('Defaults restored. Click Save preferences to keep them.')}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}>
   <div className="system-status-toolbar"><span>{statusLoading?'Checking backend status…':statusError?'Backend status unavailable':'Live status from backend API'}</span><button className="signal-filter-reset" onClick={refreshSystemStatus} disabled={statusLoading}><RefreshCw size={13}/> Refresh status</button></div>
   {statusError&&<p className="risk-warning">{statusError} Check that the FastAPI server is running at {API_BASE_URL}.</p>}
   <div className="connection-grid">
    <div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div>
    <div><span>Backend API</span><b className={systemStatus?.api?.status==='online'?'green':statusLoading?'wait':'red'}>{statusLoading?'Checking':systemStatus?.api?.status||'Unavailable'}</b><small>{systemStatus?.api?.version?'Version '+systemStatus.api.version:API_BASE_URL}</small></div>
    <div><span>MT5 market data</span><b className={systemStatus?.market_data?.status==='connected'?'green':'red'}>{systemStatus?.market_data?.status||'Unknown'}</b><small>Provider: {systemStatus?.market_data?.provider||'Not configured'}</small></div>
    <div><span>AI inference</span><b className={systemStatus?.ai_inference?.status==='connected'?'green':'red'}>{systemStatus?.ai_inference?.status||'Unknown'}</b><small>Provider: {systemStatus?.ai_inference?.provider||'Not configured'}</small></div>
    <div><span>News provider</span><b className={systemStatus?.news?.status==='connected'?'green':'red'}>{systemStatus?.news?.status||'Unknown'}</b><small>Provider: {systemStatus?.news?.provider||'Not configured'}</small></div>
    <div><span>Broker execution</span><b className="wait">{systemStatus?.broker_execution?.status||'Unknown'}</b><small>{systemStatus?.broker_execution?.orders_enabled===false?'Orders disabled · Signal-only mode':'Execution state from API'}</small></div>
    <div><span>Database</span><b className={systemStatus?.database?.status==='connected'?'green':'wait'}>{systemStatus?.database?.status||'Unknown'}</b><small>SQLite · integrity {systemStatus?.database?.integrity||'not checked'} · schema v{systemStatus?.database?.schema_version??'—'}</small></div>
    <div><span>MT5 quote feed</span><b className={systemStatus?.market_data?.tick_feed?.status==='live'?'green':systemStatus?.market_data?.tick_feed?.status==='stale'?'red':'wait'}>{systemStatus?.market_data?.tick_feed?.status||'No tick yet'}</b><small>{systemStatus?.market_data?.tick_feed?.tick_age_ms==null?'Waiting for first tick':'Tick age '+systemStatus.market_data.tick_feed.tick_age_ms+' ms'} · {systemStatus?.market_data?.default_symbol||'XAUUSD'} {systemStatus?.market_data?.symbol_available===false?'symbol unavailable':''}</small></div>
    <div><span>Database readiness</span><b className={readiness?.status==='ready'?'green':'red'}>{readiness?.status||'Checking'}</b><small>HTTP {readiness?.http_status??'—'} · actual SQLite check</small></div>
    <div><span>API latency</span><b className="wait">{apiMetrics?.average_duration_ms==null?'No samples':apiMetrics.average_duration_ms+' ms avg'}</b><small>{apiMetrics?.sample_count??0} recent requests · p95 {apiMetrics?.p95_duration_ms??'—'} ms</small></div>
   </div>
  </Panel>
  <div className="settings-actions"><button className="gold-action" onClick={savePreferences}>Save preferences</button><button className="signal-filter-reset" onClick={resetDefaults}>Reset defaults</button>{saveMessage&&<span className="save-confirm">{saveMessage}</span>}</div>
  <Disclaimer>Preferences are stored in this browser on this device only. System connection indicators are fetched from the local backend API; unavailable integrations remain disconnected. These indicators do not enable broker execution.</Disclaimer>
 </div>
}


function BacktestingPage() {
 const [symbol,setSymbol]=useState('XAUUSD')
 const [timeframe,setTimeframe]=useState('M15')
 const [days,setDays]=useState('90')
 const [spread,setSpread]=useState('0')
 const [slippage,setSlippage]=useState('0')
 const [report,setReport]=useState(null)
 const [v2Report,setV2Report]=useState(null)
 const [monteCarlo,setMonteCarlo]=useState(null)
 const [monteCarloLoading,setMonteCarloLoading]=useState(false)
 const [v2Loading,setV2Loading]=useState(false)
 const [v2BreakEven,setV2BreakEven]=useState(true)
 const [v2Trailing,setV2Trailing]=useState(true)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [validationDays,setValidationDays]=useState('90')
 const [validation,setValidation]=useState(null)
 const [validationLoading,setValidationLoading]=useState(false)
 const [costReport,setCostReport]=useState(null)
 const [costLoading,setCostLoading]=useState(false)
 const [walkForward,setWalkForward]=useState(null)
 const [walkForwardLoading,setWalkForwardLoading]=useState(false)
 const [walkForwardDays,setWalkForwardDays]=useState('90')
 const [walkForwardFolds,setWalkForwardFolds]=useState('4')
 const [diagnostics,setDiagnostics]=useState(null)
 const [diagnosticsLoading,setDiagnosticsLoading]=useState(false)
 const [diagnosticsTimeframe,setDiagnosticsTimeframe]=useState('M15')
 const [comparison,setComparison]=useState(null)
 const [comparisonLoading,setComparisonLoading]=useState(false)
 const [commissionPrice,setCommissionPrice]=useState('0')
 const [walkComparison,setWalkComparison]=useState(null)
 const [walkComparisonLoading,setWalkComparisonLoading]=useState(false)
 const [phase4Grid,setPhase4Grid]=useState(null)
 const [phase4GridLoading,setPhase4GridLoading]=useState(false)
 const [phase41,setPhase41]=useState(null)
 const [phase41Loading,setPhase41Loading]=useState(false)
 const [swapLong,setSwapLong]=useState('0')
 const [swapShort,setSwapShort]=useState('0')
 const [startDate,setStartDate]=useState('')
 const [endDate,setEndDate]=useState('')
 const [startingBalance,setStartingBalance]=useState('10000')
 const [riskPercent,setRiskPercent]=useState('1')
 const [tickSize,setTickSize]=useState('0.01')
 const [tickValue,setTickValue]=useState('1')
 const [lotSize,setLotSize]=useState('0.01')
 const [maxOpenPositions,setMaxOpenPositions]=useState('1')
 const runPhase4Grid=async()=>{
  setPhase4GridLoading(true);setError('');setPhase4Grid(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,days:String(Math.max(30,Number(days)||30)),
    spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:String(lotSize),max_open_trades:String(maxOpenPositions),
    monte_carlo_simulations:'1000',
    ...(startDate?{start_date:startDate+'T00:00:00Z'}:{}),
    ...(endDate?{end_date:endDate+'T23:59:59Z'}:{}),
    starting_balance:String(startingBalance),risk_percent:String(riskPercent),
    tick_size:String(tickSize),tick_value_per_lot:String(tickValue)
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Phase 4 parameter grid failed.')
   setPhase4Grid(data)
  }catch(e){setError(e.message||'Could not run Phase 4 parameter grid.')}
  finally{setPhase4GridLoading(false)}
 }
 const runPhase41Validation=async()=>{
  setPhase41Loading(true);setError('');setPhase41(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:'0.01',max_open_trades:'1',
    monte_carlo_simulations:'1000'
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4/validation-suite?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Phase 4.1 validation failed.')
   setPhase41(data)
  }catch(e){setError(e.message||'Could not run Phase 4.1 validation.')}
  finally{setPhase41Loading(false)}
 }
 const runValidation=async()=>{
  setValidationLoading(true);setError('');setValidation(null)
  try {
   const query=new URLSearchParams({symbol,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/validation?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Strategy validation failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Insufficient historical data for validation.')
   setValidation(data)
  } catch(e) { setError(e.message||'Could not validate strategy.') }
  finally { setValidationLoading(false) }
 }
 const runCostSensitivity=async()=>{
  setCostLoading(true);setError('');setCostReport(null)
  try{
   const query=new URLSearchParams({symbol,days:String(validationDays)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/cost-sensitivity?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Cost sensitivity test failed.')
   setCostReport(data)
  }catch(e){setError(e.message||'Could not run cost sensitivity test.')}
  finally{setCostLoading(false)}
 }
 const runWalkForward=async()=>{
  setWalkForwardLoading(true);setError('');setWalkForward(null)
  try{
   const query=new URLSearchParams({symbol,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward test failed.')
   setWalkForward(data)
  }catch(e){setError(e.message||'Could not run walk-forward test.')}
  finally{setWalkForwardLoading(false)}
 }
 const runDiagnostics=async()=>{
  setDiagnosticsLoading(true);setError('');setDiagnostics(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/diagnostics?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy diagnostics failed.')
   setDiagnostics(data)
  }catch(e){setError(e.message||'Could not run strategy diagnostics.')}
  finally{setDiagnosticsLoading(false)}
 }
 const runStrategyComparison=async()=>{
  setComparisonLoading(true);setError('');setComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy comparison failed.')
   setComparison(data)
  }catch(e){setError(e.message||'Could not run strategy comparison.')}
  finally{setComparisonLoading(false)}
 }
 const runWalkForwardComparison=async()=>{
  setWalkComparisonLoading(true);setError('');setWalkComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward comparison failed.')
   setWalkComparison(data)
  }catch(e){setError(e.message||'Could not run walk-forward strategy comparison.')}
  finally{setWalkComparisonLoading(false)}
 }
 const params=()=>new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage)})
 const run=async()=>{
  setLoading(true);setError('');setReport(null)
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/run?'+params().toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Backtest request failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Historical MT5 data is unavailable.')
   setReport(data)
  } catch(e) { setError(e.message||'Could not run backtest.') }
  finally { setLoading(false) }
 }
 const runV2=async()=>{
  setV2Loading(true);setError('');setV2Report(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),break_even:String(v2BreakEven),trailing_stop:String(v2Trailing)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/v2?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Backtesting V2 failed.')
   setV2Report(data)
  }catch(e){setError(e.message||'Could not run Backtesting V2.')}
  finally{setV2Loading(false)}
 }
 const runMonteCarlo=async()=>{
  setMonteCarloLoading(true);setError('');setMonteCarlo(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),simulations:'1000'})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/monte-carlo?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Monte Carlo request failed.')
   if(data.status!=='ok') throw new Error(data.monte_carlo?.message||data.message||'Not enough closed trades for Monte Carlo.')
   setMonteCarlo(data)
  }catch(e){setError(e.message||'Could not run Monte Carlo analysis.')}
  finally{setMonteCarloLoading(false)}
 }
 const exportCsv=async()=>{
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/export?'+params().toString())
   if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||'CSV export failed.')}
   const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a')
   a.href=url;a.download='backtest_'+symbol+'_'+timeframe+'_'+days+'d.csv';a.click();URL.revokeObjectURL(url)
  } catch(e) { setError(e.message||'Could not export CSV.') }
 }
 const metrics=report?.metrics||{}
 const trades=Array.isArray(report?.trades)?report.trades:[]
 const fmt=(value,digits=2)=>Number.isFinite(Number(value))?Number(value).toFixed(digits):'—'
 const pct=value=>Number.isFinite(Number(value))?Number(value).toFixed(2)+'%':'—'
 const rCurve=trades.filter(t=>Number.isFinite(Number(t.r_multiple))).reduce((acc,t)=>{acc.push((acc[acc.length-1]||0)+Number(t.r_multiple));return acc},[])
 const minR=Math.min(0,...rCurve),maxR=Math.max(0,...rCurve),span=Math.max(maxR-minR,0.01)
 const points=rCurve.map((v,i)=>((i/Math.max(rCurve.length-1,1))*780+10)+','+(180-((v-minR)/span)*150)).join(' ')
 const phase9Equity=phase4Grid?.phase9_analytics?.equity_curve||[]
 const phase9Drawdown=phase4Grid?.phase9_analytics?.drawdown_curve||[]
 const curvePoints=(rows,key)=>{const values=rows.map(x=>Number(x[key]||0));const low=Math.min(0,...values),high=Math.max(0,...values),range=Math.max(high-low,0.01);return values.map((v,i)=>((i/Math.max(values.length-1,1))*780+10)+','+(180-((v-low)/range)*150)).join(' ')}
 return <div className="workspace-page backtesting-page">
  <PageHeading eyebrow="HISTORICAL STRATEGY LAB" title="Backtesting" description="Simulate the rule-based XAUUSD signal engine against historical MT5 candles. No broker orders are placed." tag="READ-ONLY SIMULATION"/>
  <Panel title="Backtest Configuration" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Instrument<select value={symbol} onChange={e=>setSymbol(e.target.value)}><option value="XAUUSD">XAUUSD · Gold</option></select></label>
    <label className="field-label">Timeframe<select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label className="field-label">Lookback days<input type="number" min="1" max="730" value={days} onChange={e=>setDays(e.target.value)}/></label>
    <label className="field-label">Spread (price units)<input type="number" min="0" step="0.01" value={spread} onChange={e=>setSpread(e.target.value)}/></label>
    <label className="field-label">Slippage (price units)<input type="number" min="0" step="0.01" value={slippage} onChange={e=>setSlippage(e.target.value)}/></label>
    <button className="gold-action" onClick={run} disabled={loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0}>{loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {loading?'Running simulation…':'Run backtest'}</button>
   </div>
   {error&&<p className="risk-warning">{error}</p>}
   <Disclaimer>Spread and slippage are entered in XAUUSD price units. Zero-cost settings are not realistic; use values measured from your broker before interpreting results. Historical availability depends on MT5 terminal history settings.</Disclaimer>
  </Panel>
  <Panel title="Backtesting V2 · Scaled Targets & Trade Management" icon={Target}>
   <div className="backtest-controls">
    <label className="field-label">Commission (price units / round trip)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <label className="field-label">Move stop to break-even <input type="checkbox" checked={v2BreakEven} onChange={e=>setV2BreakEven(e.target.checked)}/></label>
    <label className="field-label">ATR trailing stop <input type="checkbox" checked={v2Trailing} onChange={e=>setV2Trailing(e.target.checked)}/></label>
    <button className="gold-action" onClick={runV2} disabled={v2Loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{v2Loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {v2Loading?'Running V2…':'Run Backtesting V2'}</button>
   </div>
   {v2Report&&<>
    <Metrics items={[
     ['Closed trades',v2Report.metrics?.closed_trades??0,'Scaled TP1/TP2/TP3 simulation'],
     ['Win rate',pct(v2Report.metrics?.win_rate_percent),'Closed trades only'],
     ['Net R',fmt(v2Report.metrics?.net_r_closed)+'R','Closed trades only'],
     ['Profit factor',v2Report.metrics?.profit_factor_r??'—','R-based']
    ]}/>
    <DataTable headers={['Signal time','Side','Entry','Current SL','Targets filled','Remaining','Outcome','Net P/L','R']} rows={(v2Report.trades||[]).slice(-30).reverse().map(t=>[t.signal_time||'—',t.direction,fmt(t.entry,2),fmt(t.current_stop_loss,2),(t.target_fills||[]).map(x=>'TP'+x.target).join(', ')||'—',pct(Number(t.remaining_fraction)*100),t.outcome,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>
    <p className="muted-paragraph">TP allocation: 40% / 30% / 30%. Stop is checked before targets on each OHLC candle. ATR trailing updates after candle close and applies to the next candle. Open trades include unrealized P/L separately.</p>
   </>}
   <Disclaimer>V2 is a candle-based research simulation, not a live execution model. Commission is an approximate price-unit cost per full round trip, not a broker quote or account-currency amount. No orders are placed.</Disclaimer>
  </Panel>
  <Panel title="Monte Carlo · Trade Sequence Risk" icon={Activity}>
   <div className="panel-action-row"><p className="muted-paragraph">Resamples the V2 closed-trade R results to show a range of possible trade sequences.</p><button className="gold-action" onClick={runMonteCarlo} disabled={monteCarloLoading}>{monteCarloLoading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {monteCarloLoading?'Simulating…':'Run 1,000 simulations'}</button></div>
   {monteCarlo&&<Metrics items={[
    ['Median final R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.median)+'R','Bootstrap median'],
    ['5th percentile R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.p05)+'R','Lower-tail outcome'],
    ['95th percentile DD',fmt(monteCarlo.monte_carlo?.max_drawdown_r_percentiles?.p95)+'R','Drawdown distribution'],
    ['Negative net R',pct(monteCarlo.monte_carlo?.probability_of_negative_net_r_percent),'Simulated paths']
   ]}/>}
   {monteCarlo&&<p className="muted-paragraph">Sample: {monteCarlo.monte_carlo.sample_trades} closed trades · {monteCarlo.monte_carlo.simulations} resamples · {monteCarlo.monte_carlo.method}. {monteCarlo.monte_carlo.limitations?.join(' ')}</p>}
   <Disclaimer>Monte Carlo resamples observed outcomes; it is not a forecast, cannot model unseen market regimes, and inherits the backtest assumptions and data quality.</Disclaimer>
  </Panel>
  <Panel title="Strategy Validation · M5 / M15 / H1 / H4" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Validation period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runValidation} disabled={validationLoading}>{validationLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {validationLoading?'Validating…':'Run strategy validation'}</button>
   </div>
   {validation&&<><p className="muted-paragraph">70% chronological in-sample / 30% out-of-sample. Earlier candles are retained only for indicator warm-up. Costs use the spread and slippage values above.</p>
    <DataTable headers={['Timeframe','Candles','IS trades','IS Net R','OOS trades','OOS Net R','OOS Win rate','BUY trades','SELL trades']} rows={['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];if(!item||item.status!=='ok')return [tf,item?.candle_count??0,'—','—','Insufficient','—','—','—','—'];return [tf,item.candle_count,item.in_sample.closed_trades,fmt(item.in_sample.net_r)+'R',item.out_of_sample.closed_trades,fmt(item.out_of_sample.net_r)+'R',pct(item.out_of_sample.win_rate_percent),item.by_direction.BUY.closed_trades,item.by_direction.SELL.closed_trades]})}/>
    <div className="backtest-validation-notes">{['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];return <div key={tf}><strong>{tf}</strong><span>{item?.status==='ok'?('OOS expectancy '+fmt(item.out_of_sample.expectancy_r)+'R · PF '+fmt(item.out_of_sample.profit_factor_r)):item?.message||'No data returned'}</span></div>})}</div>
    <p className="muted-paragraph">Validation is descriptive, not an optimizer. Small out-of-sample samples are flagged and should not be treated as proof of an edge.</p>
   </>}
  </Panel>
  <Panel title="M15 Cost Sensitivity · Stress Scenarios" icon={Gauge}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Uses the selected validation period. Scenario costs are illustrative XAUUSD price-unit stress tests, not your broker's measured spread.</p><button className="gold-action" onClick={runCostSensitivity} disabled={costLoading}>{costLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {costLoading?'Testing costs…':'Run cost sensitivity'}</button></div>
   {costReport&&<><p className="muted-paragraph">{costReport.scenario_note} · {costReport.candle_count} M15 candles</p><DataTable headers={['Spread','Slippage','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(Array.isArray(costReport.scenarios)?costReport.scenarios:[]).map(s=>[fmt(s.spread_price,2),fmt(s.slippage_price,2),s.closed_trades,pct(s.win_rate_percent),fmt(s.net_r)+'R',fmt(s.expectancy_r)+'R',fmt(s.profit_factor_r),fmt(s.max_drawdown_r)+'R'])}/><p className="muted-paragraph">Monthly zero-cost breakdown</p><DataTable headers={['Month','Trades','Wins','Losses','Win rate','Net R','Net points']} rows={(Array.isArray(costReport.monthly_performance_zero_cost)?costReport.monthly_performance_zero_cost:[]).map(m=>[m.month,m.trades,m.wins,m.losses,pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.net_points)])}/></>}
  </Panel>
  <Panel title="Strategy Comparison · Fixed Filter Experiments" icon={SlidersHorizontal}>
   <div className="backtest-validation-controls">
    <label className="field-label">Commission (round-turn XAUUSD price equivalent)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <button className="gold-action" onClick={runStrategyComparison} disabled={comparisonLoading}>{comparisonLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {comparisonLoading?'Comparing…':'Run strategy comparison'}</button>
   </div>
   <p className="muted-paragraph">Compares predeclared filters only: baseline, BUY/SELL, New York session, trend-down regime and combinations. No parameter optimization and no automatic signal changes. Commission must be converted to XAUUSD price units per round-turn trade; leave zero only if you are intentionally testing without commission.</p>
   {comparison&&<>
    <div className="backtest-report-heading"><strong>{comparison.symbol} · {comparison.timeframe} · {comparison.trades_analyzed} closed trades analyzed</strong><span>{comparison.days_requested} days · {comparison.data_source?.provider||'MT5'}</span></div>
    <DataTable headers={['Scenario','Closed','Win rate','Net R after costs','Expectancy R','PF (R)','Max DD (R)','Sample']} rows={(comparison.scenarios||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.minimum_sample_met?'30+ trades':'Small sample'])}/>
    <p className="muted-paragraph">{comparison.comparison_policy} {comparison.cost_model?.commission_note}</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Strategy Comparison · Fixed Filters" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runWalkForwardComparison} disabled={walkComparisonLoading}>{walkComparisonLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkComparisonLoading?'Testing OOS folds…':'Run walk-forward comparison'}</button>
   </div>
   <p className="muted-paragraph">Runs all eight predeclared filters independently in sequential unseen folds. Uses the selected timeframe, period, fold count, spread, slippage and commission above. No strategy is changed or activated.</p>
   {walkComparison&&<>
    <div className="backtest-report-heading"><strong>{walkComparison.symbol} · {walkComparison.timeframe} · {walkComparison.days_requested} days</strong><span>{walkComparison.fold_count} folds · {walkComparison.data_source?.provider||'MT5'}</span></div>
    <p className="muted-paragraph">{walkComparison.method} · {walkComparison.interpretation_note}</p>
    <p className="muted-paragraph">Combined out-of-sample results</p>
    <DataTable headers={['Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Positive folds','Consistency']} rows={(walkComparison.combined_out_of_sample||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.positive_folds+'/'+x.tested_folds,pct(x.fold_consistency_percent)])}/>
    <p className="muted-paragraph">Per-fold breakdown</p>
    <DataTable headers={['Fold','Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)']} rows={(walkComparison.folds||[]).flatMap(f=>(f.scenarios||[]).map(x=>['Fold '+f.fold,x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—']))}/>
    <p className="muted-paragraph">Only the historical out-of-sample windows are included in combined results. Minimum 30 trades is a basic sample warning, not statistical proof. Use measured broker costs; commission is supplied in XAUUSD price-unit equivalent.</p>
   </>}
  </Panel>
  <Panel title="Phase 4 · Parameter Grid & Chronological Holdout" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Start date (optional)<input type="date" value={startDate} onChange={e=>setStartDate(e.target.value)}/></label>
    <label className="field-label">End date (optional)<input type="date" value={endDate} onChange={e=>setEndDate(e.target.value)}/></label>
    <label className="field-label">Starting balance<input type="number" min="1" step="any" value={startingBalance} onChange={e=>setStartingBalance(e.target.value)}/></label>
    <label className="field-label">Risk per trade (%)<input type="number" min="0.01" max="10" step="0.01" value={riskPercent} onChange={e=>setRiskPercent(e.target.value)}/></label>
    <label className="field-label">Tick size<input type="number" min="0.000001" step="any" value={tickSize} onChange={e=>setTickSize(e.target.value)}/></label>
    <label className="field-label">Tick value / lot (account currency)<input type="number" min="0.000001" step="any" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label>
    <label className="field-label">Simulation lot size<input type="number" min="0.0001" max="100" step="0.01" value={lotSize} onChange={e=>setLotSize(e.target.value)}/></label>
    <label className="field-label">Maximum open positions<input type="number" min="1" max="10" step="1" value={maxOpenPositions} onChange={e=>setMaxOpenPositions(e.target.value)}/></label>
   </div>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runPhase4Grid} disabled={phase4GridLoading||Number(days)<30||Number(startingBalance)<=0||Number(riskPercent)<=0||Number(tickSize)<=0||Number(tickValue)<=0||Number(lotSize)<=0||!Number.isInteger(Number(maxOpenPositions))||Number(maxOpenPositions)<1||Number(maxOpenPositions)>10||(startDate&&endDate&&startDate>=endDate)}>{phase4GridLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {phase4GridLoading?'Optimizing…':'Run parameter grid & holdout'}</button>
   </div>
   <p className="muted-paragraph">The predeclared grid compares break-even and ATR-trailing configurations. Parameters are selected on the first 70% chronological training segment, then evaluated once on the final 30% holdout. It never changes live strategy settings.</p>
   {phase4Grid&&<>
    <div className="backtest-report-heading"><strong>{phase4Grid.symbol} · {phase4Grid.timeframe} · {phase4Grid.optimization?.candidate_count??0} candidates</strong><span>{phase4Grid.optimization?.status||'Holdout report'}</span></div>
    <Metrics items={[
     ['Training trades',phase4Grid.optimization?.training_selection?.train_closed_trades??'—','Selected candidate'],
     ['Training expectancy',fmt(phase4Grid.optimization?.training_selection?.train_expectancy_r)+'R','Selection only'],
     ['OOS closed trades',phase4Grid.optimization?.out_of_sample_metrics?.closed_trades??'—','Untouched holdout'],
     ['OOS Net R',fmt(phase4Grid.optimization?.out_of_sample_metrics?.net_r)+'R','Not a forecast']
    ]}/>
    <DataTable headers={['Selected parameter','Value']} rows={Object.entries(phase4Grid.optimization?.selected_parameters||{}).map(([key,value])=>[key,String(value)])}/>
    {phase4Grid.phase9_analytics&&<>
     <Panel title="Equity & Drawdown Curves · R Multiples" icon={LineChart}>
      {phase9Equity.length>1?<><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade equity curve"><polyline points={curvePoints(phase9Equity,'equity_r')} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Equity.length}</span></div></div><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade drawdown curve"><polyline points={curvePoints(phase9Drawdown,'drawdown_r')} fill="none" stroke="#e58b8b" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Drawdown.length}</span></div></div></>:<div className="empty-state">Not enough closed trades to draw curves.</div>}
     </Panel>
     <p className="muted-paragraph">Monthly performance · UTC</p>
     <DataTable headers={['Month','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.monthly_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <Metrics items={[
      ['Average win',fmt(phase4Grid.phase9_analytics.average_win_r)+'R','Closed winners'],
      ['Average loss',fmt(phase4Grid.phase9_analytics.average_loss_r)+'R','Closed losers'],
      ['Max losing streak',phase4Grid.phase9_analytics.max_consecutive_losses??0,'Historical sequence'],
      ['Max winning streak',phase4Grid.phase9_analytics.max_consecutive_wins??0,'Historical sequence']
     ]}/>
     <p className="muted-paragraph">Daily performance · UTC</p>
     <DataTable headers={['Date','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.daily_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Session performance · UTC</p>
     <DataTable headers={['Session','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.session_performance||[]).map(x=>[x.session_utc,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Long vs short</p>
     <DataTable headers={['Direction','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.direction_performance||[]).map(x=>[x.direction,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Monte Carlo maximum losing streak · 1,000 bootstrap paths</p>
     <DataTable headers={['Median streak','75th percentile','95th percentile','Maximum observed']} rows={[[fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p50,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p75,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p95,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.maximum_observed,0)]]}/>
     <p className="muted-paragraph">{phase4Grid.phase9_analytics.analytics_basis}</p>
     <p className="muted-paragraph">Indicative risk sizing · {phase4Grid.risk_sizing_reference?.risk_percent}% risk / trade · budget {fmt(phase4Grid.risk_sizing_reference?.risk_budget_per_trade)} per trade. Lot sizes are reference estimates only; the simulation still uses the fixed lot size above.</p>
     <DataTable headers={['Entry time','Side','Stop distance','Risk budget','Indicative lots']} rows={(phase4Grid.risk_sizing_reference?.trade_estimates||[]).slice(0,30).map(x=>[x.entry_time||'—',x.direction,fmt(x.stop_distance_price,3),fmt(x.risk_budget),fmt(x.indicative_lot_size,4)])}/>
    </>}
    <p className="muted-paragraph">{phase4Grid.optimization?.policy||phase4Grid.optimization?.overfitting_controls?.join(' ')||'No parameter selection was possible with the available training sample.'}</p>
    <p className="muted-paragraph">Monte Carlo: {phase4Grid.monte_carlo?.status||'unavailable'} · {phase4Grid.monte_carlo?.sample_trades??0} closed trades · {phase4Grid.monte_carlo?.simulations??0} simulations</p>
   </>}
  </Panel>
  <Panel title="Phase 4.1 · Full Validation Suite (90 / 180 / 365 days)" icon={ShieldCheck}>
   <div className="backtest-controls">
    <label className="field-label">Long swap (price units / lot / rollover)<input type="number" step="0.001" value={swapLong} onChange={e=>setSwapLong(e.target.value)}/></label>
    <label className="field-label">Short swap (price units / lot / rollover)<input type="number" step="0.001" value={swapShort} onChange={e=>setSwapShort(e.target.value)}/></label>
    <button className="gold-action" onClick={runPhase41Validation} disabled={phase41Loading||![spread,slippage,commissionPrice,swapLong,swapShort].every(v=>Number.isFinite(Number(v)))||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{phase41Loading?<RefreshCw size={14} className="spin"/>:<ShieldCheck size={14}/>} {phase41Loading?'Running validation suite…':'Run Phase 4.1 validation suite'}</button>
   </div>
   <p className="muted-paragraph">Runs separate 90-, 180- and 365-day historical validations, compares fixed-stop / break-even / ATR-trailing management, and includes Monte Carlo and risk diagnostics. Cost values are explicit price-unit assumptions; no broker fee or swap is inferred.</p>
   {phase41&&<>
    <div className="backtest-report-heading"><strong>{phase41.symbol} · {phase41.timeframe}</strong><span>{phase41.broker_execution?.mode||'historical validation only'}</span></div>
    <DataTable headers={['Period','Status','Closed trades','Win rate','Net R','Expectancy R','Max DD R','MC status']} rows={['90','180','365'].map(period=>{const item=phase41.periods?.[period];const m=item?.baseline?.metrics||{};return [period+' days',item?.status||'unavailable',m.closed_trades??'—',pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.expectancy_r)+'R',fmt(m.max_drawdown_r)+'R',item?.baseline?.monte_carlo?.status||'—']})}/>
    {['90','180','365'].map(period=>{const item=phase41.periods?.[period];if(!item||item.status!=='ok')return <p className="muted-paragraph" key={period}>{period} days: {item?.message||'Historical data unavailable.'}</p>;return <div key={period} className="backtest-validation-notes"><strong>{period}-day management comparison</strong><DataTable headers={['Management','Closed','Net R','Expectancy R','Max DD R','Max loss streak']} rows={(item.management_comparison||[]).map(x=>[x.configuration,x.metrics?.closed_trades??0,fmt(x.metrics?.net_r)+'R',fmt(x.metrics?.expectancy_r)+'R',fmt(x.metrics?.max_drawdown_r)+'R',x.risk_diagnostics?.max_consecutive_losses??0])}/><p className="muted-paragraph">Monte Carlo: {item.baseline?.monte_carlo?.status||'unavailable'} · sample {item.baseline?.monte_carlo?.sample_trades??0} trades · {item.baseline?.monte_carlo?.simulations??0} simulations</p></div>})}
    <p className="muted-paragraph">Current broker reference is informational only. Swap triple-day rules, exact contract conversion and tick-level intrabar order are not modelled. This suite does not select a winning strategy.</p>
   </>}
  </Panel>
  <Panel title="Strategy Diagnostics · Market Behaviour Breakdown" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Timeframe<select value={diagnosticsTimeframe} onChange={e=>setDiagnosticsTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(tf=><option key={tf} value={tf}>{tf}</option>)}</select></label>
    <label className="field-label">Period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runDiagnostics} disabled={diagnosticsLoading}>{diagnosticsLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {diagnosticsLoading?'Analyzing…':'Run strategy diagnostics'}</button>
   </div>
   <p className="muted-paragraph">Breaks down historical simulated trades by BUY/SELL, approximate UTC session and EMA/ATR-based market regime. Spread and slippage values above are applied.</p>
   {diagnostics&&<>
    <div className="backtest-report-heading"><strong>{diagnostics.symbol} · {diagnostics.timeframe} · {diagnostics.trades_analyzed} trades analyzed</strong><span>Max losing streak: {diagnostics.max_consecutive_losses}</span></div>
    <p className="muted-paragraph">{diagnostics.session_note} {diagnostics.regime_note}</p>
    <p className="muted-paragraph">Direction breakdown</p>
    <DataTable headers={['Side','Closed','Wins','Losses','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Max loss streak']} rows={(diagnostics.by_direction||[]).map(x=>[x.group,x.closed_trades,x.wins,x.losses,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.max_consecutive_losses])}/>
    <p className="muted-paragraph">Session breakdown · UTC</p>
    <DataTable headers={['Session','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_session_utc||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Market regime breakdown</p>
    <DataTable headers={['Regime','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_market_regime||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Small samples are descriptive only. Regime labels use a simple EMA/ATR heuristic, not a formal market-regime classifier.</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Testing · Sequential Out-of-Sample Folds" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <label className="field-label">Historical period<select value={walkForwardDays} onChange={e=>setWalkForwardDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <label className="field-label">Test folds<select value={walkForwardFolds} onChange={e=>setWalkForwardFolds(e.target.value)}><option value="2">2 folds</option><option value="3">3 folds</option><option value="4">4 folds</option><option value="5">5 folds</option><option value="6">6 folds</option></select></label>
    <button className="gold-action" onClick={runWalkForward} disabled={walkForwardLoading}>{walkForwardLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkForwardLoading?'Running folds…':'Run walk-forward test'}</button>
   </div>
   <p className="muted-paragraph">Uses an initial 40% chronological warm-up, then tests sequential non-overlapping unseen windows. Each fold starts flat; open trades at fold boundaries are excluded. Costs use the spread and slippage above.</p>
   {walkForward&&<>
    <p className="muted-paragraph">{walkForward.method} · {walkForward.interpretation_note}</p>
    <DataTable headers={['Timeframe','Fold','Test candles','Closed','Win rate','Net R','Expectancy R','Profit factor']} rows={['M5','M15','H1','H4'].flatMap(tf=>{const item=walkForward.timeframes?.[tf];if(!item||item.status!=='ok')return [[tf,'—',item?.candle_count??0,'—','—','—','—',item?.message||'Insufficient data']];const foldRows=item.folds.map(f=>[tf,'Fold '+f.fold,f.test_candles,f.closed_trades,pct(f.win_rate_percent),fmt(f.net_r)+'R',fmt(f.expectancy_r)+'R',f.profit_factor_r??'—']);const total=item.combined_out_of_sample;return [...foldRows,[tf,'Combined',item.test_candles,total.closed_trades,pct(total.win_rate_percent),fmt(total.net_r)+'R',fmt(total.expectancy_r)+'R',total.profit_factor_r??'—']]})}/>
    <p className="muted-paragraph">A fold with fewer than 30 closed trades carries a small-sample warning. Walk-forward results are descriptive, not proof of a profitable edge.</p>
   </>}
  </Panel>
  {report&&<>
   <div className="backtest-report-heading"><div><strong>{report.symbol} · {report.timeframe} · {report.days_requested} days</strong><small>{report.data_source?.first_candle_time||'—'} to {report.data_source?.last_candle_time||'—'} · {report.data_source?.candles_received??report.candle_count??0} candles</small></div><button className="signal-export" onClick={exportCsv}><Download size={14}/> Export trade ledger</button></div>
   <Metrics items={[
    ['Signals',metrics.total_signals??report.total_signals??'—','Rule engine assessments'],
    ['Closed trades',metrics.closed_trades??report.closed_trades??'—','Completed TP1 / SL outcomes'],
    ['Open trades',metrics.open_trades??report.open_trades??'—','Still open at end of data'],
    ['Win rate',pct(metrics.win_rate_percent??report.win_rate_percent),'Closed trades only','green'],
    ['Net P/L',fmt(metrics.net_points??report.net_points)+' pts','Price points, not account currency'],
    ['Net R',fmt(metrics.net_r??report.net_r)+'R','Sum of trade R multiples'],
    ['Profit factor (R)',fmt(metrics.profit_factor_r??report.profit_factor_r),'Gross wins ÷ gross losses'],
    ['Max drawdown (R)',fmt(metrics.max_drawdown_r??report.max_drawdown_r)+'R','Peak-to-trough R decline']
   ]}/>
   <Panel title="Cumulative R-Multiple Curve" icon={LineChart}>
    {rCurve.length>1?<div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Cumulative R multiple by closed trade"><line x1="10" y1={180-(0-minR)/span*150} x2="790" y2={180-(0-minR)/span*150} stroke="rgba(145,165,190,.4)" strokeDasharray="5 5"/><polyline points={points} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {rCurve.length}</span></div></div>:<div className="empty-state">Not enough closed trades to draw the R-multiple curve.</div>}
   </Panel>
   <Panel title="Trade Ledger" icon={BarChart3} className="backtest-ledger">
    {trades.length?<DataTable headers={['#','Side','Signal time','Entry','Stop loss','TP1','Exit','Outcome','P/L pts','R']} rows={trades.slice().reverse().map((t,i)=>[trades.length-i,t.direction||'—',t.signal_time?new Date(t.signal_time).toLocaleString():'—',fmt(t.entry,2),fmt(t.stop_loss,2),fmt(t.take_profit,2),fmt(t.exit_price,2),<span className={'table-pill '+(t.outcome==='win'?'buy':t.outcome==='loss'?'sell':'wait')}>{t.outcome||'open'}</span>,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>:<div className="empty-state">No trade records were returned for this period.</div>}
   </Panel>
   <p className="muted-paragraph">Data source: {report.data_source?.provider||'MT5'} · {report.data_source?.history_note||'Broker history availability may vary.'}</p>
  </>}
  <Disclaimer>Backtesting is a historical simulation, not a forecast. It does not model account-currency conversion, lot sizing or guaranteed fills. Signal-only mode remains active and broker execution is disabled.</Disclaimer>
 </div>
}

function IntelligencePage() {
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [timeframe,setTimeframe]=useState('M15')
 const [profile,setProfile]=useState('balanced')
 const apiBaseRaw=import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000'
 const apiBase=apiBaseRaw.endsWith('/')?apiBaseRaw.slice(0,-1):apiBaseRaw
 const load=useCallback(async(signal)=>{
  setLoading(true)
  try{
   const params=new URLSearchParams({symbol:'XAUUSD',timeframe,strategy_profile:profile,history_limit:'250'})
   const response=await fetch(apiBase+'/api/v1/intelligence/insights?'+params,{signal})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Unable to load intelligence report.')
   if(data.status!=='ok') throw new Error(data.message||'Market assessment is unavailable.')
   setReport(data);setError('')
  }catch(e){if(e.name!=='AbortError'){setReport(null);setError(e.message||'Intelligence request failed.')}}
  finally{if(!signal?.aborted)setLoading(false)}
 },[apiBase,timeframe,profile])
 useEffect(()=>{const controller=new AbortController();Promise.resolve().then(()=>{if(!controller.signal.aborted)load(controller.signal)});return()=>controller.abort()},[load])
 const handleRefresh=()=>{setLoading(true);load() }
 const assessment=report?.current_assessment
 const history=report?.historical_outcomes
 return <div className="workspace-page">
  <PageHeading eyebrow="EXPLAINABLE ENGINE" title="AI Intelligence" description="Rule-by-rule market assessment with descriptive diagnostics from your recorded signal history." tag="READ ONLY"/>
  <div className="panel page-panel">
   <div className="panel-heading"><b><Brain size={15} className="gold-text"/>Assessment controls</b><button className="signal-export" onClick={handleRefresh} disabled={loading}><RefreshCw size={14}/>{loading?'Loading…':'Refresh'}</button></div>
   <div className="control-row"><label>Timeframe <select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{MT5_SUPPORTED_TIMEFRAMES.map(tf=><option key={tf}>{tf}</option>)}</select></label><label>Strategy profile <select value={profile} onChange={e=>setProfile(e.target.value)}>{['conservative','balanced','aggressive'].map(x=><option key={x}>{x}</option>)}</select></label></div>
  </div>
  {error&&<div className="empty-state">{error}</div>}
  {assessment&&<>
   <Metrics items={[
    ['Current assessment',assessment.direction,'Last completed candle'],
    ['Rule checklist',assessment.rule_score+'%','Not a probability'],
    ['Checks passed',assessment.checks_passed+'/'+assessment.checks_total,'Deterministic checks'],
    ['Historical closed',history?.closed_trades??0,'Recorded outcomes only']
   ]}/>
   <Panel title="Phase 13 · Market intelligence" icon={Brain}>
    <Metrics items={[
     ['Market regime',report.market_intelligence?.market_regime?.regime||'unknown','30 completed candles'],
     ['Trend strength',report.market_intelligence?.trend_strength?.label||'unknown','ADX context'],
     ['Momentum RSI',report.market_intelligence?.momentum?.rsi_14??'—','RSI(14)'],
     ['Volatility',report.market_intelligence?.volatility?.label||'unknown','ATR regime'],
     ['MTF alignment',report.market_intelligence?.multi_timeframe?.alignment||'unknown','Higher + lower timeframe'],
     ['Historical analogues',report.market_intelligence?.historical_analogues?.matches??0,'Descriptive matches only']
    ]}/>
    <p className="muted-paragraph">Liquidity: sweep {report.market_intelligence?.liquidity?.liquidity_sweep?.type||'not observed'} · premium/discount {report.market_intelligence?.liquidity?.premium_discount||'unknown'} · active OB {report.market_intelligence?.liquidity?.active_order_blocks??0} · active FVG {report.market_intelligence?.liquidity?.active_fvgs??0}</p>
    <DataTable headers={['Strategy family','Vote','Evidence']} rows={(report.market_intelligence?.strategy_comparison?.strategy_votes||[]).map(x=>[x.strategy,x.vote,x.evidence])}/>
    <p className="muted-paragraph">{report.market_intelligence?.strategy_comparison?.score_definition||'Strategy score unavailable.'}</p>
    <p className="muted-paragraph">Historical analogue method: {report.market_intelligence?.historical_analogues?.method||report.market_intelligence?.historical_analogues?.message||'Not available'} · {report.market_intelligence?.historical_analogues?.sample_warning||'Insufficient sample'}</p>
    <p className="muted-paragraph">Evidence source: {report.market_intelligence?.evidence_source?.market||'unknown'} · {report.market_intelligence?.evidence_source?.candle_count??0} completed candles · {report.market_intelligence?.evidence_source?.history_records??0} recorded outcomes.</p>
   </Panel>
   <Panel title="Signal explanation · conflicts and risk warnings" icon={ShieldAlert}>
    <p className="muted-paragraph">Supporting: {(report.signal_explanation?.supporting_evidence||[]).join(', ')||'None confirmed'}.</p>
    <p className="muted-paragraph">Conflicting: {(report.signal_explanation?.conflicting_evidence||[]).join(', ')||'No opposing vote recorded'}.</p>
    <p className="muted-paragraph">No-trade reasoning: {report.signal_explanation?.no_trade_reason||'No WAIT reason recorded.'}</p>
    {(report.signal_explanation?.risk_warnings||[]).length?<ul>{report.signal_explanation.risk_warnings.map((x,i)=><li key={i}>{x}</li>)}</ul>:<p className="muted-paragraph">No deterministic warning flags in this snapshot.</p>}
   </Panel>
   <Panel title="Explainable rule checks" icon={CheckCircle2}>
    <DataTable headers={['Check','Status','What it means']} rows={(assessment.checks||[]).map(x=>[x.name,<span className={'table-pill '+(x.status==='pass'||x.status==='observed'?'buy':'wait')}>{x.status}</span>,x.detail])}/>
    <p className="muted-paragraph">{assessment.reason}</p>
   </Panel>
   <Panel title="Recorded outcome diagnostics" icon={BarChart3}>
    <Metrics items={[
     ['BUY win rate',history?.BUY?.win_rate_percent==null?'—':history.BUY.win_rate_percent+'%',(history?.BUY?.closed_trades||0)+' closed BUY setups'],
     ['SELL win rate',history?.SELL?.win_rate_percent==null?'—':history.SELL.win_rate_percent+'%',(history?.SELL?.closed_trades||0)+' closed SELL setups'],
     ['Pending',history?.pending??0,'Awaiting TP1 / SL'],
     ['Historical losses',report.false_signal_diagnostics?.historical_losses??0,'Retrospective only']
    ]}/>
    <p className="muted-paragraph">{history?.basis}</p>
   </Panel>
   <Panel title="Historical RSI pattern diagnostics" icon={LineChart}>
    {report.pattern_diagnostics?.length?<DataTable headers={['Direction','RSI band','Closed','Win rate','Sample note']} rows={report.pattern_diagnostics.map(x=>[x.direction,x.rsi_bucket,x.closed_trades,x.win_rate_percent+'%',x.sample_warning])}/>:<div className="empty-state">No closed history with RSI values is available yet.</div>}
   </Panel>
   <Disclaimer>Historical pattern analysis is descriptive, not predictive. The checklist score is not model probability. The free USD macro calendar is integrated; stale or unavailable data remains unknown and cannot clear a setup. This page never places orders; broker execution is disabled.</Disclaimer>
  </>}
 </div>
}


function TradeJournalPage() {
 const [items,setItems]=useState([])
 const [analytics,setAnalytics]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [closeForm,setCloseForm]=useState({id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:'',closed_at:new Date().toISOString().slice(0,16)})
 const [signalId,setSignalId]=useState('')
 const [comparison,setComparison]=useState(null)
 const [compareDates,setCompareDates]=useState({current_start:'',current_end:'',previous_start:'',previous_end:''})
 const [form,setForm]=useState({symbol:'XAUUSD',direction:'BUY',entry:'',stop_loss:'',targets:'[]',opened_at:new Date().toISOString().slice(0,16),strategy:'',timeframe:'M15',session:'',volatility:'',market_regime:'',signal_explanation:'',notes:''})
 const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 const load=async()=>{
  setLoading(true);setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal?limit=5000',{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Trade journal unavailable.');setItems(data.items||[]);setAnalytics(data.analytics||null)}
  catch(e){setError(e.message||'Could not load journal.')}finally{setLoading(false)}
 }
 useEffect(()=>{load()},[])
 const closeTrade=async()=>{
  setError('')
  try{const payload={exit_price:Number(closeForm.exit_price),exit_reason:closeForm.exit_reason,net_r:Number(closeForm.net_r),net_pnl:closeForm.net_pnl===''?null:Number(closeForm.net_pnl),closed_at:new Date(closeForm.closed_at).toISOString()}
   const response=await fetch(base+'/api/v1/trade-journal/'+Number(closeForm.id),{method:'PATCH',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not close journal trade.')
   setCloseForm(v=>({...v,id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:''}));await load()
  }catch(e){setError(e.message||'Could not update trade.')}
 }
 const comparePeriods=async()=>{
  setError('')
  try{const query=new URLSearchParams(compareDates);const response=await fetch(base+'/api/v1/trade-journal/compare?'+query.toString(),{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Historical comparison failed.');setComparison(data)}
  catch(e){setError(e.message||'Could not compare historical periods.')}
 }
 const importSignal=async()=>{
  setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal/from-signal/'+Number(signalId),{method:'POST',headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not import signal.');setSignalId('');await load()}
  catch(e){setError(e.message||'Could not import signal.')}
 }
 const create=async()=>{
  setError('')
  try{
   const targets=JSON.parse(form.targets||'[]');if(!Array.isArray(targets))throw new Error('Targets must be a JSON array.')
   const payload={...form,entry:Number(form.entry),stop_loss:form.stop_loss===''?null:Number(form.stop_loss),targets,opened_at:new Date(form.opened_at).toISOString(),record_type:'manual_execution'}
   const response=await fetch(base+'/api/v1/trade-journal',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not save trade.')
   setForm(v=>({...v,entry:'',stop_loss:'',targets:'[]',signal_explanation:'',notes:''}));await load()
  }catch(e){setError(e.message||'Invalid journal entry.')}
 }
 return <div className="workspace-page">
  <PageHeading eyebrow="PHASE 11 · PERFORMANCE" title="Trade Journal & Analytics" description="Record verified or manually entered trades, review performance in R, and export historical reports."/>
  <Panel title="Add journal record" icon={BookOpen}>
   <div className="form-grid">
    {['symbol','direction','entry','stop_loss','opened_at','strategy','timeframe','session','volatility','market_regime','targets','signal_explanation','notes'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={form[key]} onChange={e=>setForm(v=>({...v,[key]:e.target.value}))} placeholder={key==='targets'?'[{"level":"TP1","price":...}]':''}/></label>)}
   </div>
   <p className="muted-paragraph">To close a trade, update its record with exit price, exit reason, closed_at, net_r and net_pnl using the journal API. Net R must reflect the actual recorded result; it is not inferred from signal targets.</p>
   <button className="gold-action" onClick={create} disabled={loading||!form.entry||!form.opened_at}>Save journal record</button>
   {error&&<p className="error-text">{error}</p>}
  </Panel>
  <Panel title="Close or import a record" icon={CheckCircle2}>
   <div className="form-grid">
    {['id','exit_price','exit_reason','net_r','net_pnl','closed_at'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={closeForm[key]} onChange={e=>setCloseForm(v=>({...v,[key]:e.target.value}))}/></label>)}
   </div>
   <button className="gold-action" onClick={closeTrade} disabled={!closeForm.id||!closeForm.exit_price||!closeForm.net_r}>Save exit details</button>
   <div className="form-grid"><label className="field"><span>Import AI signal history ID</span><input value={signalId} onChange={e=>setSignalId(e.target.value)} placeholder="Signal ID"/></label></div>
   <button className="secondary-action" onClick={importSignal} disabled={!signalId}>Import signal outcome (simulation)</button>
   <p className="muted-paragraph">Net R is entered from the verified/manual trade result. Imported AI signals are labelled as simulation and are not actual broker executions.</p>
  </Panel>
  <Panel title="Performance overview" icon={BarChart3}>
   <div className="metrics-grid">{[
    ['Closed trades',analytics?.closed_trades??0],['Win rate',analytics?.win_rate_percent==null?'—':analytics.win_rate_percent+'%'],
    ['Profit factor',analytics?.profit_factor??'—'],['Expectancy (R)',analytics?.expectancy_r??'—'],
    ['Net R',analytics?.net_r??0],['Average R',analytics?.average_r??'—'],
    ['Maximum drawdown (R)',analytics?.max_drawdown_r??0],['Win / loss streak',String(analytics?.max_consecutive_wins??0)+' / '+String(analytics?.max_consecutive_losses??0)]
   ].map(([label,value])=><div className="metric-card" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
   <div className="button-row"><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/export.csv','_blank')}>Export CSV</button><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/report.pdf','_blank')}>Download PDF report</button><button className="secondary-action" onClick={load}>Refresh</button></div>
  </Panel>
  <Panel title="Equity curve · cumulative R" icon={LineChart}>
   {analytics?.equity_curve?.length?<><svg viewBox="0 0 720 200" role="img" aria-label="Cumulative R equity curve" style={{width:'100%',height:'220px',background:'rgba(15,23,42,.35)',borderRadius:'10px'}}><line x1="10" y1="180" x2="710" y2="180" stroke="rgba(148,163,184,.35)" strokeDasharray="4 4"/><polyline points={curvePoints} fill="none" stroke="#d5ad50" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><DataTable headers={['Trade','Closed at','Cumulative R','Drawdown R']} rows={analytics.equity_curve.map(x=>[x.trade,x.closed_at,x.cumulative_r,x.drawdown_r])}/></>:<div className="empty-state">No closed journal trades with Net R are available yet.</div>}
  </Panel>
  <Panel title="Trade distribution" icon={BarChart3}>
   {analytics?.trade_distribution?<DataTable headers={['R range','Trades']} rows={Object.entries(analytics.trade_distribution).map(([k,v])=>[k,v])}/>:<div className="empty-state">No distribution data yet.</div>}
  </Panel>
  <Panel title="Monthly results" icon={CalendarDays}>
   {analytics?.monthly_heatmap&&Object.keys(analytics.monthly_heatmap).length?<div className="metrics-grid">{Object.entries(analytics.monthly_heatmap).sort((a,b)=>a[0].localeCompare(b[0])).map(([month,value])=><div className="metric-card" key={month} style={{borderColor:Number(value)>0?'#16a34a':Number(value)<0?'#dc2626':'rgba(148,163,184,.3)'}}><span>{month}</span><strong>{Number(value)>0?'+':''}{Number(value).toFixed(2)}R</strong></div>)}</div>:<div className="empty-state">Monthly results will appear after trades are closed and Net R is recorded.</div>}
  </Panel>
  <Panel title="Daily and weekly performance" icon={CalendarDays}>
   <h4>Daily Net R</h4>
   <DataTable headers={['Date (UTC)','Net R']} rows={Object.entries(analytics?.daily_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
   <h4>Weekly Net R</h4>
   <DataTable headers={['ISO week (UTC)','Net R']} rows={Object.entries(analytics?.weekly_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
  </Panel>
  <Panel title="Performance breakdowns" icon={Activity}>
   {['by_direction','by_strategy','by_timeframe','by_session','by_volatility','by_market_regime'].map(key=><div key={key}><h4>{key.replaceAll('by_','').replaceAll('_',' ')}</h4><DataTable headers={['Group','Trades','Win rate','Net R','Expectancy R']} rows={Object.entries(analytics?.[key]||{}).map(([name,v])=>[name,v.trades,v.win_rate_percent+'%',v.net_r,v.expectancy_r])}/></div>)}
  </Panel>
  <Panel title="Historical period comparison" icon={TrendingUp}>
   <div className="form-grid">{Object.keys(compareDates).map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input type="date" value={compareDates[key]} onChange={e=>setCompareDates(v=>({...v,[key]:e.target.value}))}/></label>)}</div>
   <button className="secondary-action" onClick={comparePeriods} disabled={Object.values(compareDates).some(v=>!v)}>Compare periods</button>
   {comparison&&<div className="metrics-grid">{[['Current Net R',comparison.current_period.analytics.net_r],['Previous Net R',comparison.previous_period.analytics.net_r],['Net R change',comparison.changes.net_r],['Win-rate change (pp)',comparison.changes.win_rate_percentage_points],['Trade-count change',comparison.changes.closed_trades]].map(([k,v])=><div className="metric-card" key={k}><span>{k}</span><strong>{v}</strong></div>)}</div>}
  </Panel>
  <Panel title="Journal records" icon={BookOpen}>
   {loading?<div className="empty-state">Loading journal…</div>:<DataTable headers={['ID','Signal ID','Symbol','Side','Entry','Exit','Exit reason','Time in trade','Strategy','TF','Session','Net R','Status']} rows={items.map(t=>[t.id,t.signal_id??'—',t.symbol,t.direction,t.entry,t.exit_price??'Open',t.exit_reason||'—',t.time_in_trade_seconds==null?'—':Math.round(t.time_in_trade_seconds/60)+' min',t.strategy||'—',t.timeframe||'—',t.session||'—',t.net_r??'—',t.closed_at?'Closed':'Open'])}/>}
  </Panel>
  <Disclaimer>Only journal entries with a closed_at timestamp and recorded net_r are included in performance calculations. Manual entries are not verified MT5 fills. No orders are placed.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Intelligence') return <IntelligencePage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='Trade Journal') return <TradeJournalPage/>
 if(page==='Backtesting') return <BacktestingPage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage timeframe={timeframe}/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
+Number(provider.monthly_usage.estimated_cost_usd).toFixed(4)}</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">Responses use the selected timeframe's latest completed-candle assessment and locally recorded signal outcomes. News risk is taken from the configured calendar feed. If that feed is unavailable or stale, the response must retain an unknown-risk warning.</p></Panel></aside></div>
 </div>
}

const DEFAULT_SETTINGS = {asset:'XAUUSD',timeframe:'M15',currency:'USD',theme:'Dark',notifications:true,sound:false,compact:false,confirm:true}
const SETTINGS_STORAGE_KEY = 'gold-ai-trading-settings-v1'

function loadSettings() {
 try {
  const stored=JSON.parse(window.localStorage.getItem(SETTINGS_STORAGE_KEY)||'null')
  if(!stored||typeof stored!=='object') return DEFAULT_SETTINGS
  return {
   asset:['XAUUSD','XAGUSD','USOIL'].includes(stored.asset)?stored.asset:DEFAULT_SETTINGS.asset,
   timeframe:['M1','M5','M15','H1','H4','D1'].includes(stored.timeframe)?stored.timeframe:DEFAULT_SETTINGS.timeframe,
   currency:['USD','USDT','EUR'].includes(stored.currency)?stored.currency:DEFAULT_SETTINGS.currency,
   theme:['Dark','Dark · High contrast'].includes(stored.theme)?stored.theme:DEFAULT_SETTINGS.theme,
   notifications:typeof stored.notifications==='boolean'?stored.notifications:DEFAULT_SETTINGS.notifications,
   sound:typeof stored.sound==='boolean'?stored.sound:DEFAULT_SETTINGS.sound,
   compact:typeof stored.compact==='boolean'?stored.compact:DEFAULT_SETTINGS.compact,
   confirm:typeof stored.confirm==='boolean'?stored.confirm:DEFAULT_SETTINGS.confirm
  }
 } catch { return DEFAULT_SETTINGS }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

function SettingsPage() {
 const [settings,setSettings]=useState(loadSettings)
 const [saveMessage,setSaveMessage]=useState('')
 const [systemStatus,setSystemStatus]=useState(null)
 const [readiness,setReadiness]=useState(null)
 const [apiMetrics,setApiMetrics]=useState(null)
 const [statusLoading,setStatusLoading]=useState(true)
 const [statusError,setStatusError]=useState('')
 const loadSystemStatus=async(signal)=>{
  try {
   const requests=await Promise.allSettled([
    fetch(API_BASE_URL+'/api/v1/system/status',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/health/ready',{signal,headers:{Accept:'application/json'}}),
    fetch(API_BASE_URL+'/api/v1/system/metrics',{signal,headers:{Accept:'application/json'}}),
   ])
   const [statusResult,readyResult,metricsResult]=requests
   if(statusResult.status!=='fulfilled') throw statusResult.reason
   if(!statusResult.value.ok) throw new Error('Status API returned HTTP '+statusResult.value.status)
   setSystemStatus(await statusResult.value.json())
   if(readyResult.status==='fulfilled') {
    const data=await readyResult.value.json()
    setReadiness({http_status:readyResult.value.status,...data})
   } else setReadiness({status:'unavailable',message:readyResult.reason?.message||'Readiness request failed'})
   if(metricsResult.status==='fulfilled'&&metricsResult.value.ok) setApiMetrics(await metricsResult.value.json())
   else setApiMetrics(null)
   setStatusError('')
  } catch(error) {
   if(error.name!=='AbortError') {
    setSystemStatus(null);setReadiness(null);setApiMetrics(null)
    setStatusError(error.message||'Could not connect to the backend API.')
   }
  } finally {
   if(!signal?.aborted) setStatusLoading(false)
  }
 }
 const refreshSystemStatus=()=>{
  setStatusLoading(true)
  setStatusError('')
  loadSystemStatus()
 }
 useEffect(()=>{
  const controller=new AbortController()
  loadSystemStatus(controller.signal)
  return ()=>controller.abort()
 },[])
 const update=(key,value)=>{setSettings(old=>({...old,[key]:value}));setSaveMessage('')}
 const savePreferences=()=>{
  try {
   window.localStorage.setItem(SETTINGS_STORAGE_KEY,JSON.stringify(settings))
   setSaveMessage('Preferences saved on this device.')
  } catch {
   setSaveMessage('Could not save preferences. Check browser storage permissions.')
  }
 }
 const resetDefaults=()=>{setSettings({...DEFAULT_SETTINGS});setSaveMessage('Defaults restored. Click Save preferences to keep them.')}
 return <div className="workspace-page">
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status"/>
  <div className="page-two-col"><Panel title="Trading Workspace Defaults" icon={Settings2}><label className="field-label">Default instrument<select value={settings.asset} onChange={e=>update('asset',e.target.value)}>{['XAUUSD','XAGUSD','USOIL'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Default timeframe<select value={settings.timeframe} onChange={e=>update('timeframe',e.target.value)}>{['M1','M5','M15','H1','H4','D1'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Display currency<select value={settings.currency} onChange={e=>update('currency',e.target.value)}>{['USD','USDT','EUR'].map(x=><option key={x}>{x}</option>)}</select></label><label className="field-label">Appearance<select value={settings.theme} onChange={e=>update('theme',e.target.value)}><option>Dark</option><option>Dark · High contrast</option></select></label></Panel><Panel title="Notifications & Behaviour" icon={BellRing}><SettingLine title="Signal notifications" detail="Show alerts for newly generated signals" value={settings.notifications} onChange={v=>update("notifications",v)}/><SettingLine title="Sound alerts" detail="Play sound for priority alerts" value={settings.sound} onChange={v=>update("sound",v)}/><SettingLine title="Compact cards" detail="Use denser card spacing" value={settings.compact} onChange={v=>update("compact",v)}/><SettingLine title="Confirm risky actions" detail="Require confirmation before sensitive actions" value={settings.confirm} onChange={v=>update("confirm",v)}/></Panel></div>
  <Panel title="System Connections" icon={Zap}>
   <div className="system-status-toolbar"><span>{statusLoading?'Checking backend status…':statusError?'Backend status unavailable':'Live status from backend API'}</span><button className="signal-filter-reset" onClick={refreshSystemStatus} disabled={statusLoading}><RefreshCw size={13}/> Refresh status</button></div>
   {statusError&&<p className="risk-warning">{statusError} Check that the FastAPI server is running at {API_BASE_URL}.</p>}
   <div className="connection-grid">
    <div><span>Frontend</span><b className="green">Running</b><small>React + Vite workspace</small></div>
    <div><span>Backend API</span><b className={systemStatus?.api?.status==='online'?'green':statusLoading?'wait':'red'}>{statusLoading?'Checking':systemStatus?.api?.status||'Unavailable'}</b><small>{systemStatus?.api?.version?'Version '+systemStatus.api.version:API_BASE_URL}</small></div>
    <div><span>MT5 market data</span><b className={systemStatus?.market_data?.status==='connected'?'green':'red'}>{systemStatus?.market_data?.status||'Unknown'}</b><small>Provider: {systemStatus?.market_data?.provider||'Not configured'}</small></div>
    <div><span>AI inference</span><b className={systemStatus?.ai_inference?.status==='connected'?'green':'red'}>{systemStatus?.ai_inference?.status||'Unknown'}</b><small>Provider: {systemStatus?.ai_inference?.provider||'Not configured'}</small></div>
    <div><span>News provider</span><b className={systemStatus?.news?.status==='connected'?'green':'red'}>{systemStatus?.news?.status||'Unknown'}</b><small>Provider: {systemStatus?.news?.provider||'Not configured'}</small></div>
    <div><span>Broker execution</span><b className="wait">{systemStatus?.broker_execution?.status||'Unknown'}</b><small>{systemStatus?.broker_execution?.orders_enabled===false?'Orders disabled · Signal-only mode':'Execution state from API'}</small></div>
    <div><span>Database</span><b className={systemStatus?.database?.status==='connected'?'green':'wait'}>{systemStatus?.database?.status||'Unknown'}</b><small>SQLite · integrity {systemStatus?.database?.integrity||'not checked'} · schema v{systemStatus?.database?.schema_version??'—'}</small></div>
    <div><span>MT5 quote feed</span><b className={systemStatus?.market_data?.tick_feed?.status==='live'?'green':systemStatus?.market_data?.tick_feed?.status==='stale'?'red':'wait'}>{systemStatus?.market_data?.tick_feed?.status||'No tick yet'}</b><small>{systemStatus?.market_data?.tick_feed?.tick_age_ms==null?'Waiting for first tick':'Tick age '+systemStatus.market_data.tick_feed.tick_age_ms+' ms'} · {systemStatus?.market_data?.default_symbol||'XAUUSD'} {systemStatus?.market_data?.symbol_available===false?'symbol unavailable':''}</small></div>
    <div><span>Database readiness</span><b className={readiness?.status==='ready'?'green':'red'}>{readiness?.status||'Checking'}</b><small>HTTP {readiness?.http_status??'—'} · actual SQLite check</small></div>
    <div><span>API latency</span><b className="wait">{apiMetrics?.average_duration_ms==null?'No samples':apiMetrics.average_duration_ms+' ms avg'}</b><small>{apiMetrics?.sample_count??0} recent requests · p95 {apiMetrics?.p95_duration_ms??'—'} ms</small></div>
   </div>
  </Panel>
  <div className="settings-actions"><button className="gold-action" onClick={savePreferences}>Save preferences</button><button className="signal-filter-reset" onClick={resetDefaults}>Reset defaults</button>{saveMessage&&<span className="save-confirm">{saveMessage}</span>}</div>
  <Disclaimer>Preferences are stored in this browser on this device only. System connection indicators are fetched from the local backend API; unavailable integrations remain disconnected. These indicators do not enable broker execution.</Disclaimer>
 </div>
}


function BacktestingPage() {
 const [symbol,setSymbol]=useState('XAUUSD')
 const [timeframe,setTimeframe]=useState('M15')
 const [days,setDays]=useState('90')
 const [spread,setSpread]=useState('0')
 const [slippage,setSlippage]=useState('0')
 const [report,setReport]=useState(null)
 const [v2Report,setV2Report]=useState(null)
 const [monteCarlo,setMonteCarlo]=useState(null)
 const [monteCarloLoading,setMonteCarloLoading]=useState(false)
 const [v2Loading,setV2Loading]=useState(false)
 const [v2BreakEven,setV2BreakEven]=useState(true)
 const [v2Trailing,setV2Trailing]=useState(true)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [validationDays,setValidationDays]=useState('90')
 const [validation,setValidation]=useState(null)
 const [validationLoading,setValidationLoading]=useState(false)
 const [costReport,setCostReport]=useState(null)
 const [costLoading,setCostLoading]=useState(false)
 const [walkForward,setWalkForward]=useState(null)
 const [walkForwardLoading,setWalkForwardLoading]=useState(false)
 const [walkForwardDays,setWalkForwardDays]=useState('90')
 const [walkForwardFolds,setWalkForwardFolds]=useState('4')
 const [diagnostics,setDiagnostics]=useState(null)
 const [diagnosticsLoading,setDiagnosticsLoading]=useState(false)
 const [diagnosticsTimeframe,setDiagnosticsTimeframe]=useState('M15')
 const [comparison,setComparison]=useState(null)
 const [comparisonLoading,setComparisonLoading]=useState(false)
 const [commissionPrice,setCommissionPrice]=useState('0')
 const [walkComparison,setWalkComparison]=useState(null)
 const [walkComparisonLoading,setWalkComparisonLoading]=useState(false)
 const [phase4Grid,setPhase4Grid]=useState(null)
 const [phase4GridLoading,setPhase4GridLoading]=useState(false)
 const [phase41,setPhase41]=useState(null)
 const [phase41Loading,setPhase41Loading]=useState(false)
 const [swapLong,setSwapLong]=useState('0')
 const [swapShort,setSwapShort]=useState('0')
 const [startDate,setStartDate]=useState('')
 const [endDate,setEndDate]=useState('')
 const [startingBalance,setStartingBalance]=useState('10000')
 const [riskPercent,setRiskPercent]=useState('1')
 const [tickSize,setTickSize]=useState('0.01')
 const [tickValue,setTickValue]=useState('1')
 const [lotSize,setLotSize]=useState('0.01')
 const [maxOpenPositions,setMaxOpenPositions]=useState('1')
 const runPhase4Grid=async()=>{
  setPhase4GridLoading(true);setError('');setPhase4Grid(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,days:String(Math.max(30,Number(days)||30)),
    spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:String(lotSize),max_open_trades:String(maxOpenPositions),
    monte_carlo_simulations:'1000',
    ...(startDate?{start_date:startDate+'T00:00:00Z'}:{}),
    ...(endDate?{end_date:endDate+'T23:59:59Z'}:{}),
    starting_balance:String(startingBalance),risk_percent:String(riskPercent),
    tick_size:String(tickSize),tick_value_per_lot:String(tickValue)
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Phase 4 parameter grid failed.')
   setPhase4Grid(data)
  }catch(e){setError(e.message||'Could not run Phase 4 parameter grid.')}
  finally{setPhase4GridLoading(false)}
 }
 const runPhase41Validation=async()=>{
  setPhase41Loading(true);setError('');setPhase41(null)
  try{
   const query=new URLSearchParams({
    symbol,timeframe,spread_price:String(spread),slippage_price:String(slippage),
    commission_price:String(commissionPrice),swap_long_price_per_lot:String(swapLong),
    swap_short_price_per_lot:String(swapShort),lot_size:'0.01',max_open_trades:'1',
    monte_carlo_simulations:'1000'
   })
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/phase4/validation-suite?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Phase 4.1 validation failed.')
   setPhase41(data)
  }catch(e){setError(e.message||'Could not run Phase 4.1 validation.')}
  finally{setPhase41Loading(false)}
 }
 const runValidation=async()=>{
  setValidationLoading(true);setError('');setValidation(null)
  try {
   const query=new URLSearchParams({symbol,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/validation?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Strategy validation failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Insufficient historical data for validation.')
   setValidation(data)
  } catch(e) { setError(e.message||'Could not validate strategy.') }
  finally { setValidationLoading(false) }
 }
 const runCostSensitivity=async()=>{
  setCostLoading(true);setError('');setCostReport(null)
  try{
   const query=new URLSearchParams({symbol,days:String(validationDays)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/cost-sensitivity?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Cost sensitivity test failed.')
   setCostReport(data)
  }catch(e){setError(e.message||'Could not run cost sensitivity test.')}
  finally{setCostLoading(false)}
 }
 const runWalkForward=async()=>{
  setWalkForwardLoading(true);setError('');setWalkForward(null)
  try{
   const query=new URLSearchParams({symbol,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward test failed.')
   setWalkForward(data)
  }catch(e){setError(e.message||'Could not run walk-forward test.')}
  finally{setWalkForwardLoading(false)}
 }
 const runDiagnostics=async()=>{
  setDiagnosticsLoading(true);setError('');setDiagnostics(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/diagnostics?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy diagnostics failed.')
   setDiagnostics(data)
  }catch(e){setError(e.message||'Could not run strategy diagnostics.')}
  finally{setDiagnosticsLoading(false)}
 }
 const runStrategyComparison=async()=>{
  setComparisonLoading(true);setError('');setComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(validationDays),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Strategy comparison failed.')
   setComparison(data)
  }catch(e){setError(e.message||'Could not run strategy comparison.')}
  finally{setComparisonLoading(false)}
 }
 const runWalkForwardComparison=async()=>{
  setWalkComparisonLoading(true);setError('');setWalkComparison(null)
  try{
   const query=new URLSearchParams({symbol,timeframe:diagnosticsTimeframe,days:String(walkForwardDays),folds:String(walkForwardFolds),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/strategy-comparison/walk-forward?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||!['ok','insufficient_data'].includes(data.status)) throw new Error(data.detail||data.message||'Walk-forward comparison failed.')
   setWalkComparison(data)
  }catch(e){setError(e.message||'Could not run walk-forward strategy comparison.')}
  finally{setWalkComparisonLoading(false)}
 }
 const params=()=>new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage)})
 const run=async()=>{
  setLoading(true);setError('');setReport(null)
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/run?'+params().toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Backtest request failed (HTTP '+response.status+').')
   if(data.status!=='ok') throw new Error(data.message||'Historical MT5 data is unavailable.')
   setReport(data)
  } catch(e) { setError(e.message||'Could not run backtest.') }
  finally { setLoading(false) }
 }
 const runV2=async()=>{
  setV2Loading(true);setError('');setV2Report(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),break_even:String(v2BreakEven),trailing_stop:String(v2Trailing)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/v2?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'Backtesting V2 failed.')
   setV2Report(data)
  }catch(e){setError(e.message||'Could not run Backtesting V2.')}
  finally{setV2Loading(false)}
 }
 const runMonteCarlo=async()=>{
  setMonteCarloLoading(true);setError('');setMonteCarlo(null)
  try{
   const query=new URLSearchParams({symbol,timeframe,days:String(days),spread_price:String(spread),slippage_price:String(slippage),commission_price:String(commissionPrice),simulations:'1000'})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/monte-carlo?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Monte Carlo request failed.')
   if(data.status!=='ok') throw new Error(data.monte_carlo?.message||data.message||'Not enough closed trades for Monte Carlo.')
   setMonteCarlo(data)
  }catch(e){setError(e.message||'Could not run Monte Carlo analysis.')}
  finally{setMonteCarloLoading(false)}
 }
 const exportCsv=async()=>{
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/export?'+params().toString())
   if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||'CSV export failed.')}
   const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a')
   a.href=url;a.download='backtest_'+symbol+'_'+timeframe+'_'+days+'d.csv';a.click();URL.revokeObjectURL(url)
  } catch(e) { setError(e.message||'Could not export CSV.') }
 }
 const metrics=report?.metrics||{}
 const trades=Array.isArray(report?.trades)?report.trades:[]
 const fmt=(value,digits=2)=>Number.isFinite(Number(value))?Number(value).toFixed(digits):'—'
 const pct=value=>Number.isFinite(Number(value))?Number(value).toFixed(2)+'%':'—'
 const rCurve=trades.filter(t=>Number.isFinite(Number(t.r_multiple))).reduce((acc,t)=>{acc.push((acc[acc.length-1]||0)+Number(t.r_multiple));return acc},[])
 const minR=Math.min(0,...rCurve),maxR=Math.max(0,...rCurve),span=Math.max(maxR-minR,0.01)
 const points=rCurve.map((v,i)=>((i/Math.max(rCurve.length-1,1))*780+10)+','+(180-((v-minR)/span)*150)).join(' ')
 const phase9Equity=phase4Grid?.phase9_analytics?.equity_curve||[]
 const phase9Drawdown=phase4Grid?.phase9_analytics?.drawdown_curve||[]
 const curvePoints=(rows,key)=>{const values=rows.map(x=>Number(x[key]||0));const low=Math.min(0,...values),high=Math.max(0,...values),range=Math.max(high-low,0.01);return values.map((v,i)=>((i/Math.max(values.length-1,1))*780+10)+','+(180-((v-low)/range)*150)).join(' ')}
 return <div className="workspace-page backtesting-page">
  <PageHeading eyebrow="HISTORICAL STRATEGY LAB" title="Backtesting" description="Simulate the rule-based XAUUSD signal engine against historical MT5 candles. No broker orders are placed." tag="READ-ONLY SIMULATION"/>
  <Panel title="Backtest Configuration" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Instrument<select value={symbol} onChange={e=>setSymbol(e.target.value)}><option value="XAUUSD">XAUUSD · Gold</option></select></label>
    <label className="field-label">Timeframe<select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label className="field-label">Lookback days<input type="number" min="1" max="730" value={days} onChange={e=>setDays(e.target.value)}/></label>
    <label className="field-label">Spread (price units)<input type="number" min="0" step="0.01" value={spread} onChange={e=>setSpread(e.target.value)}/></label>
    <label className="field-label">Slippage (price units)<input type="number" min="0" step="0.01" value={slippage} onChange={e=>setSlippage(e.target.value)}/></label>
    <button className="gold-action" onClick={run} disabled={loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0}>{loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {loading?'Running simulation…':'Run backtest'}</button>
   </div>
   {error&&<p className="risk-warning">{error}</p>}
   <Disclaimer>Spread and slippage are entered in XAUUSD price units. Zero-cost settings are not realistic; use values measured from your broker before interpreting results. Historical availability depends on MT5 terminal history settings.</Disclaimer>
  </Panel>
  <Panel title="Backtesting V2 · Scaled Targets & Trade Management" icon={Target}>
   <div className="backtest-controls">
    <label className="field-label">Commission (price units / round trip)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <label className="field-label">Move stop to break-even <input type="checkbox" checked={v2BreakEven} onChange={e=>setV2BreakEven(e.target.checked)}/></label>
    <label className="field-label">ATR trailing stop <input type="checkbox" checked={v2Trailing} onChange={e=>setV2Trailing(e.target.checked)}/></label>
    <button className="gold-action" onClick={runV2} disabled={v2Loading||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>730||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{v2Loading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {v2Loading?'Running V2…':'Run Backtesting V2'}</button>
   </div>
   {v2Report&&<>
    <Metrics items={[
     ['Closed trades',v2Report.metrics?.closed_trades??0,'Scaled TP1/TP2/TP3 simulation'],
     ['Win rate',pct(v2Report.metrics?.win_rate_percent),'Closed trades only'],
     ['Net R',fmt(v2Report.metrics?.net_r_closed)+'R','Closed trades only'],
     ['Profit factor',v2Report.metrics?.profit_factor_r??'—','R-based']
    ]}/>
    <DataTable headers={['Signal time','Side','Entry','Current SL','Targets filled','Remaining','Outcome','Net P/L','R']} rows={(v2Report.trades||[]).slice(-30).reverse().map(t=>[t.signal_time||'—',t.direction,fmt(t.entry,2),fmt(t.current_stop_loss,2),(t.target_fills||[]).map(x=>'TP'+x.target).join(', ')||'—',pct(Number(t.remaining_fraction)*100),t.outcome,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>
    <p className="muted-paragraph">TP allocation: 40% / 30% / 30%. Stop is checked before targets on each OHLC candle. ATR trailing updates after candle close and applies to the next candle. Open trades include unrealized P/L separately.</p>
   </>}
   <Disclaimer>V2 is a candle-based research simulation, not a live execution model. Commission is an approximate price-unit cost per full round trip, not a broker quote or account-currency amount. No orders are placed.</Disclaimer>
  </Panel>
  <Panel title="Monte Carlo · Trade Sequence Risk" icon={Activity}>
   <div className="panel-action-row"><p className="muted-paragraph">Resamples the V2 closed-trade R results to show a range of possible trade sequences.</p><button className="gold-action" onClick={runMonteCarlo} disabled={monteCarloLoading}>{monteCarloLoading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {monteCarloLoading?'Simulating…':'Run 1,000 simulations'}</button></div>
   {monteCarlo&&<Metrics items={[
    ['Median final R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.median)+'R','Bootstrap median'],
    ['5th percentile R',fmt(monteCarlo.monte_carlo?.final_net_r_percentiles?.p05)+'R','Lower-tail outcome'],
    ['95th percentile DD',fmt(monteCarlo.monte_carlo?.max_drawdown_r_percentiles?.p95)+'R','Drawdown distribution'],
    ['Negative net R',pct(monteCarlo.monte_carlo?.probability_of_negative_net_r_percent),'Simulated paths']
   ]}/>}
   {monteCarlo&&<p className="muted-paragraph">Sample: {monteCarlo.monte_carlo.sample_trades} closed trades · {monteCarlo.monte_carlo.simulations} resamples · {monteCarlo.monte_carlo.method}. {monteCarlo.monte_carlo.limitations?.join(' ')}</p>}
   <Disclaimer>Monte Carlo resamples observed outcomes; it is not a forecast, cannot model unseen market regimes, and inherits the backtest assumptions and data quality.</Disclaimer>
  </Panel>
  <Panel title="Strategy Validation · M5 / M15 / H1 / H4" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Validation period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runValidation} disabled={validationLoading}>{validationLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {validationLoading?'Validating…':'Run strategy validation'}</button>
   </div>
   {validation&&<><p className="muted-paragraph">70% chronological in-sample / 30% out-of-sample. Earlier candles are retained only for indicator warm-up. Costs use the spread and slippage values above.</p>
    <DataTable headers={['Timeframe','Candles','IS trades','IS Net R','OOS trades','OOS Net R','OOS Win rate','BUY trades','SELL trades']} rows={['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];if(!item||item.status!=='ok')return [tf,item?.candle_count??0,'—','—','Insufficient','—','—','—','—'];return [tf,item.candle_count,item.in_sample.closed_trades,fmt(item.in_sample.net_r)+'R',item.out_of_sample.closed_trades,fmt(item.out_of_sample.net_r)+'R',pct(item.out_of_sample.win_rate_percent),item.by_direction.BUY.closed_trades,item.by_direction.SELL.closed_trades]})}/>
    <div className="backtest-validation-notes">{['M5','M15','H1','H4'].map(tf=>{const item=validation.timeframes?.[tf];return <div key={tf}><strong>{tf}</strong><span>{item?.status==='ok'?('OOS expectancy '+fmt(item.out_of_sample.expectancy_r)+'R · PF '+fmt(item.out_of_sample.profit_factor_r)):item?.message||'No data returned'}</span></div>})}</div>
    <p className="muted-paragraph">Validation is descriptive, not an optimizer. Small out-of-sample samples are flagged and should not be treated as proof of an edge.</p>
   </>}
  </Panel>
  <Panel title="M15 Cost Sensitivity · Stress Scenarios" icon={Gauge}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Uses the selected validation period. Scenario costs are illustrative XAUUSD price-unit stress tests, not your broker's measured spread.</p><button className="gold-action" onClick={runCostSensitivity} disabled={costLoading}>{costLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {costLoading?'Testing costs…':'Run cost sensitivity'}</button></div>
   {costReport&&<><p className="muted-paragraph">{costReport.scenario_note} · {costReport.candle_count} M15 candles</p><DataTable headers={['Spread','Slippage','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(Array.isArray(costReport.scenarios)?costReport.scenarios:[]).map(s=>[fmt(s.spread_price,2),fmt(s.slippage_price,2),s.closed_trades,pct(s.win_rate_percent),fmt(s.net_r)+'R',fmt(s.expectancy_r)+'R',fmt(s.profit_factor_r),fmt(s.max_drawdown_r)+'R'])}/><p className="muted-paragraph">Monthly zero-cost breakdown</p><DataTable headers={['Month','Trades','Wins','Losses','Win rate','Net R','Net points']} rows={(Array.isArray(costReport.monthly_performance_zero_cost)?costReport.monthly_performance_zero_cost:[]).map(m=>[m.month,m.trades,m.wins,m.losses,pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.net_points)])}/></>}
  </Panel>
  <Panel title="Strategy Comparison · Fixed Filter Experiments" icon={SlidersHorizontal}>
   <div className="backtest-validation-controls">
    <label className="field-label">Commission (round-turn XAUUSD price equivalent)<input type="number" min="0" step="0.01" value={commissionPrice} onChange={e=>setCommissionPrice(e.target.value)}/></label>
    <button className="gold-action" onClick={runStrategyComparison} disabled={comparisonLoading}>{comparisonLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {comparisonLoading?'Comparing…':'Run strategy comparison'}</button>
   </div>
   <p className="muted-paragraph">Compares predeclared filters only: baseline, BUY/SELL, New York session, trend-down regime and combinations. No parameter optimization and no automatic signal changes. Commission must be converted to XAUUSD price units per round-turn trade; leave zero only if you are intentionally testing without commission.</p>
   {comparison&&<>
    <div className="backtest-report-heading"><strong>{comparison.symbol} · {comparison.timeframe} · {comparison.trades_analyzed} closed trades analyzed</strong><span>{comparison.days_requested} days · {comparison.data_source?.provider||'MT5'}</span></div>
    <DataTable headers={['Scenario','Closed','Win rate','Net R after costs','Expectancy R','PF (R)','Max DD (R)','Sample']} rows={(comparison.scenarios||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.minimum_sample_met?'30+ trades':'Small sample'])}/>
    <p className="muted-paragraph">{comparison.comparison_policy} {comparison.cost_model?.commission_note}</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Strategy Comparison · Fixed Filters" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runWalkForwardComparison} disabled={walkComparisonLoading}>{walkComparisonLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkComparisonLoading?'Testing OOS folds…':'Run walk-forward comparison'}</button>
   </div>
   <p className="muted-paragraph">Runs all eight predeclared filters independently in sequential unseen folds. Uses the selected timeframe, period, fold count, spread, slippage and commission above. No strategy is changed or activated.</p>
   {walkComparison&&<>
    <div className="backtest-report-heading"><strong>{walkComparison.symbol} · {walkComparison.timeframe} · {walkComparison.days_requested} days</strong><span>{walkComparison.fold_count} folds · {walkComparison.data_source?.provider||'MT5'}</span></div>
    <p className="muted-paragraph">{walkComparison.method} · {walkComparison.interpretation_note}</p>
    <p className="muted-paragraph">Combined out-of-sample results</p>
    <DataTable headers={['Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Positive folds','Consistency']} rows={(walkComparison.combined_out_of_sample||[]).map(x=>[x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.positive_folds+'/'+x.tested_folds,pct(x.fold_consistency_percent)])}/>
    <p className="muted-paragraph">Per-fold breakdown</p>
    <DataTable headers={['Fold','Scenario','Closed','Win rate','Net R','Expectancy R','PF (R)']} rows={(walkComparison.folds||[]).flatMap(f=>(f.scenarios||[]).map(x=>['Fold '+f.fold,x.label,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—']))}/>
    <p className="muted-paragraph">Only the historical out-of-sample windows are included in combined results. Minimum 30 trades is a basic sample warning, not statistical proof. Use measured broker costs; commission is supplied in XAUUSD price-unit equivalent.</p>
   </>}
  </Panel>
  <Panel title="Phase 4 · Parameter Grid & Chronological Holdout" icon={SlidersHorizontal}>
   <div className="backtest-controls">
    <label className="field-label">Start date (optional)<input type="date" value={startDate} onChange={e=>setStartDate(e.target.value)}/></label>
    <label className="field-label">End date (optional)<input type="date" value={endDate} onChange={e=>setEndDate(e.target.value)}/></label>
    <label className="field-label">Starting balance<input type="number" min="1" step="any" value={startingBalance} onChange={e=>setStartingBalance(e.target.value)}/></label>
    <label className="field-label">Risk per trade (%)<input type="number" min="0.01" max="10" step="0.01" value={riskPercent} onChange={e=>setRiskPercent(e.target.value)}/></label>
    <label className="field-label">Tick size<input type="number" min="0.000001" step="any" value={tickSize} onChange={e=>setTickSize(e.target.value)}/></label>
    <label className="field-label">Tick value / lot (account currency)<input type="number" min="0.000001" step="any" value={tickValue} onChange={e=>setTickValue(e.target.value)}/></label>
    <label className="field-label">Simulation lot size<input type="number" min="0.0001" max="100" step="0.01" value={lotSize} onChange={e=>setLotSize(e.target.value)}/></label>
    <label className="field-label">Maximum open positions<input type="number" min="1" max="10" step="1" value={maxOpenPositions} onChange={e=>setMaxOpenPositions(e.target.value)}/></label>
   </div>
   <div className="backtest-validation-controls">
    <button className="gold-action" onClick={runPhase4Grid} disabled={phase4GridLoading||Number(days)<30||Number(startingBalance)<=0||Number(riskPercent)<=0||Number(tickSize)<=0||Number(tickValue)<=0||Number(lotSize)<=0||!Number.isInteger(Number(maxOpenPositions))||Number(maxOpenPositions)<1||Number(maxOpenPositions)>10||(startDate&&endDate&&startDate>=endDate)}>{phase4GridLoading?<RefreshCw size={14} className="spin"/>:<SlidersHorizontal size={14}/>} {phase4GridLoading?'Optimizing…':'Run parameter grid & holdout'}</button>
   </div>
   <p className="muted-paragraph">The predeclared grid compares break-even and ATR-trailing configurations. Parameters are selected on the first 70% chronological training segment, then evaluated once on the final 30% holdout. It never changes live strategy settings.</p>
   {phase4Grid&&<>
    <div className="backtest-report-heading"><strong>{phase4Grid.symbol} · {phase4Grid.timeframe} · {phase4Grid.optimization?.candidate_count??0} candidates</strong><span>{phase4Grid.optimization?.status||'Holdout report'}</span></div>
    <Metrics items={[
     ['Training trades',phase4Grid.optimization?.training_selection?.train_closed_trades??'—','Selected candidate'],
     ['Training expectancy',fmt(phase4Grid.optimization?.training_selection?.train_expectancy_r)+'R','Selection only'],
     ['OOS closed trades',phase4Grid.optimization?.out_of_sample_metrics?.closed_trades??'—','Untouched holdout'],
     ['OOS Net R',fmt(phase4Grid.optimization?.out_of_sample_metrics?.net_r)+'R','Not a forecast']
    ]}/>
    <DataTable headers={['Selected parameter','Value']} rows={Object.entries(phase4Grid.optimization?.selected_parameters||{}).map(([key,value])=>[key,String(value)])}/>
    {phase4Grid.phase9_analytics&&<>
     <Panel title="Equity & Drawdown Curves · R Multiples" icon={LineChart}>
      {phase9Equity.length>1?<><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade equity curve"><polyline points={curvePoints(phase9Equity,'equity_r')} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Equity.length}</span></div></div><div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Closed trade drawdown curve"><polyline points={curvePoints(phase9Drawdown,'drawdown_r')} fill="none" stroke="#e58b8b" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {phase9Drawdown.length}</span></div></div></>:<div className="empty-state">Not enough closed trades to draw curves.</div>}
     </Panel>
     <p className="muted-paragraph">Monthly performance · UTC</p>
     <DataTable headers={['Month','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.monthly_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <Metrics items={[
      ['Average win',fmt(phase4Grid.phase9_analytics.average_win_r)+'R','Closed winners'],
      ['Average loss',fmt(phase4Grid.phase9_analytics.average_loss_r)+'R','Closed losers'],
      ['Max losing streak',phase4Grid.phase9_analytics.max_consecutive_losses??0,'Historical sequence'],
      ['Max winning streak',phase4Grid.phase9_analytics.max_consecutive_wins??0,'Historical sequence']
     ]}/>
     <p className="muted-paragraph">Daily performance · UTC</p>
     <DataTable headers={['Date','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.daily_performance||[]).map(x=>[x.period,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Session performance · UTC</p>
     <DataTable headers={['Session','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.session_performance||[]).map(x=>[x.session_utc,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Long vs short</p>
     <DataTable headers={['Direction','Trades','Win rate','Net R','Expectancy R','Profit factor']} rows={(phase4Grid.phase9_analytics.direction_performance||[]).map(x=>[x.direction,x.trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—'])}/>
     <p className="muted-paragraph">Monte Carlo maximum losing streak · 1,000 bootstrap paths</p>
     <DataTable headers={['Median streak','75th percentile','95th percentile','Maximum observed']} rows={[[fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p50,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p75,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.p95,0),fmt(phase4Grid.monte_carlo?.max_losing_streak_percentiles?.maximum_observed,0)]]}/>
     <p className="muted-paragraph">{phase4Grid.phase9_analytics.analytics_basis}</p>
     <p className="muted-paragraph">Indicative risk sizing · {phase4Grid.risk_sizing_reference?.risk_percent}% risk / trade · budget {fmt(phase4Grid.risk_sizing_reference?.risk_budget_per_trade)} per trade. Lot sizes are reference estimates only; the simulation still uses the fixed lot size above.</p>
     <DataTable headers={['Entry time','Side','Stop distance','Risk budget','Indicative lots']} rows={(phase4Grid.risk_sizing_reference?.trade_estimates||[]).slice(0,30).map(x=>[x.entry_time||'—',x.direction,fmt(x.stop_distance_price,3),fmt(x.risk_budget),fmt(x.indicative_lot_size,4)])}/>
    </>}
    <p className="muted-paragraph">{phase4Grid.optimization?.policy||phase4Grid.optimization?.overfitting_controls?.join(' ')||'No parameter selection was possible with the available training sample.'}</p>
    <p className="muted-paragraph">Monte Carlo: {phase4Grid.monte_carlo?.status||'unavailable'} · {phase4Grid.monte_carlo?.sample_trades??0} closed trades · {phase4Grid.monte_carlo?.simulations??0} simulations</p>
   </>}
  </Panel>
  <Panel title="Phase 4.1 · Full Validation Suite (90 / 180 / 365 days)" icon={ShieldCheck}>
   <div className="backtest-controls">
    <label className="field-label">Long swap (price units / lot / rollover)<input type="number" step="0.001" value={swapLong} onChange={e=>setSwapLong(e.target.value)}/></label>
    <label className="field-label">Short swap (price units / lot / rollover)<input type="number" step="0.001" value={swapShort} onChange={e=>setSwapShort(e.target.value)}/></label>
    <button className="gold-action" onClick={runPhase41Validation} disabled={phase41Loading||![spread,slippage,commissionPrice,swapLong,swapShort].every(v=>Number.isFinite(Number(v)))||Number(spread)<0||Number(slippage)<0||Number(commissionPrice)<0}>{phase41Loading?<RefreshCw size={14} className="spin"/>:<ShieldCheck size={14}/>} {phase41Loading?'Running validation suite…':'Run Phase 4.1 validation suite'}</button>
   </div>
   <p className="muted-paragraph">Runs separate 90-, 180- and 365-day historical validations, compares fixed-stop / break-even / ATR-trailing management, and includes Monte Carlo and risk diagnostics. Cost values are explicit price-unit assumptions; no broker fee or swap is inferred.</p>
   {phase41&&<>
    <div className="backtest-report-heading"><strong>{phase41.symbol} · {phase41.timeframe}</strong><span>{phase41.broker_execution?.mode||'historical validation only'}</span></div>
    <DataTable headers={['Period','Status','Closed trades','Win rate','Net R','Expectancy R','Max DD R','MC status']} rows={['90','180','365'].map(period=>{const item=phase41.periods?.[period];const m=item?.baseline?.metrics||{};return [period+' days',item?.status||'unavailable',m.closed_trades??'—',pct(m.win_rate_percent),fmt(m.net_r)+'R',fmt(m.expectancy_r)+'R',fmt(m.max_drawdown_r)+'R',item?.baseline?.monte_carlo?.status||'—']})}/>
    {['90','180','365'].map(period=>{const item=phase41.periods?.[period];if(!item||item.status!=='ok')return <p className="muted-paragraph" key={period}>{period} days: {item?.message||'Historical data unavailable.'}</p>;return <div key={period} className="backtest-validation-notes"><strong>{period}-day management comparison</strong><DataTable headers={['Management','Closed','Net R','Expectancy R','Max DD R','Max loss streak']} rows={(item.management_comparison||[]).map(x=>[x.configuration,x.metrics?.closed_trades??0,fmt(x.metrics?.net_r)+'R',fmt(x.metrics?.expectancy_r)+'R',fmt(x.metrics?.max_drawdown_r)+'R',x.risk_diagnostics?.max_consecutive_losses??0])}/><p className="muted-paragraph">Monte Carlo: {item.baseline?.monte_carlo?.status||'unavailable'} · sample {item.baseline?.monte_carlo?.sample_trades??0} trades · {item.baseline?.monte_carlo?.simulations??0} simulations</p></div>})}
    <p className="muted-paragraph">Current broker reference is informational only. Swap triple-day rules, exact contract conversion and tick-level intrabar order are not modelled. This suite does not select a winning strategy.</p>
   </>}
  </Panel>
  <Panel title="Strategy Diagnostics · Market Behaviour Breakdown" icon={Activity}>
   <div className="backtest-validation-controls">
    <label className="field-label">Timeframe<select value={diagnosticsTimeframe} onChange={e=>setDiagnosticsTimeframe(e.target.value)}>{['M5','M15','H1','H4'].map(tf=><option key={tf} value={tf}>{tf}</option>)}</select></label>
    <label className="field-label">Period<select value={validationDays} onChange={e=>setValidationDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <button className="gold-action" onClick={runDiagnostics} disabled={diagnosticsLoading}>{diagnosticsLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {diagnosticsLoading?'Analyzing…':'Run strategy diagnostics'}</button>
   </div>
   <p className="muted-paragraph">Breaks down historical simulated trades by BUY/SELL, approximate UTC session and EMA/ATR-based market regime. Spread and slippage values above are applied.</p>
   {diagnostics&&<>
    <div className="backtest-report-heading"><strong>{diagnostics.symbol} · {diagnostics.timeframe} · {diagnostics.trades_analyzed} trades analyzed</strong><span>Max losing streak: {diagnostics.max_consecutive_losses}</span></div>
    <p className="muted-paragraph">{diagnostics.session_note} {diagnostics.regime_note}</p>
    <p className="muted-paragraph">Direction breakdown</p>
    <DataTable headers={['Side','Closed','Wins','Losses','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)','Max loss streak']} rows={(diagnostics.by_direction||[]).map(x=>[x.group,x.closed_trades,x.wins,x.losses,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R',x.max_consecutive_losses])}/>
    <p className="muted-paragraph">Session breakdown · UTC</p>
    <DataTable headers={['Session','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_session_utc||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Market regime breakdown</p>
    <DataTable headers={['Regime','Closed','Win rate','Net R','Expectancy R','PF (R)','Max DD (R)']} rows={(diagnostics.by_market_regime||[]).map(x=>[x.group,x.closed_trades,pct(x.win_rate_percent),fmt(x.net_r)+'R',fmt(x.expectancy_r)+'R',x.profit_factor_r??'—',fmt(x.max_drawdown_r)+'R'])}/>
    <p className="muted-paragraph">Small samples are descriptive only. Regime labels use a simple EMA/ATR heuristic, not a formal market-regime classifier.</p>
   </>}
  </Panel>
  <Panel title="Walk-Forward Testing · Sequential Out-of-Sample Folds" icon={TrendingUp}>
   <div className="backtest-validation-controls">
    <label className="field-label">Historical period<select value={walkForwardDays} onChange={e=>setWalkForwardDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label>
    <label className="field-label">Test folds<select value={walkForwardFolds} onChange={e=>setWalkForwardFolds(e.target.value)}><option value="2">2 folds</option><option value="3">3 folds</option><option value="4">4 folds</option><option value="5">5 folds</option><option value="6">6 folds</option></select></label>
    <button className="gold-action" onClick={runWalkForward} disabled={walkForwardLoading}>{walkForwardLoading?<RefreshCw size={14} className="spin"/>:<TrendingUp size={14}/>} {walkForwardLoading?'Running folds…':'Run walk-forward test'}</button>
   </div>
   <p className="muted-paragraph">Uses an initial 40% chronological warm-up, then tests sequential non-overlapping unseen windows. Each fold starts flat; open trades at fold boundaries are excluded. Costs use the spread and slippage above.</p>
   {walkForward&&<>
    <p className="muted-paragraph">{walkForward.method} · {walkForward.interpretation_note}</p>
    <DataTable headers={['Timeframe','Fold','Test candles','Closed','Win rate','Net R','Expectancy R','Profit factor']} rows={['M5','M15','H1','H4'].flatMap(tf=>{const item=walkForward.timeframes?.[tf];if(!item||item.status!=='ok')return [[tf,'—',item?.candle_count??0,'—','—','—','—',item?.message||'Insufficient data']];const foldRows=item.folds.map(f=>[tf,'Fold '+f.fold,f.test_candles,f.closed_trades,pct(f.win_rate_percent),fmt(f.net_r)+'R',fmt(f.expectancy_r)+'R',f.profit_factor_r??'—']);const total=item.combined_out_of_sample;return [...foldRows,[tf,'Combined',item.test_candles,total.closed_trades,pct(total.win_rate_percent),fmt(total.net_r)+'R',fmt(total.expectancy_r)+'R',total.profit_factor_r??'—']]})}/>
    <p className="muted-paragraph">A fold with fewer than 30 closed trades carries a small-sample warning. Walk-forward results are descriptive, not proof of a profitable edge.</p>
   </>}
  </Panel>
  {report&&<>
   <div className="backtest-report-heading"><div><strong>{report.symbol} · {report.timeframe} · {report.days_requested} days</strong><small>{report.data_source?.first_candle_time||'—'} to {report.data_source?.last_candle_time||'—'} · {report.data_source?.candles_received??report.candle_count??0} candles</small></div><button className="signal-export" onClick={exportCsv}><Download size={14}/> Export trade ledger</button></div>
   <Metrics items={[
    ['Signals',metrics.total_signals??report.total_signals??'—','Rule engine assessments'],
    ['Closed trades',metrics.closed_trades??report.closed_trades??'—','Completed TP1 / SL outcomes'],
    ['Open trades',metrics.open_trades??report.open_trades??'—','Still open at end of data'],
    ['Win rate',pct(metrics.win_rate_percent??report.win_rate_percent),'Closed trades only','green'],
    ['Net P/L',fmt(metrics.net_points??report.net_points)+' pts','Price points, not account currency'],
    ['Net R',fmt(metrics.net_r??report.net_r)+'R','Sum of trade R multiples'],
    ['Profit factor (R)',fmt(metrics.profit_factor_r??report.profit_factor_r),'Gross wins ÷ gross losses'],
    ['Max drawdown (R)',fmt(metrics.max_drawdown_r??report.max_drawdown_r)+'R','Peak-to-trough R decline']
   ]}/>
   <Panel title="Cumulative R-Multiple Curve" icon={LineChart}>
    {rCurve.length>1?<div className="backtest-equity-chart"><svg viewBox="0 0 800 205" role="img" aria-label="Cumulative R multiple by closed trade"><line x1="10" y1={180-(0-minR)/span*150} x2="790" y2={180-(0-minR)/span*150} stroke="rgba(145,165,190,.4)" strokeDasharray="5 5"/><polyline points={points} fill="none" stroke="#e6c36c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><div><span>Trade 1</span><span>Trade {rCurve.length}</span></div></div>:<div className="empty-state">Not enough closed trades to draw the R-multiple curve.</div>}
   </Panel>
   <Panel title="Trade Ledger" icon={BarChart3} className="backtest-ledger">
    {trades.length?<DataTable headers={['#','Side','Signal time','Entry','Stop loss','TP1','Exit','Outcome','P/L pts','R']} rows={trades.slice().reverse().map((t,i)=>[trades.length-i,t.direction||'—',t.signal_time?new Date(t.signal_time).toLocaleString():'—',fmt(t.entry,2),fmt(t.stop_loss,2),fmt(t.take_profit,2),fmt(t.exit_price,2),<span className={'table-pill '+(t.outcome==='win'?'buy':t.outcome==='loss'?'sell':'wait')}>{t.outcome||'open'}</span>,fmt(t.pnl_points,2),fmt(t.r_multiple,2)])}/>:<div className="empty-state">No trade records were returned for this period.</div>}
   </Panel>
   <p className="muted-paragraph">Data source: {report.data_source?.provider||'MT5'} · {report.data_source?.history_note||'Broker history availability may vary.'}</p>
  </>}
  <Disclaimer>Backtesting is a historical simulation, not a forecast. It does not model account-currency conversion, lot sizing or guaranteed fills. Signal-only mode remains active and broker execution is disabled.</Disclaimer>
 </div>
}

function IntelligencePage() {
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [timeframe,setTimeframe]=useState('M15')
 const [profile,setProfile]=useState('balanced')
 const apiBaseRaw=import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000'
 const apiBase=apiBaseRaw.endsWith('/')?apiBaseRaw.slice(0,-1):apiBaseRaw
 const load=useCallback(async(signal)=>{
  setLoading(true)
  try{
   const params=new URLSearchParams({symbol:'XAUUSD',timeframe,strategy_profile:profile,history_limit:'250'})
   const response=await fetch(apiBase+'/api/v1/intelligence/insights?'+params,{signal})
   const data=await response.json()
   if(!response.ok) throw new Error(data.detail||data.message||'Unable to load intelligence report.')
   if(data.status!=='ok') throw new Error(data.message||'Market assessment is unavailable.')
   setReport(data);setError('')
  }catch(e){if(e.name!=='AbortError'){setReport(null);setError(e.message||'Intelligence request failed.')}}
  finally{if(!signal?.aborted)setLoading(false)}
 },[apiBase,timeframe,profile])
 useEffect(()=>{const controller=new AbortController();Promise.resolve().then(()=>{if(!controller.signal.aborted)load(controller.signal)});return()=>controller.abort()},[load])
 const handleRefresh=()=>{setLoading(true);load() }
 const assessment=report?.current_assessment
 const history=report?.historical_outcomes
 return <div className="workspace-page">
  <PageHeading eyebrow="EXPLAINABLE ENGINE" title="AI Intelligence" description="Rule-by-rule market assessment with descriptive diagnostics from your recorded signal history." tag="READ ONLY"/>
  <div className="panel page-panel">
   <div className="panel-heading"><b><Brain size={15} className="gold-text"/>Assessment controls</b><button className="signal-export" onClick={handleRefresh} disabled={loading}><RefreshCw size={14}/>{loading?'Loading…':'Refresh'}</button></div>
   <div className="control-row"><label>Timeframe <select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{MT5_SUPPORTED_TIMEFRAMES.map(tf=><option key={tf}>{tf}</option>)}</select></label><label>Strategy profile <select value={profile} onChange={e=>setProfile(e.target.value)}>{['conservative','balanced','aggressive'].map(x=><option key={x}>{x}</option>)}</select></label></div>
  </div>
  {error&&<div className="empty-state">{error}</div>}
  {assessment&&<>
   <Metrics items={[
    ['Current assessment',assessment.direction,'Last completed candle'],
    ['Rule checklist',assessment.rule_score+'%','Not a probability'],
    ['Checks passed',assessment.checks_passed+'/'+assessment.checks_total,'Deterministic checks'],
    ['Historical closed',history?.closed_trades??0,'Recorded outcomes only']
   ]}/>
   <Panel title="Phase 13 · Market intelligence" icon={Brain}>
    <Metrics items={[
     ['Market regime',report.market_intelligence?.market_regime?.regime||'unknown','30 completed candles'],
     ['Trend strength',report.market_intelligence?.trend_strength?.label||'unknown','ADX context'],
     ['Momentum RSI',report.market_intelligence?.momentum?.rsi_14??'—','RSI(14)'],
     ['Volatility',report.market_intelligence?.volatility?.label||'unknown','ATR regime'],
     ['MTF alignment',report.market_intelligence?.multi_timeframe?.alignment||'unknown','Higher + lower timeframe'],
     ['Historical analogues',report.market_intelligence?.historical_analogues?.matches??0,'Descriptive matches only']
    ]}/>
    <p className="muted-paragraph">Liquidity: sweep {report.market_intelligence?.liquidity?.liquidity_sweep?.type||'not observed'} · premium/discount {report.market_intelligence?.liquidity?.premium_discount||'unknown'} · active OB {report.market_intelligence?.liquidity?.active_order_blocks??0} · active FVG {report.market_intelligence?.liquidity?.active_fvgs??0}</p>
    <DataTable headers={['Strategy family','Vote','Evidence']} rows={(report.market_intelligence?.strategy_comparison?.strategy_votes||[]).map(x=>[x.strategy,x.vote,x.evidence])}/>
    <p className="muted-paragraph">{report.market_intelligence?.strategy_comparison?.score_definition||'Strategy score unavailable.'}</p>
    <p className="muted-paragraph">Historical analogue method: {report.market_intelligence?.historical_analogues?.method||report.market_intelligence?.historical_analogues?.message||'Not available'} · {report.market_intelligence?.historical_analogues?.sample_warning||'Insufficient sample'}</p>
    <p className="muted-paragraph">Evidence source: {report.market_intelligence?.evidence_source?.market||'unknown'} · {report.market_intelligence?.market_intelligence?.evidence_source?.candle_count??report.market_intelligence?.evidence_source?.candle_count??0} completed candles · {report.market_intelligence?.evidence_source?.history_records??0} recorded outcomes.</p>
   </Panel>
   <Panel title="Signal explanation · conflicts and risk warnings" icon={ShieldAlert}>
    <p className="muted-paragraph">Supporting: {(report.signal_explanation?.supporting_evidence||[]).join(', ')||'None confirmed'}.</p>
    <p className="muted-paragraph">Conflicting: {(report.signal_explanation?.conflicting_evidence||[]).join(', ')||'No opposing vote recorded'}.</p>
    <p className="muted-paragraph">No-trade reasoning: {report.signal_explanation?.no_trade_reason||'No WAIT reason recorded.'}</p>
    {(report.signal_explanation?.risk_warnings||[]).length?<ul>{report.signal_explanation.risk_warnings.map((x,i)=><li key={i}>{x}</li>)}</ul>:<p className="muted-paragraph">No deterministic warning flags in this snapshot.</p>}
   </Panel>
   <Panel title="Explainable rule checks" icon={CheckCircle2}>
    <DataTable headers={['Check','Status','What it means']} rows={(assessment.checks||[]).map(x=>[x.name,<span className={'table-pill '+(x.status==='pass'||x.status==='observed'?'buy':'wait')}>{x.status}</span>,x.detail])}/>
    <p className="muted-paragraph">{assessment.reason}</p>
   </Panel>
   <Panel title="Recorded outcome diagnostics" icon={BarChart3}>
    <Metrics items={[
     ['BUY win rate',history?.BUY?.win_rate_percent==null?'—':history.BUY.win_rate_percent+'%',(history?.BUY?.closed_trades||0)+' closed BUY setups'],
     ['SELL win rate',history?.SELL?.win_rate_percent==null?'—':history.SELL.win_rate_percent+'%',(history?.SELL?.closed_trades||0)+' closed SELL setups'],
     ['Pending',history?.pending??0,'Awaiting TP1 / SL'],
     ['Historical losses',report.false_signal_diagnostics?.historical_losses??0,'Retrospective only']
    ]}/>
    <p className="muted-paragraph">{history?.basis}</p>
   </Panel>
   <Panel title="Historical RSI pattern diagnostics" icon={LineChart}>
    {report.pattern_diagnostics?.length?<DataTable headers={['Direction','RSI band','Closed','Win rate','Sample note']} rows={report.pattern_diagnostics.map(x=>[x.direction,x.rsi_bucket,x.closed_trades,x.win_rate_percent+'%',x.sample_warning])}/>:<div className="empty-state">No closed history with RSI values is available yet.</div>}
   </Panel>
   <Disclaimer>Historical pattern analysis is descriptive, not predictive. The checklist score is not model probability. The free USD macro calendar is integrated; stale or unavailable data remains unknown and cannot clear a setup. This page never places orders; broker execution is disabled.</Disclaimer>
  </>}
 </div>
}


function TradeJournalPage() {
 const [items,setItems]=useState([])
 const [analytics,setAnalytics]=useState(null)
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [closeForm,setCloseForm]=useState({id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:'',closed_at:new Date().toISOString().slice(0,16)})
 const [signalId,setSignalId]=useState('')
 const [comparison,setComparison]=useState(null)
 const [compareDates,setCompareDates]=useState({current_start:'',current_end:'',previous_start:'',previous_end:''})
 const [form,setForm]=useState({symbol:'XAUUSD',direction:'BUY',entry:'',stop_loss:'',targets:'[]',opened_at:new Date().toISOString().slice(0,16),strategy:'',timeframe:'M15',session:'',volatility:'',market_regime:'',signal_explanation:'',notes:''})
 const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 const load=async()=>{
  setLoading(true);setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal?limit=5000',{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Trade journal unavailable.');setItems(data.items||[]);setAnalytics(data.analytics||null)}
  catch(e){setError(e.message||'Could not load journal.')}finally{setLoading(false)}
 }
 useEffect(()=>{load()},[])
 const closeTrade=async()=>{
  setError('')
  try{const payload={exit_price:Number(closeForm.exit_price),exit_reason:closeForm.exit_reason,net_r:Number(closeForm.net_r),net_pnl:closeForm.net_pnl===''?null:Number(closeForm.net_pnl),closed_at:new Date(closeForm.closed_at).toISOString()}
   const response=await fetch(base+'/api/v1/trade-journal/'+Number(closeForm.id),{method:'PATCH',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not close journal trade.')
   setCloseForm(v=>({...v,id:'',exit_price:'',exit_reason:'',net_r:'',net_pnl:''}));await load()
  }catch(e){setError(e.message||'Could not update trade.')}
 }
 const comparePeriods=async()=>{
  setError('')
  try{const query=new URLSearchParams(compareDates);const response=await fetch(base+'/api/v1/trade-journal/compare?'+query.toString(),{headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Historical comparison failed.');setComparison(data)}
  catch(e){setError(e.message||'Could not compare historical periods.')}
 }
 const importSignal=async()=>{
  setError('')
  try{const response=await fetch(base+'/api/v1/trade-journal/from-signal/'+Number(signalId),{method:'POST',headers:{Accept:'application/json'}});const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not import signal.');setSignalId('');await load()}
  catch(e){setError(e.message||'Could not import signal.')}
 }
 const create=async()=>{
  setError('')
  try{
   const targets=JSON.parse(form.targets||'[]');if(!Array.isArray(targets))throw new Error('Targets must be a JSON array.')
   const payload={...form,entry:Number(form.entry),stop_loss:form.stop_loss===''?null:Number(form.stop_loss),targets,opened_at:new Date(form.opened_at).toISOString(),record_type:'manual_execution'}
   const response=await fetch(base+'/api/v1/trade-journal',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(payload)})
   const data=await response.json();if(!response.ok||data.status!=='ok')throw new Error(data.detail||'Could not save trade.')
   setForm(v=>({...v,entry:'',stop_loss:'',targets:'[]',signal_explanation:'',notes:''}));await load()
  }catch(e){setError(e.message||'Invalid journal entry.')}
 }
 return <div className="workspace-page">
  <PageHeading eyebrow="PHASE 11 · PERFORMANCE" title="Trade Journal & Analytics" description="Record verified or manually entered trades, review performance in R, and export historical reports."/>
  <Panel title="Add journal record" icon={BookOpen}>
   <div className="form-grid">
    {['symbol','direction','entry','stop_loss','opened_at','strategy','timeframe','session','volatility','market_regime','targets','signal_explanation','notes'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={form[key]} onChange={e=>setForm(v=>({...v,[key]:e.target.value}))} placeholder={key==='targets'?'[{"level":"TP1","price":...}]':''}/></label>)}
   </div>
   <p className="muted-paragraph">To close a trade, update its record with exit price, exit reason, closed_at, net_r and net_pnl using the journal API. Net R must reflect the actual recorded result; it is not inferred from signal targets.</p>
   <button className="gold-action" onClick={create} disabled={loading||!form.entry||!form.opened_at}>Save journal record</button>
   {error&&<p className="error-text">{error}</p>}
  </Panel>
  <Panel title="Close or import a record" icon={CheckCircle2}>
   <div className="form-grid">
    {['id','exit_price','exit_reason','net_r','net_pnl','closed_at'].map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input value={closeForm[key]} onChange={e=>setCloseForm(v=>({...v,[key]:e.target.value}))}/></label>)}
   </div>
   <button className="gold-action" onClick={closeTrade} disabled={!closeForm.id||!closeForm.exit_price||!closeForm.net_r}>Save exit details</button>
   <div className="form-grid"><label className="field"><span>Import AI signal history ID</span><input value={signalId} onChange={e=>setSignalId(e.target.value)} placeholder="Signal ID"/></label></div>
   <button className="secondary-action" onClick={importSignal} disabled={!signalId}>Import signal outcome (simulation)</button>
   <p className="muted-paragraph">Net R is entered from the verified/manual trade result. Imported AI signals are labelled as simulation and are not actual broker executions.</p>
  </Panel>
  <Panel title="Performance overview" icon={BarChart3}>
   <div className="metrics-grid">{[
    ['Closed trades',analytics?.closed_trades??0],['Win rate',analytics?.win_rate_percent==null?'—':analytics.win_rate_percent+'%'],
    ['Profit factor',analytics?.profit_factor??'—'],['Expectancy (R)',analytics?.expectancy_r??'—'],
    ['Net R',analytics?.net_r??0],['Average R',analytics?.average_r??'—'],
    ['Maximum drawdown (R)',analytics?.max_drawdown_r??0],['Win / loss streak',String(analytics?.max_consecutive_wins??0)+' / '+String(analytics?.max_consecutive_losses??0)]
   ].map(([label,value])=><div className="metric-card" key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
   <div className="button-row"><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/export.csv','_blank')}>Export CSV</button><button className="secondary-action" onClick={()=>window.open(base+'/api/v1/trade-journal/report.pdf','_blank')}>Download PDF report</button><button className="secondary-action" onClick={load}>Refresh</button></div>
  </Panel>
  <Panel title="Equity curve · cumulative R" icon={LineChart}>
   {analytics?.equity_curve?.length?<><svg viewBox="0 0 720 200" role="img" aria-label="Cumulative R equity curve" style={{width:'100%',height:'220px',background:'rgba(15,23,42,.35)',borderRadius:'10px'}}><line x1="10" y1="180" x2="710" y2="180" stroke="rgba(148,163,184,.35)" strokeDasharray="4 4"/><polyline points={curvePoints} fill="none" stroke="#d5ad50" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/></svg><DataTable headers={['Trade','Closed at','Cumulative R','Drawdown R']} rows={analytics.equity_curve.map(x=>[x.trade,x.closed_at,x.cumulative_r,x.drawdown_r])}/></>:<div className="empty-state">No closed journal trades with Net R are available yet.</div>}
  </Panel>
  <Panel title="Trade distribution" icon={BarChart3}>
   {analytics?.trade_distribution?<DataTable headers={['R range','Trades']} rows={Object.entries(analytics.trade_distribution).map(([k,v])=>[k,v])}/>:<div className="empty-state">No distribution data yet.</div>}
  </Panel>
  <Panel title="Monthly results" icon={CalendarDays}>
   {analytics?.monthly_heatmap&&Object.keys(analytics.monthly_heatmap).length?<div className="metrics-grid">{Object.entries(analytics.monthly_heatmap).sort((a,b)=>a[0].localeCompare(b[0])).map(([month,value])=><div className="metric-card" key={month} style={{borderColor:Number(value)>0?'#16a34a':Number(value)<0?'#dc2626':'rgba(148,163,184,.3)'}}><span>{month}</span><strong>{Number(value)>0?'+':''}{Number(value).toFixed(2)}R</strong></div>)}</div>:<div className="empty-state">Monthly results will appear after trades are closed and Net R is recorded.</div>}
  </Panel>
  <Panel title="Daily and weekly performance" icon={CalendarDays}>
   <h4>Daily Net R</h4>
   <DataTable headers={['Date (UTC)','Net R']} rows={Object.entries(analytics?.daily_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
   <h4>Weekly Net R</h4>
   <DataTable headers={['ISO week (UTC)','Net R']} rows={Object.entries(analytics?.weekly_results||{}).sort((a,b)=>b[0].localeCompare(a[0])).map(([k,v])=>[k,Number(v).toFixed(3)])}/>
  </Panel>
  <Panel title="Performance breakdowns" icon={Activity}>
   {['by_direction','by_strategy','by_timeframe','by_session','by_volatility','by_market_regime'].map(key=><div key={key}><h4>{key.replaceAll('by_','').replaceAll('_',' ')}</h4><DataTable headers={['Group','Trades','Win rate','Net R','Expectancy R']} rows={Object.entries(analytics?.[key]||{}).map(([name,v])=>[name,v.trades,v.win_rate_percent+'%',v.net_r,v.expectancy_r])}/></div>)}
  </Panel>
  <Panel title="Historical period comparison" icon={TrendingUp}>
   <div className="form-grid">{Object.keys(compareDates).map(key=><label className="field" key={key}><span>{key.replaceAll('_',' ')}</span><input type="date" value={compareDates[key]} onChange={e=>setCompareDates(v=>({...v,[key]:e.target.value}))}/></label>)}</div>
   <button className="secondary-action" onClick={comparePeriods} disabled={Object.values(compareDates).some(v=>!v)}>Compare periods</button>
   {comparison&&<div className="metrics-grid">{[['Current Net R',comparison.current_period.analytics.net_r],['Previous Net R',comparison.previous_period.analytics.net_r],['Net R change',comparison.changes.net_r],['Win-rate change (pp)',comparison.changes.win_rate_percentage_points],['Trade-count change',comparison.changes.closed_trades]].map(([k,v])=><div className="metric-card" key={k}><span>{k}</span><strong>{v}</strong></div>)}</div>}
  </Panel>
  <Panel title="Journal records" icon={BookOpen}>
   {loading?<div className="empty-state">Loading journal…</div>:<DataTable headers={['ID','Signal ID','Symbol','Side','Entry','Exit','Exit reason','Time in trade','Strategy','TF','Session','Net R','Status']} rows={items.map(t=>[t.id,t.signal_id??'—',t.symbol,t.direction,t.entry,t.exit_price??'Open',t.exit_reason||'—',t.time_in_trade_seconds==null?'—':Math.round(t.time_in_trade_seconds/60)+' min',t.strategy||'—',t.timeframe||'—',t.session||'—',t.net_r??'—',t.closed_at?'Closed':'Open'])}/>}
  </Panel>
  <Disclaimer>Only journal entries with a closed_at timestamp and recorded net_r are included in performance calculations. Manual entries are not verified MT5 fills. No orders are placed.</Disclaimer>
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Intelligence') return <IntelligencePage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='Trade Journal') return <TradeJournalPage/>
 if(page==='Backtesting') return <BacktestingPage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage timeframe={timeframe}/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}
