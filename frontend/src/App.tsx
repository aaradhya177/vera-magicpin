import { useEffect, useMemo, useState } from 'react'
import {
  Activity, ArrowUpRight, BellRing, Bot, Boxes, CheckCircle2, ChevronRight,
  CircleGauge, Clock3, FlaskConical, Gauge, KeyRound, LogOut, Menu,
  MessageSquareText, Play, RefreshCw, Search, Send, ShieldCheck, Sparkles,
  UserRound, UsersRound, X, Zap,
} from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, post, setCsrf } from './api'

type Page = 'overview' | 'contexts' | 'triggers' | 'sandbox' | 'conversations' | 'evaluations'
type Session = { authenticated: boolean; username: string; csrf_token: string }
type Overview = {
  contexts: Record<string, number>; actions: number; suppressions: number; conversations: number
  model: { calls: number; success_rate: number; avg_latency_ms: number }
  evaluations: Array<{ id: number; scenario: string; status: string; score: number; created_at: string }>
}
type ContextItem = { scope: string; context_id: string; version: number; payload: Record<string, any>; stored_at: string }
type TriggerItem = { trigger_id: string; eligible: boolean; reason: string; trigger: Record<string, any>; merchant?: Record<string, any> }
type Conversation = { id: string; merchant_id: string; customer_id?: string; trigger_id: string; status: string; updated_at: string }

const nav: Array<{ id: Page; label: string; description: string; icon: typeof Activity }> = [
  { id: 'overview', label: 'Overview', description: 'Service health and outreach performance', icon: CircleGauge },
  { id: 'contexts', label: 'Contexts', description: 'Current merchant intelligence and source data', icon: Boxes },
  { id: 'triggers', label: 'Triggers', description: 'Eligibility decisions and proactive outreach queue', icon: BellRing },
  { id: 'sandbox', label: 'Composer', description: 'Preview validated model and fallback messages', icon: Sparkles },
  { id: 'conversations', label: 'Conversations', description: 'Review active threads, intents, and decisions', icon: MessageSquareText },
  { id: 'evaluations', label: 'Evaluations', description: 'Run focused product quality checks', icon: FlaskConical },
]

const chartColors = ['#176f66', '#347c98', '#d15462', '#bf7b2c']

function Login({ onLogin }: { onLogin: (session: Session) => void }) {
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const session = await post<Session>('/api/admin/login', { username, password })
      setCsrf(session.csrf_token)
      onLogin(session)
    } catch {
      setError('The username or password is incorrect.')
    } finally {
      setBusy(false)
    }
  }

  return <main className="login-shell">
    <section className="login-panel">
      <div className="brand-lockup"><span className="brand-mark">V</span><div><strong>Vera</strong><small>Merchant intelligence</small></div></div>
      <div className="login-copy">
        <span className="eyebrow">Secure workspace</span>
        <h1>Welcome back</h1>
        <p>Sign in to manage merchant outreach, inspect decisions, and evaluate live conversations.</p>
      </div>
      <form onSubmit={submit}>
        <label>Username<div className="field-with-icon"><UserRound /><input value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" /></div></label>
        <label>Password<div className="field-with-icon"><KeyRound /><input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" autoFocus /></div></label>
        {error && <div className="form-error" role="alert">{error}</div>}
        <button className="primary wide" disabled={busy}>{busy ? <RefreshCw className="spin" /> : <ShieldCheck />} Sign in securely</button>
      </form>
      <p className="login-footnote"><ShieldCheck /> Protected internal operations access</p>
    </section>
    <aside className="login-visual" aria-hidden="true">
      <div className="visual-topline"><span><span className="status-dot" /> Vera is operational</span><small>Structured generation</small></div>
      <div className="conversation-preview">
        <div className="preview-heading"><span className="preview-label">LIVE COMPOSITION</span><span className="preview-time">12 ms decision</span></div>
        <div className="message incoming">Profile views rose 28% this week. Want one action to convert that interest?</div>
        <div className="message outgoing">Yes, draft it around our weekday offer.</div>
        <div className="decision"><CheckCircle2 /> Intent accepted - moving to action</div>
      </div>
      <div className="visual-stats"><div><strong>255</strong><span>Contexts ready</span></div><div><strong>100%</strong><span>Policy checked</span></div><div><strong>&lt;10s</strong><span>Bounded response</span></div></div>
    </aside>
  </main>
}

