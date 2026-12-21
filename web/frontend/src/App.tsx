import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import {
  Activity, AlertCircle, ArrowRight, Bell, CheckCircle2, Clock3,
  HeartPulse, LayoutDashboard, LogIn, LogOut, Menu, RefreshCw,
  ShieldCheck, Stethoscope, Users, X, Building2, UserRound, Gauge,
  ClipboardList, Settings, Play, Check, Ticket, MessageSquare, Sun, Moon,
} from 'lucide-react'
import api, { errorMessage } from './api'
import ObservationPage from './ObservationPage'
import QueueSenseAssistant from './QueueSenseAssistant'
import './App.css'

type Page = 'Dashboard' | 'Patient Intake' | 'Patient Queue' | 'Patient Tracking' | 'Clinician Review' | 'Observation Watch' | 'Venue Controls' | 'Capacity Intelligence' | 'Safety Rules' | 'Model Evaluation' | 'AI Assistant'
type Venue = { id: string; name: string; status: string; is_open?: boolean | number; notice?: string; delay_min?: number; counters?: number; avg_service?: number }
type QueueSummary = { venue_id: string; name: string; status: string; notice: string; delay_min: number; waiting: number; serving: number; counters: number }
type QueueToken = { id: string | number; number: number; name: string; phone: string; priority: number; travel_min: number; status: string; joined_at: string; called_at?: string | null; triage_level?: number | null; department?: string | null; clinical_status?: string | null; red_flag_codes?: string[] }
type StaffQueue = { venue: Venue; tokens: QueueToken[]; pending_review_count?: number }
type PatientStatus = { token_id: string | number; number: number; name: string; venue_name: string; status: string; people_ahead: number; estimated_wait_min: number; now_serving: number | null; notice: string; delay_min: number }
type PatientSession = { tokenId: string; accessKey: string; number: number; name: string; venueId: string; venueName: string }
type Message = { id: number; text: string; kind: string; created_at: string }

const pages: { section: string; items: { name: Page; icon: typeof LayoutDashboard }[] }[] = [
  { section: 'WORKSPACE', items: [{ name: 'Dashboard', icon: LayoutDashboard }, { name: 'Patient Intake', icon: ClipboardList }, { name: 'Patient Queue', icon: Users }, { name: 'Patient Tracking', icon: Ticket }] },
  { section: 'CLINICAL', items: [{ name: 'Clinician Review', icon: Stethoscope }, { name: 'Observation Watch', icon: HeartPulse }] },
  { section: 'OPERATIONS', items: [{ name: 'Venue Controls', icon: Settings }, { name: 'Capacity Intelligence', icon: Gauge }, { name: 'Safety Rules', icon: ShieldCheck }, { name: 'Model Evaluation', icon: Activity }] },
  { section: 'ASSISTANCE', items: [{ name: 'AI Assistant', icon: MessageSquare }] }, 
]
const descriptions: Record<Page, string> = {
  Dashboard: 'Live outpatient department operations and queue overview.',
  'Patient Intake': 'Register a patient and issue a queue token.',
  'Patient Queue': 'View and manage the active hospital queue.',
  'Patient Tracking': 'Track a patient token using its secure access key.',
  'Clinician Review': 'Clinician-authenticated assessment review and audit trail.',
  'Observation Watch': 'Time-stamped staff observations and manually escalated concerns for clinician acknowledgement.',
  'Venue Controls': 'Manage venue availability, notices and waiting-time delay.',
  'Capacity Intelligence': 'Operational workload, uncertainty-aware wait estimates and isolated what-if scenarios.',
  'Safety Rules': 'Operational safety boundaries and human oversight.',
  'Model Evaluation': 'What is currently available for model evaluation in this build.',
  'AI Assistant': 'Role-aware help for patients, staff and clinicians, grounded in QueueSense data.',
}
const readPatients = (): PatientSession[] => {
  try { return JSON.parse(sessionStorage.getItem('qs_patient_sessions') || '[]') as PatientSession[] } catch { return [] }
}

