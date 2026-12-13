import { useEffect, useMemo, useRef, useState } from 'react'
import { createChart, CandlestickSeries, HistogramSeries, LineSeries, createSeriesMarkers } from 'lightweight-charts'
import {
 Activity, AlertTriangle, ArrowUpRight, BarChart3, BellRing,
 Bot, Brain, CalendarDays, CheckCircle2, Crosshair, Download,
 Gauge, Layers3, LineChart, Newspaper, Play, RefreshCw, Search, Settings2,
 ShieldAlert, ShieldCheck, SlidersHorizontal, Sparkles, Target,
 TrendingUp, Zap
} from 'lucide-react'

const MT5_SUPPORTED_TIMEFRAMES = ['M1','M5','M15','H1','H4','D1']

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
function Switch({value,onChange,label}) { return <button type="button" role="switch" aria-checked={value} aria-label={label} className={'switch '+(value?'on':'')} onClick={()=>onChange(!value)}><i/></button> }


function SMCStructurePanel({analysis,multiTimeframe,asset,timeframe}) {
 const structure=analysis?.structure||{},liquidity=analysis?.liquidity||{},zones=analysis?.zones||{},pd=analysis?.premium_discount||{};
 const fmt=value=>Number.isFinite(Number(value))?Number(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}):'—';
 const time=value=>{if(!value)return '—';const parsed=typeof value==='number'?new Date(value<1e12?value*1000:value):new Date(value);return Number.isNaN(parsed.getTime())?'—':parsed.toLocaleString('en-US',{timeZone:'Asia/Kolkata'})};
 const zoneRows=(items,label)=>Array.isArray(items)?items.slice().reverse().map(z=>[label,fmt(z.low)+' – '+fmt(z.high),z.invalidated?'Invalidated':z.mitigated?'Mitigated':z.partially_mitigated?'Partial '+(z.mitigation_percent??'')+'%':z.fresh?'Fresh':'Active',String(z.age_bars??'—')+' bars',time(z.time)]):[];
 const allZones=[...zoneRows(zones.bullish_order_blocks,'Bullish OB'),...zoneRows(zones.bearish_order_blocks,'Bearish OB'),...zoneRows(zones.bullish_fvgs,'Bullish FVG'),...zoneRows(zones.bearish_fvgs,'Bearish FVG')];
 const event=structure.choch||structure.bos,validation=structure.bos_validation||{},sweep=liquidity.liquidity_sweep,sweepValidation=liquidity.sweep_validation||{};
 const mtf=multiTimeframe?.timeframes||{};
 return <>
  <Panel title="Smart Money Concepts · Backend Structure" icon={Target}>
   <div className="data-row"><span>Source</span><b>{asset} · {timeframe} · {analysis?.completed_candles??0} completed candles</b></div>
   {analysis?.status!=='ok'?<div className="empty-state">{analysis?.message||'Historical structure analysis is unavailable.'}</div>:<>
    <Metrics items={[
     ['Market structure',(structure.trend||'unknown').toUpperCase(),(structure.high_structure||'—')+' / '+(structure.low_structure||'—')],
     ['Break event',event?(structure.choch?'CHoCH':'BOS')+' '+String(event.direction||'').toUpperCase():'None detected',event?'Level '+fmt(event.level):'No confirmed break'],
     ['BOS validation',validation.status||'not_present',(validation.confirmation_closes??0)+' / '+(validation.required_closes??2)+' closes'],
     ['Liquidity sweep',sweep?String(sweep.type).replace('_',' ').toUpperCase():'None detected',sweepValidation.status||'not_present'],
     ['Premium / Discount',(pd.zone||'unknown').toUpperCase(),pd.position_percent==null?'Range position unavailable':fmt(pd.position_percent)+'%']
    ]}/>
    <div className="page-two-col">
     <div><b className="gold-text">Confirmed swing highs</b>{(structure.swing_highs||[]).map((p,i)=><div className="data-row" key={'sh'+i}><span>SH · {time(p.time)}</span><b>{fmt(p.price)}</b></div>)}</div>
     <div><b className="gold-text">Confirmed swing lows</b>{(structure.swing_lows||[]).map((p,i)=><div className="data-row" key={'sl'+i}><span>SL · {time(p.time)}</span><b>{fmt(p.price)}</b></div>)}</div>
    </div>
    <div className="page-two-col">
     <div><b className="gold-text">Support / Resistance</b>{(liquidity.support||[]).map((p,i)=><div className="data-row" key={'sup'+i}><span>Support</span><b>{fmt(p.price)}</b></div>)}{(liquidity.resistance||[]).map((p,i)=><div className="data-row" key={'res'+i}><span>Resistance</span><b>{fmt(p.price)}</b></div>)}</div>
     <div><b className="gold-text">Liquidity pools</b>{(liquidity.equal_highs||[]).map((p,i)=><div className="data-row" key={'eqh'+i}><span>BSL · {p.touches||2} touches</span><b>{fmt(p.level)}</b></div>)}{(liquidity.equal_lows||[]).map((p,i)=><div className="data-row" key={'eql'+i}><span>SSL · {p.touches||2} touches</span><b>{fmt(p.level)}</b></div>)}{!(liquidity.equal_highs||[]).length&&!(liquidity.equal_lows||[]).length&&<p className="muted-paragraph">No equal-high / equal-low pools detected.</p>}{sweep&&<div className="data-row"><span>Sweep level · {sweepValidation.status}</span><b>{fmt(sweep.level)}</b></div>}</div>
    </div>
    <div className="data-row"><span>Dealing range</span><b>{fmt(pd.range_low)} – {fmt(pd.range_high)} · EQ {fmt(pd.equilibrium)}</b></div>
    <p className="muted-paragraph">Latest completed candle: {time(analysis.latest_completed_candle_time)} · Historical-only analysis.</p>
   </>}
   <Disclaimer>Backend-confirmed candle calculations are technical heuristics, not proof of institutional order flow. A weak/unconfirmed BOS is not a trade trigger. Broker execution remains disabled.</Disclaimer>
  </Panel>
  <Panel title="Order Blocks & Fair Value Gaps · Zone Status" icon={Layers3}>
   {allZones.length?<DataTable headers={['Zone','Price range','State','Age','Created']} rows={allZones}/>:<div className="empty-state">No valid order-block or FVG zones were returned for this candle window.</div>}
   <p className="muted-paragraph">Only non-invalidated, non-fully-mitigated zones are drawn on the chart. Partial mitigation remains visible and is labelled in this table.</p>
  </Panel>
  <Panel title="Multi-Timeframe Confluence · M5 / M15 / H1 / H4" icon={Activity}>
   {!multiTimeframe?<div className="empty-state">Loading multi-timeframe completed-candle analysis…</div>:<>
    <Metrics items={[
     ['Higher timeframe bias',(multiTimeframe.higher_timeframe_bias||'unknown').toUpperCase(),'H1 + H4'],
     ['Lower timeframe bias',(multiTimeframe.lower_timeframe_bias||'unknown').toUpperCase(),'M5 + M15'],
     ['Alignment',(multiTimeframe.alignment||'unknown').toUpperCase(),'Agreement only; not probability'],
     ['Confluence score',(multiTimeframe.confluence_score??0)+' / '+(multiTimeframe.max_confluence_score??4),multiTimeframe.score_type||'Timeframe agreement']
    ]}/>
    <DataTable headers={['Timeframe','Data status','Combined bias','Structure','EMA bias','Last completed candle']} rows={['M5','M15','H1','H4'].map(tf=>{const row=mtf[tf]||{};return [tf,row.status==='ok'?'Ready':row.status==='insufficient_data'?'Insufficient data':'Unavailable',(row.trend||'unknown').toUpperCase(),(row.structure_trend||'unknown').toUpperCase(),(row.ema_bias||'unknown').toUpperCase(),time(row.last_completed_candle_time)]})}/>
    <p className="muted-paragraph">Timeframe data source: {['M5','M15','H1','H4'].map(tf=>tf+' '+(multiTimeframe.source_by_timeframe?.[tf]||'unknown')).join(' · ')}</p>
   </>}
   <Disclaimer>Each timeframe uses completed candles only. Missing or insufficient data stays unknown; alignment is a descriptive checklist, not a probability or guaranteed edge. Historical candles do not confirm a live quote.</Disclaimer>
  </Panel>
 </>
}