function Header({ item, menu, onMenu }: { item: (typeof nav)[number]; menu: boolean; onMenu: () => void }) {
  const Icon = item.icon
  return <header className="topbar">
    <button className="icon-button mobile-only" aria-label={menu ? 'Close navigation' : 'Open navigation'} onClick={onMenu}>{menu ? <X /> : <Menu />}</button>
    <div className="page-identity"><span className="page-icon"><Icon /></span><div><h1>{item.label}</h1><p>{item.description}</p></div></div>
    <div className="live-status"><span className="status-dot" /><div><strong>Service live</strong><small>All systems normal</small></div></div>
  </header>
}

function Metric({ label, value, detail, icon: Icon, tone }: { label: string; value: string | number; detail: string; icon: typeof Activity; tone: string }) {
  return <article className={`metric tone-${tone}`}>
    <div className="metric-head"><span>{label}</span><i><Icon /></i></div>
    <strong>{value}</strong>
    <small>{detail}</small>
  </article>
}

function OverviewPage() {
  const [data, setData] = useState<Overview | null>(null)
  const [error, setError] = useState('')
  const load = () => { setError(''); api<Overview>('/api/admin/overview').then(setData).catch(e => setError(e.message)) }
  useEffect(() => { void load() }, [])
  if (!data) return <State error={error} onRetry={load} />
  const totalContexts = Object.values(data.contexts).reduce((a, b) => a + b, 0)
  const chart = Object.entries(data.contexts).map(([name, value]) => ({ name: humanize(name), value }))
  return <div className="page-stack">
    <section className="metrics-grid">
      <Metric label="Contexts loaded" value={totalContexts} detail="Current source versions" icon={Boxes} tone="green" />
      <Metric label="Conversations" value={data.conversations} detail={`${data.actions} outbound actions`} icon={MessageSquareText} tone="blue" />
      <Metric label="Model success" value={`${data.model.success_rate}%`} detail={`${data.model.calls} recent calls`} icon={Sparkles} tone="rose" />
      <Metric label="Average latency" value={`${data.model.avg_latency_ms} ms`} detail="Successful generations" icon={Zap} tone="gold" />
    </section>
    <section className="content-grid two-one">
      <div className="panel"><PanelHead title="Context inventory" subtitle="Current records available to the composer" meta={`${totalContexts} total`} /><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><BarChart data={chart} barSize={34}><CartesianGrid stroke="#e8ece9" vertical={false} /><XAxis dataKey="name" axisLine={false} tickLine={false} /><YAxis allowDecimals={false} axisLine={false} tickLine={false} /><Tooltip cursor={{ fill: '#f3f6f4' }} contentStyle={{ borderRadius: 6, borderColor: '#dce2de', boxShadow: '0 10px 30px rgba(28,35,31,.1)' }} /><Bar dataKey="value" radius={[4, 4, 0, 0]}>{chart.map((entry, index) => <Cell key={entry.name} fill={chartColors[index % chartColors.length]} />)}</Bar></BarChart></ResponsiveContainer></div></div>
      <div className="panel"><PanelHead title="System posture" subtitle="Guardrails applied before generation" meta="Protected" /><div className="posture-list"><Posture icon={ShieldCheck} title="Consent gate" text={`${data.suppressions} active suppression records`} tone="green" /><Posture icon={Bot} title="Fallback ready" text="Deterministic category templates" tone="blue" /><Posture icon={Clock3} title="Bounded runtime" text="Timeout and schema validation" tone="gold" /></div></div>
    </section>
    <div className="panel table-panel"><PanelHead title="Recent evaluations" subtitle="Latest internal verification runs" meta={`${data.evaluations.length} runs`} />{data.evaluations.length ? <table className="responsive-table"><thead><tr><th>Scenario</th><th>Status</th><th>Score</th><th>Run at</th></tr></thead><tbody>{data.evaluations.map(e => <tr key={e.id}><td data-label="Scenario" className="strong">{humanize(e.scenario)}</td><td data-label="Status"><Badge state={e.status} /></td><td data-label="Score" className="number score-cell">{e.score}</td><td data-label="Run at">{formatDate(e.created_at)}</td></tr>)}</tbody></table> : <Empty title="No evaluation history" text="Run a scenario from the Evaluations workspace to create the first result." icon={FlaskConical} />}</div>
  </div>
}

