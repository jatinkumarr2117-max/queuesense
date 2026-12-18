import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import {
  Activity, AlertCircle, ArrowRight, Bell, CheckCircle2, Clock3,
  HeartPulse, LayoutDashboard, LogIn, LogOut, Menu, RefreshCw,
  ShieldCheck, Stethoscope, Users, X, Building2, UserRound,
  ClipboardList, Settings, Play, Check, Phone, Ticket, MessageSquare,
} from 'lucide-react'
import api, { errorMessage } from './api'
import './App.css'

type Page = 'Dashboard' | 'Patient Intake' | 'Patient Queue' | 'Patient Tracking' | 'Venue Controls' | 'Safety Rules' | 'Model Evaluation'
type Venue = { id: string; name: string; status: string; is_open?: boolean | number; notice?: string; delay_min?: number; counters?: number; avg_service?: number }
type QueueSummary = { venue_id: string; name: string; status: string; notice: string; delay_min: number; waiting: number; serving: number; counters: number }
type QueueToken = { id: string | number; number: number; name: string; phone: string; priority: number; travel_min: number; status: string; joined_at: string; called_at?: string | null }
type StaffQueue = { venue: Venue; tokens: QueueToken[] }
type PatientStatus = { token_id: string | number; number: number; name: string; venue_name: string; status: string; people_ahead: number; estimated_wait_min: number; now_serving: number | null; notice: string; delay_min: number }
type PatientSession = { tokenId: string; accessKey: string; number: number; name: string; venueId: string; venueName: string }
type Message = { id: number; text: string; kind: string; created_at: string }

const pages: { section: string; items: { name: Page; icon: typeof LayoutDashboard }[] }[] = [
  { section: 'WORKSPACE', items: [{ name: 'Dashboard', icon: LayoutDashboard }, { name: 'Patient Intake', icon: ClipboardList }, { name: 'Patient Queue', icon: Users }, { name: 'Patient Tracking', icon: Ticket }] },
  { section: 'OPERATIONS', items: [{ name: 'Venue Controls', icon: Settings }, { name: 'Safety Rules', icon: ShieldCheck }, { name: 'Model Evaluation', icon: Activity }] },
]
const descriptions: Record<Page, string> = {
  Dashboard: 'Live outpatient department operations and queue overview.',
  'Patient Intake': 'Register a patient and issue a queue token.',
  'Patient Queue': 'View and manage the active hospital queue.',
  'Patient Tracking': 'Track a patient token using its secure access key.',
  'Venue Controls': 'Manage venue availability, notices and waiting-time delay.',
  'Safety Rules': 'Operational safety boundaries and human oversight.',
  'Model Evaluation': 'What is currently available for model evaluation in this build.',
}
const readPatients = (): PatientSession[] => {
  try { return JSON.parse(localStorage.getItem('qs_patient_sessions') || '[]') as PatientSession[] } catch { return [] }
}