function App() {
  const [page, setPage] = useState<Page>('Dashboard')
  const [theme, setTheme] = useState<'dark' | 'light'>(() => localStorage.getItem('qs_theme') === 'light' ? 'light' : 'dark')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [venues, setVenues] = useState<Venue[]>([])
  const [venueId, setVenueId] = useState('')
  const [summary, setSummary] = useState<QueueSummary | null>(null)
  const [staffQueue, setStaffQueue] = useState<StaffQueue | null>(null)
  const [clinicianToken, setClinicianToken] = useState(sessionStorage.getItem('qs_clinician_token') || '')
  const [staffToken, setStaffToken] = useState(sessionStorage.getItem('qs_staff_token') || '')
  const [staffRole, setStaffRole] = useState<'staff' | 'admin'>(sessionStorage.getItem('qs_staff_role') === 'admin' ? 'admin' : 'staff')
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
  const [apiOnline, setApiOnline] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => { localStorage.setItem('qs_theme', theme) }, [theme])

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
      setApiOnline(true)
    } catch (e) { setApiOnline(false); setError(errorMessage(e)) }
    finally { setLoading(false) }
  }, [loadVenues, loadQueue, loadPatient, venueId, activePatient])

  useEffect(() => {
    let alive = true
    api.get<Venue[]>('/venues')
      .then(r => { if (alive) { const list = Array.isArray(r.data) ? r.data : []; setVenues(list); setVenueId(current => current || list[0]?.id || ''); setApiOnline(true) } })
      .catch(e => { if (alive) { setApiOnline(false); setError(errorMessage(e)) } })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [])

  useEffect(() => {
    if (!venueId) return
    let alive = true
    let running = false
    let timer: number | undefined
    const run = async () => {
      if (!alive || running || document.visibilityState === 'hidden') return
      running = true
      try {
        const pub = await api.get<QueueSummary>('/queue/' + encodeURIComponent(venueId))
        if (!alive) return
        setSummary(pub.data)
        if (staffToken) {
          const staff = await api.get<StaffQueue>('/staff/queue/' + encodeURIComponent(venueId))
          if (alive) setStaffQueue(staff.data)
        } else setStaffQueue(null)
        if (alive) setApiOnline(true)
      } catch (e) { if (alive) { setApiOnline(false); setError(errorMessage(e)) } }
      finally {
        running = false
        if (alive) timer = window.setTimeout(run, 15000)
      }
    }
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible' && !running) {
        if (timer !== undefined) window.clearTimeout(timer)
        void run()
      }
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    void run()
    return () => {
      alive = false
      if (timer !== undefined) window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [venueId, staffToken])

  useEffect(() => {
    if (!activePatient) return
    let alive = true
    let running = false
    let timer: number | undefined
    const run = async () => {
      if (!alive || running || document.visibilityState === 'hidden') return
      running = true
      try {
        const headers = { Authorization: 'Bearer ' + activePatient.accessKey }
        const [s, m] = await Promise.all([
          api.get<PatientStatus>('/status/' + encodeURIComponent(activePatient.tokenId), { headers }),
          api.get<Message[]>('/messages/' + encodeURIComponent(activePatient.tokenId), { headers }),
        ])
        if (alive) { setPatientStatus(s.data); setMessages(Array.isArray(m.data) ? m.data : []); setApiOnline(true) }
      } catch (e) { if (alive) { setApiOnline(false); setError(errorMessage(e)) } }
      finally {
        running = false
        if (alive) timer = window.setTimeout(run, 15000)
      }
    }
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible' && !running) {
        if (timer !== undefined) window.clearTimeout(timer)
        void run()
      }
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    void run()
    return () => {
      alive = false
      if (timer !== undefined) window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [activePatient])

  const navigate = (next: Page) => { setPage(next); setSidebarOpen(false); setError(''); setSuccess('') }

  const login = async (event: FormEvent) => {
    event.preventDefault()
    setLoginBusy(true); setError(''); setSuccess('')
    try {
      const endpoint = staffRole === 'admin' ? '/auth/admin/login' : '/auth/staff/login'
      const response = await api.post<{ access_token: string }>(endpoint, { password: loginPassword })
      setStaffToken(response.data.access_token)
      sessionStorage.setItem('qs_staff_token', response.data.access_token)
      sessionStorage.setItem('qs_staff_role', staffRole)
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
    sessionStorage.removeItem('qs_staff_token')
    sessionStorage.removeItem('qs_staff_role')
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
      setPatients(next); sessionStorage.setItem('qs_patient_sessions', JSON.stringify(next))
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

  const callNext = async (department?: string) => {
    if (!venueId) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const params = department ? { department } : undefined
      const r = await api.post<{ message: string; called: { number: number; name: string } | null }>('/call-next/' + encodeURIComponent(venueId), null, { params })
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
    <div className="app-shell" data-theme={theme}>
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
          <div className="topbar-right"><div className="system-status"><span className={'status-dot' + (apiOnline ? '' : ' offline')} />{loading ? 'Connecting' : apiOnline ? 'API connected' : 'API unavailable'}</div><button className="icon-button" onClick={() => void refreshAll()} title="Refresh" aria-label="Refresh"><RefreshCw size={18} /></button><button className="theme-toggle" onClick={() => setTheme(current => current === 'dark' ? 'light' : 'dark')} title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'} aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'} aria-pressed={theme === 'light'}><span className="theme-toggle-icon">{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}</span><span className="theme-toggle-label">{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span></button><div className="topbar-date"><Building2 size={16} /><span>{selectedVenue?.name || 'QueueSense'}</span></div></div>
        </header>
        <div className="page-content">
          <div className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line" />CLINICAL OPERATIONS</div><h2>{page}</h2><p>{descriptions[page]}</p></div><div className="heading-actions"><select className="venue-select" value={venueId} onChange={e => setVenueId(e.target.value)} aria-label="Select venue">{venues.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></div></div>
          {error && <div className="notice-banner error-banner" role="alert"><AlertCircle size={18} />{error}<button onClick={() => setError('')} aria-label="Dismiss error"><X size={16} /></button></div>}
          {success && <div className="notice-banner success-banner" role="status"><CheckCircle2 size={18} />{success}<button onClick={() => setSuccess('')} aria-label="Dismiss message"><X size={16} /></button></div>}
          {page === 'Dashboard' && <Dashboard summary={summary} queue={staffQueue} loggedIn={!!staffToken} onNavigate={navigate} />}
          {page === 'Patient Intake' && <><section className="panel form-panel"><PanelHeading icon={<UserRound size={19} />} title="New patient registration" subtitle="Create a queue token for the selected venue." /><form className="data-form" onSubmit={registerPatient}><label>Patient full name<input value={formName} onChange={e => setFormName(e.target.value)} minLength={2} maxLength={60} required placeholder="Enter patient name" /></label><label>Mobile number<input value={formPhone} onChange={e => setFormPhone(e.target.value)} minLength={7} maxLength={15} required inputMode="tel" placeholder="Phone number" /></label><label>Estimated travel time (minutes)<input type="number" min="0" max="180" value={travelMin} onChange={e => setTravelMin(e.target.value)} required /></label><div className="form-note"><ShieldCheck size={17} />The backend validates registration and issues a private patient access key. Keep that key confidential.</div><button className="primary-button" type="submit" disabled={busy || !venueId}>{busy ? 'Registering…' : 'Register and generate token'}<ArrowRight size={17} /></button></form></section><BulkRegistrationPanel venueId={venueId} loggedIn={!!staffToken} /></>}
          {page === 'Patient Queue' && <QueuePage loggedIn={!!staffToken} password={loginPassword} setPassword={setLoginPassword} login={login} loginBusy={loginBusy} role={staffRole} setRole={setStaffRole} queue={staffQueue} summary={summary} waiting={waitingTokens} serving={servingTokens} busy={busy} callNext={callNext} finishToken={finishToken} />}
          {page === 'Patient Tracking' && <TrackingPage patients={patients} active={activePatient} status={patientStatus} messages={messages} busy={busy} choose={choosePatient} action={patientAction} />}
          {page === 'Clinician Review' && <ClinicianPage token={clinicianToken} setToken={setClinicianToken} />}
          {page === 'Observation Watch' && <ObservationPage staffToken={staffToken} staffRole={staffRole} clinicianToken={clinicianToken} tokens={staffQueue?.tokens || []} />}
          {page === 'Patient Tracking' && activePatient && <ClinicalIntakeForm patient={activePatient} />}
          {page === 'Venue Controls' && <VenuePage venue={selectedVenue} notice={notice} setNotice={setNotice} delay={delay} setDelay={setDelay} update={updateVenue} busy={busy} loggedIn={!!staffToken} />}
          {page === 'Capacity Intelligence' && <CapacityPage venueId={venueId} loggedIn={!!staffToken} />}
          {page === 'Safety Rules' && <SafetyPage />}
          {page === 'Model Evaluation' && <ModelPage />}
          {page === 'AI Assistant' && <QueueSenseAssistant mode="page" venueId={venueId} staffToken={staffToken} clinicianToken={clinicianToken} staffRole={staffRole} patient={activePatient} /> }
          <footer className="app-footer"><div><span className="footer-dot" />QueueSense Queue Management</div><span>Operational support software · Human oversight required</span></footer>
        </div>
      </main>
      <QueueSenseAssistant mode="floating" venueId={venueId} staffToken={staffToken} clinicianToken={clinicianToken} staffRole={staffRole} patient={activePatient} onOpenPage={() => navigate('AI Assistant')} />
    </div>
  )
}

function PanelHeading({ icon, title, subtitle }: { icon: ReactNode; title: string; subtitle: string }) {
  return <div className="panel-header"><div><div className="panel-title">{icon}<h3>{title}</h3></div><p>{subtitle}</p></div></div>
}

function Dashboard({ summary, queue, loggedIn, onNavigate }: { summary: QueueSummary | null; queue: StaffQueue | null; loggedIn: boolean; onNavigate: (p: Page) => void }) {
  const metrics = [
    { label: 'Waiting patients', value: summary?.waiting ?? '—', icon: Users, tone: 'emerald', detail: 'In the live queue' },
    { label: 'Currently serving', value: summary?.serving ?? '—', icon: Activity, tone: 'champagne', detail: 'At active counters' },
    { label: 'Available counters', value: summary ? Math.max(0, summary.counters - summary.serving) : '—', icon: Stethoscope, tone: 'purple', detail: 'Ready for next patient' },
    { label: 'Venue delay', value: summary ? summary.delay_min + ' min' : '—', icon: Clock3, tone: 'red', detail: 'Current operational delay' },
  ]
  const waitingCount = summary?.waiting ?? 0
  const servingCount = summary?.serving ?? 0
  const counterCount = summary?.counters ?? 0
  const utilization = counterCount > 0 ? Math.min(100, Math.round((servingCount / counterCount) * 100)) : 0
  return <div className="dashboard-content">
    <section className="dashboard-hero">
      <div className="hero-orbit hero-orbit-one" /><div className="hero-orbit hero-orbit-two" /><div className="hero-glow" />
      <div className="hero-copy">
        <div className="hero-kicker"><span className="hero-live-pulse" /> QUEUESENSE INTELLIGENCE <span className="hero-kicker-divider">/</span> OPERATIONS OVERVIEW</div>
        <h3>Better flow.<br/><em>Better care.</em></h3>
        <p>Your outpatient operations, brought into focus. Monitor the queue, understand capacity and keep every decision under human oversight.</p>
        <div className="hero-actions"><button className="hero-primary" onClick={() => onNavigate(loggedIn ? 'Patient Queue' : 'Patient Intake')}>{loggedIn ? 'Open live queue' : 'Register a patient'} <ArrowRight size={17}/></button><button className="hero-secondary" onClick={() => onNavigate('Capacity Intelligence')}>Explore capacity <Activity size={16}/></button></div>
        <div className="hero-trust"><ShieldCheck size={15}/> Human-led clinical decisions <span/> Privacy-conscious queue operations</div>
      </div>
      <div className="hero-visual" aria-label="Live queue overview">
        <div className="hero-visual-label"><span>LIVE QUEUE SNAPSHOT</span><span className="hero-visual-live"><i/> {summary ? 'CONNECTED' : 'AWAITING DATA'}</span></div>
        <div className="hero-ring-wrap"><div className="hero-ring hero-ring-outer"/><div className="hero-ring hero-ring-middle"/><div className="hero-ring hero-ring-inner"/><div className="hero-ring-core"><span>WAITING NOW</span><strong>{summary?.waiting ?? '—'}</strong><small>patients in queue</small></div><div className="hero-orbit-dot hero-orbit-dot-a"/><div className="hero-orbit-dot hero-orbit-dot-b"/><div className="hero-orbit-dot hero-orbit-dot-c"/></div>
        <div className="hero-visual-bottom"><div><span>IN SERVICE</span><strong>{summary?.serving ?? '—'}</strong></div><div className="hero-visual-divider"/><div><span>COUNTERS</span><strong>{summary?.counters ?? '—'}</strong></div><div className="hero-util"><span>UTILISATION</span><strong>{summary ? utilization + '%' : '—'}</strong><div className="hero-util-track"><i style={{width: utilization + '%'}}/></div></div></div>
      </div>
      <div className="hero-bottom-line"><span>{summary?.name || 'Hospital workspace'}</span><span className="hero-bottom-status"><i/>{summary?.status === 'open' ? 'Accepting registrations' : summary ? 'Venue not accepting registrations' : 'Connecting to venue'}</span><span className="hero-bottom-refresh">AUTO-REFRESH · 15 SEC</span></div>
    </section>
    <section className="metrics-grid">{metrics.map((m, index) => { const Icon = m.icon; return <article className="metric-card" key={m.label} style={{'--metric-index': index} as React.CSSProperties}><div className="metric-top"><span>{m.label}</span><div className={'metric-icon ' + m.tone}><Icon size={20} /></div></div><div className="metric-value">{m.value}</div><div className="metric-description">{m.detail}</div><div className="metric-bottom-line" /></article> })}</section>
    <section className="dashboard-grid">
      <article className="panel dashboard-queue-panel"><PanelHeading icon={<Users size={19} />} title="Queue in motion" subtitle="A live view of patients waiting or currently being served." /><div className="queue-panel-statline"><div><span>WAITING</span><strong>{summary?.waiting ?? '—'}</strong></div><div><span>IN SERVICE</span><strong>{summary?.serving ?? '—'}</strong></div><div><span>OPEN COUNTERS</span><strong>{summary ? Math.max(0, summary.counters - summary.serving) : '—'}</strong></div></div>{loggedIn && queue ? <QueueTable tokens={queue.tokens.slice(0, 6)} compact /> : <div className="empty-state"><div className="empty-icon"><ClipboardList size={27} /></div><h4>{loggedIn ? 'Loading staff queue' : 'Your queue, at a glance'}</h4><p>{loggedIn ? 'The staff queue is being refreshed.' : 'Sign in to view patient-level details and manage the live queue. Public view keeps patient identities private.'}</p><button className="text-button" onClick={() => onNavigate('Patient Queue')}>{loggedIn ? 'Refresh queue view' : 'Open staff queue'} <ArrowRight size={15} /></button></div>}<div className="panel-footer"><span>Live data cadence</span><strong>Every 15 seconds</strong></div></article>
      <article className="panel dashboard-insight-panel"><PanelHeading icon={<Activity size={19} />} title="Operational pulse" subtitle="A quick read of current venue activity."/><div className="pulse-meter"><div className="pulse-meter-head"><span>Counter utilisation</span><strong>{summary ? utilization + '%' : '—'}</strong></div><div className="pulse-meter-track"><i style={{width: utilization + '%'}}/></div><div className="pulse-meter-foot"><span>{servingCount} active</span><span>{Math.max(0,counterCount-servingCount)} available</span></div></div><div className="pulse-stat-row"><div className="pulse-stat-icon"><Clock3 size={17}/></div><div><span>Venue delay</span><strong>{summary ? summary.delay_min + ' minutes' : 'Awaiting data'}</strong></div></div><div className="pulse-stat-row"><div className="pulse-stat-icon"><Users size={17}/></div><div><span>Waiting workload</span><strong>{summary ? waitingCount + ' patients' : 'Awaiting data'}</strong></div></div><div className="safety-callout"><ShieldCheck size={18}/><div><strong>Human oversight stays central</strong><p>Queue order is operational support, not a clinical diagnosis or triage recommendation.</p></div></div><button className="text-button" onClick={() => onNavigate('Safety Rules')}>Explore safety principles <ArrowRight size={15}/></button></article>
    </section>
  </div>
}
function QueuePage({ loggedIn, role, setRole, password, setPassword, login, loginBusy, queue, summary, waiting, serving, busy, callNext, finishToken }: { loggedIn: boolean; password: string; setPassword: (s: string) => void; login: (e: FormEvent) => void; loginBusy: boolean; role: 'staff' | 'admin'; setRole: (r: 'staff' | 'admin') => void; queue: StaffQueue | null; summary: QueueSummary | null; waiting: QueueToken[]; serving: QueueToken[]; busy: boolean; callNext: (department?: string) => void; finishToken: (id: string | number) => void }) {
  // Keep hooks unconditional: staff authentication can change while this page remains mounted.
  const [departmentFilter,setDepartmentFilter]=useState('')
  if (!loggedIn) return <section className="panel form-panel auth-panel"><PanelHeading icon={<LogIn size={19} />} title="Staff authentication" subtitle="Sign in to view patient identities and operate the queue." /><form className="data-form" onSubmit={login}><label>Access role<select value={role} onChange={e => setRole(e.target.value as 'staff' | 'admin')}><option value="staff">Staff</option><option value="admin">Administrator</option></select></label><label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" placeholder="Enter workspace password" /></label><button className="primary-button" disabled={loginBusy}>{loginBusy ? 'Signing in…' : 'Sign in to queue'}<ArrowRight size={17} /></button><p className="muted-note">Credentials are verified by the backend. No default password is provided by this interface.</p></form></section>
  const departmentOptions=Array.from(new Set(waiting.map(token=>token.department||'Unassigned'))).sort()
  const filteredWaiting=waiting.filter(token=>!departmentFilter||(token.department||'Unassigned')===departmentFilter)
  const filteredServing=serving.filter(token=>!departmentFilter||(token.department||'Unassigned')===departmentFilter)
  const visibleTokens=(queue?.tokens||[]).filter(token=>!departmentFilter||(token.department||'Unassigned')===departmentFilter)
  const pendingReviews=queue?.pending_review_count||0
  return <div className="queue-workspace">{pendingReviews>0&&<div className="notice-banner warning-banner"><AlertCircle size={18}/>{pendingReviews} patient(s) are awaiting clinician review. Review these intakes before calling the next patient.</div>}<section className="panel queue-toolbar"><div><div className="panel-title"><Users size={19} /><h3>Queue operations</h3></div><p>{summary?.name || 'Selected venue'} · {filteredWaiting.length} waiting · {filteredServing.length} serving</p></div><div className="action-row"><label>Department queue<select value={departmentFilter} onChange={event=>setDepartmentFilter(event.target.value)}><option value="">All departments</option>{departmentOptions.map(department=><option key={department} value={department}>{department}</option>)}</select></label><button className="primary-button" onClick={()=>callNext(departmentFilter||undefined)} disabled={busy || !filteredWaiting.length || pendingReviews>0}><Play size={16} />{pendingReviews>0?'Review pending first':'Call next patient'}</button></div></section><section className="panel"><PanelHeading icon={<Clock3 size={19} />} title="Currently serving" subtitle="Finish service when the patient has been attended." />{filteredServing.length ? <div className="token-cards">{filteredServing.map(t => <div className="serving-card" key={t.id}><div><span className="token-label">TOKEN</span><strong>#{t.number}</strong><p>{t.name}</p></div><button className="secondary-button" onClick={() => finishToken(t.id)} disabled={busy}><Check size={16} />Finish</button></div>)}</div> : <p className="empty-inline">No patients are currently being served.</p>}</section><section className="panel"><PanelHeading icon={<ClipboardList size={19} />} title="Waiting list" subtitle="Pending clinical reviews appear first; reviewed patients follow triage level, then token priority." />{visibleTokens.length ? <QueueTable tokens={visibleTokens} /> : <p className="empty-inline">No active patient records were returned.</p>}</section></div>
}

function QueueTable({ tokens, compact = false }: { tokens: QueueToken[]; compact?: boolean }) {
  const rows = compact ? tokens : tokens
  return <div className="table-wrap"><table className="queue-table"><thead><tr><th>Token</th><th>Patient</th><th>Clinical priority</th><th>Red flags</th><th>Status</th>{!compact && <><th>Department</th><th>Joined</th></>}</tr></thead><tbody>{rows.map(t => <tr key={t.id}><td><strong>#{t.number}</strong></td><td>{t.name}</td><td>{t.triage_level ? <strong>Level {t.triage_level}</strong> : <span className="muted-note">{t.clinical_status === 'pending_review' ? 'Awaiting review' : 'Not assessed'}</span>}</td><td>{t.red_flag_codes?.length ? t.red_flag_codes.join(', ') : '—'}</td><td><span className={'status-pill ' + t.status}>{t.status}</span></td>{!compact && <><td>{t.department || '—'}</td><td>{new Date(t.joined_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</td></>}</tr>)}</tbody></table></div>
}

function TrackingPage({ patients, active, status, messages, busy, choose, action }: { patients: PatientSession[]; active: PatientSession | null; status: PatientStatus | null; messages: Message[]; busy: boolean; choose: (p: PatientSession) => void; action: (a: 'confirm' | 'cancel') => void }) {
  return <div className="dashboard-grid tracking-grid"><section className="panel"><PanelHeading icon={<Ticket size={19} />} title="Saved patient tokens" subtitle="Tokens are stored in this browser only." />{patients.length ? <div className="patient-session-list">{patients.map(p => <button key={p.tokenId} className={'patient-session ' + (active?.tokenId === p.tokenId ? 'selected' : '')} onClick={() => choose(p)}><span className="session-token">#{p.number}</span><span><strong>{p.name}</strong><small>{p.venueName}</small></span><ArrowRight size={16} /></button>)}</div> : <p className="empty-inline">No saved tokens in this browser. Register a patient to create one.</p>}</section><section className="panel"><PanelHeading icon={<Activity size={19} />} title="Live token status" subtitle="Updates automatically every 15 seconds." />{active && status ? <><div className="token-hero"><span>YOUR TOKEN</span><strong>#{status.number}</strong><span className={'status-pill ' + status.status}>{status.status}</span><p>{status.venue_name}</p></div><div className="patient-stats"><div><span>People ahead</span><strong>{status.people_ahead}</strong></div><div><span>Estimated wait</span><strong>{status.estimated_wait_min} min</strong></div><div><span>Now serving</span><strong>{status.now_serving ?? '—'}</strong></div></div>{status.notice && <div className="form-note"><Bell size={16} />{status.notice}</div>}{status.status === 'waiting' && <div className="action-row">{messages.some(m => m.kind === 'action') && !messages.some(m => m.text === 'Thanks. Your place is confirmed.') && <button className="primary-button" disabled={busy} onClick={() => action('confirm')}>Confirm I'm present</button>}<button className="secondary-button danger-button" disabled={busy} onClick={() => action('cancel')}>Cancel token</button></div>}<div className="message-list"><h4><MessageSquare size={16} /> Queue messages</h4>{messages.length ? messages.slice().reverse().map(m => <div className="message-item" key={m.id}><span className={'message-dot ' + m.kind} /><div><p>{m.text}</p><small>{new Date(m.created_at).toLocaleString()}</small></div></div>) : <p className="empty-inline">No messages yet.</p>}</div></> : <div className="empty-state"><div className="empty-icon"><Ticket size={26} /></div><h4>Select a saved token</h4><p>Register a patient or choose a token from the list to see its status.</p></div>}</section></div>
}

function VenuePage({ venue, notice, setNotice, delay, setDelay, update, busy, loggedIn }: { venue: Venue | null; notice: string; setNotice: (s: string) => void; delay: string; setDelay: (s: string) => void; update: (f: 'status' | 'notice' | 'delay', v: string | number) => void; busy: boolean; loggedIn: boolean }) {
  if (!loggedIn) return <section className="panel"><p className="empty-inline">Staff or administrator sign-in is required to change venue settings. Open Patient Queue to authenticate.</p></section>
  return <section className="panel form-panel"><PanelHeading icon={<Settings size={19} />} title="Venue configuration" subtitle={venue?.name || 'Selected venue'} /><div className="settings-block"><div><strong>Registration status</strong><p>Control whether new patients can join this venue.</p></div><span className={'status-pill ' + (venue?.status || 'unknown')}>{venue?.status || 'unknown'}</span><div className="action-row"><button className="secondary-button" disabled={busy || venue?.status === 'open'} onClick={() => update('status', 'open')}>Open registrations</button><button className="secondary-button danger-button" disabled={busy || venue?.status === 'closed'} onClick={() => update('status', 'closed')}>Close registrations</button></div></div><div className="settings-block"><label>Patient notice<textarea value={notice} maxLength={300} onChange={e => setNotice(e.target.value)} placeholder="Optional notice shown to patients" /></label><button className="primary-button" disabled={busy} onClick={() => update('notice', notice)}>Save notice</button></div><div className="settings-block"><label>Additional delay (minutes)<input type="number" min="0" max="240" value={delay} onChange={e => setDelay(e.target.value)} /></label><button className="primary-button" disabled={busy || Number(delay) < 0 || Number(delay) > 240} onClick={() => update('delay', Number(delay))}>Update delay</button></div></section>
}

function SafetyPage() {
  return <section className="panel form-panel"><PanelHeading icon={<ShieldCheck size={19} />} title="Safety and operational boundaries" subtitle="Current backend capabilities and limitations." /><div className="safety-list"><div><CheckCircle2 size={17} /><span>Staff queue endpoints require a signed role token.</span><strong>Active</strong></div><div><CheckCircle2 size={17} /><span>Patient status requires a per-token access key.</span><strong>Active</strong></div><div><CheckCircle2 size={17} /><span>Clinical decisions require a qualified human reviewer.</span><strong>Required</strong></div><div><AlertCircle size={17} /><span>The synthetic hackathon rubric is not used for live clinical decisions.</span><strong>Unavailable</strong></div></div><p className="safety-note">This software must not independently diagnose, assign emergency priority, or replace a qualified clinician. If a patient appears seriously unwell, staff must follow the hospital's established emergency escalation process.</p></section>
}

function ModelPage() {
  return <section className="panel form-panel"><PanelHeading icon={<Activity size={19} />} title="Model evaluation status" subtitle="Experimental model assistance is separated from clinician decisions." /><div className="notice-banner warning-banner"><AlertCircle size={18} />The triage assistant is trained on synthetic hackathon data. It can suggest a level, department and red flags for clinician review, apply hard-coded escalation rules, or abstain. It is not clinically validated and never commits a priority automatically.</div><div className="settings-block"><strong>H1 triage assistant</strong><p>The training pipeline is in ml/triage_train.py. Run it from the repository root to generate ml/triage_model.joblib. The clinician review screen can then display a model suggestion. A qualified clinician must verify and save the final assessment.</p></div><div className="settings-block"><strong>Wait-time model</strong><p>The repository also contains a separate LightGBM wait-time API trained on synthetic queue simulations. It is experimental and is not a validated real-world hospital ETA.</p></div><div className="settings-block"><strong>Evaluation</strong><p>The H1 dataset, primer and official evaluation script are under web/. Reported performance must be measured on a held-out split and must not be described as clinical validation.</p></div><p className="safety-note">All healthcare data and rubric assets in this project are synthetic hackathon material. Never use this prototype for real patient care. Follow the hospital's emergency escalation process without waiting for software.</p></section>
}



type ClinicalAssessment = {
  id: string | number; token_id: string | number; token_number: number; patient_name: string;
  assessment_status: string; triage_level?: number | null; department?: string | null;
  created_at: string; intake?: Record<string, unknown>; red_flag_codes?: string[];
  intake_quality?: { complete: boolean; missing_information: string[]; note: string };
}
type ClinicalSuggestion = {
  available: boolean; triage_level: number | null; department: string | null;
  red_flag_codes: string[]; confidence?: number | null; department_confidence?: number | null;
  confidence_type?: string; model_version?: string; prediction_source?: string;
  reason_codes?: string[]; safety_triggers?: string[]; missing_information?: string[];
  abstention_reason?: string | null; clinical_validation?: string;
  rule_override?: boolean; abstained?: boolean; message?: string;
}
const departments = ['General Medicine','Paediatrics','Obstetrics & Gynaecology','General Surgery','Orthopaedics','ENT','Ophthalmology','Dermatology','Psychiatry','Dental','Cardiology','Pulmonology/Chest & TB','Emergency/Casualty']
const redFlagOptions = ['RF_CHEST_PAIN_CARDIAC','RF_STROKE_SIGNS','RF_RESP_DISTRESS','RF_ALTERED_SENSORIUM','RF_SEIZURE','RF_SEVERE_BLEEDING','RF_PREGNANCY_BLEEDING','RF_ECLAMPSIA_SIGNS','RF_REDUCED_FETAL_MOVEMENT','RF_POISONING','RF_SNAKEBITE','RF_SCORPION_STING','RF_SEVERE_DEHYDRATION','RF_HIGH_FEVER_INFANT','RF_CHILD_DANGER_SIGNS','RF_SEPSIS_SIGNS','RF_MENINGITIS_SIGNS','RF_DENGUE_WARNING','RF_SUICIDAL','RF_ACUTE_PSYCHOSIS_AGITATION','RF_TRAUMA_MAJOR','RF_ANAPHYLAXIS','RF_DKA_SIGNS','RF_HYPOGLYCAEMIA','RF_HEAT_STROKE','RF_ACUTE_ABDOMEN','RF_THUNDERCLAP_HEADACHE','RF_TESTICULAR_TORSION','RF_EYE_EMERGENCY','RF_BURNS_MAJOR']

function ClinicalIntakeForm({ patient }: { patient: PatientSession }) {
  const [complaint,setComplaint]=useState('')
  const [symptoms,setSymptoms]=useState('')
  const [duration,setDuration]=useState('')
  const [history,setHistory]=useState('')
  const [medications,setMedications]=useState('')
  const [allergies,setAllergies]=useState('')
  const [age,setAge]=useState('')
  const [sex,setSex]=useState('unknown')
  const [pregnant,setPregnant]=useState('unknown')
  const [arrival,setArrival]=useState('walk-in')
  const [vitals,setVitals]=useState({temp_c:'',pulse_bpm:'',respiratory_rate:'',bp_systolic:'',bp_diastolic:'',spo2_pct:''})
  const [busy,setBusy]=useState(false)
  const [notice,setNotice]=useState('')
  const [error,setError]=useState('')
  const [slipFile,setSlipFile]=useState<File|null>(null)
  const [slipBusy,setSlipBusy]=useState(false)
  const [slipWarning,setSlipWarning]=useState('')
  const [structuredDraft,setStructuredDraft]=useState<Record<string,any>|null>(null)
  const [voiceStatus,setVoiceStatus]=useState('')
  const startVoiceCapture=()=>{
    const browserWindow=window as any
    const SpeechRecognition=browserWindow.SpeechRecognition||browserWindow.webkitSpeechRecognition
    if(!SpeechRecognition){setVoiceStatus('Voice input is not supported in this browser. You can type the symptoms instead.');return}
    try{
      const recognition=new SpeechRecognition()
      recognition.lang='en-IN'
      recognition.continuous=false
      recognition.interimResults=false
      recognition.maxAlternatives=1
      setVoiceStatus('Listening… speak clearly, then review the transcript.')
      recognition.onresult=(event:any)=>{
        const transcript=String(event.results?.[0]?.[0]?.transcript||'').trim()
        if(transcript)setSymptoms(value=>(value ? value+'\n' : '')+transcript)
        setVoiceStatus(transcript?'Transcript added to symptoms. Verify it before submitting.':'No speech was detected. You can try again or type the symptoms.')
      }
      recognition.onerror=(event:any)=>setVoiceStatus('Voice capture failed ('+String(event.error||'unknown error')+'). You can type the symptoms instead.')
      recognition.onend=()=>setVoiceStatus(value=>value==='Listening… speak clearly, then review the transcript.'?'Voice capture stopped. Review the transcript or try again.':value)
      recognition.start()
    }catch{setVoiceStatus('Could not start voice capture. Check microphone permission or type the symptoms instead.')}
  }
  const applyStructuredDraft=()=>{
    if(!structuredDraft?.fields)return
    const fields=structuredDraft.fields
    if(fields.chief_complaint?.value)setComplaint(String(fields.chief_complaint.value).slice(0,12000))
    if(fields.age_years?.value!=null)setAge(String(fields.age_years.value))
    if(fields.medications?.value)setMedications(String(fields.medications.value).slice(0,2000))
    if(fields.allergies?.value)setAllergies(String(fields.allergies.value).slice(0,1000))
    setVitals(v=>{
      const next={...v}
      if(fields.temperature_c?.value!=null)next.temp_c=String(fields.temperature_c.value)
      if(fields.pulse_bpm?.value!=null)next.pulse_bpm=String(fields.pulse_bpm.value)
      if(fields.spo2_pct?.value!=null)next.spo2_pct=String(fields.spo2_pct.value)
      if(fields.blood_pressure?.value){
        next.bp_systolic=String(fields.blood_pressure.value.systolic)
        next.bp_diastolic=String(fields.blood_pressure.value.diastolic)
      }
      return next
    })
    setSlipWarning('Candidates copied into editable fields. Verify every value against the original slip before submitting.')
  }
  const extractSlip=async()=>{
    if(!slipFile)return
    setSlipBusy(true);setError('');setSlipWarning('')
    try {
      const form=new FormData()
      form.append('file',slipFile)
      const res=await api.post('/clinical/intake/'+encodeURIComponent(patient.tokenId)+'/slip/structured',form,{headers:{Authorization:'Bearer '+patient.accessKey,'Content-Type':'multipart/form-data'}})
      setStructuredDraft(res.data.structured_draft||null)
      setComplaint(v=>(v ? v+'\n\n[Text extracted from uploaded slip — verify]\n'+res.data.extracted_text : res.data.extracted_text).slice(0,12000))
      setSlipWarning(res.data.warning||'Check the extracted text against the original slip.')
    } catch(e){setError(errorMessage(e))}
    finally{setSlipBusy(false)}
  }
  const submit=async(e:FormEvent)=>{
    e.preventDefault();setBusy(true);setError('');setNotice('')
    try {
      const vital_signs=Object.fromEntries(Object.entries(vitals).map(([k,v])=>[k,v.trim()===''?null:Number(v)]))
      const res=await api.post('/clinical/intake/'+encodeURIComponent(patient.tokenId),{
        chief_complaint:complaint,symptoms,symptom_duration:duration,medical_history:history,
        medications,allergies,age_years:age===''?null:Number(age),sex,pregnant,arrival_mode:arrival,vital_signs
      },{headers:{Authorization:'Bearer '+patient.accessKey}})
      setNotice('Intake submitted. Reference: '+res.data.assessment_id+'. A qualified clinician must assess the patient.')
    } catch(e){setError(errorMessage(e))}
    finally{setBusy(false)}
  }
  return <section className="panel form-panel clinical-intake"><PanelHeading icon={<HeartPulse size={19}/>} title={'Clinical intake · Token #'+patient.number} subtitle="Record information for clinician review. This form does not generate a diagnosis or automated priority."/>
    <div className="settings-block"><strong>Upload a general slip (optional)</strong><p>Upload a PDF, PNG or JPEG. Extracted text is added as an editable draft; the file is processed in memory and not stored.</p><div className="clinical-fields"><label>Take a photo of the slip or choose a file<input type="file" accept=".pdf,image/png,image/jpeg" capture="environment" onChange={e=>setSlipFile(e.target.files?.[0]||null)}/></label><button type="button" className="secondary-button" disabled={!slipFile||slipBusy} onClick={()=>void extractSlip()}>{slipBusy?'Extracting…':'Extract text from slip'}</button></div>{slipWarning&&<p className="muted-note">{slipWarning}</p>}{structuredDraft&&<div className="settings-block"><strong>Structured extraction candidates · Unverified</strong><p>Only explicit label/value matches are shown. Review each source excerpt before applying.</p>{Object.entries(structuredDraft.fields||{}).filter(([,candidate]:any)=>candidate).map(([key,candidate]:any)=><p key={key}><strong>{key}:</strong> {JSON.stringify(candidate.value)} <span className="muted-note">Source: {candidate.source_excerpt}</span></p>)}<button type="button" className="secondary-button" onClick={applyStructuredDraft}>Copy candidates into editable fields</button></div>}</div>
    <form className="data-form" onSubmit={submit}>
      <label>Chief complaint<textarea required maxLength={12000} value={complaint} onChange={e=>setComplaint(e.target.value)} placeholder="Describe the main reason for visit"/></label>
      <label>Symptoms<textarea value={symptoms} maxLength={4000} onChange={e=>setSymptoms(e.target.value)} placeholder="Symptoms reported by patient"/></label>
      <div className="action-row"><button type="button" className="secondary-button" onClick={startVoiceCapture}>Start voice transcription</button><span className="muted-note">Browser speech recognition · review before saving</span></div>{voiceStatus&&<p className="muted-note" role="status">{voiceStatus}</p>}
      <label>Duration<input value={duration} maxLength={100} onChange={e=>setDuration(e.target.value)} placeholder="e.g. 2 days"/></label>
      <label>Known medical history<textarea value={history} maxLength={3000} onChange={e=>setHistory(e.target.value)}/></label>
      <label>Current medications<textarea value={medications} maxLength={2000} onChange={e=>setMedications(e.target.value)}/></label>
      <label>Allergies<textarea value={allergies} maxLength={1000} onChange={e=>setAllergies(e.target.value)}/></label>
      <div className="clinical-fields">
        <label>Age (years)<input type="number" min="0" max="120" value={age} onChange={e=>setAge(e.target.value)}/></label>
        <label>Sex<select value={sex} onChange={e=>setSex(e.target.value)}><option value="unknown">Not recorded</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option></select></label>
        <label>Pregnancy status<select value={pregnant} onChange={e=>setPregnant(e.target.value)}><option value="unknown">Unknown / not recorded</option><option value="yes">Yes</option><option value="no">No</option><option value="not_applicable">Not applicable</option></select></label>
        <label>Arrival mode<select value={arrival} onChange={e=>setArrival(e.target.value)}><option>walk-in</option><option>brought by family</option><option>ambulance-referred</option></select></label>
      </div>
      <h4>Recorded observations (optional)</h4>
      <div className="clinical-fields">
        {([['temp_c','Temperature °C'],['pulse_bpm','Pulse / min'],['respiratory_rate','Respiratory rate / min'],['bp_systolic','Systolic BP'],['bp_diastolic','Diastolic BP'],['spo2_pct','SpO₂ %']] as const).map(([key,label])=><label key={key}>{label}<input type="number" step="any" value={vitals[key]} onChange={e=>setVitals(v=>({...v,[key]:e.target.value}))}/></label>)}
      </div>
      {error&&<p className="error-text">{error}</p>}{notice&&<div className="notice-banner success-banner">{notice}</div>}
      <div className="form-note"><ShieldCheck size={17}/>If the patient appears acutely unwell, follow the hospital's emergency escalation protocol immediately. Do not wait for this form or a software response.</div>
      <button className="primary-button" disabled={busy}>{busy?'Submitting…':'Submit intake for clinician review'}</button>
    </form>
  </section>
}

function ClinicianPage({token,setToken}:{token:string;setToken:(s:string)=>void}) {
  const [password,setPassword]=useState('')
  const [rows,setRows]=useState<ClinicalAssessment[]>([])
  const [selected,setSelected]=useState<ClinicalAssessment|null>(null)
  const [suggestion,setSuggestion]=useState<ClinicalSuggestion|null>(null)
  const [suggestionMessage,setSuggestionMessage]=useState('')
  const [level,setLevel]=useState('3')
  const [department,setDepartment]=useState('General Medicine')
  const [flags,setFlags]=useState<string[]>([])
  const [note,setNote]=useState('')
  const [override,setOverride]=useState('')
  const [audit,setAudit]=useState<{action:string;actor_role:string;created_at:string;details:Record<string,unknown>}[]>([])
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [status,setStatus]=useState('pending_review')
  const [batchOverview,setBatchOverview]=useState<{count:number;reviewed_priority_order:Array<any>;awaiting_clinician_review:Array<any>;unavailable:Array<any>;clinical_decisions_made:boolean;message:string}|null>(null)
  const [batchBusy,setBatchBusy]=useState(false)
  const [reassessing,setReassessing]=useState(false)
  const [reassessmentReason,setReassessmentReason]=useState('')
  const [transferDepartment,setTransferDepartment]=useState('General Medicine')
  const [transferReason,setTransferReason]=useState('')
  const [transferBusy,setTransferBusy]=useState(false)
  const [alerts,setAlerts]=useState<Array<{alert_id:string;assessment_id:string;alert_code:string;severity:string;title:string;message:string;token_number:number;patient_name:string;created_at:string;acknowledged:boolean}>>([])
  const [alertBusy,setAlertBusy]=useState<string|null>(null)
  const loadAlerts=async()=>{
    if(!token)return
    try{const r=await api.get('/clinician/alerts',{headers});setAlerts(Array.isArray(r.data?.items)?r.data.items:[])}
    catch(e){setError(errorMessage(e))}
  }
  const acknowledgeAlert=async(item:{assessment_id:string;alert_code:string;alert_id:string})=>{
    setAlertBusy(item.alert_id);setError('')
    try{await api.post('/clinician/alerts/acknowledge',{assessment_id:item.assessment_id,alert_code:item.alert_code},{headers});await loadAlerts()}
    catch(e){setError(errorMessage(e))}
    finally{setAlertBusy(null)}
  }
  const headers={Authorization:'Bearer '+token}
  const load=async()=>{if(!token)return;try{const r=await api.get<ClinicalAssessment[]>('/clinician/assessments?status='+status,{headers});setRows(r.data)}catch(e){setError(errorMessage(e))}}
  const runBatchOverview=async()=>{
    if(!rows.length)return
    setBatchBusy(true);setError('')
    try{
      const assessment_ids=rows.slice(0,50).map(row=>row.id)
      const r=await api.post('/clinician/assessments/batch',{assessment_ids},{headers})
      setBatchOverview(r.data)
    }catch(e){setError(errorMessage(e))}
    finally{setBatchBusy(false)}
  }
  useEffect(()=>{void load()},[token,status])
  useEffect(()=>{if(!token)return;void loadAlerts();const timer=window.setInterval(()=>void loadAlerts(),15000);return()=>window.clearInterval(timer)},[token])
  const login=async(e:FormEvent)=>{e.preventDefault();setBusy(true);setError('');try{const r=await api.post('/auth/clinician/login',{password});sessionStorage.setItem('qs_clinician_token',r.data.access_token);setToken(r.data.access_token);setPassword('')}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  const open=async(row:ClinicalAssessment)=>{setBusy(true);setError('');try{const [r,a,s]=await Promise.all([api.get<ClinicalAssessment>('/clinician/assessments/'+row.id,{headers}),api.get('/clinician/assessments/'+row.id+'/audit',{headers}),api.get<ClinicalSuggestion>('/clinician/assessments/'+row.id+'/suggestion',{headers}).catch(()=>null)]);setSelected(r.data);setAudit(a.data);setSuggestion(s?.data?.available?s.data:null);setSuggestionMessage(s?.data?.available===false?s.data.message||'Model is not trained yet.': '');setLevel(String(r.data.triage_level||3));setDepartment(r.data.department||'General Medicine');setTransferDepartment(r.data.department||'General Medicine');setTransferReason('');setFlags(r.data.red_flag_codes||[]);setNote('');setOverride('');setReassessing(false);setReassessmentReason('')}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  const submit=async(e:FormEvent)=>{e.preventDefault();if(!selected)return;setBusy(true);setError('');try{await api.post('/clinician/assessments/'+selected.id+'/review',{triage_level:Number(level),department,red_flag_codes:flags,reviewer_note:note,override_reason:override,model_suggestion:suggestion},{headers});setSelected(null);setSuggestion(null);setSuggestionMessage('');await load()}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  const reassess=async(e:FormEvent)=>{e.preventDefault();if(!selected)return;if(!reassessmentReason.trim()){setError('A reason is required for reassessment.');return}setBusy(true);setError('');try{await api.post('/clinician/assessments/'+selected.id+'/reassess',{triage_level:Number(level),department,red_flag_codes:flags,reviewer_note:note,reason:reassessmentReason},{headers});setSelected(null);setReassessing(false);setReassessmentReason('');await load()}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  const transferDepartmentOnly=async(e:FormEvent)=>{
    e.preventDefault()
    if(!selected)return
    setTransferBusy(true);setError('')
    try{
      await api.post('/clinician/assessments/'+selected.id+'/transfer',{department:transferDepartment,reason:transferReason},{headers})
      const [detail,history]=await Promise.all([
        api.get<ClinicalAssessment>('/clinician/assessments/'+selected.id,{headers}),
        api.get('/clinician/assessments/'+selected.id+'/audit',{headers})
      ])
      setSelected(detail.data);setAudit(history.data);setDepartment(transferDepartment);setTransferReason('')
    }catch(e){setError(errorMessage(e))}
    finally{setTransferBusy(false)}
  }
  if(!token)return <section className="panel form-panel auth-panel"><PanelHeading icon={<Stethoscope size={19}/>} title="Clinician sign in" subtitle="Restricted clinical review workspace."/><form className="data-form" onSubmit={login}><label>Clinician password<input type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} required/></label><button className="primary-button" disabled={busy}>{busy?'Signing in…':'Sign in as clinician'}</button><p className="muted-note">The backend must have QS_CLINICIAN_PASSWORD configured. Do not use a shared public password in production.</p></form></section>
  return <div className="dashboard-grid clinician-grid">{error&&<div className="notice-banner error-banner" role="alert">{error}</div>}<section className="panel"><div className="panel-header"><div><div className="panel-title"><Bell size={19}/><h3>Clinical alert centre</h3></div><p>Refreshes every 15 seconds. Alerts reflect recorded clinical assessments, not autonomous monitoring.</p></div><span className="session-token">{alerts.filter(a=>!a.acknowledged).length} unacknowledged</span></div>{alerts.length?alerts.map(item=><div className="message-item" key={item.alert_id}><div><p><strong>{item.severity==='urgent'?'Urgent · ':''}{item.title}</strong> · #{item.token_number} · {item.patient_name}</p><small>{item.message} · {new Date(item.created_at).toLocaleString()}</small><p>{item.alert_code}</p></div>{item.acknowledged?<span className="muted-note">Acknowledged</span>:<button className="secondary-button" disabled={alertBusy===item.alert_id} onClick={()=>void acknowledgeAlert(item)}>{alertBusy===item.alert_id?'Saving…':'Acknowledge'}</button>}</div>):<p className="empty-inline">No active clinical alerts in the latest feed.</p>}<p className="muted-note">Acknowledgement records the signed-in clinician role in the assessment audit trail. It does not clear a red flag or replace required clinical action.</p></section><section className="panel"><div className="panel-header"><div><div className="panel-title"><ClipboardList size={19}/><h3>Assessment worklist</h3></div><p>Review intake records submitted by patients.</p></div><button className="secondary-button" onClick={()=>{sessionStorage.removeItem('qs_clinician_token');setToken('');setSelected(null);setSuggestion(null);setSuggestionMessage('')}}><LogOut size={15}/>Sign out</button></div><div className="action-row"><select value={status} onChange={e=>setStatus(e.target.value)}><option value="pending_review">Pending review</option><option value="reviewed">Reviewed</option><option value="all">All assessments</option></select><button className="secondary-button" onClick={()=>void load()}><RefreshCw size={15}/>Refresh</button><button className="secondary-button" disabled={!rows.length||batchBusy} onClick={()=>void runBatchOverview()}>{batchBusy?'Preparing…':'Build priority board (up to 50)'}</button></div>{batchOverview&&<div className="settings-block"><strong>Smart batch priority board · {batchOverview.count} records</strong><p>{batchOverview.message}</p><h4>Clinician-confirmed priority order</h4>{batchOverview.reviewed_priority_order.map((item:any)=><div className="message-item" key={String(item.assessment_id)}><div><p><strong>Level {item.triage_level} · #{item.token_number} · {item.patient_name}</strong> · {item.department||'Department not recorded'}</p><small>{item.red_flag_codes?.length?'Clinician-recorded flags: '+item.red_flag_codes.join(', '):'No clinician-recorded red flags'} · {item.intake_complete?'Intake complete':'Missing: '+(item.missing_information||[]).join(', ')}</small><p className="muted-note">{item.chief_complaint_excerpt||'No complaint recorded'}</p></div></div>)}{!batchOverview.reviewed_priority_order.length&&<p className="empty-inline">No clinician-reviewed patients in this batch yet.</p>}<h4>Awaiting clinician review · not ranked</h4>{batchOverview.awaiting_clinician_review.map((item:any)=><div className="message-item" key={String(item.assessment_id)}><div><p><strong>#{item.token_number} · {item.patient_name}</strong> · Review required</p><small>{item.intake_complete?'Intake complete':'Missing: '+(item.missing_information||[]).join(', ')}</small><p className="muted-note">{item.chief_complaint_excerpt||'No complaint recorded'}</p></div></div>)}{batchOverview.unavailable.map((item:any)=><p key={String(item.assessment_id)}>Record {String(item.assessment_id)} · {item.error}</p>)}</div>}{rows.length?rows.map(row=><button key={row.id} className={'patient-session '+(selected?.id===row.id?'selected':'')} onClick={()=>void open(row)}><span className="session-token">#{row.token_number}</span><span><strong>{row.patient_name}</strong><small>{row.assessment_status} · {new Date(row.created_at).toLocaleString()}</small></span><ArrowRight size={16}/></button>):<p className="empty-inline">No assessments in this filter.</p>}</section>
  <section className="panel"><PanelHeading icon={<ShieldCheck size={19}/>} title="Clinician assessment" subtitle="Only a qualified clinician may record the assessment and priority."/>
    {selected?<><div className="settings-block"><strong>{selected.patient_name} · Token #{selected.token_number}</strong><p>Chief complaint: {String(selected.intake?.chief_complaint||'Not provided')}</p><p>Symptoms: {String(selected.intake?.symptoms||'Not recorded')}</p><p>History: {String(selected.intake?.medical_history||'Not recorded')}</p><p>Vitals: {JSON.stringify(selected.intake?.vital_signs||{})}</p></div>
    {suggestionMessage&&!suggestion&&<div className="notice-banner warning-banner">{suggestionMessage} Manual clinician review remains available.</div>}
    {selected.intake_quality&&<div className="settings-block"><strong>Intake completeness</strong><p>{selected.intake_quality.complete?'Required intake fields are present.':'Additional information is required before the experimental model can be interpreted.'}</p>{selected.intake_quality.missing_information.length>0&&<p>Missing: {selected.intake_quality.missing_information.join(', ')}</p>}<p className="muted-note">{selected.intake_quality.note}</p></div>}
     {suggestion&&<div className="settings-block"><strong>AI-assisted suggestion · Experimental synthetic-data model</strong>{suggestion.abstained?<><p>{suggestion.message||'The model abstained. Manual assessment is required.'}</p>{suggestion.abstention_reason&&<p>Abstention reason: {suggestion.abstention_reason}</p>}</>:<><p>Suggested level: <strong>Level {suggestion.triage_level}</strong> · {suggestion.department}</p><p>Suggested red flags: {suggestion.red_flag_codes?.length?suggestion.red_flag_codes.join(', '):'No model red flags returned'}</p>{suggestion.confidence!=null&&<p>Experimental model probability: {Math.round(suggestion.confidence*100)}% (not clinical certainty)</p>}{suggestion.department_confidence!=null&&<p>Department model probability: {Math.round(suggestion.department_confidence*100)}%</p>}{selected.assessment_status==='pending_review'&&<button type="button" className="secondary-button" onClick={()=>{if(suggestion.triage_level)setLevel(String(suggestion.triage_level));if(suggestion.department)setDepartment(suggestion.department);setFlags(suggestion.red_flag_codes||[])}}>Apply suggestion to review draft</button>}</>}<p>Prediction source: {suggestion.prediction_source||'Not reported'}</p>{suggestion.reason_codes&&suggestion.reason_codes.length>0&&<p>Reason codes: {suggestion.reason_codes.join(', ')}</p>}{suggestion.safety_triggers&&suggestion.safety_triggers.length>0&&<p>Safety-rule triggers: {suggestion.safety_triggers.join(', ')}</p>}<p className="muted-note">{suggestion.clinical_validation||'This is an experimental hackathon model, not clinically validated. Verify the patient independently; the clinician makes and records the final decision.'}</p></div>}
    {selected.assessment_status==='pending_review'?<form className="data-form" onSubmit={submit}><label>Clinician-assigned priority<select value={level} onChange={e=>setLevel(e.target.value)}>{[1,2,3,4,5].map(n=><option key={n} value={n}>Level {n}</option>)}</select></label><label>Department<select value={department} onChange={e=>setDepartment(e.target.value)}>{departments.map(d=><option key={d}>{d}</option>)}</select></label><fieldset className="flag-field"><legend>Red flags identified by clinician</legend>{redFlagOptions.map(f=><label key={f}><input type="checkbox" checked={flags.includes(f)} onChange={e=>setFlags(v=>e.target.checked?[...v,f]:v.filter(x=>x!==f))}/>{f}</label>)}</fieldset><label>Clinical review note<textarea value={note} maxLength={2000} onChange={e=>setNote(e.target.value)}/></label><label>AI override reason {suggestion&&!suggestion.abstained&&((suggestion.triage_level!=null&&Number(level)!==suggestion.triage_level)||(Boolean(suggestion.department)&&department!==suggestion.department))?'(required)':'(optional)'}<textarea value={override} maxLength={1000} required={Boolean(suggestion&&!suggestion.abstained&&((suggestion.triage_level!=null&&Number(level)!==suggestion.triage_level)||(suggestion.department&&department!==suggestion.department)))} onChange={e=>setOverride(e.target.value)}/></label><button className="primary-button" disabled={busy}>Save clinician review</button></form>:<div><div className="notice-banner success-banner">Reviewed · Level {selected.triage_level} · {selected.department}</div><button type="button" className="secondary-button" onClick={()=>{setReassessing(value=>!value);setReassessmentReason('')}}>{reassessing?'Cancel reassessment':'Reassess / update department'}</button>{reassessing&&<form className="data-form" onSubmit={reassess}><label>Updated clinician priority<select value={level} onChange={e=>setLevel(e.target.value)}>{[1,2,3,4,5].map(n=><option key={n} value={n}>Level {n}</option>)}</select></label><label>Updated department<select value={department} onChange={e=>setDepartment(e.target.value)}>{departments.map(d=><option key={d}>{d}</option>)}</select></label><fieldset className="flag-field"><legend>Red flags identified during reassessment</legend>{redFlagOptions.map(f=><label key={f}><input type="checkbox" checked={flags.includes(f)} onChange={e=>setFlags(v=>e.target.checked?[...v,f]:v.filter(x=>x!==f))}/>{f}</label>)}</fieldset><label>Reason for reassessment<textarea value={reassessmentReason} maxLength={1000} required onChange={e=>setReassessmentReason(e.target.value)} placeholder="Document why the clinician is changing the current assessment."/></label><label>Reassessment note<textarea value={note} maxLength={2000} onChange={e=>setNote(e.target.value)}/></label><button className="primary-button" disabled={busy}>{busy?'Saving…':'Save reassessment'}</button></form>}</div>}
    {selected.assessment_status==='reviewed'&&<form className="data-form department-transfer-form" onSubmit={transferDepartmentOnly}>
      <PanelHeading icon={<Building2 size={18}/>} title="Department reassignment" subtitle="For active patients only. This changes the operational destination, not clinical priority."/>
      <label>New department<select value={transferDepartment} onChange={e=>setTransferDepartment(e.target.value)}>{departments.map(d=><option key={d}>{d}</option>)}</select></label>
      <label>Reason for transfer<textarea value={transferReason} maxLength={1000} minLength={5} required onChange={e=>setTransferReason(e.target.value)} placeholder="Explain the operational reason for reassignment."/></label>
      <button className="secondary-button" disabled={transferBusy||!transferReason.trim()||transferDepartment===selected.department}>{transferBusy?'Recording transfer…':'Record department transfer'}</button>
      <p className="muted-note">The transfer is restricted to clinicians/administrators and is added to the assessment audit trail. The server rejects inactive patients and unchanged departments.</p>
    </form>}
    <div className="message-list"><h4>Audit trail</h4>{audit.map((a,i)=><div className="message-item" key={i}><div><p>{a.action} · {a.actor_role}</p>{a.action==='department_transfer'&&<small>{String(a.details?.previous_department||'Unassigned')} → {String(a.details?.new_department||'')} · {String(a.details?.reason||'No reason returned')}</small>}<small>{new Date(a.created_at).toLocaleString()}</small></div></div>)}</div></>:<p className="empty-inline">Select an assessment to review.</p>}
  </section></div>
}


type CapacitySnapshot = {
  venue_name: string; waiting: number; serving: number; configured_counters: number; busy_counters_estimate: number;
  counter_utilization_pct: number; average_service_min: number; service_sample_count: number;
  departments: Array<{ department: string; waiting: number; serving: number; estimated_wait_min: number; wait_range_min: number[]; sample_count: number; estimate_basis: string; confidence: string }>;
  alerts: Array<{ level: string; code: string; message: string }>;
  forecast_disclaimer: string; experimental_ml_wait_min?: number | null; experimental_ml_wait_notice?: string;
}
type CapacityScenario = {
  horizon_minutes: number; counters: number; avg_service_min: number;
  arrival_rate_per_hour: number; surge_factor: number; break_minutes: number;
}
type CapacitySimulation = {
  simulation_only: boolean; live_queue_modified: boolean; projected_arrivals: number;
  estimated_service_capacity: number; projected_served: number; projected_backlog: number;
  projected_utilization_pct: number; projected_wait_after_horizon_min: number; disclaimer: string;
}
type OperationalHistory = {
  period_days: number;
  totals: { registered: number; completed: number; cancelled: number };
  daily: Array<{ date: string; registered: number; completed: number; cancelled: number; average_wait_min: number | null; average_service_min: number | null }>;
  departments: Array<{ department: string; patients: number; completed: number }>;
  privacy: string;
  limitations: string;
}
function CapacityPage({venueId,loggedIn}:{venueId:string;loggedIn:boolean}) {
  const [snapshot,setSnapshot]=useState<CapacitySnapshot|null>(null)
  const [history,setHistory]=useState<OperationalHistory|null>(null)
  const [historyDays,setHistoryDays]=useState(30)
  const [historyBusy,setHistoryBusy]=useState(false)
  const [historyError,setHistoryError]=useState('')
  const [scenario,setScenario]=useState<CapacityScenario>({horizon_minutes:60,counters:5,avg_service_min:15,arrival_rate_per_hour:8,surge_factor:1,break_minutes:0})
  const [simulation,setSimulation]=useState<CapacitySimulation|null>(null)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const alerts = Array.isArray(snapshot?.alerts) ? snapshot.alerts : []
  const departments = Array.isArray(snapshot?.departments) ? snapshot.departments : []
  const load=async()=>{if(!venueId||!loggedIn)return;setBusy(true);setError('');try{const r=await api.get<CapacitySnapshot>('/operations/capacity/'+encodeURIComponent(venueId));setSnapshot(r.data && typeof r.data === 'object' ? r.data : null)}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  const loadHistory=async()=>{
    if(!venueId||!loggedIn){setHistory(null);return}
    setHistoryBusy(true);setHistoryError('')
    try{const r=await api.get<OperationalHistory>('/operations/history/'+encodeURIComponent(venueId),{params:{days:historyDays}});setHistory(r.data)}
    catch(e){setHistoryError(errorMessage(e))}
    finally{setHistoryBusy(false)}
  }
  useEffect(()=>{setSnapshot(null);setSimulation(null);void load()},[venueId,loggedIn])
  useEffect(()=>{setHistory(null);void loadHistory()},[venueId,loggedIn,historyDays])
  const runSimulation=async(e:FormEvent)=>{e.preventDefault();if(!venueId)return;setBusy(true);setError('');try{const r=await api.post<CapacitySimulation>('/operations/simulate/'+encodeURIComponent(venueId),scenario);setSimulation(r.data)}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
  if(!loggedIn)return <section className="panel"><p className="empty-inline">Staff or administrator sign-in is required. Open Patient Queue to authenticate before viewing operational capacity.</p></section>
  return <div className="dashboard-content">
    {error&&<div className="notice-banner error-banner" role="alert">{error}</div>}
    <section className="metrics-grid">
      {[{label:'Waiting workload',value:snapshot?.waiting??'—'},{label:'Currently serving',value:snapshot?.serving??'—'},{label:'Counter utilisation',value:snapshot?snapshot.counter_utilization_pct+'%':'—'},{label:'Observed service time',value:snapshot?snapshot.average_service_min+' min':'—'},{label:'Experimental ML wait estimate',value:snapshot?(snapshot.experimental_ml_wait_min==null?'Unavailable':snapshot.experimental_ml_wait_min+' min'):'—'}].map(item=><article className="metric-card" key={item.label}><div className="metric-top"><span>{item.label}</span><div className="metric-icon emerald"><Gauge size={19}/></div></div><div className="metric-value">{item.value}</div><div className="metric-description">Aggregate operational data</div><div className="metric-bottom-line"/></article>)}
    </section>
    <section className="panel">
      <div className="panel-header"><div><div className="panel-title"><Activity size={19}/><h3>Live hospital flow map · schematic</h3></div><p>Current aggregate snapshot of waiting workload and counter activity.</p></div></div>
      <div className="live-flow-map">
        <article className="flow-node"><span>Waiting area</span><strong>{snapshot?.waiting??'—'}</strong><small>patients waiting</small></article>
        <div className="flow-arrow" aria-hidden="true">→</div>
        <article className="flow-node flow-node-wide"><span>Active counters</span><strong>{snapshot?.serving??'—'} / {snapshot?.configured_counters??'—'}</strong><small>serving / configured counters</small><div className="counter-grid">{Array.from({length:Math.min(snapshot?.configured_counters??0,20)},(_,index)=><span className={'counter-tile '+(index<(snapshot?.busy_counters_estimate??0)?'busy':'')} key={index}>Counter {index+1}</span>)}</div></article>
        <div className="flow-arrow" aria-hidden="true">→</div>
        <article className="flow-node"><span>Counter utilisation</span><strong>{snapshot?.counter_utilization_pct??'—'}{snapshot?'%':''}</strong><small>{snapshot?.service_sample_count??0} completed service samples</small></article>
      </div>
      {departments.length>0&&<div className="department-chip-row">{departments.map(department=><span className="department-chip" key={department.department}>{department.department}: {department.waiting} waiting · {department.serving} serving</span>)}</div>}
      <p className="muted-note">Schematic operational view only; this is not a floorplan, patient-specific forecast or validated live hospital digital twin.</p>
    </section>
    <section className="panel">
      <div className="panel-header"><div><div className="panel-title"><Activity size={19}/><h3>Capacity monitor</h3></div><p>{snapshot?.venue_name||'Hospital'} · {snapshot?.configured_counters??'—'} configured counters · {snapshot?.service_sample_count??0} completed service samples</p></div><button className="secondary-button" onClick={()=>void load()} disabled={busy}><RefreshCw size={15}/>Refresh</button></div>
      {alerts.length ? alerts.map(a=><div className={'notice-banner '+(a.level==='warning'?'warning-banner':'')} key={a.code}><AlertCircle size={17}/>{a.message}</div>) : <p className="empty-inline">No operational congestion rules are currently triggered.</p>}
      <h4>Department workload and estimated waits</h4>
      {departments.length ? <div className="table-wrap"><table className="queue-table"><thead><tr><th>Department</th><th>Waiting</th><th>Serving</th><th>Estimated wait</th><th>Confidence</th></tr></thead><tbody>{departments.map(d=><tr key={d.department}><td>{d.department}</td><td>{d.waiting}</td><td>{d.serving}</td><td>{d.estimated_wait_min} min ({Array.isArray(d.wait_range_min) && d.wait_range_min.length >= 2 ? `${d.wait_range_min[0]}–${d.wait_range_min[1]}` : 'range unavailable'} min)</td><td>{d.confidence}</td></tr>)}</tbody></table></div> : <p className="empty-inline">No active department workload.</p>}
      <p className="muted-note">{snapshot?.forecast_disclaimer||'Wait estimates are operational planning ranges, not guaranteed appointment times.'} Estimates use a venue fallback until at least three completed service samples are available; confidence remains low with fewer than ten samples.</p><p className="muted-note">{snapshot?.experimental_ml_wait_notice}</p>
    </section>
    <section className="panel history-panel">
      <div className="panel-header"><div><div className="panel-title"><Activity size={19}/><h3>Historical flow intelligence</h3></div><p>Daily aggregate activity over the last {historyDays} days. No patient identifiers are exposed.</p></div><div className="action-row"><label>History window<select value={historyDays} onChange={e=>setHistoryDays(Number(e.target.value))}><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select></label><button className="secondary-button" onClick={()=>void loadHistory()} disabled={historyBusy}><RefreshCw size={15}/>{historyBusy?'Loading…':'Refresh history'}</button></div></div>
      {historyError&&<div className="notice-banner error-banner" role="alert">{historyError}</div>}
      {history&&<><div className="history-total-grid">
        <div><span>Registered</span><strong>{history.totals.registered}</strong></div>
        <div><span>Completed</span><strong>{history.totals.completed}</strong></div>
        <div><span>Cancelled</span><strong>{history.totals.cancelled}</strong></div>
      </div>
      <div className="history-chart" role="img" aria-label={"Daily registrations and completed visits for the last "+historyDays+" days"}>
        {history.daily.filter((_,index)=>index%Math.max(1,Math.ceil(history.daily.length/15))===0||index===history.daily.length-1).map(day=>{
          const maximum=Math.max(1,...history.daily.map(item=>Math.max(item.registered,item.completed)))
          return <div className="history-day" key={day.date} title={day.date+': '+day.registered+' registered, '+day.completed+' completed'}>
            <span className="history-day-label">{day.date.slice(5)}</span>
            <div className="history-bar-pair"><i className="history-registered" style={{height:Math.max(2,day.registered/maximum*100)+'%'}}/><i className="history-completed" style={{height:Math.max(2,day.completed/maximum*100)+'%'}}/></div>
          </div>
        })}
      </div>
      <div className="history-legend"><span><i className="history-registered-key"/>Registered</span><span><i className="history-completed-key"/>Completed</span></div>
      <h4>Department activity</h4>
      {history.departments.length?<div className="table-wrap"><table className="queue-table"><thead><tr><th>Department</th><th>Patients</th><th>Completed</th></tr></thead><tbody>{history.departments.map(item=><tr key={item.department}><td>{item.department}</td><td>{item.patients}</td><td>{item.completed}</td></tr>)}</tbody></table></div>:<p className="empty-inline">No historical department activity in this period.</p>}
      <p className="muted-note">{history.privacy} {history.limitations}</p></>}
      {!history&&historyBusy&&<p className="empty-inline">Loading aggregate operational history…</p>}
    </section>
    <section className="panel form-panel">
      <PanelHeading icon={<Gauge size={19}/>} title="Digital-twin scenario lab" subtitle="Change assumptions and explore a hypothetical future queue. This does not change live operations."/>
      <form className="data-form" onSubmit={runSimulation}>
        <div className="clinical-fields">
          <label>Forecast horizon (minutes)<input type="number" min="15" max="480" value={scenario.horizon_minutes} onChange={e=>setScenario(s=>({...s,horizon_minutes:Number(e.target.value)}))}/></label>
          <label>Staffed counters<input type="number" min="1" max="30" value={scenario.counters} onChange={e=>setScenario(s=>({...s,counters:Number(e.target.value)}))}/></label>
          <label>Average service time (minutes)<input type="number" min="1" max="180" step="0.5" value={scenario.avg_service_min} onChange={e=>setScenario(s=>({...s,avg_service_min:Number(e.target.value)}))}/></label>
          <label>Arrivals per hour<input type="number" min="0" max="300" step="0.5" value={scenario.arrival_rate_per_hour} onChange={e=>setScenario(s=>({...s,arrival_rate_per_hour:Number(e.target.value)}))}/></label>
          <label>Demand surge multiplier<input type="number" min="0.25" max="5" step="0.25" value={scenario.surge_factor} onChange={e=>setScenario(s=>({...s,surge_factor:Number(e.target.value)}))}/></label>
          <label>Break time (minutes)<input type="number" min="0" max="120" value={scenario.break_minutes} onChange={e=>setScenario(s=>({...s,break_minutes:Number(e.target.value)}))}/></label>
        </div>
        <button className="primary-button" disabled={busy}>{busy?'Calculating…':'Run isolated scenario'}<ArrowRight size={16}/></button>
      </form>
      {simulation&&<div className="settings-block"><strong>Scenario result · Simulation only</strong><div className="patient-stats"><div><span>Projected arrivals</span><strong>{simulation.projected_arrivals}</strong></div><div><span>Estimated service capacity</span><strong>{simulation.estimated_service_capacity}</strong></div><div><span>Projected backlog</span><strong>{simulation.projected_backlog}</strong></div></div><p>Projected counter utilisation: <strong>{simulation.projected_utilization_pct}%</strong> · Estimated wait after horizon: <strong>{simulation.projected_wait_after_horizon_min} min</strong></p><p className="muted-note">{simulation.disclaimer}</p><div className="form-note"><ShieldCheck size={17}/>Live queue modified: no. Scenario inputs are not applied to hospital settings.</div></div>}
    </section>
  </div>
}


type BulkRegistrationResponse = {
  submitted:number; created:number; rejected:number; warning:string;
  results:Array<{row:number;ok:boolean;token_id?:string;token_number?:number;access_key?:string;error?:string}>
}
function BulkRegistrationPanel({venueId,loggedIn}:{venueId:string;loggedIn:boolean}) {
  const [csv,setCsv]=useState('')
  const [result,setResult]=useState<BulkRegistrationResponse|null>(null)
  const [showAccessKeys,setShowAccessKeys]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const submit=async(event:FormEvent)=>{
    event.preventDefault()
    if(!venueId)return
    setBusy(true);setError('');setResult(null)
    try{
      const lines=csv.split(/\r?\n/).map(line=>line.trim()).filter(Boolean)
      const data=lines.filter((line,index)=>!(index===0&&/^name\s*,/i.test(line)))
      if(!data.length)throw new Error('Add at least one patient row.')
      if(data.length>50)throw new Error('A batch can contain at most 50 patients.')
      const records=data.map((line,index)=>{
        const [name,phone,travel]=line.split(',').map(value=>value.trim())
        if(!name||!phone)throw new Error('Row '+(index+1)+' must contain name and phone.')
        const travel_min=travel?Number(travel):15
        if(!Number.isInteger(travel_min)||travel_min<0||travel_min>180)throw new Error('Row '+(index+1)+' has an invalid travel time.')
        return {name,phone,travel_min}
      })
      const response=await api.post<BulkRegistrationResponse>('/staff/bulk-register/'+encodeURIComponent(venueId),{records})
      setResult(response.data)
      setShowAccessKeys(false)
    }catch(e){setError(e instanceof Error?e.message:errorMessage(e))}
    finally{setBusy(false)}
  }
  return <section className="panel form-panel bulk-registration-panel">
    <PanelHeading icon={<Users size={19}/>} title="Staff bulk registration" subtitle="Register up to 50 patients in one submission. Individual row outcomes are returned."/>
    {!loggedIn?<p className="empty-inline">Staff or administrator sign-in is required. Open Patient Queue to authenticate before using bulk registration.</p>:<>
      <form className="data-form" onSubmit={submit}>
        <label>Patient rows · CSV<textarea value={csv} onChange={e=>setCsv(e.target.value)} rows={6} placeholder={'Name,Phone,Travel minutes\nAarav Kumar,9876543210,15\nMira Shah,9876543211,20'} required/></label>
        <p className="muted-note">Use one patient per line: name, phone, travel minutes. Do not include commas inside names. Leave travel time blank to use 15 minutes. Maximum 50 rows.</p>
        {error&&<div className="notice-banner error-banner" role="alert">{error}</div>}
        <button className="primary-button" disabled={busy||!csv.trim()}>{busy?'Registering batch…':'Register patient batch'}<ArrowRight size={16}/></button>
      </form>
      {result&&<div className="settings-block"><div className="panel-header"><strong>Batch result · {result.created} created · {result.rejected} rejected</strong><div className="action-row"><button type="button" className="secondary-button" onClick={()=>setShowAccessKeys(value=>!value)}>{showAccessKeys?'Hide access keys':'Reveal access keys'}</button><button type="button" className="secondary-button" onClick={()=>{setResult(null);setShowAccessKeys(false)}}>Clear results</button></div></div><p className="muted-note">{result.warning}</p>
        <div className="bulk-result-list">{result.results.map(item=><div className="message-item" key={item.row}><div><p><strong>CSV row {item.row}</strong> · {item.ok?'Token #'+item.token_number:'Rejected'}</p>{item.ok?<p className="bulk-access-key"><span>One-time patient access key</span><code>{showAccessKeys?item.access_key:'Hidden — reveal to hand to the patient'}</code></p>:<small>{item.error}</small>}</div><span className={'status-pill '+(item.ok?'done':'cancelled')}>{item.ok?'Created':'Rejected'}</span></div>)}</div>
      </div>}
    </>}
  </section>
}

export default App