function ContextsPage() {
  const [items, setItems] = useState<ContextItem[]>([])
  const [scope, setScope] = useState('')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<ContextItem | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  useEffect(() => {
    setLoading(true); setError('')
    api<{items: ContextItem[]}>(`/api/admin/contexts?scope=${scope}&search=${encodeURIComponent(search)}`).then(r => setItems(r.items)).catch(e => setError(e.message)).finally(() => setLoading(false))
  }, [scope, search])
  return <div className="page-stack">
    <div className="toolbar"><div className="search"><Search /><input aria-label="Search context ID" placeholder="Search context ID" value={search} onChange={e => setSearch(e.target.value)} />{search && <button aria-label="Clear search" onClick={() => setSearch('')}><X /></button>}</div><div className="segmented" aria-label="Context scope">{['', 'category', 'merchant', 'customer', 'trigger'].map(x => <button className={scope === x ? 'active' : ''} onClick={() => setScope(x)} key={x}>{x || 'All'}</button>)}</div></div>
    <div className="panel table-panel"><PanelHead title="Context explorer" subtitle="Atomic versions currently used by the service" meta={loading ? 'Loading' : `${items.length} records`} />{loading ? <State /> : error ? <State error={error} /> : items.length ? <table className="responsive-table"><thead><tr><th>Scope</th><th>Context ID</th><th>Version</th><th>Stored</th><th><span className="sr-only">Inspect</span></th></tr></thead><tbody>{items.map(item => <tr key={`${item.scope}:${item.context_id}`}><td data-label="Scope"><span className={`scope scope-${item.scope}`}>{item.scope}</span></td><td data-label="Context ID" className="strong mono-id">{item.context_id}</td><td data-label="Version" className="number">v{item.version}</td><td data-label="Stored">{formatDate(item.stored_at)}</td><td className="row-action"><button className="icon-button" aria-label={`Inspect ${item.context_id}`} onClick={() => setSelected(item)}><ChevronRight /></button></td></tr>)}</tbody></table> : <Empty title="No matching contexts" text="Adjust the scope or search term to broaden the results." icon={Search} />}</div>
    {selected && <Drawer eyebrow="Context inspector" title={selected.context_id} onClose={() => setSelected(null)}><div className="drawer-meta"><span className={`scope scope-${selected.scope}`}>{selected.scope}</span><span>Version {selected.version}</span><span>{formatDate(selected.stored_at)}</span></div><CodeBlock value={selected.payload} /></Drawer>}
  </div>
}