function TradingViewStyleChart({candles,indicators,indicatorRows,smcLayers,smcAnalysis,asset,timeframe}) {
 const containerRef=useRef(null),zoneOverlayRef=useRef(null),chartRef=useRef(null),seriesRef=useRef(null),volumeRef=useRef(null),markerRef=useRef(null),lineRefs=useRef([]),hasFitRef=useRef(false),selectionRef=useRef(''),zoomSpacingRef=useRef(9),rsiContainerRef=useRef(null),rsiChartRef=useRef(null),rsiSeriesRef=useRef(null),drawingModeRef=useRef(''),drawingPointsRef=useRef([]),manualDrawingsRef=useRef([]);
 const [chartReady,setChartReady]=useState(false),[lastCrosshair,setLastCrosshair]=useState(null),[drawingMode,setDrawingMode]=useState('');
 useEffect(()=>{drawingModeRef.current=drawingMode;drawingPointsRef.current=[]},[drawingMode]);
 useEffect(()=>{
  if(!containerRef.current)return;
  const chart=createChart(containerRef.current,{
   autoSize:true,height:520,layout:{background:{color:'#07111d'},textColor:'#91a4b8',fontFamily:'Inter,Arial,sans-serif',fontSize:11},
   grid:{vertLines:{color:'rgba(117,145,174,.12)'},horzLines:{color:'rgba(117,145,174,.12)'}},
   crosshair:{mode:1,vertLine:{color:'#d7b86b',width:1,style:2,labelBackgroundColor:'#a98438'},horzLine:{color:'#d7b86b',width:1,style:2,labelBackgroundColor:'#a98438'}},
   rightPriceScale:{borderColor:'rgba(139,160,184,.25)',autoScale:true,scaleMargins:{top:.08,bottom:.2}},
   timeScale:{borderColor:'rgba(139,160,184,.25)',timeVisible:true,secondsVisible:false,rightOffset:8,barSpacing:zoomSpacingRef.current,minBarSpacing:2},
   handleScroll:{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:true},
   handleScale:{mouseWheel:true,pinch:true,axisPressedMouseMove:{time:true,price:true},axisDoubleClickReset:true},
   kineticScroll:{mouse:true,touch:true}
  });
  const candlesSeries=chart.addSeries(CandlestickSeries,{upColor:'#16c784',downColor:'#ea5966',borderUpColor:'#16c784',borderDownColor:'#ea5966',wickUpColor:'#16c784',wickDownColor:'#ea5966',priceLineVisible:true,lastValueVisible:true});
  const volumeSeries=chart.addSeries(HistogramSeries,{priceFormat:{type:'volume'},priceScaleId:'volume',lastValueVisible:false,priceLineVisible:false});
  volumeSeries.priceScale().applyOptions({scaleMargins:{top:.84,bottom:0},visible:false});
  const ema9=chart.addSeries(LineSeries,{color:'#f4c95d',lineWidth:2,priceLineVisible:false,lastValueVisible:false});
  const ema21=chart.addSeries(LineSeries,{color:'#58b9ff',lineWidth:2,priceLineVisible:false,lastValueVisible:false});
  const bbUpper=chart.addSeries(LineSeries,{color:'rgba(174,139,220,.85)',lineWidth:1,lineStyle:2,priceLineVisible:false,lastValueVisible:false});
  const bbMiddle=chart.addSeries(LineSeries,{color:'rgba(174,139,220,.45)',lineWidth:1,priceLineVisible:false,lastValueVisible:false});
  const bbLower=chart.addSeries(LineSeries,{color:'rgba(174,139,220,.85)',lineWidth:1,lineStyle:2,priceLineVisible:false,lastValueVisible:false});
  chartRef.current=chart;seriesRef.current={candles:candlesSeries,ema9,ema21,bbUpper,bbMiddle,bbLower};volumeRef.current=volumeSeries;
  markerRef.current=createSeriesMarkers(candlesSeries,[]);
  chart.subscribeClick(param=>{
   const mode=drawingModeRef.current;if(!mode||!param.point)return;
   const price=candlesSeries.coordinateToPrice(param.point.y),time=chart.timeScale().coordinateToTime(param.point.x);
   if(price===null||time===null)return;
   if(mode==='horizontal'){
    const line=candlesSeries.createPriceLine({price,color:'#e6c36c',lineWidth:2,lineStyle:0,axisLabelVisible:true,title:'Manual level'});
    manualDrawingsRef.current.push({type:'price',line});setDrawingMode('');return;
   }
   const points=[...drawingPointsRef.current,{time,price}];drawingPointsRef.current=points;
   if(points.length<2)return;
   if(mode==='fib'){
    const high=Math.max(points[0].price,points[1].price),low=Math.min(points[0].price,points[1].price),range=high-low;
    [0,.236,.382,.5,.618,.786,1].forEach(level=>{
     const value=high-range*level,line=candlesSeries.createPriceLine({price:value,color:level===.618?'#e6c36c':'rgba(180,195,215,.7)',lineWidth:level===.618?2:1,lineStyle:2,axisLabelVisible:true,title:'Fib '+(level*100).toFixed(1)+'%'});
     manualDrawingsRef.current.push({type:'price',line});
    });
    setDrawingMode('');return;
   }
   const ordered=points.sort((a,b)=>a.time-b.time),trend=chart.addSeries(LineSeries,{color:'#e6c36c',lineWidth:2,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:true});
   trend.setData(ordered.map(p=>({time:p.time,value:p.price})));
   manualDrawingsRef.current.push({type:'series',series:trend});setDrawingMode('');
  });
  chart.subscribeCrosshairMove(param=>{
   const d=param.seriesData.get(candlesSeries);
   setLastCrosshair(d?{open:d.open,high:d.high,low:d.low,close:d.close}:null);
  });
  setChartReady(true);
  return ()=>{manualDrawingsRef.current=[];setChartReady(false);chart.remove();chartRef.current=null;seriesRef.current=null;volumeRef.current=null;markerRef.current=null;lineRefs.current=[]};
 },[]);
 useEffect(()=>{
  if(!indicators.rsi||!rsiContainerRef.current){rsiChartRef.current?.remove();rsiChartRef.current=null;rsiSeriesRef.current=null;return}
  const chart=createChart(rsiContainerRef.current,{autoSize:true,height:145,layout:{background:{color:'#07111d'},textColor:'#91a4b8',fontSize:10},grid:{vertLines:{color:'rgba(117,145,174,.1)'},horzLines:{color:'rgba(117,145,174,.1)'}},rightPriceScale:{borderColor:'rgba(139,160,184,.2)',scaleMargins:{top:.08,bottom:.08}},timeScale:{visible:false},crosshair:{mode:1},handleScroll:{mouseWheel:true,pressedMouseMove:true},handleScale:{mouseWheel:true,pinch:true}});
  const series=chart.addSeries(LineSeries,{color:'#b48cff',lineWidth:2,priceLineVisible:false,lastValueVisible:true});
  series.createPriceLine({price:70,color:'rgba(234,89,102,.7)',lineStyle:2,lineWidth:1,axisLabelVisible:true,title:'Overbought 70'});
  series.createPriceLine({price:30,color:'rgba(22,199,132,.7)',lineStyle:2,lineWidth:1,axisLabelVisible:true,title:'Oversold 30'});
  rsiChartRef.current=chart;rsiSeriesRef.current=series;
  return ()=>{chart.remove();rsiChartRef.current=null;rsiSeriesRef.current=null}
 },[indicators.rsi]);
 useEffect(()=>{
  if(!chartReady||!seriesRef.current||!candles?.length)return;
  const api=seriesRef.current;
  const selection=asset+'|'+timeframe;if(selectionRef.current!==selection){selectionRef.current=selection;hasFitRef.current=false}
  lineRefs.current.forEach(line=>api.candles.removePriceLine(line));lineRefs.current=[];
  const toChartTime=value=>typeof value==='number'?Math.floor(value):Math.floor(Date.parse(value)/1000);
  const clean=candles.filter(c=>Number.isFinite(toChartTime(c.time))&&[c.open,c.high,c.low,c.close].every(v=>Number.isFinite(Number(v)))).map(c=>({time:toChartTime(c.time),open:Number(c.open),high:Number(c.high),low:Number(c.low),close:Number(c.close)})).sort((a,b)=>a.time-b.time);
  if(!clean.length)return;
  const unique=clean.filter((c,i)=>!i||c.time!==clean[i-1].time);
  api.candles.setData(unique);
  volumeRef.current.applyOptions({visible:indicators.volume});
  volumeRef.current.setData(candles.filter(c=>Number.isFinite(toChartTime(c.time))).map(c=>({time:toChartTime(c.time),value:Number(c.tick_volume||0),color:Number(c.close)>=Number(c.open)?'rgba(22,199,132,.48)':'rgba(234,89,102,.48)'})).sort((a,b)=>a.time-b.time).filter((c,i,a)=>!i||c.time!==a[i-1].time));
  const rows=(indicatorRows||[]).filter(r=>Number.isFinite(toChartTime(r.time))).map(r=>({time:toChartTime(r.time),...r}));
  const lineData=(key)=>rows.filter(r=>Number.isFinite(Number(r[key]))).map(r=>({time:r.time,value:Number(r[key])}));
  api.ema9.setData(indicators.ema?lineData('ema_9'):[]);
  api.ema21.setData(indicators.ema?lineData('ema_21'):[]);
  api.bbUpper.setData(indicators.bb?lineData('bb_upper'):[]);
  api.bbMiddle.setData(indicators.bb?lineData('bb_middle'):[]);
  api.bbLower.setData(indicators.bb?lineData('bb_lower'):[]);
  if(rsiSeriesRef.current)rsiSeriesRef.current.setData(lineData('rsi_14'));
  const structure=smcAnalysis?.structure||{},liquidity=smcAnalysis?.liquidity||{},premiumDiscount=smcAnalysis?.premium_discount||{};
  const markers=[];
  const toMarkerTime=value=>toChartTime(value);
  if(smcLayers.structure){
   for(const p of structure.swing_highs||[]){const t=toMarkerTime(p.time);if(Number.isFinite(t))markers.push({time:t,position:'aboveBar',color:'#f0aa61',shape:'circle',text:'SH'});}
   for(const p of structure.swing_lows||[]){const t=toMarkerTime(p.time);if(Number.isFinite(t))markers.push({time:t,position:'belowBar',color:'#45c7ad',shape:'circle',text:'SL'});}
   const event=structure.choch||structure.bos;
   if(event){const t=toMarkerTime(unique[unique.length-1]?.time);if(Number.isFinite(t))markers.push({time:t,position:event.direction==='bullish'?'belowBar':'aboveBar',color:structure.choch?'#e98ba0':'#f3c969',shape:structure.choch?'circle':event.direction==='bullish'?'arrowUp':'arrowDown',text:(structure.choch?'CHoCH ':'BOS ')+event.direction.toUpperCase()+' '+Number(event.level).toFixed(2)});}
  }
  if(smcLayers.liquidity){
   for(const item of liquidity.equal_highs||[]){const line=api.candles.createPriceLine({price:Number(item.level),color:'#b48cff',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'BSL · equal highs'});lineRefs.current.push(line);}
   for(const item of liquidity.equal_lows||[]){const line=api.candles.createPriceLine({price:Number(item.level),color:'#b48cff',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'SSL · equal lows'});lineRefs.current.push(line);}
   const sweep=liquidity.liquidity_sweep;
   if(sweep){const t=toMarkerTime(unique[unique.length-1]?.time);if(Number.isFinite(t))markers.push({time:t,position:sweep.type==='buy_side'?'aboveBar':'belowBar',color:'#e7c56e',shape:'square',text:(sweep.type==='buy_side'?'BSL':'SSL')+' sweep · '+(liquidity.sweep_validation?.status||'unverified')});}
  }
  if(smcLayers.sr){
   for(const item of liquidity.support||[]){const line=api.candles.createPriceLine({price:Number(item.price),color:'rgba(66,183,164,.75)',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'Support'});lineRefs.current.push(line);}
   for(const item of liquidity.resistance||[]){const line=api.candles.createPriceLine({price:Number(item.price),color:'rgba(240,166,90,.75)',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'Resistance'});lineRefs.current.push(line);}
  }
  if(premiumDiscount.status==='ok'){
   const eq=Number(premiumDiscount.equilibrium);
   if(Number.isFinite(eq)){const line=api.candles.createPriceLine({price:eq,color:'#e6c36c',lineWidth:1,lineStyle:2,axisLabelVisible:true,title:'Equilibrium · '+premiumDiscount.zone});lineRefs.current.push(line);}
  }
  // Apply backend-confirmed SMC markers to the candlestick series.
  // Keep markers chronological so the chart library can render them reliably.
  markerRef.current?.setMarkers(markers.sort((a,b)=>a.time-b.time));

  if(!hasFitRef.current){chartRef.current?.timeScale().fitContent();hasFitRef.current=true}
 },[chartReady,candles,indicatorRows,indicators,smcLayers,smcAnalysis,asset,timeframe]);
 useEffect(()=>{
  const svg=zoneOverlayRef.current,chart=chartRef.current,series=seriesRef.current?.candles,host=containerRef.current;
  if(!svg||!chart||!series||!host)return;
  const zoneGroups=[
   ...(smcLayers.fvg?(smcAnalysis?.zones?.bullish_fvgs||[]).map(z=>({...z,label:'Bullish FVG',color:'#16c784'})):[]),
   ...(smcLayers.fvg?(smcAnalysis?.zones?.bearish_fvgs||[]).map(z=>({...z,label:'Bearish FVG',color:'#ea5966'})):[]),
   ...(smcLayers.ob?(smcAnalysis?.zones?.bullish_order_blocks||[]).map(z=>({...z,label:'Bullish OB',color:'#16c784'})):[]),
   ...(smcLayers.ob?(smcAnalysis?.zones?.bearish_order_blocks||[]).map(z=>({...z,label:'Bearish OB',color:'#ea5966'})):[])
  ].filter(z=>!z.invalidated&&!z.mitigated&&Number.isFinite(Number(z.low))&&Number.isFinite(Number(z.high))&&Number(z.high)>Number(z.low));
  const toTime=value=>typeof value==='number'?Math.floor(value):Math.floor(new Date(value).getTime()/1000);
  const latestZoneByLabel=new Map();
  for(const zone of zoneGroups){
   const key=zone.label,current=latestZoneByLabel.get(key);
   if(!current||toTime(zone.time)>toTime(current.time))latestZoneByLabel.set(key,zone);
  }
  const labelOrder=['Bullish OB','Bearish OB','Bullish FVG','Bearish FVG'];
  const draw=()=>{
   const width=host.clientWidth,height=host.clientHeight||520;
   if(!width||!height)return;
   svg.setAttribute('viewBox','0 0 '+width+' '+height);
   const last=candles?.[candles.length-1],lastTime=last?toTime(last.time):null;
   const right=lastTime==null?width:(chart.timeScale().timeToCoordinate(lastTime)??width);
   const rects=[];
   for(const zone of zoneGroups){
    const startTime=toTime(zone.time),rawX=chart.timeScale().timeToCoordinate(startTime);
    const x=Math.max(0,rawX==null?0:rawX),x2=Math.min(width,Math.max(x+3,right??width));
    const top=series.priceToCoordinate(Number(zone.high)),bottom=series.priceToCoordinate(Number(zone.low));
    if(top==null||bottom==null||x2<=x)continue;
    const y=Math.max(0,Math.min(top,bottom)),h=Math.max(2,Math.min(height,Math.max(top,bottom))-y);
    if(y>height||y+h<0)continue;
    const state=zone.invalidated?'invalidated':zone.mitigated?'mitigated':zone.partially_mitigated?'partial':zone.fresh?'fresh':'active';
    let label='';
    if(latestZoneByLabel.get(zone.label)===zone){
     const offset=labelOrder.indexOf(zone.label)*12;
     const labelY=Math.min(height-3,Math.max(12,y+13+offset));
     label='<text x="'+Math.min(width-125,x+5).toFixed(1)+'" y="'+labelY.toFixed(1)+'" fill="'+zone.color+'" font-size="10" font-weight="700">'+zone.label+' · '+state+'</text>';
    }
    rects.push('<g><rect x="'+x.toFixed(1)+'" y="'+y.toFixed(1)+'" width="'+(x2-x).toFixed(1)+'" height="'+h.toFixed(1)+'" fill="'+zone.color+'" fill-opacity=".14" stroke="'+zone.color+'" stroke-opacity=".8" stroke-dasharray="4 3"/>'+label+'</g>');
   }
   svg.innerHTML=rects.join('');
  };
  const timeScale=chart.timeScale();
  timeScale.subscribeVisibleTimeRangeChange(draw);
  const observer=new ResizeObserver(draw);observer.observe(host);
  draw();
  return ()=>{timeScale.unsubscribeVisibleTimeRangeChange(draw);observer.disconnect();svg.innerHTML=''};
 },[chartReady,candles,smcAnalysis,smcLayers]);
 return <div className="tv-chart-shell">
  <div className="tv-chart-toolbar"><div className="tv-chart-ohlc"><span>{asset} · {timeframe}</span>{lastCrosshair?<><b>O {lastCrosshair.open?.toFixed(2)}</b><b>H {lastCrosshair.high?.toFixed(2)}</b><b>L {lastCrosshair.low?.toFixed(2)}</b><b>C {lastCrosshair.close?.toFixed(2)}</b></>:<span>Move cursor over candles for OHLC</span>}</div><div className="tv-chart-actions"><button className={drawingMode==='horizontal'?'active':''} onClick={()=>setDrawingMode(v=>v==='horizontal'?'':'horizontal')}>H-Line</button><button className={drawingMode==='trend'?'active':''} onClick={()=>setDrawingMode(v=>v==='trend'?'':'trend')}>Trend</button><button className={drawingMode==='fib'?'active':''} onClick={()=>setDrawingMode(v=>v==='fib'?'':'fib')}>Fib</button><button onClick={()=>{manualDrawingsRef.current.forEach(d=>d.type==='price'?seriesRef.current?.candles.removePriceLine(d.line):chartRef.current?.removeSeries(d.series));manualDrawingsRef.current=[];drawingPointsRef.current=[]}}>Clear</button><button onClick={()=>chartRef.current?.timeScale().fitContent()}>Fit</button><button onClick={()=>chartRef.current?.timeScale().scrollToRealTime()}>Latest</button><button onClick={()=>{zoomSpacingRef.current=Math.min(30,zoomSpacingRef.current+2);chartRef.current?.timeScale().applyOptions({barSpacing:zoomSpacingRef.current})}}>+</button><button onClick={()=>{zoomSpacingRef.current=Math.max(2,zoomSpacingRef.current-2);chartRef.current?.timeScale().applyOptions({barSpacing:zoomSpacingRef.current})}}>−</button></div></div>
  <div className="tv-chart-plot" style={{position:"relative",height:520}}><div className="tv-chart-canvas" ref={containerRef}/><svg ref={zoneOverlayRef} aria-hidden="true" style={{position:"absolute",inset:0,width:"100%",height:"100%",pointerEvents:"none",zIndex:4,overflow:"hidden"}}/></div>
  {indicators.rsi&&<div className="tv-rsi-pane"><span>RSI 14 · 70 / 30</span><div className="tv-rsi-canvas" ref={rsiContainerRef}/></div>}
  <div className="tv-chart-footer"><span>{drawingMode==='trend'?'Trendline: click two chart points':drawingMode==='fib'?'Fibonacci: click swing high and low':drawingMode==='horizontal'?'Horizontal level: click chart once':'Scroll = zoom · Drag = pan · Crosshair = inspect'}</span><span>{candles?.length||0} candles · MT5 historical data</span></div>
 </div>
}

