import { useEffect, useState } from 'react'
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Brain, CheckCircle2, Clock3, Download, Filter, Gauge, Radio, ShieldCheck, Sparkles } from 'lucide-react'

const API_BASE_RAW = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const API_BASE = API_BASE_RAW.endsWith('/') ? API_BASE_RAW.slice(0, -1) : API_BASE_RAW
const TIMEFRAMES = ['M1', 'M5', 'M15', 'H1', 'H4', 'D1']

function Metric({ label, value, detail }) {
  return <div className="panel workspace-metric"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>
}

function formatPrice(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export default function AISignalsPage() {
  const [asset, setAsset] = useState('XAUUSD')
  const [timeframe, setTimeframe] = useState('M15')
  const [strategyProfile, setStrategyProfile] = useState('balanced')
  const [payload, setPayload] = useState(null)
  const [feedState, setFeedState] = useState('loading')
  const [error, setError] = useState('')
  const [shadowStats, setShadowStats] = useState(null)
  const [historyItems, setHistoryItems] = useState([])
  const [historyStats, setHistoryStats] = useState(null)
  const [calendarInfo, setCalendarInfo] = useState(null)

  useEffect(() => {
    let cancelled = false
    const controller = new AbortController()

    const loadSignal = async () => {
      try {
        const params = new URLSearchParams({ symbol: asset, timeframe, strategy_profile: strategyProfile })
        const response = await fetch(API_BASE + '/api/v1/signals/latest?' + params, {
          signal: controller.signal,
          headers: { Accept: 'application/json' },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Signal API request failed.')
        const shadowParams = new URLSearchParams({ symbol: asset, timeframe })
        const shadowResponse = await fetch(API_BASE + '/api/v1/signals/shadow-stats?' + shadowParams, {
          signal: controller.signal,
          headers: { Accept: 'application/json' },
        })
        const shadowData = shadowResponse.ok ? await shadowResponse.json() : null
        const historyParams = new URLSearchParams({ symbol: asset, timeframe, limit: '10' })
        const statsParams = new URLSearchParams({ symbol: asset, timeframe })
        const safeJson = async request => {
          try {
            const result = await request
            return result.ok ? await result.json() : null
          } catch {
            return null
          }
        }
        const [historyData, statsData, calendarData] = await Promise.all([
          safeJson(fetch(API_BASE + '/api/v1/signals/history?' + historyParams, { signal: controller.signal, headers: { Accept: 'application/json' } })),
          safeJson(fetch(API_BASE + '/api/v1/signals/stats?' + statsParams, { signal: controller.signal, headers: { Accept: 'application/json' } })),
          safeJson(fetch(API_BASE + '/api/v1/news/calendar?days=7', { signal: controller.signal, headers: { Accept: 'application/json' } })),
        ])
        if (!cancelled) {
          setPayload(data)
          setShadowStats(shadowData?.status === 'ok' ? shadowData : null)
          setHistoryItems(Array.isArray(historyData?.items) ? historyData.items : [])
          setHistoryStats(statsData?.status === 'ok' ? statsData : null)
          setCalendarInfo(calendarData)
          setFeedState(data.status === 'ok' ? 'connected' : 'unavailable')
          setError(data.message || '')
        }
      } catch (requestError) {
        if (!cancelled && requestError.name !== 'AbortError') {
          setFeedState('offline')
          setError(requestError.message || 'Backend unavailable. Start the FastAPI server.')
          setPayload(null)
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
  }, [asset, timeframe, strategyProfile])

  const signal = payload?.signal
  const direction = signal?.direction || 'WAIT'
  const isSetup = direction === 'BUY' || direction === 'SELL'
  const takeProfits = signal?.take_profits || []
  const DirectionIcon = direction === 'SELL' ? ArrowDownRight : direction === 'BUY' ? ArrowUpRight : Clock3

  const exportSnapshot = () => {
    const row = {
      fetched_at: new Date().toISOString(),
      symbol: payload?.symbol || asset,
      timeframe: payload?.timeframe || timeframe,
      strategy_profile: signal?.strategy_profile?.profile || strategyProfile,
      profile_assessment: signal?.strategy_profile?.status || '',
      source: payload?.source || '',
      direction,
      status: signal?.status || feedState,
      reason: signal?.reason || error,
      candle_time: signal?.candle_time || '',
      entry: signal?.entry ?? '',
      stop_loss: signal?.stop_loss ?? '',
      take_profits: takeProfits.map(item => item.price).join(';'),
      checklist_score: signal?.confidence ?? '',
      method: signal?.method || '',
    }
    const columns = Object.keys(row)
    const csv = [columns.join(','), columns.map(key => '"' + String(row[key]).replaceAll('"', '""') + '"').join(',')].join('\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8;' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'gold-ai-multi-asset-signal.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  return <div className="workspace-page signals-page">
    <div className="workspace-page-heading">
      <div><span className="eyebrow"><Radio size={13}/> SIGNAL INTELLIGENCE CENTER <i className="live-dot"/> {feedState === 'connected' ? 'MT5 DATA' : 'LIVE FEED STATUS'}</span><h2>AI Signals</h2><p>Rule-based signal assessment from the last completed MT5 candle</p></div>
      <span className="page-demo-tag"><ShieldCheck size={14}/> SIGNAL ONLY · NO ORDERS</span>
    </div>

    <div className="signal-kpi-grid">
      <Metric label="Current Direction" value={direction} detail={signal?.status || 'Awaiting backend signal'}/>
      <Metric label="Symbol" value={asset} detail="MetaTrader 5 market feed"/>
      <Metric label="Timeframe" value={timeframe} detail="Last completed candle"/>
      <Metric label="Checklist Score" value={isSetup ? (signal?.confidence ?? 0) + '%' : '—'} detail="Rule score, not probability"/>
      <Metric label="Signal Source" value={payload?.source ? 'MT5' : '—'} detail={feedState === 'connected' ? payload?.source : feedState}/>
    </div>

    <section className="panel signal-filterbar">
      <div className="signal-assets"><span>ASSET</span><button className={asset === 'XAUUSD' ? 'active' : ''} onClick={() => setAsset('XAUUSD')}>XAUUSD</button><button className={asset === 'BTCUSD.' ? 'active' : ''} onClick={() => setAsset('BTCUSD.')}>BTCUSD.</button></div>
      <label>TIMEFRAME<select value={timeframe} onChange={event => setTimeframe(event.target.value)}>{TIMEFRAMES.map(value => <option key={value}>{value}</option>)}</select></label>
      <label>STRATEGY PROFILE<select value={strategyProfile} onChange={event => setStrategyProfile(event.target.value)}><option value="conservative">Conservative</option><option value="balanced">Balanced</option><option value="aggressive">Aggressive</option></select></label>
      <button className="signal-filter-reset" onClick={() => { setAsset('XAUUSD'); setTimeframe('M15'); setStrategyProfile('balanced') }}><Filter size={14}/> Reset</button>
    </section>

    <section className="panel confluence-panel">
      <div className="panel-heading"><div className="heading-label">Market Intelligence · Live Evidence</div></div>
      <p className="signals-note">M15 primary setup · M5 timing · H1 confirmation · H4 direction · D1 macro. Research evidence is not a trade recommendation.</p>
      {['D1', 'H4', 'H1', 'M15', 'M5'].map(tf => <div className="data-row" key={tf}><span>{tf} · {signal?.multi_timeframe?.timeframe_roles?.[tf] || 'context'}</span><b>{signal?.multi_timeframe?.timeframes?.[tf]?.trend || 'unknown'} · {signal?.live_data_validation?.[tf]?.status || 'not verified'}</b></div>)}
      <div className="data-row"><span>Market regime</span><b>{signal?.market_regime?.label || 'unknown'}</b></div>
      <div className="data-row"><span>Dealing range</span><b>{signal?.premium_discount?.range_source || 'unknown'} · {signal?.premium_discount?.zone || 'unknown'}</b></div>
      <div className="data-row"><span>MSS</span><b>{signal?.market_structure?.mss?.direction || 'not confirmed'}</b></div>
      <div className="data-row"><span>Liquidity validation</span><b>{signal?.support_resistance_liquidity?.sweep_validation?.status || 'unknown'}</b></div>
      {Object.entries(signal?.master_decision?.checks || {}).map(([name, passed]) => <div className="data-row" key={name}><span>{name.replaceAll('_', ' ')}</span><b>{passed ? 'PASS' : 'BLOCKED'}</b></div>)}
    </section>

    <div className="signals-main-grid">
      <section className="panel signal-cards-panel">
        <div className="panel-heading"><div className="heading-label"><span className="gold-icon"><Sparkles size={16}/></span> MT5 Signal Assessment</div><span className="auto-refresh"><i/> {feedState === 'connected' ? 'Refreshing every 30 sec' : feedState.toUpperCase()}</span></div>
        <div className="signal-cards-grid">
          <article className="signal-detail-card">
            <div className="signal-card-top"><div className="signal-asset-icon">{asset === 'BTCUSD.' ? '₿' : 'Au'}</div><div><strong>{asset}</strong><small>{asset === 'BTCUSD.' ? 'Bitcoin / US Dollar' : 'Gold / US Dollar'} · {timeframe}</small></div><span className="signal-age"><i/>{signal?.candle_time ? new Date(signal.candle_time).toLocaleString() : 'No candle time'}</span></div>
            <div className={'signal-side ' + direction.toLowerCase()}><DirectionIcon size={21}/><strong>{direction} {asset}</strong><span className="signal-confidence-tag">{isSetup ? 'Rule setup' : 'No trade'}</span></div>
            <div className="signal-price-levels"><div><span>Entry Price</span><b>{formatPrice(signal?.entry)}</b></div><div><span>Stop Loss</span><b className="red">{formatPrice(signal?.stop_loss)}</b></div><div><span>Take Profit 1</span><b className="green">{formatPrice(takeProfits[0]?.price)}</b></div></div>
            <div className="signal-confidence-row"><span>Rule checklist score</span><b>{isSetup ? (signal?.confidence ?? 0) + '%' : '—'}</b></div>
            <div className="signal-confidence-track"><i style={{ width: (isSetup ? signal?.confidence || 0 : 0) + '%' }}/></div>
            <div className="signal-card-footer"><span>Risk : Reward <b>{isSetup ? signal?.risk_reward || '—' : '—'}</b></span><span>{signal?.status || feedState}</span></div>
            <div className="signal-reasons"><strong>Backend assessment</strong><span><CheckCircle2 size={13}/>{signal?.reason || error || 'Waiting for signal data.'}</span><small>{signal?.method || 'Rule-based engine information will appear when available.'}</small></div>
          </article>
        </div>
        <p className="signals-note"><AlertTriangle size={13}/> This is a rule-based technical assessment, not an AI prediction or a trade recommendation. Broker orders are disabled.</p>
      </section>
      <aside className="signals-side-stack">
        <section className="panel signal-radar-panel"><div className="panel-heading"><div className="heading-label"><Gauge size={16} className="gold-text"/> Signal Status</div><span className="muted">{feedState.toUpperCase()}</span></div><div className="radar-content"><div className="radar-checks"><span>{payload?.status === 'ok' && payload?.source ? <CheckCircle2/> : <AlertTriangle/>}Market data source {payload?.status === 'ok' && payload?.source ? 'validated' : 'not verified'}</span><span>{payload?.status === 'ok' && signal?.candle_time ? <CheckCircle2/> : <AlertTriangle/>}Completed-candle analysis {payload?.status === 'ok' && signal?.candle_time ? 'available' : 'unavailable'}</span><span>{payload?.status === 'ok' && signal?.indicators ? <CheckCircle2/> : <AlertTriangle/>}EMA / RSI / ATR data {payload?.status === 'ok' && signal?.indicators ? 'available' : 'unavailable'}</span><span><AlertTriangle/>{calendarInfo?.status === 'ok' ? 'News calendar loaded · coverage unverified' : calendarInfo?.status === 'stale' ? 'News calendar stale' : calendarInfo?.status === 'empty_unverified' ? 'News calendar empty · unverified' : 'News calendar ' + (calendarInfo?.status || 'not checked').replaceAll('_', ' ')}</span></div></div></section>
        <section className="panel signal-insights-panel"><div className="panel-heading"><div className="heading-label"><Brain size={16} className="gold-text"/> Indicator Values</div></div><div className="data-row"><span>EMA 9</span><b>{formatPrice(signal?.indicators?.ema_9)}</b></div><div className="data-row"><span>EMA 21</span><b>{formatPrice(signal?.indicators?.ema_21)}</b></div><div className="data-row"><span>RSI 14</span><b>{formatPrice(signal?.indicators?.rsi_14)}</b></div><div className="data-row"><span>ATR 14</span><b>{formatPrice(signal?.indicators?.atr_14)}</b></div><div className="data-row"><span>AI prediction</span><b className="wait">Not used</b></div></section>
      </aside>
    </div>

    <section className="panel confluence-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><ShieldCheck size={16}/></span> SELL + New York Shadow Test</div>
        <span className="confluence-mode">SHADOW ONLY · NO ORDERS</span>
      </div>
      <p className="signals-note">Experimental candidate: baseline SELL signals during the approximate 13:00–20:59 UTC New York session. The baseline signal is not modified. Session hours are fixed UTC buckets and do not adjust for daylight saving.</p>
      {shadowStats ? <>
        <div className="signal-kpi-grid">
          <Metric label="Eligible signals" value={shadowStats.eligible_signals ?? 0} detail="Candidate passed fixed filter"/>
          <Metric label="Closed shadow trades" value={shadowStats.closed_trades ?? 0} detail="TP1 / SL outcomes"/>
          <Metric label="Win rate" value={shadowStats.win_rate_percent == null ? '—' : shadowStats.win_rate_percent + '%'} detail="Closed shadow trades only"/>
          <Metric label="Net R" value={Number(shadowStats.closed_trades ?? 0) > 0 ? (shadowStats.net_r ?? 0).toFixed(2) + 'R' : '—'} detail="Historical shadow outcomes"/>
          <Metric label="Profit factor" value={Number(shadowStats.closed_trades ?? 0) > 0 ? (shadowStats.profit_factor_r ?? '—') : '—'} detail="Gross profit R / gross loss R"/>
          <Metric label="Max drawdown" value={Number(shadowStats.closed_trades ?? 0) > 0 ? (shadowStats.max_drawdown_r ?? 0).toFixed(2) + 'R' : '—'} detail="Closed-trade R sequence"/>
        </div>
        <div className="signal-reasons">
          <strong>{shadowStats.sample_warning || 'Shadow ledger is collecting observations.'}</strong>
          <small>{shadowStats.pending ?? 0} eligible setups awaiting TP1/SL · {shadowStats.filtered_assessments ?? 0} assessments filtered · {shadowStats.assessments ?? 0} total assessments</small>
        </div>
      </> : <p className="muted">Shadow metrics are not available yet. Confirm that the updated backend is running.</p>}
    </section>

    <section className="panel confluence-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Gauge size={16}/></span> Strategy Context · ADX / Volatility / Session</div>
        <span className="confluence-mode">CONTEXT ONLY · NO SIGNAL OVERRIDE</span>
      </div>
      <div className="signal-kpi-grid">
        <Metric label="Trend Strength · ADX 14" value={signal?.strategy_context?.trend_strength?.adx_14 ?? '—'} detail={signal?.strategy_context?.trend_strength?.label || 'Insufficient data'}/>
        <Metric label="Volatility Regime" value={signal?.strategy_context?.volatility_regime?.label || '—'} detail={signal?.strategy_context?.volatility_regime?.percentile == null ? 'ATR percentile unavailable' : 'ATR percentile '+signal.strategy_context.volatility_regime.percentile+'%'}/>
        <Metric label="Market Session" value={signal?.strategy_context?.session?.session || '—'} detail={signal?.strategy_context?.session?.timezone || 'Session unavailable'}/>
        <Metric label="News Risk" value={signal?.strategy_context?.news_risk?.risk || 'unknown'} detail={(calendarInfo?.provider || 'Calendar provider') + ' · ' + (calendarInfo?.status === 'ok' ? 'loaded; coverage unverified' : (calendarInfo?.status || 'not checked').replaceAll('_', ' '))}/>
      </div>
      <p className="signals-note">{signal?.strategy_context?.news_risk?.reason || 'News risk cannot be assessed without an economic calendar feed.'} Session windows use fixed UTC hours and do not adjust for daylight saving. These context fields do not block or change BUY/SELL/WAIT.</p>
    </section>

    <section className="panel confluence-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Gauge size={16}/></span> Order Blocks & Fair Value Gaps</div>
        <span className="confluence-mode">ZONE MONITOR · COMPLETED CANDLES</span>
      </div>
      {signal?.order_blocks_fvg ? <>
        <div className="signal-kpi-grid">
          <Metric label="Bullish OB" value={signal.order_blocks_fvg.bullish_order_blocks?.filter(zone => !zone.invalidated && !zone.mitigated).length ?? 0} detail="Active unfilled candidates"/>
          <Metric label="Bearish OB" value={signal.order_blocks_fvg.bearish_order_blocks?.filter(zone => !zone.invalidated && !zone.mitigated).length ?? 0} detail="Active unfilled candidates"/>
          <Metric label="Bullish FVG" value={signal.order_blocks_fvg.bullish_fvgs?.filter(zone => !zone.invalidated && !zone.mitigated).length ?? 0} detail="Active unfilled gaps"/>
          <Metric label="Bearish FVG" value={signal.order_blocks_fvg.bearish_fvgs?.filter(zone => !zone.invalidated && !zone.mitigated).length ?? 0} detail="Active unfilled gaps"/>
        </div>
        <div className="confluence-reasons-grid">
          {[
            ...((signal.order_blocks_fvg.bullish_order_blocks || []).map(zone => ({...zone, kind: 'Bullish OB'}))),
            ...((signal.order_blocks_fvg.bearish_order_blocks || []).map(zone => ({...zone, kind: 'Bearish OB'}))),
            ...((signal.order_blocks_fvg.bullish_fvgs || []).map(zone => ({...zone, kind: 'Bullish FVG'}))),
            ...((signal.order_blocks_fvg.bearish_fvgs || []).map(zone => ({...zone, kind: 'Bearish FVG'}))),
          ].slice(-8).map((zone, index) => <div className="confluence-reason-card" key={zone.kind + zone.index + index}>
            <strong>{zone.kind} · {formatPrice(zone.low)}–{formatPrice(zone.high)}</strong>
            <small>{zone.invalidated ? 'INVALIDATED' : zone.mitigated ? 'FULLY MITIGATED' : zone.partially_mitigated ? 'PARTIAL RETEST' : 'FRESH / UNRETESTED'}</small>
            <small>Mitigation: {zone.mitigation_percent ?? 0}% · Age: {zone.age_bars ?? 0} bars</small>
          </div>)}
        </div>
        <p className="signals-note">OB displacement is ATR-checked when sufficient history exists. Zone status is based only on candles after creation; candidate zones are not proof of institutional activity.</p>
      </> : <p className="muted">OB/FVG zone details unavailable.</p>}
    </section>

    <section className="panel confluence-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><ShieldCheck size={16}/></span> Configurable Strategy Profile</div>
        <span className="confluence-mode">ADVISORY CHECKLIST · NO ORDERS</span>
      </div>
      {signal?.strategy_profile ? <>
        <div className="confluence-meta">
          <span>Profile: <b>{signal.strategy_profile.label}</b></span>
          <span>Assessment: <b>{(signal.strategy_profile.status || '').replaceAll('_', ' ')}</b></span>
          <span>Checks passed: <b>{signal.strategy_profile.passed_checks}/{signal.strategy_profile.total_checks}</b></span>
          <span>News gate: <b>{signal.strategy_profile.news_gate?.status || 'unknown'}</b></span>
        </div>
        <div className="confluence-reasons-grid">
          {Object.entries(signal.strategy_profile_comparison?.profiles || {}).map(([name, profile]) => <div className="confluence-reason-card" key={name}>
            <strong>{profile.label}</strong>
            <small>{(profile.status || '').replaceAll('_', ' ').toUpperCase()}</small>
            <small>{profile.passed_checks}/{profile.total_checks} technical checks · News: {profile.news_gate?.status || 'unknown'}</small>
          </div>)}
        </div>
        <div className="confluence-reasons-grid">
          {signal.strategy_profile.checks.map(check => <div className="confluence-reason-card" key={check.name}>
            <strong>{check.name.replaceAll('_', ' ')}</strong>
            <small>{check.passed ? 'PASS' : 'NOT MET'} · Actual: {Array.isArray(check.actual) ? check.actual.join(', ') : (check.actual ?? 'unknown')}</small>
            <small>Required: {Array.isArray(check.required) ? check.required.join(', ') : check.required}</small>
          </div>)}
        </div>
        <div className="confluence-reasons-grid">
          {Object.entries(signal.strategy_profile.confluence_breakdown || {}).map(([name, item]) => <div className="confluence-reason-card" key={name}>
            <strong>{name.replaceAll('_', ' ')}</strong>
            <small>{signal.strategy_profile.direction_context === 'WAIT'
              ? 'N/A · WAIT (no directional side)'
              : item.points == null
                ? 'N/A · score unavailable'
                : `${item.points} directional points${item.opposing_points ? ' · ' + item.opposing_points + ' opposing' : ''}`}</small>
            {item.required_points != null && <small>Profile threshold: {item.required_points} · {item.passed ? 'PASS' : 'NOT MET'}</small>}
          </div>)}
        </div>
        <p className="signals-note">{signal.strategy_profile.disclaimer} {signal.strategy_profile.news_gate?.blocks_clearance ? 'News review is still required because no calendar provider is connected.' : ''}</p>
      </> : <p className="muted">Profile assessment unavailable.</p>}
    </section>

    <section className="panel confluence-panel">
      <div className="panel-heading">
        <div className="heading-label"><span className="gold-icon"><Gauge size={16}/></span> Technical Confluence Engine</div>
        <span className="confluence-mode">SHADOW MODE · NOT FILTERING SIGNALS</span>
      </div>
      {signal?.confluence ? <>
        <div className="confluence-summary">
          <div className="confluence-direction">
            <span>Confluence assessment</span>
            <strong className={signal.confluence.direction.toLowerCase()}>{signal.confluence.direction}</strong>
            <small>{signal.confluence.strength || 'weak'} · {signal.confluence.scores?.[signal.confluence.direction] ?? 0}/10 directional points</small>
          </div>
          <div className="confluence-score-list">
            {['BUY', 'SELL'].map(side => <div className="confluence-score-row" key={side}>
              <span>{side}</span><div className="confluence-track"><i className={side.toLowerCase()} style={{ width: ((signal.confluence.scores?.[side] || 0) / 10 * 100) + '%' }}/></div><b>{signal.confluence.scores?.[side] ?? 0}/10</b>
            </div>)}
          </div>
        </div>
        <div className="confluence-mtf-grid">
          {['M5', 'M15', 'H1', 'H4'].map(tf => {
            const item = signal.multi_timeframe?.timeframes?.[tf]
            return <div className="confluence-mtf-card" key={tf}>
              <span>{tf}</span><b className={item?.trend || 'unknown'}>{(item?.trend || 'unknown').toUpperCase()}</b>
              <small>EMA: {item?.ema_bias || 'unknown'} · Structure: {item?.structure_trend || 'unknown'}</small>
            </div>
          })}
        </div>
        <div className="confluence-meta">
          <span>Higher TF: <b>{signal.multi_timeframe?.higher_timeframe_bias || 'unknown'}</b></span>
          <span>Lower TF: <b>{signal.multi_timeframe?.lower_timeframe_bias || 'unknown'}</b></span>
          <span>Alignment: <b className={signal.multi_timeframe?.alignment === 'aligned' ? 'aligned' : 'conflict'}>{signal.multi_timeframe?.alignment || 'unknown'}</b></span>
          <span>Conflict: <b>{signal.confluence.conflict ? 'Detected' : 'No'}</b></span>
        </div>
        <div className="confluence-reasons-grid">
          {['BUY', 'SELL'].map(side => <div className="confluence-reason-card" key={side}>
            <strong>{side} evidence</strong>
            {(signal.confluence.reasons?.[side] || []).length
              ? <ul>{signal.confluence.reasons[side].map((reason, index) => <li key={side + index}>{reason}</li>)}</ul>
              : <small>No supporting evidence currently available.</small>}
          </div>)}
        </div>
        <p className="confluence-disclaimer"><AlertTriangle size={13}/> Weighted technical checklist only—not probability, win rate, or trade advice. This assessment does not override the live signal while shadow mode is active.</p>
      </> : <div className="empty-state"><Clock3 size={20}/><strong>Confluence data unavailable</strong><p>It will appear after the backend returns multi-timeframe and confluence analysis.</p></div>}
    </section>

    <section className="panel signal-history-panel">
      <div className="signal-history-toolbar"><div className="signal-tabs"><button className="active">Recent Signal History</button></div><div className="signal-history-actions"><button className="signal-export" onClick={exportSnapshot}><Download size={14}/> Export Current Signal</button></div></div>
      {historyStats ? <>
        <div className="signal-kpi-grid">
          <Metric label="Closed Outcomes" value={historyStats.closed_trades ?? 0} detail="TP1 / SL resolved signals"/>
          <Metric label="Measured Win Rate" value={historyStats.win_rate_percent == null ? '—' : historyStats.win_rate_percent + '%'} detail="Closed outcomes only"/>
          <Metric label="Net Price Points" value={historyStats.closed_trades ? Number(historyStats.net_points || 0).toFixed(2) : '—'} detail="Not account-currency P/L"/>
          <Metric label="Pending Setups" value={historyStats.pending ?? 0} detail="Awaiting later completed candles"/>
        </div>
        {historyItems.length ? <div className="signal-history-list">{historyItems.map(item => <div className="data-row" key={item.id}><span>{item.direction} · {item.timeframe} · {item.candle_time ? new Date(item.candle_time).toLocaleString() : '—'}</span><b className={item.outcome === 'win' ? 'green' : item.outcome === 'loss' ? 'red' : ''}>{String(item.outcome || 'unknown').toUpperCase()} · {item.pnl_points == null ? '—' : Number(item.pnl_points).toFixed(2) + ' pts'}</b></div>)}</div> : <div className="empty-state"><Clock3 size={20}/><strong>No signal assessments recorded for this filter yet</strong><p>New completed-candle assessments will appear here. No sample trades are generated.</p></div>}
      </> : <div className="empty-state"><Clock3 size={20}/><strong>Signal history unavailable</strong><p>Check that the backend is running and the signal-history API is reachable.</p></div>}
    </section>
    <div className="signal-bottom-note"><AlertTriangle size={14}/> Performance uses recorded TP1/SL outcomes only; win rate remains blank until at least one setup closes. Calendar status: {calendarInfo?.provider || 'provider not configured'} · {calendarInfo?.status || 'unknown'}. <span>Signal only · no orders</span></div>
  </div>
}