function TriggersPage() {
  const [items, setItems] = useState<TriggerItem[]>([])
  const [selected, setSelected] = useState<TriggerItem | null>(null)
  const [busy, setBusy] = useState('')
  const [filter, setFilter] = useState<'all' | 'eligible' | 'suppressed'>('all')
  const [notice, setNotice] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const load = () => api<{items: TriggerItem[]}>('/api/admin/triggers').then(r => setItems(r.items))
  useEffect(() => { void load() }, [])
  const visible = useMemo(() => items.filter(item => filter === 'all' || (filter === 'eligible' ? item.eligible : !item.eligible)), [items, filter])
  async function run(item: TriggerItem) {
    setBusy(item.trigger_id); setNotice(null)
    try {
      const result: any = await post('/api/admin/ticks', { now: new Date().toISOString(), available_triggers: [item.trigger_id] })
      setNotice({ type: 'success', text: result?.actions?.length ? 'Outbound action generated successfully.' : 'Tick completed with no outbound action.' })
      await load()
    } catch (error: any) {
      setNotice({ type: 'error', text: error.message || 'The trigger could not be run.' })
    } finally { setBusy('') }
  }
  const eligible = items.filter(x => x.eligible).length
  return <div className="page-stack">
    <div className="toolbar toolbar-summary"><div><strong>{eligible} eligible</strong><span>{items.length - eligible} currently suppressed</span></div><div className="segmented"><button className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')}>All</button><button className={filter === 'eligible' ? 'active' : ''} onClick={() => setFilter('eligible')}>Eligible</button><button className={filter === 'suppressed' ? 'active' : ''} onClick={() => setFilter('suppressed')}>Suppressed</button></div></div>
    {notice && <Notice type={notice.type} text={notice.text} onClose={() => setNotice(null)} />}
    <div className="panel table-panel"><PanelHead title="Trigger queue" subtitle="Ranked outreach opportunities and eligibility decisions" meta={`${visible.length} shown`} />{visible.length ? <table className="responsive-table"><thead><tr><th>Trigger</th><th>Merchant</th><th>Urgency</th><th>Decision</th><th><span className="sr-only">Run</span></th></tr></thead><tbody>{visible.map(item => <tr key={item.trigger_id}><td data-label="Trigger"><button className="text-button" onClick={() => setSelected(item)}>{humanize(item.trigger?.kind || item.trigger_id)}</button><small className="cell-sub">{item.trigger_id}</small></td><td data-label="Merchant"><span className="merchant-cell"><i>{initials(item.merchant?.identity?.name || '?')}</i>{item.merchant?.identity?.name || 'Unavailable'}</span></td><td data-label="Urgency"><span className="urgency">{item.trigger?.urgency || 0}</span></td><td data-label="Decision"><Badge state={item.eligible ? 'eligible' : 'suppressed'} label={item.eligible ? 'Eligible' : item.reason} /></td><td className="row-action"><button className="icon-button run-button" aria-label={`Run ${item.trigger_id}`} disabled={!item.eligible || busy === item.trigger_id} onClick={() => run(item)}>{busy === item.trigger_id ? <RefreshCw className="spin" /> : <Play />}</button></td></tr>)}</tbody></table> : <Empty title="No triggers in this view" text="Change the eligibility filter or load trigger contexts." icon={BellRing} />}</div>
    {selected && <Drawer eyebrow="Decision inspector" title={selected.trigger_id} onClose={() => setSelected(null)}><div className={`decision-banner ${selected.eligible ? '' : 'danger'}`}><span>{selected.eligible ? <CheckCircle2 /> : <ShieldCheck />}</span><div><strong>{selected.eligible ? 'Eligible to send' : 'Suppressed'}</strong><p>{selected.reason}</p></div></div><CodeBlock value={selected.trigger} /></Drawer>}
  </div>
}

function SandboxPage() {
  const [contexts, setContexts] = useState<ContextItem[]>([])
  const [merchant, setMerchant] = useState('')
  const [trigger, setTrigger] = useState('')
  const [result, setResult] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { api<{items: ContextItem[]}>('/api/admin/contexts?limit=500').then(r => setContexts(r.items)).catch(e => setError(e.message)) }, [])
  const merchants = useMemo(() => contexts.filter(x => x.scope === 'merchant'), [contexts])
  const triggers = useMemo(() => contexts.filter(x => x.scope === 'trigger' && (!merchant || x.payload?.merchant_id === merchant)), [contexts, merchant])
  const merchantName = merchants.find(x => x.context_id === merchant)?.payload?.identity?.name
  async function compose() {
    setBusy(true); setError(''); setResult(null)
    try { setResult(await post('/api/admin/sandbox', { merchant_id: merchant, trigger_id: trigger, use_gemini: true })) }
    catch (e: any) { setError(e.message || 'Composition failed.') }
    finally { setBusy(false) }
  }
  return <div className="page-stack">
    <section className="composer-controls panel"><PanelHead title="Composition sandbox" subtitle="Generate against the exact selected context" meta="Safe preview" /><div className="control-row"><label>Merchant<select value={merchant} onChange={e => { setMerchant(e.target.value); setTrigger(''); setResult(null) }}><option value="">Select merchant</option>{merchants.map(x => <option key={x.context_id} value={x.context_id}>{x.payload?.identity?.name ? `${x.payload.identity.name} - ${x.context_id}` : x.context_id}</option>)}</select></label><label>Eligible trigger<select value={trigger} onChange={e => { setTrigger(e.target.value); setResult(null) }} disabled={!merchant}><option value="">{merchant ? 'Select trigger' : 'Select a merchant first'}</option>{triggers.map(x => <option key={x.context_id} value={x.context_id}>{humanize(x.payload?.kind || x.context_id)}</option>)}</select></label><button className="primary" disabled={!merchant || !trigger || busy} onClick={compose}>{busy ? <RefreshCw className="spin" /> : <Sparkles />} Compose</button></div>{merchant && <div className="selection-strip"><span><UsersRound /> {merchantName || merchant}</span><ChevronRight /><span><BellRing /> {trigger ? humanize(triggers.find(x => x.context_id === trigger)?.payload?.kind || trigger) : 'Choose trigger'}</span><ChevronRight /><span><ShieldCheck /> Validation</span></div>}</section>
    {error && <Notice type="error" text={error} onClose={() => setError('')} />}
    {result ? <section className="compare-grid"><MessageCard title="Gemini output" source={result.model ? (result.model.valid ? 'Validated' : 'Rejected') : 'Unavailable'} body={result.model?.body || 'Gemini was unavailable. The deterministic fallback remains ready.'} rationale={result.model?.rationale || result.diagnostic?.error} icon={Sparkles} /><MessageCard title="Deterministic fallback" source="Ready" body={result.fallback.body} rationale={result.fallback.rationale} icon={ShieldCheck} /></section> : <div className="panel"><Empty title="Ready to compose" text="Select a merchant and one of its triggers to compare both generation paths." icon={Sparkles} /></div>}
  </div>
}

