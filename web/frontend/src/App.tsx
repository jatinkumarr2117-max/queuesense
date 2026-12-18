import React, { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from './api'
import './App.css'

type Venue = {
  id: string | number
  name: string
  status?: string
  is_open?: boolean | number
  notice?: string
  delay_min?: number
}

type QueueStatus = {
  token_id: number
  number: number
  name: string
  venue_name: string
  status: string
  asked_still?: number
  people_ahead: number
  estimated_wait_min: number
  now_serving: number
  notice?: string | null
  delay_min?: number
}

type QueueMessage = {
  id: number
  text: string
  kind?: string
  created_at?: string
}

type PatientSession = {
  token_id: string
  token_number: string
  access_key: string
  name: string
  venue_id: string
}

type IntakeForm = {
  chief_complaint: string
  symptoms: string
  symptom_duration: string
  medical_history: string
  current_medications: string
  allergies: string
  age_years: string
  sex: string
  pregnant: string
  arrival_mode: string
  temperature: string
  pulse: string
  respiratory_rate: string
  systolic_bp: string
  diastolic_bp: string
  oxygen_saturation: string
}

const emptyIntake: IntakeForm = {
  chief_complaint: '',
  symptoms: '',
  symptom_duration: '',
  medical_history: '',
  current_medications: '',
  allergies: '',
  age_years: '',
  sex: '',
  pregnant: '',
  arrival_mode: 'walk-in',
  temperature: '',
  pulse: '',
  respiratory_rate: '',
  systolic_bp: '',
  diastolic_bp: '',
  oxygen_saturation: '',
}

function loadSavedPatients(): PatientSession[] {
  try {
    const saved = sessionStorage.getItem('qs_patients')

    if (saved) {
      const parsed = JSON.parse(saved)
      if (Array.isArray(parsed)) return parsed
    }

    // Migrate the previous single-patient session.
    const accessKey = sessionStorage.getItem('qs_access_token')
    const tokenId = sessionStorage.getItem('qs_token_id')

    if (accessKey && tokenId) {
      return [{
        token_id: tokenId,
        token_number: sessionStorage.getItem('qs_token_number') || '',
        access_key: accessKey,
        name: 'Patient',
        venue_id: '',
      }]
    }
  } catch {
    return []
  }

  return []
}

export default function App() {
  const [venues, setVenues] = useState<Venue[]>([])
  const [venueId, setVenueId] = useState('')
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [travelMin, setTravelMin] = useState('15')

  // Multiple patient sessions are stored independently.
  const [patients, setPatients] = useState<PatientSession[]>(
    loadSavedPatients,
  )

  const [tokenId, setTokenId] = useState(
    sessionStorage.getItem('qs_token_id') || '',
  )
  const [tokenNumber, setTokenNumber] = useState(
    sessionStorage.getItem('qs_token_number') || '',
  )

  const [activeTab, setActiveTab] = useState<'join' | 'queue'>(
    sessionStorage.getItem('qs_token_id') ? 'queue' : 'join',
  )

  const [queue, setQueue] = useState<QueueStatus | null>(null)
  const [messages, setMessages] = useState<QueueMessage[]>([])
  const [intake, setIntake] = useState<IntakeForm>(emptyIntake)

  const [loadingVenues, setLoadingVenues] = useState(true)
  const [registering, setRegistering] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [refreshing, setRefreshing] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [showIntake, setShowIntake] = useState(false)

  // Keep the patient's list saved in this browser tab.
  useEffect(() => {
    sessionStorage.setItem('qs_patients', JSON.stringify(patients))
  }, [patients])

  // Keep the existing single-token API interceptor in sync.
  const activatePatient = (patient: PatientSession) => {
    sessionStorage.setItem('qs_access_token', patient.access_key)
    sessionStorage.setItem('qs_token_id', patient.token_id)
    sessionStorage.setItem('qs_token_number', patient.token_number)

    setTokenId(patient.token_id)
    setTokenNumber(patient.token_number)
    setQueue(null)
    setMessages([])
    setShowIntake(false)
    setIntake(emptyIntake)
    setActiveTab('queue')
    setError('')
    setSuccess('')

    void refreshStatus(patient.token_id)
  }

  // Load hospitals and clinics.
  const loadVenues = useCallback(async () => {
    setLoadingVenues(true)

    try {
      const response = await api.get('/venues')
      const list: Venue[] = Array.isArray(response.data)
        ? response.data
        : []

      setVenues(list)

      if (list.length && !venueId) {
        setVenueId(String(list[0].id))
      }
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoadingVenues(false)
    }
  }, [venueId])

  // Refresh the currently selected patient's status and messages.
  const refreshStatus = useCallback(async (id?: string) => {
    const selectedId = id || tokenId

    if (!selectedId) return

    setRefreshing(true)

    try {
      const statusResponse = await api.get(`/status/${selectedId}`)
      setQueue(statusResponse.data)

      try {
        const messageResponse = await api.get(`/messages/${selectedId}`)

        setMessages(
          Array.isArray(messageResponse.data)
            ? messageResponse.data
            : [],
        )
      } catch {
        setMessages([])
      }
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setRefreshing(false)
    }
  }, [tokenId])

  useEffect(() => {
    void loadVenues()
  }, [loadVenues])

  // Restore a saved patient session on initial page load.
  useEffect(() => {
    if (!patients.length) return

    const currentId = sessionStorage.getItem('qs_token_id')
    const currentPatient = patients.find(
      (patient) => patient.token_id === currentId,
    )

    if (currentPatient) {
      sessionStorage.setItem(
        'qs_access_token',
        currentPatient.access_key,
      )
      setTokenId(currentPatient.token_id)
      setTokenNumber(currentPatient.token_number)
      setActiveTab('queue')
    } else if (!currentId) {
      setActiveTab('join')
    }
    // Runs once to restore the existing browser session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Automatic queue updates every 15 seconds.
  useEffect(() => {
    if (
      !tokenId ||
      !sessionStorage.getItem('qs_access_token') ||
      activeTab !== 'queue'
    ) {
      return
    }

    void refreshStatus(tokenId)

    const timer = window.setInterval(() => {
      void refreshStatus(tokenId)
    }, 15000)

    return () => window.clearInterval(timer)
  }, [tokenId, refreshStatus, activeTab])

  // Register a new patient without overwriting existing patient records.
  const register = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault()

    setError('')
    setSuccess('')

    if (!venueId) {
      setError('Please select a hospital or clinic.')
      return
    }

    if (name.trim().length < 2) {
      setError('Please enter the full name.')
      return
    }

    if (phone.trim().length < 7) {
      setError('Please enter a valid phone number.')
      return
    }

    setRegistering(true)

    try {
      const response = await api.post('/join', {
        venue_id: venueId,
        name: name.trim(),
        phone: phone.trim(),
        travel_min: Number(travelMin),
      })

      const result = response.data

      if (!result.access_key || !result.token_id) {
        throw new Error(
          'Registration response did not contain a valid queue token.',
        )
      }

      const newPatient: PatientSession = {
        token_id: String(result.token_id),
        token_number: String(result.number ?? ''),
        access_key: result.access_key,
        name: name.trim(),
        venue_id: venueId,
      }

      // Add the new patient while retaining all previous patients.
      setPatients((previous) => {
        const updated = [
          ...previous.filter(
            (patient) => patient.token_id !== newPatient.token_id,
          ),
          newPatient,
        ]

        sessionStorage.setItem(
          'qs_patients',
          JSON.stringify(updated),
        )

        return updated
      })

      // Activate the new patient's credentials.
      sessionStorage.setItem(
        'qs_access_token',
        newPatient.access_key,
      )
      sessionStorage.setItem(
        'qs_token_id',
        newPatient.token_id,
      )
      sessionStorage.setItem(
        'qs_token_number',
        newPatient.token_number,
      )

      setTokenId(newPatient.token_id)
      setTokenNumber(newPatient.token_number)
      setQueue(null)
      setMessages([])
      setShowIntake(false)
      setIntake(emptyIntake)

      // Clear the registration fields for the next patient.
      setName('')
      setPhone('')
      setTravelMin('15')

      setActiveTab('queue')

      setSuccess(
        `Token ${newPatient.token_number} generated successfully for ${newPatient.name}.`,
      )

      await refreshStatus(newPatient.token_id)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setRegistering(false)
    }
  }

  // Switch back to registration without deleting any patient.
  const openRegistration = () => {
    setActiveTab('join')
    setError('')
    setSuccess('')
    setName('')
    setPhone('')
    setTravelMin('15')
    setShowIntake(false)
  }

  // Select an existing patient.
  const selectPatient = (patient: PatientSession) => {
    activatePatient(patient)
  }

  // Update clinical intake fields.
  const updateIntake = (
    field: keyof IntakeForm,
    value: string,
  ) => {
    setIntake((previous) => ({
      ...previous,
      [field]: value,
    }))
  }

  // Submit clinical information.
  const submitIntake = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault()

    setError('')
    setSuccess('')

    if (
      !tokenId ||
      !sessionStorage.getItem('qs_access_token')
    ) {
      setError('No active queue token found. Please select a patient.')
      return
    }

    if (queue?.status === 'noshow') {
      setError('This queue token has expired. Please register again.')
      return
    }

    if (!intake.chief_complaint.trim()) {
      setError('Please enter the chief complaint.')
      return
    }

    const vital_signs: Record<string, number> = {}

    const mappings: [keyof IntakeForm, string][] = [
      ['temperature', 'temp_c'],
      ['pulse', 'pulse_bpm'],
      ['respiratory_rate', 'respiratory_rate'],
      ['systolic_bp', 'bp_systolic'],
      ['diastolic_bp', 'bp_diastolic'],
      ['oxygen_saturation', 'spo2_pct'],
    ]

    mappings.forEach(([field, key]) => {
      const value = intake[field]

      if (value.trim() !== '') {
        const numericValue = Number(value)

        if (Number.isFinite(numericValue)) {
          vital_signs[key] = numericValue
        }
      }
    })

    const payload = {
      chief_complaint: intake.chief_complaint.trim(),
      symptoms: intake.symptoms,
      symptom_duration: intake.symptom_duration || null,
      medical_history: intake.medical_history || null,
      current_medications: intake.current_medications || null,
      allergies: intake.allergies || null,
      vital_signs,
      age_years:
        intake.age_years === ''
          ? null
          : Number(intake.age_years),
      sex: intake.sex || null,
      pregnant: intake.pregnant || null,
      arrival_mode: intake.arrival_mode || 'walk-in',
    }

    setSubmitting(true)

    try {
      await api.post(`/clinical/intake/${tokenId}`, payload)

      setSuccess('Clinical intake submitted successfully.')
      setShowIntake(false)

      await refreshStatus(tokenId)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  // Confirm that the patient is still present.
  const confirmArrival = async () => {
    setError('')
    setSuccess('')

    if (
      !tokenId ||
      !sessionStorage.getItem('qs_access_token')
    ) {
      setError('No active queue token found. Please select a patient.')
      return
    }

    if (
      queue?.status !== 'waiting' ||
      queue?.asked_still !== 1
    ) {
      setError(
        'There is no pending arrival confirmation for this token.',
      )
      return
    }

    setConfirming(true)

    try {
      await api.post(`/confirm/${tokenId}`)

      setSuccess('Patient presence confirmed successfully.')

      await refreshStatus(tokenId)
    } catch (err) {
      setError(errorMessage(err))
      await refreshStatus(tokenId)
    } finally {
      setConfirming(false)
    }
  }

  // Remove the selected patient's local session only.
  // This does not cancel or delete the backend queue token.
  const removeLocalSession = () => {
    const remaining = patients.filter(
      (patient) => patient.token_id !== tokenId,
    )

    setPatients(remaining)
    sessionStorage.setItem(
      'qs_patients',
      JSON.stringify(remaining),
    )

    sessionStorage.removeItem('qs_access_token')
    sessionStorage.removeItem('qs_token_id')
    sessionStorage.removeItem('qs_token_number')

    setTokenId('')
    setTokenNumber('')
    setQueue(null)
    setMessages([])
    setShowIntake(false)
    setIntake(emptyIntake)
    setActiveTab('join')

    setError('')
    setSuccess(
      'This patient was removed from the local patient list. Their backend queue token has not been cancelled.',
    )
  }

  const activeVenue = venues.find(
    (venue) => String(venue.id) === venueId,
  )

  const isNoShow = queue?.status === 'noshow'

  const activePatient = patients.find(
    (patient) => patient.token_id === tokenId,
  )

  return (
    <div className="app-shell">
      <header className="topbar">
        <a
          className="brand"
          href="#"
          onClick={(event) => event.preventDefault()}
        >
          <span className="brand-mark">Q</span>
          <span>
            <strong>QueueSense</strong>
            <small>SMART OPD EXPERIENCE</small>
          </span>
        </a>

        <div className="topbar-right">
          <span className="system-status">
            <span className="pulse-dot" />
            Queue management portal
          </span>
          <span className="avatar">P</span>
        </div>
      </header>

      <main className="main-wrap">
        <section className="welcome-row">
          <div>
            <div className="eyebrow">
              <span className="eyebrow-line" />
              SMARTER HEALTHCARE, LESS WAITING
            </div>

            <h1>
              Care begins
              <br />
              without the <span>long wait.</span>
            </h1>

            <p className="lead">
              Register multiple patients, manage their queue tokens,
              and share clinical information before consultation.
            </p>
          </div>

          <div className="hero-art" aria-hidden="true">
            <div className="hero-circle circle-one" />
            <div className="hero-circle circle-two" />
            <div className="hero-cross">+</div>
            <div className="hero-card">
              <b>QueueSense</b>
              <br />
              Smart OPD queue
            </div>
            <div className="hero-mini">
              ● Live queue updates
            </div>
          </div>
        </section>

        {(error || success) && (
          <div
            className={`alert ${
              error ? 'alert-error' : 'alert-success'
            }`}
          >
            <span>{error || success}</span>

            <button
              type="button"
              onClick={() => {
                setError('')
                setSuccess('')
              }}
            >
              ×
            </button>
          </div>
        )}

        <section className="workspace">
          <aside className="role-panel">
            <div className="section-kicker">
              PATIENT MANAGEMENT
            </div>

            <h2>Queue workspace</h2>

            <p className="muted">
              Register new patients or select an existing patient
              to track their OPD queue.
            </p>

            <div className="role-list">
              <button
                type="button"
                className={`role-option ${
                  activeTab === 'join' ? 'selected' : ''
                }`}
                onClick={openRegistration}
                style={{
                  width: '100%',
                  border: 'none',
                  textAlign: 'left',
                  cursor: 'pointer',
                  font: 'inherit',
                }}
              >
                <span className="role-icon">＋</span>
                <span className="role-copy">
                  <b>Join queue</b>
                  <small>Register another patient</small>
                </span>
                <span className="role-arrow">›</span>
              </button>

              <button
                type="button"
                className={`role-option ${
                  activeTab === 'queue' ? 'selected' : ''
                }`}
                onClick={() => {
                  setActiveTab('queue')
                  setError('')
                  if (tokenId) void refreshStatus(tokenId)
                }}
                disabled={!tokenId}
                style={{
                  width: '100%',
                  border: 'none',
                  textAlign: 'left',
                  cursor: tokenId ? 'pointer' : 'not-allowed',
                  font: 'inherit',
                  opacity: tokenId ? 1 : 0.5,
                }}
              >
                <span className="role-icon">◷</span>
                <span className="role-copy">
                  <b>My queue</b>
                  <small>Track selected patient</small>
                </span>
                <span className="role-arrow">›</span>
              </button>
            </div>

            <div className="privacy-note">
              <span>✓</span>
              <span>
                <b>Registered patients: {patients.length}</b>
                <small>
                  Each patient has a separately stored queue access key.
                </small>
              </span>
            </div>

            {patients.length > 0 && (
              <div style={{ marginTop: 22 }}>
                <div className="section-kicker">
                  PATIENT LIST
                </div>

                <div className="role-list">
                  {patients.map((patient) => (
                    <button
                      type="button"
                      key={patient.token_id}
                      className={`role-option ${
                        tokenId === patient.token_id ? 'selected' : ''
                      }`}
                      onClick={() => selectPatient(patient)}
                      style={{
                        width: '100%',
                        border: 'none',
                        textAlign: 'left',
                        cursor: 'pointer',
                        font: 'inherit',
                      }}
                    >
                      <span className="role-icon">P</span>
                      <span className="role-copy">
                        <b>{patient.name}</b>
                        <small>
                          Token {patient.token_number || patient.token_id}
                        </small>
                      </span>
                      <span className="role-arrow">›</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </aside>

          <section className="content-panel">
            {activeTab === 'join' ? (
              <div className="form-area">
                <div className="panel-icon">＋</div>

                <div className="section-kicker">
                  PATIENT REGISTRATION
                </div>

                <h2>Join the queue</h2>

                <p className="muted">
                  Enter the next patient's details to generate a new
                  digital OPD token. Previously registered patients
                  will remain saved.
                </p>

                <form className="stack-form" onSubmit={register}>
                  <label>
                    Hospital / Clinic

                    <select
                      value={venueId}
                      onChange={(event) =>
                        setVenueId(event.target.value)
                      }
                      required
                    >
                      <option value="">
                        {loadingVenues
                          ? 'Loading hospitals...'
                          : 'Select hospital'}
                      </option>

                      {venues.map((venue) => (
                        <option
                          key={venue.id}
                          value={String(venue.id)}
                        >
                          {venue.name}
                        </option>
                      ))}
                    </select>
                  </label>

                  {activeVenue?.notice && (
                    <div className="notice-box">
                      ℹ {activeVenue.notice}
                    </div>
                  )}

                  <label>
                    Full name

                    <input
                      value={name}
                      onChange={(event) =>
                        setName(event.target.value)
                      }
                      placeholder="Enter patient's full name"
                      minLength={2}
                      maxLength={60}
                      required
                    />
                  </label>

                  <label>
                    Phone number

                    <input
                      value={phone}
                      onChange={(event) =>
                        setPhone(event.target.value)
                      }
                      placeholder="Enter patient's phone number"
                      minLength={7}
                      maxLength={15}
                      type="tel"
                      required
                    />
                  </label>

                  <label>
                    Estimated travel time

                    <select
                      value={travelMin}
                      onChange={(event) =>
                        setTravelMin(event.target.value)
                      }
                    >
                      <option value="0">Already at hospital</option>
                      <option value="15">Up to 15 minutes</option>
                      <option value="30">15–30 minutes</option>
                      <option value="60">30–60 minutes</option>
                      <option value="90">60–90 minutes</option>
                      <option value="120">More than 90 minutes</option>
                    </select>
                  </label>

                  <button
                    className="primary-button"
                    type="submit"
                    disabled={
                      registering ||
                      loadingVenues ||
                      !venues.length
                    }
                  >
                    {registering
                      ? 'Registering...'
                      : 'Generate patient queue token →'}
                  </button>
                </form>

                <div className="form-hint">
                  🔒 Each registration receives its own token and
                  access credentials.
                </div>

                {patients.length > 0 && (
                  <div className="notice-box">
                    {patients.length} patient(s) already registered.
                    Their tokens remain available in the patient list.
                  </div>
                )}
              </div>
            ) : !tokenId ? (
              <div className="form-area">
                <h2>No patient selected</h2>
                <p className="muted">
                  Register a new patient or select a patient from
                  the patient list.
                </p>
                <button
                  className="primary-button"
                  type="button"
                  onClick={openRegistration}
                >
                  Register a patient →
                </button>
              </div>
            ) : (
              <div className="dashboard">
                <div className="dashboard-heading">
                  <div>
                    <div className="section-kicker">
                      PATIENT QUEUE DASHBOARD
                    </div>

                    <h2>
                      Hello, {queue?.name || activePatient?.name || 'Patient'}
                    </h2>

                    <p className="muted">
                      {queue?.venue_name ||
                        'Your registered healthcare facility'}
                    </p>
                  </div>

                  <button
                    className="secondary-button"
                    type="button"
                    onClick={() => void refreshStatus()}
                    disabled={refreshing}
                  >
                    {refreshing ? 'Refreshing...' : '↻ Refresh'}
                  </button>
                </div>

                <div className="token-banner">
                  <div>
                    <span>QUEUE TOKEN</span>
                    <strong>
                      {queue?.number ?? tokenNumber ?? '—'}
                    </strong>
                  </div>

                  <div className="token-state">
                    <span className="state-dot" />
                    {queue?.status || 'Loading'}
                  </div>
                </div>

                <div className="stats-grid">
                  <div className="stat-card">
                    <span className="stat-label">People ahead</span>
                    <strong>{queue?.people_ahead ?? '—'}</strong>
                  </div>

                  <div className="stat-card">
                    <span className="stat-label">Estimated wait</span>
                    <strong>
                      {queue?.estimated_wait_min != null
                        ? `${Math.round(queue.estimated_wait_min)} min`
                        : '—'}
                    </strong>
                  </div>

                  <div className="stat-card">
                    <span className="stat-label">Now serving</span>
                    <strong>{queue?.now_serving ?? '—'}</strong>
                  </div>
                </div>

                {queue?.notice && (
                  <div className="notice-box">
                    ℹ {queue.notice}
                  </div>
                )}

                {queue?.delay_min ? (
                  <div className="notice-box">
                    Estimated additional delay: {queue.delay_min} minutes.
                  </div>
                ) : null}

                {queue?.status === 'waiting' &&
                  queue?.asked_still === 1 && (
                    <div className="notice-box">
                      <strong>Arrival confirmation required</strong>

                      <p>
                        The hospital needs the patient to confirm
                        that they are still present and available.
                      </p>

                      <button
                        className="primary-button"
                        type="button"
                        onClick={() => void confirmArrival()}
                        disabled={confirming}
                      >
                        {confirming
                          ? 'Confirming...'
                          : '✓ Confirm Arrival'}
                      </button>
                    </div>
                  )}

                {isNoShow && (
                  <div className="notice-box">
                    <strong>Queue token expired.</strong>

                    <p>
                      The patient's presence was not confirmed within
                      the required time. This token can no longer be
                      used. Register again if a new token is needed.
                    </p>

                    <button
                      className="primary-button"
                      type="button"
                      onClick={openRegistration}
                    >
                      Register Another Patient →
                    </button>
                  </div>
                )}

                {!isNoShow && (
                  <>
                    <div className="clinical-banner">
                      <span>✚</span>
                      <span>
                        <b>Clinical intake</b>
                        <small>
                          Share symptoms and available vital signs
                          for clinician review.
                        </small>
                      </span>
                    </div>

                    <div className="action-row">
                      <button
                        className="primary-button"
                        type="button"
                        onClick={() => setShowIntake(!showIntake)}
                      >
                        {showIntake
                          ? 'Close clinical intake'
                          : 'Submit clinical intake →'}
                      </button>

                      <button
                        className="secondary-button"
                        type="button"
                        onClick={() => void refreshStatus()}
                      >
                        Update queue status
                      </button>

                      <button
                        className="secondary-button"
                        type="button"
                        onClick={openRegistration}
                      >
                        + Register Another Patient
                      </button>
                    </div>
                  </>
                )}

                {showIntake && !isNoShow && (
                  <form
                    className="stack-form wide-form"
                    onSubmit={submitIntake}
                  >
                    <h2>Clinical intake</h2>

                    <p className="muted">
                      Please provide accurate information. A healthcare
                      professional must review the information.
                    </p>

                    <label>
                      Chief complaint *

                      <textarea
                        value={intake.chief_complaint}
                        onChange={(event) =>
                          updateIntake('chief_complaint', event.target.value)
                        }
                        placeholder="What is the main reason for the visit?"
                        maxLength={1000}
                        required
                      />
                    </label>

                    <label>
                      Symptoms

                      <textarea
                        value={intake.symptoms}
                        onChange={(event) =>
                          updateIntake('symptoms', event.target.value)
                        }
                        placeholder="Describe the symptoms"
                        maxLength={3000}
                      />
                    </label>

                    <div className="field-grid">
                      <label>
                        Symptom duration
                        <input
                          value={intake.symptom_duration}
                          onChange={(event) =>
                            updateIntake('symptom_duration', event.target.value)
                          }
                          placeholder="e.g. 2 days"
                        />
                      </label>

                      <label>
                        Age (years)
                        <input
                          type="number"
                          min="0"
                          max="120"
                          value={intake.age_years}
                          onChange={(event) =>
                            updateIntake('age_years', event.target.value)
                          }
                        />
                      </label>

                      <label>
                        Sex
                        <select
                          value={intake.sex}
                          onChange={(event) =>
                            updateIntake('sex', event.target.value)
                          }
                        >
                          <option value="">Prefer not to say</option>
                          <option value="male">Male</option>
                          <option value="female">Female</option>
                          <option value="other">Other</option>
                        </select>
                      </label>

                      <label>
                        Pregnancy (if applicable)
                        <select
                          value={intake.pregnant}
                          onChange={(event) =>
                            updateIntake('pregnant', event.target.value)
                          }
                        >
                          <option value="">Not specified</option>
                          <option value="yes">Yes</option>
                          <option value="no">No</option>
                          <option value="not_applicable">Not applicable</option>
                        </select>
                      </label>
                    </div>

                    <div className="subsection-title">
                      ✚ Vital signs (if available)
                    </div>

                    <div className="vitals-grid">
                      <label>
                        Temperature (°C)
                        <input
                          type="number"
                          step="0.1"
                          value={intake.temperature}
                          onChange={(event) =>
                            updateIntake('temperature', event.target.value)
                          }
                          placeholder="37.0"
                        />
                      </label>

                      <label>
                        Pulse (bpm)
                        <input
                          type="number"
                          value={intake.pulse}
                          onChange={(event) =>
                            updateIntake('pulse', event.target.value)
                          }
                          placeholder="80"
                        />
                      </label>

                      <label>
                        Respiratory rate
                        <input
                          type="number"
                          value={intake.respiratory_rate}
                          onChange={(event) =>
                            updateIntake('respiratory_rate', event.target.value)
                          }
                          placeholder="16"
                        />
                      </label>

                      <label>
                        Systolic BP
                        <input
                          type="number"
                          value={intake.systolic_bp}
                          onChange={(event) =>
                            updateIntake('systolic_bp', event.target.value)
                          }
                          placeholder="120"
                        />
                      </label>

                      <label>
                        Diastolic BP
                        <input
                          type="number"
                          value={intake.diastolic_bp}
                          onChange={(event) =>
                            updateIntake('diastolic_bp', event.target.value)
                          }
                          placeholder="80"
                        />
                      </label>

                      <label>
                        Oxygen saturation (%)
                        <input
                          type="number"
                          step="0.1"
                          value={intake.oxygen_saturation}
                          onChange={(event) =>
                            updateIntake('oxygen_saturation', event.target.value)
                          }
                          placeholder="98"
                        />
                      </label>
                    </div>

                    <label>
                      Medical history
                      <textarea
                        value={intake.medical_history}
                        onChange={(event) =>
                          updateIntake('medical_history', event.target.value)
                        }
                        placeholder="Existing medical conditions"
                      />
                    </label>

                    <label>
                      Current medications
                      <textarea
                        value={intake.current_medications}
                        onChange={(event) =>
                          updateIntake('current_medications', event.target.value)
                        }
                        placeholder="Medicines currently taken"
                      />
                    </label>

                    <label>
                      Allergies
                      <textarea
                        value={intake.allergies}
                        onChange={(event) =>
                          updateIntake('allergies', event.target.value)
                        }
                        placeholder="Known allergies, or write none"
                      />
                    </label>

                    <label>
                      Arrival mode
                      <select
                        value={intake.arrival_mode}
                        onChange={(event) =>
                          updateIntake('arrival_mode', event.target.value)
                        }
                      >
                        <option value="walk-in">Walk-in</option>
                        <option value="ambulance">Ambulance</option>
                        <option value="wheelchair">Wheelchair</option>
                        <option value="other">Other</option>
                      </select>
                    </label>

                    <button
                      className="primary-button"
                      type="submit"
                      disabled={submitting}
                    >
                      {submitting
                        ? 'Submitting...'
                        : 'Submit clinical information →'}
                    </button>

                    <p className="form-hint">
                      This is decision-support information, not a diagnosis.
                      A clinician must assess the patient's condition.
                    </p>
                  </form>
                )}

                <div className="table-wrap">
                  <div className="table-title">
                    <h3>Queue updates</h3>
                    <span>Latest messages</span>
                  </div>

                  {messages.length ? (
                    <div
                      className="message-list"
                      style={{ padding: 16 }}
                    >
                      {messages.map((message) => (
                        <div
                          className="message-item"
                          key={message.id}
                        >
                          <span className="message-dot" />
                          <div>
                            <b>{message.text}</b>
                            {message.created_at && (
                              <small>
                                {new Date(message.created_at).toLocaleString()}
                              </small>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-inline">
                      No queue messages yet. Updates will appear here.
                    </div>
                  )}
                </div>

                <p className="form-hint">
                  Queue status refreshes approximately every 15 seconds
                  while this patient's dashboard is open.
                </p>

                <button
                  className="secondary-button"
                  type="button"
                  onClick={removeLocalSession}
                >
                  Remove this patient from this device
                </button>
              </div>
            )}
          </section>
        </section>

        <footer className="footer">
          <span>© QueueSense · Smart OPD Queue Management</span>
          <span>
            AI-assisted clinical decision support · Clinician-led care
          </span>
        </footer>
      </main>
    </div>
  )
}