function LiveChartPage({timeframe,setTimeframe}) {
 const [asset,setAsset]=useState('XAUUSD')
 const assetLabel=asset==='BTCUSD.'?'BTCUSD':asset
 const assetDescription=asset==='XAUUSD'?'Gold / US Dollar':asset==='XAGUSD'?'Silver / US Dollar':asset==='BTCUSD.'?'Bitcoin / US Dollar':'Crude Oil'
 const [indicators,setIndicators]=useState({ema:false,volume:true,rsi:false,bb:false})
 const [smcLayers,setSmcLayers]=useState({structure:true,liquidity:true,fvg:true,ob:true,sr:true})
 const [showSettings,setShowSettings]=useState(false)
 const [candles,setCandles]=useState([])
 const [indicatorRows,setIndicatorRows]=useState([])
 const [indicatorStatus,setIndicatorStatus]=useState('loading')
 const [feedStatus,setFeedStatus]=useState('loading')
 const [feedMessage,setFeedMessage]=useState('Connecting to local MT5 bridge…')
 const [smcAnalysis,setSmcAnalysis]=useState(null)
 const [multiTimeframe,setMultiTimeframe]=useState(null)
 const [lastUpdated,setLastUpdated]=useState(null)
 const [refreshNonce,setRefreshNonce]=useState(0)
 const apiBase=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 useEffect(()=>{
  const controller=new AbortController()
  let requestInFlight=false
  let initialLoad=true
  const loadCandles=async()=>{
   if(requestInFlight||controller.signal.aborted)return
   requestInFlight=true
   try{
    const params=new URLSearchParams({symbol:asset,timeframe,count:initialLoad?'500':'1'})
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
     const indicatorParams=new URLSearchParams({symbol:asset,timeframe,count:'500'})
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
    setFeedStatus('candles_only')
    setFeedMessage('Historical MT5 candle snapshot; a fresh tick is verified separately.')
    setLastUpdated(new Date().toLocaleTimeString('en-US',{timeZone:'Asia/Kolkata'}))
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
  const interval=setInterval(loadCandles,5000)
  return ()=>{controller.abort();clearInterval(interval)}
 },[asset,timeframe,apiBase,refreshNonce])
 useEffect(()=>{
  const controller=new AbortController();let active=true;
  const load=async()=>{
   try{const params=new URLSearchParams({symbol:asset,timeframe,count:'500'});const response=await fetch(apiBase+'/api/v1/market-data/structure?'+params,{signal:controller.signal,headers:{Accept:'application/json'}});const data=await response.json();if(active)setSmcAnalysis(response.ok?data:null)}
   catch(error){if(active&&error.name!=='AbortError')setSmcAnalysis(null)}
  };
  load();const timer=setInterval(load,30000);
  return ()=>{active=false;controller.abort();clearInterval(timer)};
 },[apiBase,asset,timeframe,refreshNonce])
 useEffect(()=>{
  const controller=new AbortController();let active=true;
  const load=async()=>{
   try{const response=await fetch(apiBase+'/api/v1/market-data/multi-timeframe?symbol='+encodeURIComponent(asset),{signal:controller.signal,headers:{Accept:'application/json'}});const data=await response.json();if(active)setMultiTimeframe(response.ok?data:null)}
   catch(error){if(active&&error.name!=='AbortError')setMultiTimeframe(null)}
  };
  load();const timer=setInterval(load,60000);
  return ()=>{active=false;controller.abort();clearInterval(timer)};
 },[apiBase,asset,refreshNonce])
 const values=candles.length?candles:[]
 const latest=values[values.length-1]
 const latestIndicators=indicatorRows[indicatorRows.length-1]
 const price=v=>Number(v).toFixed(2)
 return <div className="workspace-page live-chart-page">
  <PageHeading eyebrow="MARKET CHART TERMINAL" title="Live Chart" description="Read-only market candles streamed from your local MetaTrader 5 terminal" tag="MT5 DATA"/>
  <Metrics items={[[ 'Instrument',assetLabel,assetDescription],['Market Feed',feedStatus==='candles_only'?'CANDLES ONLY':feedStatus.toUpperCase(),feedStatus==='candles_only'?'Historical terminal candles':'Waiting for terminal data'],['Timeframe',timeframe,'Selected interval'],['Candles',values.length,'Historical bars loaded']]}/>
  <Panel title="Advanced Chart Workspace" icon={LineChart} action={<button className="signal-filter-reset" onClick={()=>setShowSettings(v=>!v)}><SlidersHorizontal size={14}/> Chart settings</button>}>
   <div className="chart-page-toolbar"><div className="signal-assets"><span>SYMBOL</span>{[{value:'XAUUSD',label:'XAUUSD'},{value:'XAGUSD',label:'XAGUSD'},{value:'BTCUSD.',label:'BTCUSD'},{value:'USOIL',label:'USOIL'}].map(item=><button key={item.value} className={asset===item.value?'active':''} onClick={()=>setAsset(item.value)}>{item.label}</button>)}</div><div className="timeframes">{MT5_SUPPORTED_TIMEFRAMES.map(t=><button key={t} className={timeframe===t?'selected':''} onClick={()=>setTimeframe(t)}>{t}</button>)}</div><span className="feed-state"><i/> {feedStatus==='candles_only'?'HISTORICAL ONLY':feedStatus==='loading'?'CONNECTING':'MT5 OFFLINE'}</span></div>
   <div className="chart-caption"><strong>{assetLabel} · {timeframe} · {feedStatus==='candles_only'?'MT5 HISTORICAL CANDLES':'NO CANDLE DATA'}</strong><span>{feedMessage}{lastUpdated?' · Last checked '+lastUpdated+' IST':''}</span></div>
   {indicators.rsi&&<div className="chart-indicator-row"><span>RSI (14)</span><b>{Number.isFinite(latestIndicators?.rsi_14)?latestIndicators.rsi_14.toFixed(2):'Warming up / unavailable'}</b><div><i style={{width:(Number.isFinite(latestIndicators?.rsi_14)?latestIndicators.rsi_14:0)+'%'}}/></div><small>{indicatorStatus==='ok'?'Calculated from MT5 candles · Wilder RSI':'Waiting for sufficient MT5 history'}</small></div>}
   {(indicators.ema||indicators.bb)&&<div className="chart-indicator-row"><span>Latest technical values</span><b>{indicatorStatus==='ok'?'MT5 calculated':'Indicators warming up'}</b><small>EMA 9: {Number.isFinite(latestIndicators?.ema_9)?price(latestIndicators.ema_9):'—'} · EMA 21: {Number.isFinite(latestIndicators?.ema_21)?price(latestIndicators.ema_21):'—'}</small><small>ATR 14: {Number.isFinite(latestIndicators?.atr_14)?price(latestIndicators.atr_14):'—'} · BB upper/lower: {Number.isFinite(latestIndicators?.bb_upper)?price(latestIndicators.bb_upper)+' / '+price(latestIndicators.bb_lower):'—'}</small></div>}
   <div className="chart-settings-grid smc-layer-controls"><div className="setting-row"><strong>Structure · BOS / CHoCH</strong><Switch label="Structure overlays" value={smcLayers.structure} onChange={v=>setSmcLayers(s=>({...s,structure:v}))}/></div><div className="setting-row"><strong>Liquidity · BSL / SSL</strong><Switch label="Liquidity overlays" value={smcLayers.liquidity} onChange={v=>setSmcLayers(s=>({...s,liquidity:v}))}/></div><div className="setting-row"><strong>Fair Value Gaps</strong><Switch label="FVG overlays" value={smcLayers.fvg} onChange={v=>setSmcLayers(s=>({...s,fvg:v}))}/></div><div className="setting-row"><strong>Order Block candidates</strong><Switch label="Order block overlays" value={smcLayers.ob} onChange={v=>setSmcLayers(s=>({...s,ob:v}))}/></div><div className="setting-row"><strong>Support / Resistance</strong><Switch label="Support and resistance overlays" value={smcLayers.sr} onChange={v=>setSmcLayers(s=>({...s,sr:v}))}/></div></div>
   {showSettings&&<div className="chart-settings-grid">{Object.entries({ema:'EMA 9 / EMA 21',volume:'Tick Volume',rsi:'RSI (14)',bb:'Bollinger Bands'}).map(([key,label])=><div className="setting-row" key={key}><strong>{label}</strong><Switch label={label} value={indicators[key]} onChange={v=>setIndicators(old=>({...old,[key]:v}))}/></div>)}</div>}
   <TradingViewStyleChart candles={values} indicators={indicators} indicatorRows={indicatorRows} smcLayers={smcLayers} smcAnalysis={smcAnalysis} asset={assetLabel} timeframe={timeframe}/>
  </Panel>
  <SMCStructurePanel analysis={smcAnalysis} multiTimeframe={multiTimeframe} asset={asset} timeframe={timeframe}/>
  <div className="page-two-col"><Panel title="Latest MT5 Candle · May Be Forming" icon={Activity}>{latest?<><div className="connection-row"><span>Time (IST)</span><b>{new Date(latest.time).toLocaleString('en-US',{timeZone:'Asia/Kolkata'})}</b></div><div className="connection-row"><span>Open / Close</span><b>{price(latest.open)} / {price(latest.close)}</b></div><div className="connection-row"><span>High / Low</span><b>{price(latest.high)} / {price(latest.low)}</b></div><div className="connection-row"><span>Tick volume / Spread</span><b>{latest.tick_volume} / {latest.spread}</b></div></>:<p className="muted">{feedMessage}</p>}</Panel><Panel title="Chart Feed & Connection" icon={Zap}><div className="connection-row"><span>Chart data source</span><b className={feedStatus==='live'?'green':'wait'}>{feedStatus==='candles_only'?'MetaTrader 5 historical data':'Unavailable'}</b></div><div className="connection-row"><span>MT5 terminal</span><b className={feedStatus==='live'?'green':'red'}>{feedStatus==='candles_only'?'Terminal data available':'Not connected'}</b></div><div className="connection-row"><span>Auto refresh</span><b>Every 5 seconds (polling target)</b></div><button className="gold-action" onClick={()=>{setLastUpdated(null);setRefreshNonce(value=>value+1)}}><RefreshCw size={14}/> Refresh feed</button></Panel></div>
  <Disclaimer>Read-only MT5 historical candles. BTC uses the broker's exact symbol BTCUSD. (shown as BTCUSD in this selector). No broker orders are sent. The chart checks for updated MT5 candles every 5 seconds; actual price changes still depend on incoming broker ticks. Indicators are calculated on initial load only.</Disclaimer>
 </div>
}

function AnalysisPage() {
 const [tf,setTf]=useState('M15')
 const [profile,setProfile]=useState('balanced')
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const [smcReport,setSmcReport]=useState(null)
 const [smcError,setSmcError]=useState('')
 const apiBase=API_BASE_URL
 useEffect(()=>{
  const controller=new AbortController()
  let active=true
  requestIntelligenceReport(apiBase,tf,profile,controller.signal)
   .then(data=>{if(active){setReport(data);setError('')}})
   .catch(err=>{if(active&&err.name!=='AbortError'){setReport(null);setError(err.message||'Market analysis is unavailable.')}})
   .finally(()=>{if(active)setLoading(false)})
  return ()=>{active=false;controller.abort()}
 },[apiBase,tf,profile])
 useEffect(()=>{
  const controller=new AbortController()
  let active=true
  const load=async()=>{
   try{
    const response=await fetch(apiBase+'/api/v1/setups/entry-confirmation?symbol=XAUUSD',{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok)throw new Error(data.detail||'SMC entry confirmation unavailable.')
    if(active){setSmcReport(data);setSmcError('')}
   }catch(err){if(active&&err.name!=='AbortError')setSmcError(err.message||'SMC entry confirmation unavailable.')}
  }
  load()
  const timer=setInterval(load,30000)
  return ()=>{active=false;controller.abort();clearInterval(timer)}
 },[apiBase])
 const assessment=report?.current_assessment
 return <div className="workspace-page">
  <PageHeading eyebrow="LIVE RULE-BASED MARKET ANALYSIS" title="Market Analysis" description="Current completed-candle assessment and transparent rule checks from the backend." tag="RULE BASED"/>
  <section className="panel page-panel">
   <div className="analysis-toolbar">
    <div className="timeframes">{MT5_SUPPORTED_TIMEFRAMES.map(x=><button key={x} className={tf===x?'selected':''} onClick={()=>{setTf(x);setReport(null);setLoading(true)}}>{x}</button>)}</div>
    <select className="dark-select" value={profile} onChange={e=>{setProfile(e.target.value);setReport(null);setLoading(true)}}><option value="conservative">Conservative</option><option value="balanced">Balanced</option><option value="aggressive">Aggressive</option></select>
    <span className="muted">XAUUSD · {tf}</span>
   </div>
  </section>
  {loading&&<div className="empty-state">Loading completed-candle market assessment from MT5…</div>}
  {error&&<div className="risk-warning">{error}</div>}
  <section className="panel page-panel entry-confirmation-panel">
   <div className="panel-heading"><b><Crosshair size={15} className="gold-text"/> SMC Entry Confirmation · XAUUSD H1</b><span className="entry-status">{smcReport?.paper_setup_eligible?'PAPER SETUP ELIGIBLE':'WAIT · NO SETUP'}</span></div>
   <div className="entry-summary">
    <div><small>COMPLETED-CANDLE SETUP</small><strong className={smcReport?.direction==='BUY'?'green':smcReport?.direction==='SELL'?'red':'wait'}>{smcReport?.direction||'CHECKING'}</strong><span>{smcReport?.reason||smcError||'Checking SMC and risk confirmations…'}</span></div>
    <div className="entry-freshness"><small>H1 DATA FRESHNESS</small><b className={smcReport?.data_freshness?.status==='fresh'?'green':'wait'}>{smcReport?.data_freshness?.status==='fresh'?'FRESH':'STALE / UNVERIFIED'}</b><span>{Number.isFinite(smcReport?.data_freshness?.age_seconds)?Math.round(smcReport.data_freshness.age_seconds/3600)+'h old':'—'}</span></div>
   </div>
   <div className="entry-check-grid">{Object.entries({
    confirmed_bos:'Confirmed BOS',
    directional_liquidity_sweep:'Liquidity sweep',
    order_block_or_fvg_retest:'OB / FVG retest',
    multi_timeframe_alignment:'MTF alignment',
    risk_guard_clear:'Risk guard',
    risk_policy_within_limits:'Risk policy',
    paper_account_ready:'Paper account',
    fresh_h1_candle:'Fresh H1 candle'
   }).map(([key,label])=>{const pass=smcReport?.checks?.[key]===true;return <div key={key}><i className={pass?'passed':'blocked'}/><span>{label}</span><b>{pass?'PASS':'WAIT'}</b></div>})}</div>
   <p className="entry-disclaimer">Analysis only. Checklist scores are not probabilities. No paper trade is opened and broker orders remain disabled.</p>
  </section>
  {assessment&&<>
   <Metrics items={[
    ['Current direction',assessment.direction||'WAIT','Rule-based assessment'],
    ['Rule checklist',assessment.rule_score==null?'—':assessment.rule_score+'%','Not a probability'],
    ['Checks passed',String(assessment.checks_passed??0)+'/'+String(assessment.checks_total??0),'Deterministic checks'],
    ['Historical closed',String(report?.historical_outcomes?.closed_trades??0),'Recorded outcomes only']
   ]}/>
   <Panel title="Technical and strategy validation" icon={Activity}>
    <DataTable headers={['Rule check','Status','Evidence']} rows={(assessment.checks||[]).map(item=>[item.name,<span className={'table-pill '+(item.status==='pass'||item.status==='observed'?'buy':'wait')}>{item.status}</span>,item.detail])}/>
    <p className="muted-paragraph">{assessment.reason||'No explanation returned.'}</p>
   </Panel>
   <Panel title="Historical outcomes" icon={BarChart3}>
    <Metrics items={[
     ['BUY win rate',report?.historical_outcomes?.BUY?.win_rate_percent==null?'—':report.historical_outcomes.BUY.win_rate_percent+'%',String(report?.historical_outcomes?.BUY?.closed_trades??0)+' closed BUY signals'],
     ['SELL win rate',report?.historical_outcomes?.SELL?.win_rate_percent==null?'—':report.historical_outcomes.SELL.win_rate_percent+'%',String(report?.historical_outcomes?.SELL?.closed_trades??0)+' closed SELL signals'],
     ['Pending',String(report?.historical_outcomes?.pending??0),'Awaiting outcome'],
     ['Historical losses',String(report?.false_signal_diagnostics?.historical_losses??0),'Retrospective only']
    ]}/>
   </Panel>
  </>}
  <Disclaimer>This page displays backend rule checks, not predictive AI. Missing market data or history is shown as unavailable. No broker orders are placed.</Disclaimer>
 </div>
}

function BotsPage() {
 const [category,setCategory]=useState('All')
 const [timeframe,setTimeframe]=useState('M15')
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const [refreshKey,setRefreshKey]=useState(0)
 useEffect(()=>{
  const controller=new AbortController()
  let active=true
  const load=async()=>{
   try{
    const query=new URLSearchParams({symbol:'XAUUSD',timeframe})
    const response=await fetch(API_BASE_URL+'/api/v1/agents/analysis?'+query.toString(),{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok)throw new Error(data.detail||'Specialist analysis request failed.')
    if(active){setReport(data);setError('')}
   }catch(err){if(active&&err.name!=='AbortError'){setReport(null);setError(err.message||'MT5 specialist analysis is unavailable.')}}
   finally{if(active)setLoading(false)}
  }
  load()
  return ()=>{active=false;controller.abort()}
 },[timeframe,refreshKey])
 const agentRows=report?.agents||[]
 const categories=['All',...new Set(agentRows.map(agent=>agent.category))]
 const visible=agentRows.filter(agent=>category==='All'||agent.category===category)
 const evaluated=report?.summary?.evaluated??0
 const pipelineStatus=loading?'CHECKING':report?.status==='ok'?'PIPELINE COMPLETE':'MT5 UNAVAILABLE'
 return <div className="workspace-page">
  <PageHeading eyebrow="SPECIALIST ANALYSIS ORCHESTRATOR" title="AI Bots Control" description="Twelve specialist analysis modules run against the same completed MT5 candles. Results are calculated on request, not fabricated health scores." tag={pipelineStatus}/>
  <div className="backtest-validation-controls">
   <label className="field-label">Analysis timeframe<select className="dark-select" value={timeframe} onChange={e=>{setTimeframe(e.target.value);setReport(null);setLoading(true)}}>{MT5_SUPPORTED_TIMEFRAMES.map(tf=><option key={tf}>{tf}</option>)}</select></label>
   <button className="gold-action" onClick={()=>{setLoading(true);setRefreshKey(value=>value+1)}} disabled={loading}><RefreshCw size={14} className={loading?'spin':''}/> Refresh analysis</button>
  </div>
  <Metrics items={[
   ['Specialist Modules',String(report?.summary?.total??12),'Deterministic analysis roles'],
   ['Evaluated',String(evaluated),'Current request'],
   ['Signal Direction',report?.direction||'—','Rule-based, not a recommendation'],
   ['Master Controller',report?.master_controller?.status?.toUpperCase()||'—','Single-request pipeline']
  ]}/>
  {loading&&<div className="empty-state">Reading MT5 candles and running specialist analysis…</div>}
  {error&&<div className="risk-warning">{error}</div>}
  {report?.message&&<div className="risk-warning">{report.message}</div>}
  {agentRows.length>0&&<section className="panel page-panel">
   <div className="panel-heading"><b><Bot size={15} className="gold-text"/> Specialist Analysis Results</b><span className="muted">{report.symbol} · {report.timeframe} · {report.candle_time||'No completed candle'}</span></div>
   <div className="bot-category-tabs">{categories.map(item=><button key={item} className={category===item?'active':''} onClick={()=>setCategory(item)}>{item}</button>)}</div>
   <div className="agent-grid">{visible.map(agent=><article className="agent-card rich-agent" key={agent.name}>
    <div className="agent-card-top"><span className="agent-index">{String(agentRows.indexOf(agent)+1).padStart(2,'0')}</span><span className={agent.status==='ok'||agent.status==='planned'||agent.status==='advisory'?'green':agent.status==='unknown'?'wait':'red'}>{agent.status.toUpperCase()}</span></div>
    <strong>{agent.name}</strong><p>{agent.summary}</p>
    <div className="agent-card-bottom"><span className="muted">{agent.category}</span><span className="muted">{JSON.stringify(agent.evidence||{})}</span></div>
   </article>)}</div>
  </section>}
  {report?.master_controller&&<Panel title="Master Controller" icon={Bot}>
   <div className="data-row"><span>Pipeline type</span><b>{report.master_controller.type}</b></div>
   <div className="data-row"><span>Autonomous workers</span><b>No</b></div>
   <div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div>
  </Panel>}
  <Disclaimer>These are deterministic specialist analysis modules in one backend request, not independent autonomous AI workers. Missing market/news data remains unavailable or unknown. The pipeline does not place or manage orders.</Disclaimer>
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
 const [lossAnalysis,setLossAnalysis]=useState(null)
 const [lossAnalysisError,setLossAnalysisError]=useState('')
 const [lossAnalysisLoading,setLossAnalysisLoading]=useState(true)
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
 useEffect(()=>{
  const controller=new AbortController()
  const loadLossAnalysis=async()=>{
   try{
    setLossAnalysisLoading(true)
    const params=new URLSearchParams()
    if(asset!=='All')params.set('symbol',asset)
    if(timeframe!=='All')params.set('timeframe',timeframe)
    const suffix=params.toString()?('?'+params.toString()):''
    const response=await fetch(apiBase+'/api/v1/signals/loss-analysis'+suffix,{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok)throw new Error(data.detail||'Loss analysis request failed.')
    setLossAnalysis(data);setLossAnalysisError('')
   }catch(err){if(err.name!=='AbortError')setLossAnalysisError(err.message||'Could not load loss analysis.')}
   finally{if(!controller.signal.aborted)setLossAnalysisLoading(false)}
  }
  loadLossAnalysis()
  const timer=setInterval(loadLossAnalysis,30000)
  return ()=>{controller.abort();clearInterval(timer)}
 },[apiBase,asset,timeframe])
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
 const fmt=value=>value===null||value===undefined||!Number.isFinite(Number(value))?'—':Number(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
 const hasValidPnl=s=>s.pnl_points!==null&&s.pnl_points!==undefined&&s.pnl_points!==''&&Number.isFinite(Number(s.pnl_points))
 const isValidClosed=s=>(s.outcome==='win'||s.outcome==='loss')&&hasValidPnl(s)
 const rows=filtered.map(s=>[s.id,s.candle_time?new Date(s.candle_time).toLocaleString():'—',s.symbol||'—',s.timeframe||'—',s.direction||'WAIT',fmt(s.entry),fmt(s.stop_loss),fmt(s.take_profit_1),(s.outcome||'no_trade').toUpperCase(),hasValidPnl(s)?(Number(s.pnl_points)>0?'+':'')+fmt(s.pnl_points)+' pts':'—',s.confidence==null?'—':String(s.confidence)+'%'])
 const wins=filtered.filter(s=>isValidClosed(s)&&s.outcome==='win').length
 const losses=filtered.filter(s=>isValidClosed(s)&&s.outcome==='loss').length
 const incompleteOutcomes=filtered.filter(s=>(s.outcome==='win'||s.outcome==='loss')&&!hasValidPnl(s)).length
 const ratedItems=filtered.filter(s=>Number.isInteger(s.setup_quality)&&s.setup_quality>=1&&s.setup_quality<=5)
 const averageSetupQuality=ratedItems.length? ratedItems.reduce((sum,s)=>sum+s.setup_quality,0)/ratedItems.length:null
 const exportRows=[['ID','Candle time','Symbol','Timeframe','Direction','Entry','Stop loss','TP1','Outcome','P/L points','Checklist score','Setup quality','Journal notes','Entry review','Exit review'],...filtered.map(s=>[s.id,s.candle_time,s.symbol,s.timeframe,s.direction,s.entry??'',s.stop_loss??'',s.take_profit_1??'',s.outcome,s.pnl_points??'',s.confidence??'',s.setup_quality??'',s.journal_notes||'',s.entry_review||'',s.exit_review||''])]
 const journalExportRows=[['Signal ID','Candle time','Symbol','Timeframe','Direction','Outcome','Setup quality','Journal notes','Entry review','Exit review'],...filtered.filter(s=>s.journal_notes||s.entry_review||s.exit_review||s.setup_quality!=null).map(s=>[s.id,s.candle_time,s.symbol,s.timeframe,s.direction,s.outcome,s.setup_quality??'',s.journal_notes||'',s.entry_review||'',s.exit_review||''])]
 const qualityRows=[1,2,3,4,5].map(rating=>{
  const group=ratedItems.filter(s=>s.setup_quality===rating)
  const done=group.filter(isValidClosed)
  const won=done.filter(s=>s.outcome==='win').length
  const netPoints=done.reduce((sum,s)=>sum+Number(s.pnl_points),0)
  const rs=done.map(s=>{const risk=Math.abs(Number(s.entry)-Number(s.stop_loss));const pnl=Number(s.pnl_points);return Number.isFinite(risk)&&risk>0&&Number.isFinite(pnl)?pnl/risk:null}).filter(value=>value!==null&&Number.isFinite(value))
  return [rating+'/5',String(group.length),String(done.length),done.length?(won/done.length*100).toFixed(1)+'%':'—',done.length?fmt(netPoints):'—',rs.length?(rs.reduce((sum,value)=>sum+value,0)).toFixed(2)+'R':'—']
 })
 const bestQuality=[...qualityRows].filter(row=>Number(row[2])>0).sort((a,b)=>Number(b[3].replace('%','')||0)-Number(a[3].replace('%','')||0))
 const qualityBest=bestQuality.length?bestQuality[0][0]:'—'
 return <div className="workspace-page">
  <PageHeading eyebrow="SIGNAL AUDIT TRAIL" title="Signal History" description="Persisted rule-based assessments and TP1/SL outcomes from the backend" tag="SQLITE HISTORY"/>
  <Metrics items={[[ 'Filtered Assessments',String(filtered.length),'Matching saved records'],['TP1 Wins',String(wins),'Valid closed outcomes'],['SL Losses',String(losses),'Valid closed outcomes'],['Incomplete Outcomes',String(incompleteOutcomes),'Resolved status without valid P/L'],['Pending Setups',String(filtered.filter(s=>s.outcome==='pending').length),'Awaiting TP1 or SL'],['Rated Setups',String(ratedItems.length),'Journal quality ratings'],['Average Setup Quality',averageSetupQuality===null?'—':averageSetupQuality.toFixed(2)+'/5','Rated signals only']]}/>
  <Panel title="SMC Loss Analysis" icon={BarChart3}>
   <p className="muted-paragraph">Descriptive audit of persisted losing outcomes. Groups show where losses occurred; they do not prove why a trade lost. {asset==='All'?'All assets':asset} · {timeframe==='All'?'All timeframes':timeframe}</p>
   {lossAnalysisLoading?<div className="empty-state">Loading loss analysis…</div>:lossAnalysisError?<div className="risk-warning">{lossAnalysisError}</div>:<>
    <div className="data-row"><span>Losing outcomes analyzed</span><b>{lossAnalysis?.losses_analyzed??0}</b></div>
    {lossAnalysis?.sample_warning&&<div className="risk-warning">{lossAnalysis.sample_warning}</div>}
    <div className="page-two-col">
     <div><h4>Losses by direction</h4><DataTable headers={['Side','Trades','Net P/L']} rows={Object.entries(lossAnalysis?.by_direction||{}).map(([key,value])=>[key,String(value.trades),Number(value.net_points).toFixed(2)+' pts'])}/></div>
     <div><h4>Losses by timeframe</h4><DataTable headers={['TF','Trades','Net P/L']} rows={Object.entries(lossAnalysis?.by_timeframe||{}).map(([key,value])=>[key,String(value.trades),Number(value.net_points).toFixed(2)+' pts'])}/></div>
    </div>
    <h4>Repeated recorded reasons</h4>
    {(lossAnalysis?.repeated_reasons||[]).length?<DataTable headers={['Reason text','Count','Net P/L']} rows={lossAnalysis.repeated_reasons.map(item=>[item.reason,String(item.count),Number(item.net_points).toFixed(2)+' pts'])}/>:<div className="empty-state">No repeated reason text found in the selected losing records.</div>}
    <div className="data-row"><span>Indicator fields available in saved records</span><b>{(lossAnalysis?.evidence_coverage?.indicator_keys_available||[]).join(', ')||'None recorded'}</b></div>
    <p className="muted-paragraph">{lossAnalysis?.evidence_coverage?.note||''} {lossAnalysis?.interpretation||''}</p>
    <h4>Most recent losing outcomes</h4>
    {(lossAnalysis?.recent_losses||[]).length?<DataTable headers={['ID','Asset','TF','Side','P/L','R','Reason']} rows={lossAnalysis.recent_losses.slice(0,10).map(item=>[String(item.signal_id),item.symbol,item.timeframe,item.direction,Number(item.pnl_points).toFixed(2)+' pts',item.r_multiple==null?'—':Number(item.r_multiple).toFixed(2)+'R',item.reason||'—'])}/>:<div className="empty-state">No losing outcomes in this selection.</div>}
   </>}
  </Panel>
  <Panel title="Setup Quality Analysis" icon={BarChart3}>
   <p className="muted-paragraph">Compares manually rated setups with their recorded TP1/SL outcomes. Descriptive only; small samples can be misleading.</p>
   <div className="data-row"><span>Highest win-rate rating (closed outcomes)</span><b>{qualityBest}</b></div>
   <DataTable headers={['Rating','Rated','Closed','Win Rate','Net P/L','Net R']} rows={qualityRows}/>
   {ratedItems.length===0&&<div className="empty-state">Rate setups in the journal editor to build this analysis.</div>}
  </Panel>
  <section className="panel page-panel">
   <div className="history-filters">
    <label><span>PERIOD</span><select className="dark-select" value={period} onChange={e=>setPeriod(e.target.value)}>{['24H','7D','30D','90D','ALL'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label><span>TIMEFRAME</span><select className="dark-select" value={timeframe} onChange={e=>{setTimeframe(e.target.value);setLoading(true)}}>{['All','M1','M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select></label>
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
 const resolved=filtered.filter(s=>s.outcome==='win'||s.outcome==='loss')
 const hasValidPnl=s=>s.pnl_points!==null&&s.pnl_points!==undefined&&s.pnl_points!==''&&Number.isFinite(Number(s.pnl_points))
 const closed=resolved.filter(hasValidPnl)
 const incompleteOutcomes=resolved.length-closed.length
 const wins=closed.filter(s=>s.outcome==='win')
 const losses=closed.filter(s=>s.outcome==='loss')
 const net=closed.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
 const grossProfit=wins.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
 const grossLoss=Math.abs(losses.reduce((sum,s)=>sum+Number(s.pnl_points||0),0))
 const winRate=closed.length?(wins.length/closed.length)*100:0
 const profitFactor=closed.length?(grossLoss?grossProfit/grossLoss:(grossProfit?null:0)):null
 const chronological=[...closed].sort((a,b)=>Date.parse(a.candle_time)-Date.parse(b.candle_time))
 const equity=chronological.reduce((values,s)=>[...values,(values.length?values[values.length-1]:0)+Number(s.pnl_points||0)],[])
 const maxDrawdown=closed.length?equity.reduce((state,value)=>{const peak=Math.max(state.peak,value);return {peak,drawdown:Math.max(state.drawdown,peak-value)}},{peak:0,drawdown:0}).drawdown:null
 const rTrades=chronological.map(s=>{
  const risk=Math.abs(Number(s.entry)-Number(s.stop_loss))
  return {direction:s.direction,risk,r:Number(s.pnl_points)/risk}
 }).filter(t=>Number.isFinite(t.r)&&Number.isFinite(t.risk)&&t.risk>0)
 const rValues=rTrades.map(t=>t.r)
 const avgR=rValues.length?rValues.reduce((sum,value)=>sum+value,0)/rValues.length:null
 const grossProfitR=rValues.filter(value=>value>0).reduce((sum,value)=>sum+value,0)
 const grossLossR=Math.abs(rValues.filter(value=>value<0).reduce((sum,value)=>sum+value,0))
 const profitFactorR=rTrades.length?(grossLossR?grossProfitR/grossLossR:(grossProfitR?null:0)):null
 const maxDrawdownR=rValues.length?rValues.reduce((state,value)=>{
  const cumulative=state.cumulative+value
  const peak=Math.max(state.peak,cumulative)
  return {cumulative,peak,drawdown:Math.max(state.drawdown,peak-cumulative)}
 },{cumulative:0,peak:0,drawdown:0}).drawdown:null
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
  if((s.outcome==='win'||s.outcome==='loss')&&hasValidPnl(s)){
   row.closed+=1
   if(s.outcome==='win')row.wins+=1
   row.net+=Number(s.pnl_points||0)
   const risk=Math.abs(Number(s.entry)-Number(s.stop_loss))
   const r=Number(s.pnl_points)/risk
   if(Number.isFinite(r)&&risk>0){row.netR+=r;row.rCount+=1}
  }
 })
 const fmt=value=>(value<0?'-':'')+Math.abs(value).toFixed(2)+' pts'
 const monthlyRows=[...monthlyMap.entries()].sort((a,b)=>b[0].localeCompare(a[0])).map(([month,row])=>[month,String(row.assessments),String(row.closed),row.closed?(row.wins/row.closed*100).toFixed(1)+'%':'—',row.closed?fmt(row.net):'—',row.rCount?row.netR.toFixed(2)+'R':'—'])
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
  const done=rows.filter(s=>(s.outcome==='win'||s.outcome==='loss')&&hasValidPnl(s))
  const won=done.filter(s=>s.outcome==='win').length
  const pnl=done.reduce((sum,s)=>sum+Number(s.pnl_points||0),0)
  return [symbol,String(rows.length),done.length?((won/done.length)*100).toFixed(1)+'%':'—',done.length?fmt(pnl):'—']
 })
 return <div className="workspace-page">
  <PageHeading eyebrow="TRADING PERFORMANCE LAB" title="Performance" description="Measured TP1/SL outcomes from persisted backend signal assessments" tag="SQLITE HISTORY"/>
  <div className="performance-toolbar"><div className="segmented-pills">{['24H','7D','30D','90D','ALL'].map(x=><button key={x} className={period===x?'active':''} onClick={()=>setPeriod(x)}>{x}</button>)}</div><select className="dark-select" value={asset} onChange={e=>setAsset(e.target.value)}><option>All Assets</option><option>XAUUSD</option><option>XAGUSD</option><option>USOIL</option></select><select className="dark-select" value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{['All','M1','M5','M15','H1','H4'].map(x=><option key={x}>{x}</option>)}</select><span className="muted">{loading?'Loading backend records…':error?'Backend unavailable':filtered.length+' assessments · '+period+' · '+timeframe}</span></div>
  {error&&<div className="risk-warning">{error} Check that the FastAPI backend is running.</div>}
  <Metrics items={[[ 'Win Rate',closed.length?winRate.toFixed(1)+'%':'—',wins.length+' wins / '+losses.length+' losses',winRate>=50&&closed.length?'green':''],['Profit Factor',profitFactor===null?'—':profitFactor.toFixed(2),'Gross profit ÷ gross loss · points'],['Net P/L',closed.length?fmt(net):'—','Closed outcomes · price points',closed.length?(net>=0?'green':'red'):''],['Max Drawdown',maxDrawdown===null?'—':fmt(maxDrawdown),'Maximum peak-to-trough decline · price points'],['Avg R Multiple',avgR===null?'—':avgR.toFixed(2)+'R',rTrades.length+' valid closed trades'],['Profit Factor (R)',profitFactorR===null?'—':grossLossR?profitFactorR.toFixed(2):grossProfitR?'∞':'—','Calculated in R multiples'],['Max Drawdown (R)',maxDrawdownR===null?'—':maxDrawdownR.toFixed(2)+'R','Chronological peak-to-trough R decline'],['Total Assessments',String(filtered.length),closed.length+' valid closed · '+incompleteOutcomes+' incomplete · '+filtered.filter(s=>s.outcome==='pending').length+' pending']]}/>
  <div className="page-two-col"><Panel title="Cumulative Outcome Curve · Price Points" icon={TrendingUp}><div className="performance-chart">{closed.length?<svg viewBox="0 0 620 190" preserveAspectRatio="none"><defs><linearGradient id="equityFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#20d18d" stopOpacity=".22"/><stop offset="1" stopColor="#20d18d" stopOpacity="0"/></linearGradient></defs><path d={path+' L600 190 L0 190 Z'} fill="url(#equityFill)"/><path d={path} fill="none" stroke="#2cdb98" strokeWidth="3" vectorEffect="non-scaling-stroke"/></svg>:<div className="empty-state"><Activity size={22}/><strong>{loading?'Loading outcomes':'No closed outcomes yet'}</strong><p>Curve appears after later completed MT5 candles hit TP1 or SL.</p></div>}</div><div className="chart-legend"><span>● Cumulative measured price points</span><span>● Not broker account equity</span></div></Panel><Panel title="Win / Loss Distribution" icon={BarChart3}>{closed.length?<><div className="winloss-bar"><i style={{width:winRate+'%'}}/><i style={{width:(100-winRate)+'%'}}/></div><div className="data-row"><span>Winning outcomes</span><b className="green">{wins.length} · {winRate.toFixed(1)}%</b></div><div className="data-row"><span>Losing outcomes</span><b className="red">{losses.length} · {(100-winRate).toFixed(1)}%</b></div></>:<div className="empty-state"><strong>No closed outcomes yet</strong><p>Distribution will appear after TP1 or SL is reached.</p></div>}<div className="data-row"><span>Pending setups</span><b>{filtered.filter(s=>s.outcome==='pending').length}</b></div><div className="data-row"><span>No-trade assessments</span><b>{filtered.filter(s=>s.outcome==='no_trade').length}</b></div></Panel></div>
  <div className="page-two-col"><Panel title="Performance by Asset" icon={Activity}><DataTable headers={['Asset','Assessments','Win Rate','Net P/L']} rows={assetRows}/></Panel><Panel title="Risk & Consistency" icon={ShieldCheck}><div className="data-row"><span>Average winning outcome</span><b className="green">{wins.length?fmt(grossProfit/wins.length):'—'}</b></div><div className="data-row"><span>Average losing outcome</span><b className="red">{losses.length?fmt(-grossLoss/losses.length):'—'}</b></div><div className="data-row"><span>Largest win</span><b>{wins.length?fmt(Math.max(...wins.map(s=>Number(s.pnl_points||0)))):'—'}</b></div><div className="data-row"><span>Largest loss</span><b>{losses.length?fmt(Math.min(...losses.map(s=>Number(s.pnl_points||0)))):'—'}</b></div><div className="data-row"><span>Net R</span><b>{rValues.length?(rValues.reduce((sum,value)=>sum+value,0)).toFixed(2)+'R':'—'}</b></div><div className="data-row"><span>BUY win rate (R)</span><b>{rWinRate(buyR)===null?'—':rWinRate(buyR).toFixed(1)+'%'}</b></div><div className="data-row"><span>SELL win rate (R)</span><b>{rWinRate(sellR)===null?'—':rWinRate(sellR).toFixed(1)+'%'}</b></div><div className="data-row"><span>Consecutive wins</span><b>N/A · sequence not tracked</b></div></Panel></div>
  <div className="page-two-col"><Panel title="BUY vs SELL Performance" icon={BarChart3}><div className="panel-heading"><span className="muted">Filtered closed signal outcomes</span><ExportButton rows={[['Side','Closed','Win Rate','Average R','Net P/L'],...sideRows]} filename="gold-ai-buy-sell-performance.csv"/></div><DataTable headers={['Side','Closed','Win Rate','Average R','Net P/L']} rows={sideRows}/></Panel><Panel title="Monthly Performance Report · UTC" icon={CalendarDays}><div className="panel-heading"><span className="muted">Grouped by UTC candle month</span><ExportButton rows={[['Month','Assessments','Closed','Win Rate','Net P/L points','Net R'],...monthlyRows]} filename="gold-ai-monthly-performance.csv"/></div><DataTable headers={['Month','Assessments','Closed','Win Rate','Net P/L','Net R']} rows={monthlyRows}/>{monthlyRows.length===0&&<div className="empty-state">No monthly records for the selected filters.</div>}</Panel></div>
  <Disclaimer>{error?'Performance data could not be loaded from the backend.':'Metrics use persisted TP1/SL outcomes from the local SQLite database. P/L is price points, not USD/USDT or broker account equity. No sample trades are included.'}</Disclaimer>
 </div>
}
function NewsPage() {
 const [tab,setTab]=useState('Economic Calendar')
 const [impact,setImpact]=useState('All Impact')
 const [currency,setCurrency]=useState('All')
 const [query,setQuery]=useState('')
 const [events,setEvents]=useState([])
 const [calendarProvider,setCalendarProvider]=useState('')
 const [calendarStatus,setCalendarStatus]=useState('loading')
 const [calendarMessage,setCalendarMessage]=useState('Checking configured local calendar…')
 const apiBase=API_BASE_URL
 useEffect(()=>{
  const controller=new AbortController()
  let active=true
  const load=async()=>{
   try{
    const response=await fetch(apiBase+'/api/v1/news/calendar?days=7',{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok)throw new Error(data.detail||'Calendar request failed.')
    if(active){
     setEvents(Array.isArray(data.events)?data.events:[])
     setCalendarProvider(data.provider||data.source||'')
     setCalendarStatus(data.status||'unavailable')
     setCalendarMessage(data.message||'Calendar status unavailable.')
    }
   }catch(error){
    if(active&&error.name!=='AbortError'){
     setEvents([]);setCalendarStatus('error');setCalendarMessage(error.message||'Calendar feed unavailable.')
    }
   }
  }
  load()
  const timer=setInterval(load,300000)
  return ()=>{active=false;controller.abort();clearInterval(timer)}
 },[apiBase])
 const filtered=events.filter(event=>(impact==='All Impact'||event.impact===impact.toLowerCase())&&(currency==='All'||event.currency===currency)&&(!query||event.title.toLowerCase().includes(query.toLowerCase())))
 const highCount=events.filter(event=>event.impact==='high').length
 const mediumCount=events.filter(event=>event.impact==='medium').length
 const providerTag=calendarStatus==='ok'?'LOADED · COVERAGE UNVERIFIED':calendarStatus==='stale'?'STALE FEED':calendarStatus==='loading'?'CHECKING':calendarStatus==='not_configured'?'NOT CONFIGURED':'PROVIDER UNAVAILABLE'
 const calendarStatusLabel=calendarStatus==='ok'?'LOADED · UNVERIFIED':calendarStatus.toUpperCase()
 return <div className="workspace-page">
  <PageHeading eyebrow="MACRO & EVENT INTELLIGENCE" title="News & Calendar" description="Economic events from the explicitly selected calendar provider. Missing or incomplete data never clears event risk." tag={providerTag}/>
  <Metrics items={[[ 'Events Returned',String(events.length),calendarProvider||'Selected provider · coverage unverified'],['High Impact',String(highCount),'Among returned events only'],['Medium Impact',String(mediumCount),'Among returned events only'],['Calendar Status',calendarStatusLabel,calendarMessage]]}/>
  <div className="news-page-tabs">{['Economic Calendar','Market News','Event Risk Settings'].map(x=><button key={x} className={tab===x?'active':''} onClick={()=>setTab(x)}>{x}</button>)}</div>
  {tab==='Economic Calendar'&&<Panel title="Economic Event Schedule · Next 7 Days" icon={CalendarDays}>
   <p className="muted-paragraph">{calendarMessage} Event times are displayed in your browser's local timezone.</p>
   <div className="history-filters">
    <label><span>IMPACT</span><select className="dark-select" value={impact} onChange={e=>setImpact(e.target.value)}>{['All Impact','high','medium','low'].map(x=><option key={x} value={x}>{x==='All Impact'?x:x[0].toUpperCase()+x.slice(1)}</option>)}</select></label>
    <label><span>CURRENCY</span><select className="dark-select" value={currency} onChange={e=>setCurrency(e.target.value)}>{['All','USD','EUR','GBP','JPY'].map(x=><option key={x}>{x}</option>)}</select></label>
    <label className="history-search"><span>SEARCH EVENTS</span><div><Search size={14}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Event name..."/></div></label>
   </div>
   {calendarStatus==='not_configured'&&<div className="empty-state"><CalendarDays size={28}/><strong>No calendar provider configured</strong><p>{calendarProvider==='FMP'?'Set FMP_API_KEY and ECONOMIC_CALENDAR_PROVIDER=fmp. Confirm that your FMP subscription includes the Economic Data Releases Calendar endpoint.':'Configure ECONOMIC_CALENDAR_JSON with a trusted, regularly refreshed event file, or select an available provider. Missing events must not be interpreted as event-free.'}</p></div>}
   {!['ok','stale','loading','not_configured'].includes(calendarStatus)&&<div className="risk-warning">{calendarMessage}</div>}
   {calendarStatus==='ok'&&calendarProvider==='FMP'&&events.length===0&&<div className="risk-warning">FMP returned no events for this period. An empty response does not verify event-free conditions; news risk remains unknown until feed coverage is confirmed.</div>}
   {calendarStatus==='stale'&&<div className="risk-warning">Calendar data is stale. Verify the selected provider and refresh the feed before relying on event-risk information.</div>}
   {(calendarStatus==='ok'||calendarStatus==='stale')&&<><DataTable headers={['Time (local)','Currency','Event','Impact','Actual','Forecast','Previous']} rows={filtered.map(event=>[new Date(event.time).toLocaleString(),event.currency,event.title,<span className={'impact-tag '+event.impact}>{event.impact}</span>,event.actual??'—',event.forecast??'—',event.previous??'—'])}/>{filtered.length===0&&<div className="empty-state">No configured events match these filters in the selected horizon.</div>}</>}
  </Panel>}
  {tab==='Market News'&&<Panel title="Market News Feed" icon={Newspaper}><div className="empty-state"><Newspaper size={28}/><strong>News provider not connected</strong><p>No headlines or sentiment scores are generated from sample data.</p></div></Panel>}
  {tab==='Event Risk Settings'&&<Panel title="Pre-event Risk Controls" icon={ShieldAlert}><SettingLine title="Flag high-impact USD events" detail="Preference only; no verified calendar feed is connected" initial={false}/><SettingLine title="Pause new signals before major releases" detail="Not enforced by the signal engine" initial={false}/><SettingLine title="Show post-event volatility warning" detail="Requires verified event times and live ATR monitoring" initial={false}/><SettingLine title="Require manual confirmation after news" detail="Preference only; no execution path exists" initial={false}/></Panel>}
  <Disclaimer>Calendar completeness and freshness depend on the selected provider. Missing, stale, empty-unverified, or restricted feeds mean event risk is unknown, not zero. This is context only; broker execution remains disabled.</Disclaimer>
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
 const [riskGuard,setRiskGuard]=useState(null)
 const [guardLoading,setGuardLoading]=useState(false)
 const [guardError,setGuardError]=useState('')
 const [killSwitchUpdating,setKillSwitchUpdating]=useState(false)
 const [openPositions,setOpenPositions]=useState(null)
 const [positionsLoading,setPositionsLoading]=useState(false)
 const [positionsError,setPositionsError]=useState('')
 const [entryPrice,setEntryPrice]=useState('')
 const [stopPrice,setStopPrice]=useState('')
 const [tradeDirection,setTradeDirection]=useState('BUY')
 const [brokerSizing,setBrokerSizing]=useState(null)
 const [brokerSizingLoading,setBrokerSizingLoading]=useState(false)
 const [brokerSizingError,setBrokerSizingError]=useState('')
 const calculateBrokerSizing=async()=>{
  setBrokerSizingLoading(true);setBrokerSizingError('');setBrokerSizing(null)
  try{
   const base=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
   const query=new URLSearchParams({symbol:'XAUUSD',direction:tradeDirection,entry:entryPrice,stop_loss:stopPrice,risk_percent:String(inputs.risk)})
   const response=await fetch(base+'/api/v1/risk/position-size?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.message||'Broker-native sizing is unavailable.')
   setBrokerSizing(data)
  }catch(error){setBrokerSizingError(error.message||'Could not calculate broker-native position size.')}
  finally{setBrokerSizingLoading(false)}
 }
 const apiBase=(import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000').replace(/\/$/,'')
 const loadRiskGuard=async()=>{
  setGuardLoading(true);setGuardError('')
  try{
   const response=await fetch(apiBase+'/api/v1/risk/guard',{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.reason||'Risk guard state is unavailable.')
   setRiskGuard(data)
  }catch(error){setGuardError(error.message||'Could not load emergency-stop state.');setRiskGuard(null)}
  finally{setGuardLoading(false)}
 }
 const loadOpenPositions=async()=>{
  setPositionsLoading(true);setPositionsError('')
  try{
   const response=await fetch(apiBase+'/api/v1/risk/open-positions',{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.message||'Open-position snapshot is unavailable.')
   setOpenPositions(data)
  }catch(error){setPositionsError(error.message||'Could not load open positions.');setOpenPositions(null)}
  finally{setPositionsLoading(false)}
 }
 const updateKillSwitch=async(enabled)=>{
  setKillSwitchUpdating(true);setGuardError('')
  try{
   const response=await fetch(apiBase+'/api/v1/risk/guard/kill-switch',{
    method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},
    body:JSON.stringify({enabled}),
   })
   const data=await response.json()
   if(!response.ok||data.status!=='ok')throw new Error(data.detail||data.reason||'Emergency-stop update failed.')
   setRiskGuard(data)
  }catch(error){setGuardError(error.message||'Could not update emergency stop.');await loadRiskGuard()}
  finally{setKillSwitchUpdating(false)}
 }
 useEffect(()=>{
  let active=true
  const loadInitial=async()=>{
   const requests=[
    fetch(apiBase+'/api/v1/risk/guard',{headers:{Accept:'application/json'}}).then(async r=>{const d=await r.json();if(!r.ok||d.status!=='ok')throw new Error(d.detail||d.reason||'Risk guard unavailable');if(active)setRiskGuard(d)}).catch(e=>{if(active){setRiskGuard(null);setGuardError(e.message)}}),
    fetch(apiBase+'/api/v1/risk/open-positions',{headers:{Accept:'application/json'}}).then(async r=>{const d=await r.json();if(!r.ok||d.status!=='ok')throw new Error(d.detail||d.message||'Open positions unavailable');if(active)setOpenPositions(d)}).catch(e=>{if(active){setOpenPositions(null);setPositionsError(e.message)}}),
    fetch(apiBase+'/api/v1/account/snapshot',{headers:{Accept:'application/json'}}).then(async r=>{const d=await r.json();if(!r.ok||d.status!=='ok')throw new Error(d.detail||d.message||'MT5 account unavailable');if(active)setAccountSnapshot(d)}).catch(e=>{if(active){setAccountSnapshot(null);setAccountError(e.message)}}),
   ]
   await Promise.all(requests)
  }
  void loadInitial()
  return ()=>{active=false}
 },[apiBase])
 const loadAccountSnapshot=async()=>{
  setAccountLoading(true);setAccountError('')
  try{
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
  <PageHeading eyebrow="CAPITAL PRESERVATION CENTER" title="Risk Management" description="Calculate planned risk, configure guardrails and keep execution controls transparent" tag="READ-ONLY RISK"/>
  <Metrics items={[[ 'Account Balance',validBalance?fmt(balance):'Invalid input','Example input · not linked to account'],['Risk Per Trade',validRisk?riskPct.toFixed(2)+'%':'Invalid input','Must be above 0 and at most 100%'],['Risk Budget',validBalance&&validRisk?fmt(riskCash):'—','Maximum planned loss'],['Indicative Position',validBalance&&validRisk&&validStop&&validPointValue?lots.toFixed(3)+' lots':'—','Requires verified contract specs']]}/>
  <Panel title="Live Risk Guard · Emergency Stop" icon={ShieldCheck} action={<button className="signal-export" onClick={loadRiskGuard} disabled={guardLoading}>{guardLoading?'Checking…':'Refresh status'}</button>}>
   <div className="risk-result"><span>Signal-generation kill switch</span><strong className={riskGuard?.kill_switch_enabled?'red':riskGuard?.status==='ok'?'green':''}>{guardLoading?'Checking':riskGuard?.status==='ok'?(riskGuard.kill_switch_enabled?'ENABLED · SIGNALS BLOCKED':'DISABLED · NORMAL GUARDS APPLY'):'UNAVAILABLE · FAIL-CLOSED'}</strong></div>
   <div className="master-control-wide"><div><strong>{riskGuard?.kill_switch_enabled?'Emergency stop is ON':'Emergency stop is OFF'}</strong><p>This persistent backend control blocks new signal approvals when enabled. It does not close existing broker positions or place/modify orders.</p></div><div className="master-control-actions"><button className={riskGuard?.kill_switch_enabled?'gold-action':'signal-export'} onClick={()=>updateKillSwitch(!riskGuard?.kill_switch_enabled)} disabled={killSwitchUpdating||guardLoading}>{killSwitchUpdating?'Updating…':riskGuard?.kill_switch_enabled?'Disable emergency stop':'Enable emergency stop'}</button></div></div>
   {guardError&&<p className="risk-warning">{guardError}</p>}
   <p className="muted-paragraph">Backend daily-loss limit: {riskGuard?.daily_loss_limit_percent!=null?Number(riskGuard.daily_loss_limit_percent).toFixed(2)+'%':'Unavailable'} · This threshold is read from backend configuration; the editable calculator limit below is a local monitoring preference.</p>
  </Panel>
  <Panel title="Open MT5 Positions · Stop-Loss Exposure" icon={Activity} action={<button className="signal-export" onClick={loadOpenPositions} disabled={positionsLoading}>{positionsLoading?'Refreshing…':'Refresh positions'}</button>}>
   {positionsError&&<p className="risk-warning">{positionsError}</p>}
   {openPositions?<>
    <Metrics items={[[ 'Open Positions',String(openPositions.count??0),'Live MT5 positions'],['Known SL Risk',openPositions.account_currency?openPositions.account_currency+' '+Number(openPositions.known_stop_loss_risk||0).toFixed(2):'—','Broker order_calc_profit estimate'],['Unknown Risk Positions',String(openPositions.unknown_risk_positions??0),'Missing SL or unavailable calculation'],['Account Currency',openPositions.account_currency||'—','MT5 account']]}/>
    {openPositions.positions?.length?<DataTable headers={['Ticket','Symbol','Side','Volume','Entry','Stop Loss','Risk to SL','Floating P/L','Risk status']} rows={openPositions.positions.map(p=>[p.ticket??'—',p.symbol||'—',p.direction||'—',Number(p.volume_lots||0).toFixed(2),Number(p.entry_price||0).toFixed(3),p.stop_loss==null?'MISSING':Number(p.stop_loss).toFixed(3),p.risk_to_stop_loss==null?'UNKNOWN':(openPositions.account_currency||'')+' '+Number(p.risk_to_stop_loss).toFixed(2),(openPositions.account_currency||'')+' '+Number(p.floating_profit||0).toFixed(2),p.risk_status||'unknown'])}/> : <p className="muted-paragraph">No open MT5 positions reported.</p>}
    <p className="muted-paragraph">{openPositions.risk_note||'Stop-loss exposure is an estimate, not a guaranteed maximum loss.'}</p>
   </>:!positionsLoading&&!positionsError?<p className="muted-paragraph">Loading open positions…</p>:null}
  </Panel>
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
    <p className="muted-paragraph">Daily-loss blocking is controlled by the backend environment setting shown in Live Risk Guard. This local threshold is used only for dashboard alerts.</p>
    <p className="muted-paragraph">Open-position stop-loss exposure is displayed in the live MT5 positions panel. No automatic close or exposure-based order blocking is implemented.</p>
    <SettingLine title="High-impact news filter" detail="Flag event windows for manual review" initial/>
    <SettingLine title="Signal-only mode" detail="Broker execution remains disabled" initial/>
   </Panel></div>
  <Panel title="Broker-Native Position Sizing · MT5" icon={Target}>
   <p className="muted-paragraph">Uses the connected MT5 account equity, broker contract and order_calc_profit conversion to estimate stop-loss risk in your actual account currency. It does not place an order.</p>
   <div className="calculator-grid">
    <label className="field-label">Direction<select value={tradeDirection} onChange={e=>setTradeDirection(e.target.value)}><option value="BUY">BUY</option><option value="SELL">SELL</option></select></label>
    <label className="field-label">Entry price<input type="number" min="0.000001" step="any" value={entryPrice} onChange={e=>setEntryPrice(e.target.value)} placeholder="Enter planned entry"/></label>
    <label className="field-label">Stop-loss price<input type="number" min="0.000001" step="any" value={stopPrice} onChange={e=>setStopPrice(e.target.value)} placeholder="Enter planned stop"/></label>
    <label className="field-label">Risk per trade (%)<input type="number" min="0.01" max="10" step=".1" value={inputs.risk} onChange={e=>update('risk',e.target.value)}/></label>
   </div>
   <button className="gold-action" onClick={calculateBrokerSizing} disabled={brokerSizingLoading||!entryPrice||!stopPrice||!Number.isFinite(Number(inputs.risk))||Number(inputs.risk)<=0||Number(inputs.risk)>10}>{brokerSizingLoading?<RefreshCw size={14} className="spin"/>:<Target size={14}/>} {brokerSizingLoading?'Calculating with MT5…':'Calculate using live MT5 account'}</button>
   {brokerSizingError&&<p className="risk-warning">{brokerSizingError}</p>}
   {brokerSizing&&<>
    <div className="risk-result"><span>Account equity / currency</span><strong>{brokerSizing.account_currency} {Number(brokerSizing.account_equity).toFixed(2)}</strong></div>
    <div className="risk-result"><span>Risk budget</span><strong>{brokerSizing.account_currency} {Number(brokerSizing.risk_budget).toFixed(2)}</strong></div>
    <div className="risk-result"><span>Raw calculated volume</span><strong>{Number(brokerSizing.raw_volume_lots).toFixed(4)} lots</strong></div>
    <div className="risk-result"><span>Broker-step volume</span><strong>{brokerSizing.recommended_volume_lots==null?'No valid volume':Number(brokerSizing.recommended_volume_lots).toFixed(4)+' lots'}</strong></div>
    <div className="risk-result"><span>Estimated loss at stop</span><strong>{brokerSizing.estimated_risk_amount==null?'—':brokerSizing.account_currency+' '+Number(brokerSizing.estimated_risk_amount).toFixed(2)}</strong></div>
    <p className="muted-paragraph">Broker calculation: {brokerSizing.calculation_source}. {brokerSizing.message||'Volume rounded down to the broker step.'}</p>
   </>}
   <Disclaimer>This calculation is only as current as the connected terminal, account equity and broker symbol settings. Verify the planned entry, stop, spread and slippage. No order is placed.</Disclaimer>
  </Panel>
  <Panel title="Live MT5 Account Snapshot · Read Only" icon={Activity}>
   <div className="backtest-validation-controls"><p className="muted-paragraph">Fetch balance, equity, floating P/L and margin directly from the currently connected MetaTrader 5 account.</p><button className="gold-action" onClick={loadAccountSnapshot} disabled={accountLoading}>{accountLoading?<RefreshCw size={14} className="spin"/>:<Activity size={14}/>} {accountLoading?'Reading MT5…':'Refresh live account'}</button></div>
   {accountError&&<p className="risk-warning">{accountError}</p>}
   {accountSnapshot&&<>
    <div className="risk-result"><span>Account balance</span><strong>{accountSnapshot.currency||''} {Number(accountSnapshot.balance).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})}</strong></div>
    <div className="risk-result"><span>Account equity</span><strong>{accountSnapshot.currency||''} {Number(accountSnapshot.equity).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})}</strong></div>
    <div className="risk-result"><span>Floating P/L</span><strong className={Number(accountSnapshot.floating_profit)>=0?'green':'red'}>{accountSnapshot.currency||''} {Number(accountSnapshot.floating_profit).toFixed(2)}</strong></div>
    <div className="risk-result"><span>Today's realized P/L (UTC)</span><strong className={Number(accountSnapshot.daily_realized_pnl)>=0?'green':'red'}>{accountSnapshot.daily_realized_pnl==null?'Unavailable':(accountSnapshot.currency||'')+' '+Number(accountSnapshot.daily_realized_pnl).toFixed(2)}</strong></div>
    <div className="risk-result"><span>Today's realized + floating P/L</span><strong className={Number(accountSnapshot.daily_total_pnl)>=0?'green':'red'}>{accountSnapshot.daily_total_pnl==null?'Unavailable':(accountSnapshot.currency||'')+' '+Number(accountSnapshot.daily_total_pnl).toFixed(2)}</strong></div>
    <div className="risk-result"><span>Estimated daily loss %</span><strong className={Number(accountSnapshot.daily_loss_percent_estimate)>0?'red':'green'}>{accountSnapshot.daily_loss_percent_estimate==null?'Unavailable':Number(accountSnapshot.daily_loss_percent_estimate).toFixed(2)+'%'}</strong></div>
    <div className="risk-result"><span>Used / free margin</span><strong>{Number(accountSnapshot.margin_used).toFixed(2)} / {Number(accountSnapshot.free_margin).toFixed(2)} {accountSnapshot.currency||''}</strong></div>
    <div className="risk-result"><span>Margin level / leverage</span><strong>{accountSnapshot.margin_level_percent==null?'—':Number(accountSnapshot.margin_level_percent).toFixed(2)+'%'} / {accountSnapshot.leverage?('1:'+accountSnapshot.leverage):'—'}</strong></div>
    <p className="muted-paragraph">Server: {accountSnapshot.server||'Not supplied'} · Snapshot: {new Date(accountSnapshot.snapshot_time).toLocaleString()} · Daily P/L is calculated from MT5 deal history since UTC midnight plus current floating P/L. Starting balance is estimated as current balance minus today's net realized deals. {accountSnapshot.daily_pnl_error?'Deal history warning: '+accountSnapshot.daily_pnl_error:''}</p>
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
  <Panel title="Risk Checklist" icon={ShieldAlert}><div className="reasoning-list"><div><CheckCircle2/><span><b>Define invalidation before entry</b><small>Stop level must be set before considering a setup.</small></span></div><div><CheckCircle2/><span><b>Confirm lot size with broker contract details</b><small>Tick value, contract size, account currency and symbol suffix can change the result.</small></span></div><div><AlertTriangle/><span><b>Do not rely on UI toggles as enforcement</b><small>Hard risk limits must be validated by the backend execution service.</small></span></div></div></Panel>
  <Disclaimer>The manual calculator is an estimate and does not convert account currencies. Prefer the broker-native MT5 calculator above when connected. The emergency stop blocks new signal approvals when enabled; it does not close positions. Broker orders remain disabled.</Disclaimer>
 </div>
}
function AssistantPage({timeframe='M15'}) {
 const [input,setInput]=useState('')
 const [loading,setLoading]=useState(false)
 const [error,setError]=useState('')
 const [aiStatus,setAiStatus]=useState('checking')
 const [aiModel,setAiModel]=useState(null)
 const [messages,setMessages]=useState([{role:'assistant',text:'Gold AI Copilot uses the deterministic market-context service by default. If a local Ollama model is configured and available, the backend can use it to explain the same verified context. Broker execution is disabled.'}])
 const prompts=['Explain the current market structure','How do I calculate position risk?','What confirms a high-quality setup?','Summarize the multi-timeframe checklist']
 useEffect(()=>{
  const controller=new AbortController()
  let active=true
  const loadStatus=async()=>{
   try{
    const response=await fetch(API_BASE_URL+'/api/v1/system/status',{signal:controller.signal,headers:{Accept:'application/json'}})
    const data=await response.json()
    if(!response.ok)throw new Error('System status unavailable.')
    if(active){
     setAiStatus(data.ai_inference?.status||'not_configured')
     setAiModel(data.ai_inference?.model||null)
    }
   }catch(error){if(active&&error.name!=='AbortError')setAiStatus('unavailable')}
  }
  loadStatus()
  const timer=setInterval(loadStatus,30000)
  return ()=>{active=false;controller.abort();clearInterval(timer)}
 },[])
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
   const source=data.mode==='local_ollama_assisted_context'?'LOCAL OLLAMA · '+(data.model||aiModel||'configured model'):'RULE-BASED CONTEXT'
   setMessages(old=>[...old,{role:'assistant',text:source+'\n\n'+data.response}])
  }catch(e){setError(e.message||'Assistant request failed.')}
  finally{setLoading(false)}
 }
 const ollamaConnected=aiStatus==='connected'
 const assistantTag=ollamaConnected?'LOCAL OLLAMA':'RULE-BASED MODE'
 return <div className="workspace-page">
  <PageHeading eyebrow="GOLD AI COPILOT" title="AI Assistant" description="Explain verified MT5 market context with deterministic rules or an optional local Ollama model" tag={assistantTag}/>
  <div className="assistant-layout"><section className="panel assistant-shell"><div className="assistant-top"><div className="assistant-avatar"><Bot size={23}/></div><div><strong>Gold AI Copilot</strong><small><i className="live-dot"/> Context service · {timeframe} · read-only</small></div></div><div className="assistant-prompt-row">{prompts.map(p=><button key={p} onClick={()=>send(p)} disabled={loading}>{p}</button>)}</div><div className="chat-messages">{messages.map((m,i)=><div className={'chat-message '+m.role} key={i}><span>{m.role==='assistant'?'GOLD AI':'YOU'}</span><p>{m.text}</p></div>)}{loading&&<div className="chat-message assistant"><span>GOLD AI</span><p>Reviewing the latest completed-candle context…</p></div>}</div>{error&&<p className="risk-warning">{error}</p>}<div className="chat-composer"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&send()} placeholder="Ask about indicators, market structure or risk..." maxLength={1000}/><button onClick={()=>send()} disabled={!input.trim()||loading}>Send <ArrowUpRight size={15}/></button></div><p className="muted-paragraph assistant-footnote">Local model status: {aiStatus}{aiModel?' · '+aiModel:''}. Model output may be inaccurate and must be checked against MT5 data. No trade execution or financial advice.</p></section><aside className="assistant-context"><Panel title="Assistant Capabilities" icon={Sparkles}><div className="data-row"><span>Market data access</span><b className="green">Read-only MT5</b></div><div className="data-row"><span>Signal explanations</span><b className="wait">Rule-based</b></div><div className="data-row"><span>Risk education</span><b className="wait">Context-aware</b></div><div className="data-row"><span>Local Ollama</span><b className={ollamaConnected?'green':'red'}>{aiStatus.toUpperCase()}</b></div><div className="data-row"><span>Broker execution</span><b className="red">Disabled</b></div></Panel><Panel title="Context Checklist" icon={Brain}><p className="muted-paragraph">Responses use the selected timeframe's latest completed-candle assessment and locally recorded signal outcomes. Missing news or market data is reported as unavailable. Local LLM output is optional and does not change the underlying signal rules.</p></Panel></aside></div>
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
 const [statusLoading,setStatusLoading]=useState(true)
 const [statusError,setStatusError]=useState('')
 const loadSystemStatus=async(signal)=>{
  try {
   const response=await fetch(API_BASE_URL+'/api/v1/system/status',{signal,headers:{Accept:'application/json'}})
   if(!response.ok) throw new Error('Status API returned HTTP '+response.status)
   setSystemStatus(await response.json())
   setStatusError('')
  } catch(error) {
   if(error.name!=='AbortError') setStatusError(error.message||'Could not connect to the backend API.')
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
  const fetchInitialStatus=async()=>{
   try {
    const response=await fetch(API_BASE_URL+'/api/v1/system/status',{signal:controller.signal,headers:{Accept:'application/json'}})
    if(!response.ok) throw new Error('Status API returned HTTP '+response.status)
    setSystemStatus(await response.json())
   } catch(error) {
    if(error.name!=='AbortError') setStatusError(error.message||'Could not connect to the backend API.')
   } finally {
    if(!controller.signal.aborted) setStatusLoading(false)
   }
  }
  fetchInitialStatus()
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
  <PageHeading eyebrow="PLATFORM CONFIGURATION" title="Settings" description="Manage workspace defaults, alert preferences and service connection status" tag="LOCAL SETTINGS"/>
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
    <div><span>Database</span><b className={systemStatus?.database?.status==='connected'?'green':'wait'}>{systemStatus?.database?.status||'Unknown'}</b><small>Backend-reported database state</small></div>
   </div>
  </Panel>
  <div className="settings-actions"><button className="gold-action" onClick={savePreferences}>Save preferences</button><button className="signal-filter-reset" onClick={resetDefaults}>Reset defaults</button>{saveMessage&&<span className="save-confirm">{saveMessage}</span>}</div>
  <Disclaimer>Preferences are stored in this browser on this device only. System connection indicators are fetched from the local backend API; unavailable integrations remain disconnected. These indicators do not enable broker execution.</Disclaimer>
 </div>
}


function BacktestingPage() {
 const [symbol,setSymbol]=useState('XAUUSD')
 const [timeframe,setTimeframe]=useState('M15')
 const [days,setDays]=useState('7')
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
 const [smcReport,setSmcReport]=useState(null)
 const [smcLoading,setSmcLoading]=useState(false)
 const [smcDays,setSmcDays]=useState('90')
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
 const runSmc=async()=>{
  setSmcLoading(true);setError('');setSmcReport(null)
  try{
   const query=new URLSearchParams({symbol,days:String(smcDays),spread_price:String(spread),slippage_price:String(slippage)})
   const response=await fetch(API_BASE_URL+'/api/v1/backtesting/smc?'+query.toString(),{headers:{Accept:'application/json'}})
   const data=await response.json()
   if(!response.ok||data.status!=='ok') throw new Error(data.detail||data.message||'SMC historical backtest failed.')
   setSmcReport(data)
  }catch(e){setError(e.message||'Could not run SMC backtest.')}
  finally{setSmcLoading(false)}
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
  <Panel title="SMC Backtesting · H1 Multi-Timeframe" icon={Crosshair}>
   <div className="backtest-controls">
    <label className="field-label">SMC lookback days<input type="number" min="1" max="365" value={smcDays} onChange={e=>setSmcDays(e.target.value)}/></label>
    <div className="field-label"><span>Entry rules</span><b>BOS + liquidity sweep + OB/FVG retest + M5/M15/H1/H4 alignment</b></div>
    <button className="gold-action" onClick={runSmc} disabled={smcLoading||!Number.isInteger(Number(smcDays))||Number(smcDays)<1||Number(smcDays)>365||Number(spread)<0||Number(slippage)<0}>{smcLoading?<RefreshCw size={14} className="spin"/>:<Play size={14}/>} {smcLoading?'Running SMC simulation…':'Run SMC backtest'}</button>
   </div>
   {smcReport&&<>
    <Metrics items={[
     ['Qualified setups',smcReport.metrics?.total_setups??0,'H1 SMC entries'],
     ['Win rate',smcReport.metrics?.closed_trades? pct(smcReport.metrics?.win_rate_percent):'—','Closed trades only'],
     ['Net result',smcReport.metrics?.closed_trades?fmt(smcReport.metrics?.net_r)+'R':'—','Closed trades only'],
     ['Expectancy',smcReport.metrics?.closed_trades?fmt(smcReport.metrics?.expectancy_r)+'R':'—','Average R per closed trade'],
     ['Profit factor',smcReport.metrics?.profit_factor_r??'—','R-based'],
     ['Max drawdown',smcReport.metrics?.closed_trades?fmt(smcReport.metrics?.max_drawdown_r)+'R':'—','Closed-trade equity curve']
    ]}/>
    <div className="data-row"><span>Historical candles</span><b>{Object.entries(smcReport.candles_by_timeframe||{}).map(([tf,count])=>tf+' '+count).join(' · ')}</b></div>
    <DataTable headers={['Signal time','Side','Entry','Stop','TP2 (2R)','Exit time','Outcome','P/L (points)','R']} rows={(smcReport.trades||[]).slice(-30).reverse().map(t=>[t.signal_time||'—',t.direction,fmt(t.entry,2),fmt(t.stop_loss,2),fmt(t.take_profit,2),t.exit_time||'Open',t.outcome,t.pnl_points==null?'—':fmt(t.pnl_points,2),t.r_multiple==null?'—':fmt(t.r_multiple,2)])}/>
    <p className="muted-paragraph">Strategy: completed H1 setup, next H1 open entry, full exit at 2R or stop loss. Open trades are excluded from win rate, expectancy, profit factor and drawdown. Win rate is a historical sample statistic, not a probability or guarantee.</p>
   </>}
   <Disclaimer>Historical SMC simulation only. Uses completed M5/M15/H1/H4 candles; same-candle stop/target collisions count as a stop. Spread and slippage are adverse price-unit costs. No live tick, paper trade or broker order is used.</Disclaimer>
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

async function requestIntelligenceReport(apiBase, timeframe, profile, signal) {
 const params=new URLSearchParams({symbol:'XAUUSD',timeframe,strategy_profile:profile,history_limit:'250'})
 const response=await fetch(apiBase+'/api/v1/intelligence/insights?'+params,{signal})
 const data=await response.json()
 if(!response.ok) throw new Error(data.detail||data.message||'Unable to load intelligence report.')
 if(data.status!=='ok') throw new Error(data.message||'Market assessment is unavailable.')
 return data
}

function IntelligencePage() {
 const [report,setReport]=useState(null)
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 const [timeframe,setTimeframe]=useState('M15')
 const [profile,setProfile]=useState('balanced')
 const apiBaseRaw=import.meta.env.VITE_API_BASE_URL||'http://127.0.0.1:8000'
 const apiBase=apiBaseRaw.endsWith('/')?apiBaseRaw.slice(0,-1):apiBaseRaw
 const load=async()=>{
  setLoading(true);setError('')
  try{setReport(await requestIntelligenceReport(apiBase,timeframe,profile))}
  catch(e){setError(e.message||'Intelligence request failed.')}
  finally{setLoading(false)}
 }
 useEffect(()=>{
  let active=true
  const controller=new AbortController()
  requestIntelligenceReport(apiBase,timeframe,profile,controller.signal)
   .then(data=>{if(active){setReport(data);setError('')}})
   .catch(e=>{if(active&&e.name!=='AbortError')setError(e.message||'Intelligence request failed.')})
   .finally(()=>{if(active)setLoading(false)})
  return ()=>{active=false;controller.abort()}
 },[apiBase,timeframe,profile])
 const assessment=report?.current_assessment
 const history=report?.historical_outcomes
 return <div className="workspace-page">
  <PageHeading eyebrow="EXPLAINABLE ENGINE" title="AI Intelligence" description="Rule-by-rule market assessment with descriptive diagnostics from your recorded signal history." tag="READ ONLY"/>
  <div className="panel page-panel">
   <div className="panel-heading"><b><Brain size={15} className="gold-text"/>Assessment controls</b><button className="signal-export" onClick={load} disabled={loading}><RefreshCw size={14}/>{loading?'Loading…':'Refresh'}</button></div>
   <div className="control-row"><label>Timeframe <select value={timeframe} onChange={e=>setTimeframe(e.target.value)}>{MT5_SUPPORTED_TIMEFRAMES.map(tf=><option key={tf}>{tf}</option>)}</select></label><label>Strategy profile <select value={profile} onChange={e=>{setProfile(e.target.value);setLoading(true)}}>{['conservative','balanced','aggressive'].map(x=><option key={x}>{x}</option>)}</select></label></div>
  </div>
  {error&&<div className="empty-state">{error}</div>}
  {assessment&&<>
   <Metrics items={[
    ['Current assessment',assessment.direction,'Last completed candle'],
    ['Rule checklist',assessment.rule_score+'%','Not a probability'],
    ['Checks passed',assessment.checks_passed+'/'+assessment.checks_total,'Deterministic checks'],
    ['Historical closed',history?.closed_trades??0,'Recorded outcomes only']
   ]}/>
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
   <Disclaimer>Historical pattern analysis is descriptive, not predictive. The checklist score is not model probability. News calendar data is not connected. This page never places orders; broker execution is disabled.</Disclaimer>
  </>}
 </div>
}

export default function AdditionalPages({page,timeframe,setTimeframe}) {
 if(page==='Live Chart') return <LiveChartPage timeframe={timeframe} setTimeframe={setTimeframe}/>
 if(page==='AI Analysis') return <AnalysisPage/>
 if(page==='AI Intelligence') return <IntelligencePage/>
 if(page==='AI Bots Control') return <BotsPage/>
 if(page==='Signal History') return <HistoryPage/>
 if(page==='Performance') return <PerformancePage/>
 if(page==='Backtesting') return <BacktestingPage/>
 if(page==='News & Calendar') return <NewsPage/>
 if(page==='Risk Management') return <RiskPage/>
 if(page==='AI Assistant') return <AssistantPage timeframe={timeframe}/>
 if(page==='Settings') return <SettingsPage/>
 return <div className="workspace-page"><PageHeading eyebrow="WORKSPACE" title={page} description="Page is not configured."/></div>
}