function ConversationsPage() {
  const [items, setItems] = useState<Conversation[]>([])
  const [detail, setDetail] = useState<any>(null)
  const [reply, setReply] = useState('')
  const [sending, setSending] = useState(false)
  const [filter, setFilter] = useState('all')
  const [error, setError] = useState('')
  useEffect(() => { api<{items: Conversation[]}>('/api/admin/conversations').then(r => setItems(r.items)).catch(e => setError(e.message)) }, [])
  const visible = items.filter(x => filter === 'all' || x.status === filter)
  async function open(id: string) { try { setDetail(await api(`/api/admin/conversations/${id}`)) } catch (e: any) { setError(e.message) } }
  async function sendReply() {
    if (!reply.trim()) return
    setSending(true); setError('')
    try { await post(`/api/admin/conversations/${detail.conversation.id}/reply`, { message: reply }); setReply(''); await open(detail.conversation.id) }
    catch (e: any) { setError(e.message || 'Reply could not be processed.') }
    finally { setSending(false) }
  }
  return <div className="page-stack">
    <div className="toolbar toolbar-summary"><div><strong>{items.length} conversations</strong><span>{items.filter(x => x.status !== 'ended').length} require monitoring</span></div><div className="segmented"><button className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')}>All</button><button className={filter === 'active' ? 'active' : ''} onClick={() => setFilter('active')}>Active</button><button className={filter === 'ended' ? 'active' : ''} onClick={() => setFilter('ended')}>Ended</button></div></div>
    {error && <Notice type="error" text={error} onClose={() => setError('')} />}
    <div className="panel table-panel"><PanelHead title="Conversation inbox" subtitle="Recent merchant and customer threads" meta={`${visible.length} shown`} />{visible.length ? <table className="responsive-table"><thead><tr><th>Conversation</th><th>Recipient</th><th>Trigger</th><th>Status</th><th>Updated</th><th><span className="sr-only">Open</span></th></tr></thead><tbody>{visible.map(c => <tr key={c.id}><td data-label="Conversation" className="strong mono-id">{c.id}</td><td data-label="Recipient">{c.customer_id || c.merchant_id}</td><td data-label="Trigger">{humanize(c.trigger_id)}</td><td data-label="Status"><Badge state={c.status} /></td><td data-label="Updated">{formatDate(c.updated_at)}</td><td className="row-action"><button aria-label={`Open ${c.id}`} className="icon-button" onClick={() => open(c.id)}><ChevronRight /></button></td></tr>)}</tbody></table> : <Empty title="No conversations in this view" text="Run an eligible trigger to begin a new conversation." icon={MessageSquareText} />}</div>
    {detail && <Drawer eyebrow="Conversation" title={detail.conversation.id} onClose={() => setDetail(null)}><div className="conversation-summary"><div><span>Recipient</span><strong>{detail.conversation.customer_id || detail.conversation.merchant_id}</strong></div><div><span>Status</span><Badge state={detail.conversation.status} /></div><div><span>Turns</span><strong>{detail.turns.length}</strong></div></div><div className="thread">{detail.turns.map((t: any) => <div key={t.id} className={`thread-turn ${t.role === 'vera' ? 'vera' : 'recipient'}`}><div className="turn-label"><span>{t.role}</span>{t.intent && <Badge state={t.intent} />}</div><p>{t.body}</p>{t.rationale && <small>{t.rationale}</small>}</div>)}</div>{detail.conversation.status !== 'ended' && <div className="reply-composer"><input aria-label="Simulate a merchant reply" placeholder="Simulate a merchant reply" value={reply} onChange={e => setReply(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') void sendReply() }} /><button className="primary" disabled={sending || !reply.trim()} onClick={sendReply}>{sending ? <RefreshCw className="spin" /> : <Send />} Send</button></div>}</Drawer>}
  </div>
}

function EvaluationsPage() {
  const [result, setResult] = useState<any>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const scenarios = [
    { id: 'warmup', title: 'Warmup contract', text: 'Checks base context counts.', icon: Boxes },
    { id: 'proactive', title: 'Proactive message', text: 'Scores the latest outbound action.', icon: BellRing },
    { id: 'auto_reply', title: 'Auto-reply handling', text: 'Tracks graceful backoff behavior.', icon: Clock3 },
    { id: 'intent_transition', title: 'Intent transition', text: 'Checks action routing after acceptance.', icon: ArrowUpRight },
    { id: 'hostile', title: 'Hostile and off-topic', text: 'Checks boundaries and clean exits.', icon: ShieldCheck },
  ]
  async function run(id: string) {
    setBusy(id); setError('')
    try { setResult(await post('/api/admin/evaluations', { scenario: id })) }
    catch (e: any) { setError(e.message || 'Evaluation failed.') }
    finally { setBusy('') }
  }
  return <div className="page-stack">
    {error && <Notice type="error" text={error} onClose={() => setError('')} />}
    <div className="evaluation-grid">{scenarios.map(s => { const Icon = s.icon; return <article className="evaluation-card" key={s.id}><span className="evaluation-icon"><Icon /></span><div><strong>{s.title}</strong><p>{s.text}</p></div><button className="secondary" onClick={() => run(s.id)} disabled={!!busy}>{busy === s.id ? <RefreshCw className="spin" /> : <Play />} Run evaluation</button></article> })}</div>
    {result && <div className="panel result-panel"><PanelHead title={`${humanize(result.scenario)} result`} subtitle={`Completed evaluation run #${result.id}`} meta={<Badge state={result.status} />} /><div className="result-overview"><div className="result-score"><strong>{result.score}</strong><span>Overall score</span></div><div className="score-track"><span style={{ width: `${Math.max(0, Math.min(100, result.score))}%` }} /></div></div><CodeBlock value={result.details} /></div>}
  </div>
}

function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [checking, setChecking] = useState(true)
  const [page, setPage] = useState<Page>('overview')
  const [menu, setMenu] = useState(false)
  useEffect(() => { api<Session>('/api/admin/session').then(s => { setCsrf(s.csrf_token); setSession(s) }).catch(() => {}).finally(() => setChecking(false)) }, [])
  if (checking) return <div className="splash"><span className="brand-mark">V</span></div>
  if (!session) return <Login onLogin={setSession} />
  const current = nav.find(n => n.id === page)!
  async function logout() { await post('/api/admin/logout', {}); setSession(null) }
  return <div className="app-shell">
    {menu && <button className="nav-scrim" aria-label="Close navigation" onClick={() => setMenu(false)} />}
    <aside className={`sidebar ${menu ? 'open' : ''}`}>
      <div className="brand-lockup"><span className="brand-mark">V</span><div><strong>Vera</strong><small>Operations</small></div></div>
      <span className="nav-label">Workspace</span>
      <nav>{nav.map(item => { const Icon = item.icon; return <button aria-current={page === item.id ? 'page' : undefined} className={page === item.id ? 'active' : ''} key={item.id} onClick={() => { setPage(item.id); setMenu(false) }}><span><Icon /></span>{item.label}</button> })}</nav>
      <div className="environment"><span className="status-dot" /><div><strong>Production ready</strong><small>Protected admin surface</small></div></div>
      <div className="sidebar-foot"><div className="admin-chip"><span>{session.username.charAt(0).toUpperCase()}</span><div><strong>{session.username}</strong><small>Administrator</small></div></div><button className="icon-button inverse" aria-label="Sign out" onClick={logout}><LogOut /></button></div>
    </aside>
    <div className="workspace"><Header item={current} menu={menu} onMenu={() => setMenu(!menu)} /><main className="content">{page === 'overview' && <OverviewPage />}{page === 'contexts' && <ContextsPage />}{page === 'triggers' && <TriggersPage />}{page === 'sandbox' && <SandboxPage />}{page === 'conversations' && <ConversationsPage />}{page === 'evaluations' && <EvaluationsPage />}</main></div>
  </div>
}

function PanelHead({ title, subtitle, meta }: { title: string; subtitle: string; meta?: React.ReactNode }) { return <div className="panel-head"><div><h2>{title}</h2><p>{subtitle}</p></div>{meta && <div className="panel-meta">{meta}</div>}</div> }
function Posture({ icon: Icon, title, text, tone }: { icon: typeof Activity; title: string; text: string; tone: string }) { return <div className="posture"><span className={`tone-${tone}`}><Icon /></span><div><strong>{title}</strong><small>{text}</small></div><CheckCircle2 className="posture-check" /></div> }
function State({ error, onRetry }: { error?: string; onRetry?: () => void }) { return <div className="state"><span className={`state-icon ${error ? 'error' : ''}`}>{error ? <ShieldCheck /> : <RefreshCw className="spin" />}</span><strong>{error ? 'Unable to load this view' : 'Loading current state...'}</strong>{error && <p>{error}</p>}{error && onRetry && <button className="secondary" onClick={onRetry}><RefreshCw /> Retry</button>}</div> }
function Empty({ title, text, icon: Icon }: { title: string; text: string; icon: typeof Activity }) { return <div className="empty"><span><Icon /></span><strong>{title}</strong><p>{text}</p></div> }
function Badge({ state, label }: { state: string; label?: string }) { return <span className={`badge badge-${state}`}>{label || humanize(state)}</span> }
function Notice({ type, text, onClose }: { type: 'success' | 'error'; text: string; onClose: () => void }) { return <div className={`notice notice-${type}`} role="status">{type === 'success' ? <CheckCircle2 /> : <ShieldCheck />}<span>{text}</span><button aria-label="Dismiss" onClick={onClose}><X /></button></div> }
function Drawer({ eyebrow, title, children, onClose }: { eyebrow: string; title: string; children: React.ReactNode; onClose: () => void }) { return <div className="drawer-backdrop" onClick={onClose}><aside className="drawer" role="dialog" aria-modal="true" aria-label={title} onClick={e => e.stopPropagation()}><header><div><span className="eyebrow">{eyebrow}</span><h2>{title}</h2></div><button className="icon-button" aria-label="Close inspector" onClick={onClose}><X /></button></header><div className="drawer-body">{children}</div></aside></div> }
function MessageCard({ title, source, body, rationale, icon: Icon }: { title: string; source: string; body: string; rationale?: string; icon: typeof Activity }) { return <article className="message-card"><header><div><span><Icon /></span><h2>{title}</h2></div><Badge state={source === 'Validated' || source === 'Ready' ? 'eligible' : 'suppressed'} label={source} /></header><div className="wa-message">{body}</div>{rationale && <footer><strong>Decision rationale</strong><p>{rationale}</p></footer>}</article> }
function CodeBlock({ value }: { value: unknown }) { return <pre>{JSON.stringify(value, null, 2)}</pre> }
function humanize(value: string) { return value.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase()) }
function formatDate(value: string) { return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) }
function initials(value: string) { return value.split(/\s+/).slice(0, 2).map(x => x.charAt(0)).join('').toUpperCase() }

export default App