function App() {
  const [page, setPage] = useState<Page>('Dashboard')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [venues, setVenues] = useState<Venue[]>([])
  const [venueId, setVenueId] = useState('')
  const [summary, setSummary] = useState<QueueSummary | null>(null)
  const [staffQueue, setStaffQueue] = useState<StaffQueue | null>(null)
  const [staffToken, setStaffToken] = useState(localStorage.getItem('qs_staff_token') || '')
  const [staffRole, setStaffRole] = useState<'staff' | 'admin'>(localStorage.getItem('qs_staff_role') === 'admin' ? 'admin' : 'staff')
  const [loginPassword, setLoginPassword] = useState('')
  const [loginBusy, setLoginBusy] = useState(false)
  const [patients, setPatients] = useState<PatientSession[]>(readPatients)
  const [activePatient, setActivePatient] = useState<PatientSession | null>(null)
  const [patientStatus, setPatientStatus] = useState<PatientStatus | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [formName, setFormName] = useState('')
  const [formPhone, setFormPhone] = useState('')
  const [travelMin, setTravelMin] = useState('15')
  const [notice, setNotice] = useState('')
  const [delay, setDelay] = useState('0')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const selectedVenue = useMemo(() => venues.find(v => v.id === venueId) || null, [venues, venueId])
  const waitingTokens = staffQueue?.tokens.filter(t => t.status === 'waiting') || []
  const servingTokens = staffQueue?.tokens.filter(t => t.status === 'serving') || []

  const loadVenues = useCallback(async () => {
    const response = await api.get<Venue[]>('/venues')
    const list = Array.isArray(response.data) ? response.data : []
    setVenues(list)
    setVenueId(current => current && list.some(v => v.id === current) ? current : (list[0]?.id || ''))
  }, [])

  const loadQueue = useCallback(async (id = venueId) => {
    if (!id) return
    const [publicResult, staffResult] = await Promise.all([
      api.get<QueueSummary>('/queue/' + encodeURIComponent(id)),
      staffToken ? api.get<StaffQueue>('/staff/queue/' + encodeURIComponent(id)).catch(() => null) : Promise.resolve(null),
    ])
    setSummary(publicResult.data)
    if (staffResult) setStaffQueue(staffResult.data)
    else setStaffQueue(null)
  }, [venueId, staffToken])

  const loadPatient = useCallback(async (session: PatientSession) => {
    const headers = { Authorization: 'Bearer ' + session.accessKey }
    const [statusResult, messagesResult] = await Promise.all([
      api.get<PatientStatus>('/status/' + encodeURIComponent(session.tokenId), { headers }),
      api.get<Message[]>('/messages/' + encodeURIComponent(session.tokenId), { headers }),
    ])
    setPatientStatus(statusResult.data)
    setMessages(Array.isArray(messagesResult.data) ? messagesResult.data : [])
  }, [])

  const refreshAll = useCallback(async () => {
    setError('')
    try {
      await loadVenues()
      if (venueId) await loadQueue(venueId)
      if (activePatient) await loadPatient(activePatient)
    } catch (e) { setError(errorMessage(e)) }
    finally { setLoading(false) }
  }, [loadVenues, loadQueue, loadPatient, venueId, activePatient])

  useEffect(() => {
    let alive = true
    api.get<Venue[]>('/venues')
      .then(r => { if (alive) { const list = Array.isArray(r.data) ? r.data : []; setVenues(list); setVenueId(current => current || list[0]?.id || '') } })
      .catch(e => { if (alive) setError(errorMessage(e)) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [])

  useEffect(() => {
    if (!venueId) return
    let alive = true
    const run = async () => {
      try {
        const pub = await api.get<QueueSummary>('/queue/' + encodeURIComponent(venueId))
        if (!alive) return
        setSummary(pub.data)
        if (staffToken) {
          const staff = await api.get<StaffQueue>('/staff/queue/' + encodeURIComponent(venueId))
          if (alive) setStaffQueue(staff.data)
        } else setStaffQueue(null)
      } catch (e) { if (alive) setError(errorMessage(e)) }
    }
    void run()
    const timer = window.setInterval(run, 15000)
    return () => { alive = false; window.clearInterval(timer) }
  }, [venueId, staffToken])

  useEffect(() => {
    if (!activePatient) return
    let alive = true
    const run = async () => {
      try {
        const headers = { Authorization: 'Bearer ' + activePatient.accessKey }
        const [s, m] = await Promise.all([
          api.get<PatientStatus>('/status/' + encodeURIComponent(activePatient.tokenId), { headers }),
          api.get<Message[]>('/messages/' + encodeURIComponent(activePatient.tokenId), { headers }),
        ])
        if (alive) { setPatientStatus(s.data); setMessages(Array.isArray(m.data) ? m.data : []) }
      } catch (e) { if (alive) setError(errorMessage(e)) }
    }
    void run()
    const timer = window.setInterval(run, 15000)
    return () => { alive = false; window.clearInterval(timer) }
  }, [activePatient])

  const navigate = (next: Page) => { setPage(next); setSidebarOpen(false); setError(''); setSuccess('') }

  const login = async (event: FormEvent) => {
    event.preventDefault()
    setLoginBusy(true); setError(''); setSuccess('')
    try {
      const endpoint = staffRole === 'admin' ? '/auth/admin/login' : '/auth/staff/login'
      const response = await api.post<{ access_token: string }>(endpoint, { password: loginPassword })
      setStaffToken(response.data.access_token)
      localStorage.setItem('qs_staff_token', response.data.access_token)
      localStorage.setItem('qs_staff_role', staffRole)
      setLoginPassword('')
      setSuccess('Signed in successfully.')
      if (venueId) {
        const result = await api.get<StaffQueue>('/staff/queue/' + encodeURIComponent(venueId), { headers: { Authorization: 'Bearer ' + response.data.access_token } })
        setStaffQueue(result.data)
      }
    } catch (e) { setError(errorMessage(e)) }
    finally { setLoginBusy(false) }
  }

  const logout = () => {
    setStaffToken('')
    setStaffQueue(null)
    localStorage.removeItem('qs_staff_token')
    localStorage.removeItem('qs_staff_role')
    setSuccess('Signed out.')
  }

  const registerPatient = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!venueId) { setError('Select an open venue first.'); return }
    setBusy(true); setError(''); setSuccess('')
    try {
      const result = await api.post<{ token_id: string | number; access_key: string; number: number }>('/join', {
        venue_id: venueId, name: formName.trim(), phone: formPhone.trim(), priority: false, travel_min: Number(travelMin),
      })
      const session: PatientSession = {
        tokenId: String(result.data.token_id), accessKey: result.data.access_key, number: result.data.number,
        name: formName.trim(), venueId, venueName: selectedVenue?.name || 'Hospital',
      }
      const next = [session, ...patients.filter(p => p.tokenId !== session.tokenId)]
      setPatients(next); localStorage.setItem('qs_patient_sessions', JSON.stringify(next))
      setActivePatient(session); setFormName(''); setFormPhone('')
      setSuccess('Token created. Save your token number and access key securely.')
      navigate('Patient Tracking')
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  const choosePatient = (session: PatientSession) => { setActivePatient(session); setPatientStatus(null); setMessages([]); navigate('Patient Tracking') }

  const patientAction = async (action: 'confirm' | 'cancel') => {
    if (!activePatient) return
    setBusy(true); setError(''); setSuccess('')
    try {
      await api.post('/' + action + '/' + encodeURIComponent(activePatient.tokenId), {}, { headers: { Authorization: 'Bearer ' + activePatient.accessKey } })
      setSuccess(action === 'confirm' ? 'Your place in the queue is confirmed.' : 'Your token has been cancelled.')
      await loadPatient(activePatient)
      if (venueId) await loadQueue(venueId)
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  const callNext = async () => {
    if (!venueId) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const r = await api.post<{ message: string; called: { number: number; name: string } | null }>('/call-next/' + encodeURIComponent(venueId))
      setSuccess(r.data.called ? 'Called token #' + r.data.called.number + ' — ' + r.data.called.name : r.data.message)
      await loadQueue(venueId)
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  const finishToken = async (id: string | number) => {
    setBusy(true); setError(''); setSuccess('')
    try { await api.post('/finish/' + encodeURIComponent(String(id))); setSuccess('Service marked complete.'); await loadQueue(venueId) }
    catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  const updateVenue = async (field: 'status' | 'notice' | 'delay', value: string | number) => {
    if (!venueId) return
    setBusy(true); setError(''); setSuccess('')
    try {
      await api.post('/venues/' + encodeURIComponent(venueId) + '/' + field, { value })
      setSuccess('Venue setting updated.')
      await loadVenues()
      await loadQueue(venueId)
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  useEffect(() => { if (selectedVenue) { setNotice(selectedVenue.notice || ''); setDelay(String(selectedVenue.delay_min ?? 0)) } }, [selectedVenue])

  return (
    <div className="app-shell">
      <aside className={'sidebar ' + (sidebarOpen ? 'sidebar-open' : '')}>
        <div className="brand">
          <div className="brand-mark"><HeartPulse size={25} /></div>
          <div className="brand-text"><h1>Queue<span>Sense</span></h1><p>INTELLIGENT OPD QUEUE</p></div>
          <button className="mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close navigation"><X size={20} /></button>
        </div>
        <div className="hospital-card">
          <div className="hospital-icon"><Stethoscope size={19} /></div>
          <div><strong>{selectedVenue?.name || 'Hospital Workspace'}</strong><span>Outpatient Department</span></div>
          <Building2 size={15} />
        </div>
        <nav className="navigation">
          {pages.map(group => <div className="nav-group" key={group.section}>
            <p className="nav-heading">{group.section}</p>
            {group.items.map(item => { const Icon = item.icon; return <button key={item.name} className={'nav-item ' + (page === item.name ? 'active' : '')} onClick={() => navigate(item.name)} aria-current={page === item.name ? 'page' : undefined}><Icon size={18} /><span>{item.name}</span></button> })}
          </div>)}
        </nav>
        <div className="sidebar-bottom">
          <div className="human-review-card"><div className="review-icon"><ShieldCheck size={19} /></div><div><strong>Human oversight</strong><p>Queue priority and clinical decisions must be reviewed by qualified staff.</p></div></div>
          <div className="profile"><div className="profile-avatar">{staffToken ? staffRole === 'admin' ? 'A' : 'S' : 'Q'}</div><div className="profile-info"><strong>{staffToken ? (staffRole === 'admin' ? 'Administrator' : 'Staff session') : 'Public workspace'}</strong><span>{staffToken ? 'Authenticated' : 'Not signed in'}</span></div>{staffToken ? <button className="icon-button" onClick={logout} aria-label="Sign out"><LogOut size={17} /></button> : <LogIn size={17} />}</div>
        </div>
      </aside>
      {sidebarOpen && <button className="sidebar-overlay" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar" />}
      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left"><button className="menu-button" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu size={22} /></button><div className="breadcrumb"><span>Workspace</span><span className="breadcrumb-divider">/</span><strong>{page}</strong></div></div>
          <div className="topbar-right"><div className="system-status"><span className="status-dot" />{loading ? 'Connecting' : 'API connected'}</div><button className="icon-button" onClick={() => void refreshAll()} title="Refresh" aria-label="Refresh"><RefreshCw size={18} /></button><div className="topbar-date"><Building2 size={16} /><span>{selectedVenue?.name || 'QueueSense'}</span></div></div>
        </header>
        <div className="page-content">
          <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line" />CLINICAL OPERATIONS</div><h2>{page}</h2><p>{descriptions[page]}</p></div><div className="heading-actions"><select className="venue-select" value={venueId} onChange={e => setVenueId(e.target.value)} aria-label="Select venue">{venues.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></div></div>
          {error && <div className="notice-banner error-banner" role="alert"><AlertCircle size={18} />{error}<button onClick={() => setError('')} aria-label="Dismiss error"><X size={16} /></button></div>}
          {success && <div className="notice-banner success-banner" role="status"><CheckCircle2 size={18} />{success}<button onClick={() => setSuccess('')} aria-label="Dismiss message"><X size={16} /></button></div>}
          {page === 'Dashboard' && <Dashboard summary={summary} queue={staffQueue} loggedIn={!!staffToken} onNavigate={navigate} />}
          {page === 'Patient Intake' && <section className="panel form-panel"><PanelHeading icon={<UserRound size={19} />} title="New patient registration" subtitle="Create a queue token for the selected venue." /><form className="data-form" onSubmit={registerPatient}><label>Patient full name<input value={formName} onChange={e => setFormName(e.target.value)} minLength={2} maxLength={60} required placeholder="Enter patient name" /></label><label>Mobile number<input value={formPhone} onChange={e => setFormPhone(e.target.value)} minLength={7} maxLength={15} required inputMode="tel" placeholder="Phone number" /></label><label>Estimated travel time (minutes)<input type="number" min="0" max="180" value={travelMin} onChange={e => setTravelMin(e.target.value)} required /></label><div className="form-note"><ShieldCheck size={17} />The backend validates registration and issues a private patient access key. Keep that key confidential.</div><button className="primary-button" type="submit" disabled={busy || !venueId}>{busy ? 'Registering…' : 'Register and generate token'}<ArrowRight size={17} /></button></form></section>}
          {page === 'Patient Queue' && <QueuePage loggedIn={!!staffToken} role={staffRole} password={loginPassword} setPassword={setLoginPassword} login={login} loginBusy={loginBusy} role={staffRole} setRole={setStaffRole} queue={staffQueue} summary={summary} waiting={waitingTokens} serving={servingTokens} busy={busy} callNext={callNext} finishToken={finishToken} />}
          {page === 'Patient Tracking' && <TrackingPage patients={patients} active={activePatient} status={patientStatus} messages={messages} busy={busy} choose={choosePatient} action={patientAction} />}
          {page === 'Venue Controls' && <VenuePage venue={selectedVenue} notice={notice} setNotice={setNotice} delay={delay} setDelay={setDelay} update={updateVenue} busy={busy} loggedIn={!!staffToken} />}
          {page === 'Safety Rules' && <SafetyPage />}
          {page === 'Model Evaluation' && <ModelPage />}
          <footer className="app-footer"><div><span className="footer-dot" />QueueSense Queue Management</div><span>Operational support software · Human oversight required</span></footer>
        </div>
      </main>
    </div>
  )
}

function PanelHeading({ icon, title, subtitle }: { icon: ReactNode; title: string; subtitle: string }) {
  return <div className="panel-header"><div><div className="panel-title">{icon}<h3>{title}</h3></div><p>{subtitle}</p></div></div>
}

function Dashboard({ summary, queue, loggedIn, onNavigate }: { summary: QueueSummary | null; queue: StaffQueue | null; loggedIn: boolean; onNavigate: (p: Page) => void }) {
  const metrics = [
    { label: 'Waiting patients', value: summary?.waiting ?? '—', icon: Users, tone: 'emerald' },
    { label: 'Currently serving', value: summary?.serving ?? '—', icon: Activity, tone: 'champagne' },
    { label: 'Available counters', value: summary ? Math.max(0, summary.counters - summary.serving) : '—', icon: Stethoscope, tone: 'purple' },
    { label: 'Venue delay', value: summary ? summary.delay_min + ' min' : '—', icon: Clock3, tone: 'red' },
  ]
  return <div className="dashboard-content">
    <section className="connection-banner"><div className="connection-icon"><Activity size={21} /></div><div className="connection-copy"><strong>{summary?.name || 'QueueSense'} · {summary?.status === 'open' ? 'Accepting registrations' : 'Venue status unavailable'}</strong><p>{summary?.notice || 'Queue figures are read from the live QueueSense API and refresh every 15 seconds.'}</p></div><div className="connection-label"><span />{summary ? 'LIVE API' : 'NO DATA'}</div></section>
    <section className="metrics-grid">{metrics.map(m => { const Icon = m.icon; return <article className="metric-card" key={m.label}><div className="metric-top"><span>{m.label}</span><div className={'metric-icon ' + m.tone}><Icon size={20} /></div></div><div className="metric-value">{m.value}</div><div className="metric-description">Live venue information</div><div className="metric-bottom-line" /></article> })}</section>
    <section className="dashboard-grid"><article className="panel"><PanelHeading icon={<Users size={19} />} title="Active queue" subtitle="Patients currently waiting or being served." />{loggedIn && queue ? <QueueTable tokens={queue.tokens.slice(0, 6)} compact /> : <div className="empty-state"><div className="empty-icon"><ClipboardList size={27} /></div><h4>{loggedIn ? 'Loading staff queue' : 'Staff sign-in required'}</h4><p>Public dashboard shows aggregate counts. Authenticate to view patient queue details.</p><button className="text-button" onClick={() => onNavigate('Patient Queue')}>Open patient queue <ArrowRight size={15} /></button></div>}<div className="panel-footer"><span>Queue refresh</span><strong>Every 15 seconds</strong></div></article><article className="panel"><PanelHeading icon={<ShieldCheck size={19} />} title="Operational safeguards" subtitle="System behaviour and safety boundaries." /><div className="safety-list"><div><CheckCircle2 size={17} /><span>Role-protected staff queue</span><strong>Enabled</strong></div><div><CheckCircle2 size={17} /><span>Private patient access keys</span><strong>Enabled</strong></div><div><CheckCircle2 size={17} /><span>Human clinical oversight</span><strong>Required</strong></div></div><p className="safety-note">Queue priority is operational ordering, not a clinical diagnosis or triage recommendation.</p><button className="text-button" onClick={() => onNavigate('Safety Rules')}>Review safety rules <ArrowRight size={15} /></button></article></section>
  </div>
}

function QueuePage({ loggedIn, role, setRole, password, setPassword, login, loginBusy, queue, summary, waiting, serving, busy, callNext, finishToken }: { loggedIn: boolean; role: 'staff' | 'admin'; password: string; setPassword: (s: string) => void; login: (e: FormEvent) => void; loginBusy: boolean; role: 'staff' | 'admin'; setRole: (r: 'staff' | 'admin') => void; queue: StaffQueue | null; summary: QueueSummary | null; waiting: QueueToken[]; serving: QueueToken[]; busy: boolean; callNext: () => void; finishToken: (id: string | number) => void }) {
  if (!loggedIn) return <section className="panel form-panel auth-panel"><PanelHeading icon={<LogIn size={19} />} title="Staff authentication" subtitle="Sign in to view patient identities and operate the queue." /><form className="data-form" onSubmit={login}><label>Access role<select value={role} onChange={e => setRole(e.target.value as 'staff' | 'admin')}><option value="staff">Staff</option><option value="admin">Administrator</option></select></label><label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" placeholder="Enter workspace password" /></label><button className="primary-button" disabled={loginBusy}>{loginBusy ? 'Signing in…' : 'Sign in to queue'}<ArrowRight size={17} /></button><p className="muted-note">Credentials are verified by the backend. No default password is provided by this interface.</p></form></section>
  return <div className="queue-workspace"><section className="panel queue-toolbar"><div><div className="panel-title"><Users size={19} /><h3>Queue operations</h3></div><p>{summary?.name || 'Selected venue'} · {waiting.length} waiting · {serving.length} serving</p></div><button className="primary-button" onClick={callNext} disabled={busy || !waiting.length}><Play size={16} />Call next patient</button></section><section className="panel"><PanelHeading icon={<Clock3 size={19} />} title="Currently serving" subtitle="Finish service when the patient has been attended." />{serving.length ? <div className="token-cards">{serving.map(t => <div className="serving-card" key={t.id}><div><span className="token-label">TOKEN</span><strong>#{t.number}</strong><p>{t.name}</p></div><button className="secondary-button" onClick={() => finishToken(t.id)} disabled={busy}><Check size={16} />Finish</button></div>)}</div> : <p className="empty-inline">No patients are currently being served.</p>}</section><section className="panel"><PanelHeading icon={<ClipboardList size={19} />} title="Waiting list" subtitle="Ordered by backend priority and token number." />{queue?.tokens.length ? <QueueTable tokens={queue.tokens} /> : <p className="empty-inline">No active patient records were returned.</p>}</section></div>
}

function QueueTable({ tokens, compact = false }: { tokens: QueueToken[]; compact?: boolean }) {
  const rows = compact ? tokens : tokens
  return <div className="table-wrap"><table className="queue-table"><thead><tr><th>Token</th><th>Patient</th><th>Phone</th><th>Status</th>{!compact && <th>Joined</th>}</tr></thead><tbody>{rows.map(t => <tr key={t.id}><td><strong>#{t.number}</strong></td><td>{t.name}</td><td>{t.phone}</td><td><span className={'status-pill ' + t.status}>{t.status}</span></td>{!compact && <td>{new Date(t.joined_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</td>}</tr>)}</tbody></table></div>
}

function TrackingPage({ patients, active, status, messages, busy, choose, action }: { patients: PatientSession[]; active: PatientSession | null; status: PatientStatus | null; messages: Message[]; busy: boolean; choose: (p: PatientSession) => void; action: (a: 'confirm' | 'cancel') => void }) {
  return <div className="dashboard-grid tracking-grid"><section className="panel"><PanelHeading icon={<Ticket size={19} />} title="Saved patient tokens" subtitle="Tokens are stored in this browser only." />{patients.length ? <div className="patient-session-list">{patients.map(p => <button key={p.tokenId} className={'patient-session ' + (active?.tokenId === p.tokenId ? 'selected' : '')} onClick={() => choose(p)}><span className="session-token">#{p.number}</span><span><strong>{p.name}</strong><small>{p.venueName}</small></span><ArrowRight size={16} /></button>)}</div> : <p className="empty-inline">No saved tokens in this browser. Register a patient to create one.</p>}</section><section className="panel"><PanelHeading icon={<Activity size={19} />} title="Live token status" subtitle="Updates automatically every 15 seconds." />{active && status ? <><div className="token-hero"><span>YOUR TOKEN</span><strong>#{status.number}</strong><span className={'status-pill ' + status.status}>{status.status}</span><p>{status.venue_name}</p></div><div className="patient-stats"><div><span>People ahead</span><strong>{status.people_ahead}</strong></div><div><span>Estimated wait</span><strong>{status.estimated_wait_min} min</strong></div><div><span>Now serving</span><strong>{status.now_serving ?? '—'}</strong></div></div>{status.notice && <div className="form-note"><Bell size={16} />{status.notice}</div>}{status.status === 'waiting' && <div className="action-row">{messages.some(m => m.kind === 'action') && !messages.some(m => m.text === 'Thanks. Your place is confirmed.') && <button className="primary-button" disabled={busy} onClick={() => action('confirm')}>Confirm I'm present</button>}<button className="secondary-button danger-button" disabled={busy} onClick={() => action('cancel')}>Cancel token</button></div>}<div className="message-list"><h4><MessageSquare size={16} /> Queue messages</h4>{messages.length ? messages.slice().reverse().map(m => <div className="message-item" key={m.id}><span className={'message-dot ' + m.kind} /><div><p>{m.text}</p><small>{new Date(m.created_at).toLocaleString()}</small></div></div>) : <p className="empty-inline">No messages yet.</p>}</div></> : <div className="empty-state"><div className="empty-icon"><Ticket size={26} /></div><h4>Select a saved token</h4><p>Register a patient or choose a token from the list to see its status.</p></div>}</section></div>
}

function VenuePage({ venue, notice, setNotice, delay, setDelay, update, busy, loggedIn }: { venue: Venue | null; notice: string; setNotice: (s: string) => void; delay: string; setDelay: (s: string) => void; update: (f: 'status' | 'notice' | 'delay', v: string | number) => void; busy: boolean; loggedIn: boolean }) {
  if (!loggedIn) return <section className="panel"><p className="empty-inline">Staff or administrator sign-in is required to change venue settings. Open Patient Queue to authenticate.</p></section>
  return <section className="panel form-panel"><PanelHeading icon={<Settings size={19} />} title="Venue configuration" subtitle={venue?.name || 'Selected venue'} /><div className="settings-block"><div><strong>Registration status</strong><p>Control whether new patients can join this venue.</p></div><span className={'status-pill ' + (venue?.status || 'unknown')}>{venue?.status || 'unknown'}</span><div className="action-row"><button className="secondary-button" disabled={busy || venue?.status === 'open'} onClick={() => update('status', 'open')}>Open registrations</button><button className="secondary-button danger-button" disabled={busy || venue?.status === 'closed'} onClick={() => update('status', 'closed')}>Close registrations</button></div></div><div className="settings-block"><label>Patient notice<textarea value={notice} maxLength={300} onChange={e => setNotice(e.target.value)} placeholder="Optional notice shown to patients" /></label><button className="primary-button" disabled={busy} onClick={() => update('notice', notice)}>Save notice</button></div><div className="settings-block"><label>Additional delay (minutes)<input type="number" min="0" max="240" value={delay} onChange={e => setDelay(e.target.value)} /></label><button className="primary-button" disabled={busy || Number(delay) < 0 || Number(delay) > 240} onClick={() => update('delay', Number(delay))}>Update delay</button></div></section>
}

function SafetyPage() {
  return <section className="panel form-panel"><PanelHeading icon={<ShieldCheck size={19} />} title="Safety and operational boundaries" subtitle="Current backend capabilities and limitations." /><div className="safety-list"><div><CheckCircle2 size={17} /><span>Staff queue endpoints require a signed role token.</span><strong>Active</strong></div><div><CheckCircle2 size={17} /><span>Patient status requires a per-token access key.</span><strong>Active</strong></div><div><CheckCircle2 size={17} /><span>Queue priority is not clinical triage.</span><strong>Important</strong></div><div><AlertCircle size={17} /><span>No live triage assessment endpoint is exposed in the current API.</span><strong>Unavailable</strong></div></div><p className="safety-note">This software must not independently diagnose, assign emergency priority, or replace a qualified clinician. If a patient appears seriously unwell, staff must follow the hospital's established emergency escalation process.</p></section>
}

function ModelPage() {
  return <section className="panel form-panel"><PanelHeading icon={<Activity size={19} />} title="Model evaluation status" subtitle="Only verified model outputs should be presented as live metrics." /><div className="notice-banner warning-banner"><AlertCircle size={18} />The current backend does not expose a model evaluation API or triage prediction endpoint. This page intentionally does not invent accuracy, recall, F1 or live prediction values.</div><div className="settings-block"><strong>Wait-time model files</strong><p>The repository contains a separate LightGBM wait-time training and prediction script under ml/. It is not currently called by the FastAPI queue endpoints.</p></div><div className="settings-block"><strong>H1 triage evaluation</strong><p>The repository also contains an offline H1 evaluation script and synthetic-data rubric under web/. Those are evaluation assets, not a live hospital triage service.</p></div><p className="safety-note">The H1 primer explicitly describes its rubric and data as synthetic hackathon material and not for clinical use. Do not connect it to real patient care without appropriate clinical validation, governance and safety review.</p></section>
}

export default App
