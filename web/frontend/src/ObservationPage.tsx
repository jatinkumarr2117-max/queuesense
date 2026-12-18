import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Activity, AlertCircle, CheckCircle2, HeartPulse, RefreshCw, ShieldCheck } from 'lucide-react'
import api, { errorMessage } from './api'

type QueueToken = { id: string | number; number: number; name: string; status: string }
type Observation = {
  id: string
  token_id: string
  token_number: number
  patient_name: string
  patient_status: string
  observed_at: string
  actor_role: string
  vital_signs: Record<string, number | null>
  note: string
  staff_concern: boolean
  concern_note: string
  acknowledged: boolean
  acknowledged_by?: string | null
  acknowledged_at?: string | null
}

export default function ObservationPage({
  staffToken,
  staffRole,
  clinicianToken,
  tokens,
}: {
  staffToken: string
  staffRole: 'staff' | 'admin'
  clinicianToken: string
  tokens: QueueToken[]
}) {
  const [items, setItems] = useState<Observation[]>([])
  const [selectedToken, setSelectedToken] = useState('')
  const [vitals, setVitals] = useState({ temp_c: '', pulse_bpm: '', respiratory_rate: '', bp_systolic: '', bp_diastolic: '', spo2_pct: '' })
  const [note, setNote] = useState('')
  const [staffConcern, setStaffConcern] = useState(false)
  const [concernNote, setConcernNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const accessToken = staffToken || clinicianToken
  const headers = { Authorization: 'Bearer ' + accessToken }
  const activeTokens = tokens.filter(token => token.status === 'waiting' || token.status === 'serving')

  const load = async () => {
    if (!accessToken) return
    setBusy(true)
    setError('')
    try {
      const response = await api.get('/observations/watch', { headers })
      setItems(Array.isArray(response.data?.items) ? response.data.items : [])
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (activeTokens.length && !selectedToken) setSelectedToken(String(activeTokens[0].id))
  }, [activeTokens, selectedToken])

  useEffect(() => {
    if (accessToken) void load()
  }, [accessToken])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!selectedToken) return
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const vital_signs = Object.fromEntries(Object.entries(vitals).map(([key, value]) => [key, value.trim() === '' ? null : Number(value)]))
      const response = await api.post('/observations/' + encodeURIComponent(selectedToken), {
        vital_signs,
        note,
        staff_concern: staffConcern,
        concern_note: concernNote,
      }, { headers })
      setMessage(response.data?.message || 'Observation recorded.')
      setVitals({ temp_c: '', pulse_bpm: '', respiratory_rate: '', bp_systolic: '', bp_diastolic: '', spo2_pct: '' })
      setNote('')
      setStaffConcern(false)
      setConcernNote('')
      await load()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const acknowledge = async (id: string) => {
    const reviewerToken = clinicianToken || (staffRole === 'admin' ? staffToken : '')
    if (!reviewerToken) {
      setError('Clinician or administrator sign-in is required to acknowledge a concern.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/observations/' + encodeURIComponent(id) + '/acknowledge', {}, {
        headers: { Authorization: 'Bearer ' + reviewerToken },
      })
      setMessage('Staff concern acknowledged. Follow the hospital reassessment protocol.')
      await load()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  if (!accessToken) {
    return <section className="panel form-panel"><div className="panel-title"><ShieldCheck size={19} /><h3>Staff authentication required</h3></div><p>Sign in through Patient Queue before recording or viewing patient observations.</p></section>
  }

  return <div className="dashboard-content">
    {error && <div className="notice-banner error-banner" role="alert"><AlertCircle size={18} />{error}</div>}
    {message && <div className="notice-banner success-banner" role="status"><CheckCircle2 size={18} />{message}</div>}
    <section className="panel form-panel">
      <div className="panel-header"><div><div className="panel-title"><HeartPulse size={19} /><h3>Record patient observation</h3></div><p>Save a time-stamped observation for a waiting or serving patient.</p></div></div>
      {activeTokens.length ? <form className="data-form" onSubmit={submit}>
        <label>Active patient token<select value={selectedToken} onChange={event => setSelectedToken(event.target.value)}>{activeTokens.map(token => <option key={token.id} value={String(token.id)}>#{token.number} · {token.name} · {token.status}</option>)}</select></label>
        <div className="clinical-fields">
          {([['temp_c', 'Temperature °C'], ['pulse_bpm', 'Pulse / min'], ['respiratory_rate', 'Respiratory rate / min'], ['bp_systolic', 'Systolic BP'], ['bp_diastolic', 'Diastolic BP'], ['spo2_pct', 'SpO₂ %']] as const).map(([key, label]) => <label key={key}>{label}<input type="number" step="any" value={vitals[key]} onChange={event => setVitals(current => ({ ...current, [key]: event.target.value }))} /></label>)}
        </div>
        <label>Observation note<textarea maxLength={1000} value={note} onChange={event => setNote(event.target.value)} placeholder="Optional factual observation note" /></label>
        <label className="flag-field"><input type="checkbox" checked={staffConcern} onChange={event => setStaffConcern(event.target.checked)} /> Staff concern — request clinician reassessment</label>
        {staffConcern && <label>Reason for concern<textarea required maxLength={1000} value={concernNote} onChange={event => setConcernNote(event.target.value)} placeholder="Describe the concern factually; do not enter an AI diagnosis." /></label>}
        <p className="form-note"><ShieldCheck size={17} />Measurements are stored as recorded. QueueSense does not interpret vital signs or autonomously detect deterioration. Follow hospital escalation procedures immediately when concerned.</p>
        <button className="primary-button" disabled={busy || (!note.trim() && Object.values(vitals).every(value => !value.trim()))}>{busy ? 'Saving…' : 'Save observation'}</button>
      </form> : <p className="empty-inline">No waiting or serving patients are available. Sign in to the staff queue and refresh the active patient list.</p>}
    </section>
    <section className="panel">
      <div className="panel-header"><div><div className="panel-title"><Activity size={19} /><h3>Observation watch</h3></div><p>Manual staff concerns are shown first. Clinician acknowledgement is recorded.</p></div><button className="secondary-button" onClick={() => void load()} disabled={busy}><RefreshCw size={15} />Refresh</button></div>
      {items.length ? items.map(item => <article className="message-item" key={item.id}>
        <div><p><strong>#{item.token_number} · {item.patient_name}</strong> · {item.patient_status}</p><small>{new Date(item.observed_at).toLocaleString()} · recorded by {item.actor_role}</small>
          <p>Observations: {Object.entries(item.vital_signs || {}).filter(([, value]) => value !== null).map(([key, value]) => key + ': ' + value).join(' · ') || 'No numeric measurements recorded'}</p>
          {item.note && <p>{item.note}</p>}
          {item.staff_concern && <p className="muted-note"><strong>Staff concern:</strong> {item.concern_note}</p>}
          {item.acknowledged && <p className="muted-note">Acknowledged by {item.acknowledged_by} · {item.acknowledged_at ? new Date(item.acknowledged_at).toLocaleString() : ''}</p>}
        </div>
        {item.staff_concern && !item.acknowledged && (clinicianToken || staffRole === 'admin') && <button className="secondary-button" disabled={busy} onClick={() => void acknowledge(item.id)}>Acknowledge</button>}
      </article>) : <p className="empty-inline">No observations have been recorded for active patients.</p>}
      <p className="muted-note">This is a staff-recorded observation and escalation log, not an automated deterioration prediction system.</p>
    </section>
  </div>
}
