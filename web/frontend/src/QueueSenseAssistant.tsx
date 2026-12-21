import { useEffect, useMemo, useRef, useState } from 'react'
import { Bot, Send, X, Sparkles, MessageCircle, Maximize2, Minimize2, RotateCcw, ShieldCheck } from 'lucide-react'
import api, { errorMessage } from './api'
import './Assistant.css'

type PatientSession = { tokenId: string; accessKey: string; number: number; name: string; venueId: string; venueName: string }
type Props = {
  mode: 'floating' | 'page'
  venueId: string
  staffToken: string
  clinicianToken: string
  staffRole: 'staff' | 'admin'
  patient: PatientSession | null
  onOpenPage?: () => void
}
type ChatMessage = { id: number; role: 'assistant' | 'user'; text: string; source?: string }

const suggestions = {
  public: ['How busy is the hospital?', 'How do I track my token?', 'What can QueueSense do?'],
  patient: ['How many people are ahead of me?', 'What is my estimated wait?', 'Where do I check my token?'],
  staff: ['Show current queue status', 'Which department is busiest?', 'What does pending review mean?'],
  admin: ['Show current queue status', 'Which department is busiest?', 'What does pending review mean?'],
  clinician: ['Show my review workload', 'Are there pending clinical reviews?', 'Where can I see observations?'],
}

export default function QueueSenseAssistant({ mode, venueId, staffToken, clinicianToken, staffRole, patient, onOpenPage }: Props) {
  const [open, setOpen] = useState(mode === 'page')
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const scrollRef = useRef<HTMLDivElement>(null)

  const role = useMemo(() => patient ? 'patient' : clinicianToken ? 'clinician' : staffToken ? staffRole : 'public', [patient, clinicianToken, staffToken, staffRole])
  const quickPrompts = suggestions[role] || suggestions.public

  useEffect(() => {
    if (mode === 'page') setOpen(true)
  }, [mode])

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages, busy])

  const send = async (value = draft) => {
    const message = value.trim()
    if (!message || busy) return
    setDraft('')
    setError('')
    const userMessage: ChatMessage = { id: Date.now(), role: 'user', text: message }
    setMessages(current => [...current, userMessage])
    setBusy(true)
    try {
      const token = patient?.accessKey || clinicianToken || staffToken
      const response = await api.post<{ reply: string; role: string; source: string }>('/assistant/chat', {
        message,
        venue_id: venueId || undefined,
        patient_token_id: patient?.tokenId,
      }, token ? { headers: { Authorization: 'Bearer ' + token } } : undefined)
      setMessages(current => [...current, { id: Date.now() + 1, role: 'assistant', text: response.data.reply, source: response.data.source }])
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const content = (
    <>
      <div className="qs-assistant-heading">
        <div className="qs-assistant-brand">
          <span className="qs-assistant-avatar"><Bot size={21}/></span>
          <span><strong>QueueSense AI</strong><small><i/> {role === 'public' ? 'Public assistant' : role + ' assistant'} · Live context</small></span>
        </div>
        {mode === 'floating' ? <div className="qs-assistant-actions">
          {onOpenPage && <button type="button" title="Open full assistant" onClick={onOpenPage}><Maximize2 size={16}/></button>}
          <button type="button" title="Close assistant" onClick={() => setOpen(false)}><X size={18}/></button>
        </div> : <button type="button" className="qs-assistant-clear" onClick={() => setMessages([])}><RotateCcw size={14}/> New chat</button>}
      </div>
      <div className="qs-assistant-context"><ShieldCheck size={14}/><span>Role-restricted answers · No autonomous clinical decisions</span></div>
      <div className="qs-assistant-messages" ref={scrollRef} aria-live="polite">
        {messages.length === 0 && <div className="qs-assistant-welcome">
          <span className="qs-assistant-spark"><Sparkles size={20}/></span>
          <h3>How can I help?</h3>
          <p>Ask about queue status, patient tracking or operational workflows. Answers are grounded in QueueSense data and your access level.</p>
          <div className="qs-assistant-suggestions">{quickPrompts.map(prompt => <button key={prompt} type="button" onClick={() => void send(prompt)}>{prompt}<span>↗</span></button>)}</div>
        </div>}
        {messages.map(item => <div className={'qs-chat-row ' + item.role} key={item.id}>
          <div className="qs-chat-bubble">{item.text}{item.source && <small>Source: {item.source}</small>}</div>
        </div>)}
        {busy && <div className="qs-chat-row assistant"><div className="qs-chat-bubble qs-typing"><i/><i/><i/></div></div>}
      </div>
      {error && <div className="qs-assistant-error" role="alert">{error}</div>}
      <form className="qs-assistant-composer" onSubmit={event => { event.preventDefault(); void send() }}>
        <input value={draft} onChange={event => setDraft(event.target.value)} maxLength={1200} placeholder="Ask QueueSense…" aria-label="Message QueueSense AI"/>
        <button type="submit" disabled={!draft.trim() || busy} aria-label="Send message"><Send size={17}/></button>
      </form>
      <p className="qs-assistant-disclaimer">Operational information only. For emergencies, follow hospital emergency procedures immediately.</p>
    </>
  )

  if (mode === 'page') return <section className="qs-assistant-page panel">{content}</section>
  return <>
    {open && <div className="qs-assistant-floating-panel">{content}</div>}
    <button type="button" className={'qs-assistant-launcher ' + (open ? 'is-open' : '')} onClick={() => setOpen(value => !value)} aria-label={open ? 'Close QueueSense assistant' : 'Open QueueSense assistant'}>
      {open ? <Minimize2 size={21}/> : <><MessageCircle size={21}/><span>AI Assistant</span><i/></>}
    </button>
  </>
}
