import { useEffect, useMemo, useRef, useState } from 'react'
import { Hospital, Send, X, MessageCircle, Maximize2, Minimize2, RotateCcw, ShieldCheck, Stethoscope, ClipboardList } from 'lucide-react'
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
type ChatMessage = { id: number; role: 'assistant' | 'user'; text: string; source?: string; engine?: 'openai' | 'deterministic' | 'safety' }

function renderInline(text: string) {
  const parts = text.split(/(`[^`]+\`|\*\*[^*]+\*\*|\\*[^*]+\\*)/g)
  return parts.map((part, index) => {
    if (part.startsWith('`') && part.endsWith('`')) return <code className="qs-inline-code" key={index}>{part.slice(1, -1)}</code>
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>
    if (part.startsWith('*') && part.endsWith('*')) return <em key={index}>{part.slice(1, -1)}</em>
    return <span key={index}>{part}</span>
  })
}

function renderAssistantText(text: string) {
  const blocks = text.replace(/\r\n/g, '\n').split(/\n{2,}/)
  return <div className="qs-assistant-markdown">{blocks.map((block, index) => {
    const trimmed = block.trim()
    if (!trimmed) return null
    const code = trimmed.match(/^\`\`\`([\\w+-]*)\n([\\s\\S]*?)\n?\`\`\`$/)
    if (code) return <pre className="qs-code-block" key={index}><div className="qs-code-language">{code[1] || 'code'}</div><code>{code[2]}</code></pre>
    const lines = trimmed.split('\n')
    if (lines.every(line => /^\\s*[-*]\\s+/.test(line))) return <ul key={index}>{lines.map((line, i) => <li key={i}>{renderInline(line.replace(/^\\s*[-*]\\s+/, ''))}</li>)}</ul>
    if (lines.every(line => /^\\s*\\d+[.)]\\s+/.test(line))) return <ol key={index}>{lines.map((line, i) => <li key={i}>{renderInline(line.replace(/^\\s*\\d+[.)]\\s+/, ''))}</li>)}</ol>
    const heading = trimmed.match(/^(#{1,3})\\s+(.+)$/)
    if (heading) {
      const Tag = heading[1].length === 1 ? 'h3' : heading[1].length === 2 ? 'h4' : 'h5'
      return <Tag key={index}>{renderInline(heading[2])}</Tag>
    }
    return <p key={index}>{lines.map((line, i) => <span key={i}>{i > 0 && <br/>}{renderInline(line)}</span>)}</p>
  })}</div>
}

const suggestions = {
  public: ['How busy is the hospital right now?', 'How can I track my queue token?', 'Where can I find hospital information?'],
  patient: ['How many people are ahead of me?', 'What is my estimated waiting time?', 'How do I check my token status?'],
  staff: ['Give me a summary of the current queue', 'Which department needs attention?', 'Explain the pending review count'],
  admin: ['Summarise current hospital activity', 'Which department needs attention?', 'Show me the queue overview'],
  clinician: ['Summarise my review workload', 'Are there pending clinical reviews?', 'Where can I review observations?'],
}

const roleLabel: Record<string, string> = {
  public: 'Visitor support',
  patient: 'Patient assistance',
  staff: 'Staff workspace',
  admin: 'Hospital administration',
  clinician: 'Clinical workspace',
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
      const history = messages.slice(-8).map(item => ({ role: item.role, content: item.text }))
      const response = await api.post<{ reply: string; role: string; source: string; engine?: 'openai' | 'deterministic' | 'safety' }>('/assistant/chat', {
        message,
        venue_id: venueId || undefined,
        patient_token_id: patient?.tokenId,
        history,
      }, token ? { headers: { Authorization: 'Bearer ' + token } } : undefined)
      setMessages(current => [...current, { id: Date.now() + 1, role: 'assistant', text: response.data.reply, source: response.data.source, engine: response.data.engine }])
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const content = (
    <>
      <header className="qs-assistant-heading">
        <div className="qs-assistant-brand">
          <span className="qs-assistant-avatar"><Hospital size={21} strokeWidth={1.8}/></span>
          <span className="qs-assistant-brand-copy">
            <strong>QueueSense Assistant</strong>
            <small><i/> {roleLabel[role] || 'Hospital support'}</small>
          </span>
        </div>
        {mode === 'floating' ? <div className="qs-assistant-actions">
          {onOpenPage && <button type="button" title="Open full assistant" onClick={onOpenPage}><Maximize2 size={16}/></button>}
          <button type="button" title="Close assistant" onClick={() => setOpen(false)}><X size={18}/></button>
        </div> : <button type="button" className="qs-assistant-clear" onClick={() => setMessages([])}><RotateCcw size={14}/> New conversation</button>}
      </header>
      <div className="qs-assistant-context"><ShieldCheck size={15}/><span>Secure assistance · Responses depend on your access permissions</span></div>
      <div className="qs-assistant-messages" ref={scrollRef} aria-live="polite">
        {messages.length === 0 && <div className="qs-assistant-welcome">
          <span className="qs-assistant-welcome-icon"><Stethoscope size={23} strokeWidth={1.7}/></span>
          <p className="qs-assistant-eyebrow">QUEUESENSE DIGITAL SUPPORT</p>
          <h3>How can we help you today?</h3>
          <p className="qs-assistant-intro">Get help with hospital queues, patient updates and day-to-day workflows. Choose a question below or type your own.</p>
          <div className="qs-assistant-suggestions">
            {quickPrompts.map(prompt => <button key={prompt} type="button" onClick={() => void send(prompt)}><span>{prompt}</span><span className="qs-suggestion-arrow">›</span></button>)}
          </div>
          <div className="qs-assistant-human-note"><ClipboardList size={15}/><span>For urgent medical concerns, please contact hospital staff directly.</span></div>
        </div>}
        {messages.map(item => <div className={'qs-chat-row ' + item.role} key={item.id}>
          {item.role === 'assistant' && <span className="qs-message-mark"><Hospital size={14}/></span>}
          <div className="qs-chat-bubble">{item.role === 'assistant' ? renderAssistantText(item.text) : item.text}{item.source && <small>Information source: {item.source}</small>}{item.role === 'assistant' && item.engine && <small>{item.engine === 'openai' ? 'AI-generated · grounded in live QueueSense data' : item.engine === 'safety' ? 'Safety guidance' : 'Verified guided response · live QueueSense data'}</small>}</div>
        </div>)}
        {busy && <div className="qs-chat-row assistant"><span className="qs-message-mark"><Hospital size={14}/></span><div className="qs-chat-bubble qs-typing"><i/><i/><i/></div></div>}
      </div>
      {error && <div className="qs-assistant-error" role="alert">{error}</div>}
      <form className="qs-assistant-composer" onSubmit={event => { event.preventDefault(); void send() }}>
        <input value={draft} onChange={event => setDraft(event.target.value)} maxLength={1200} placeholder="Write your message…" aria-label="Message QueueSense Assistant"/>
        <button type="submit" disabled={!draft.trim() || busy} aria-label="Send message"><Send size={17}/></button>
      </form>
      <p className="qs-assistant-disclaimer">Queue and operational guidance only. This assistant does not provide diagnosis or treatment.</p>
    </>
  )

  if (mode === 'page') return <section className="qs-assistant-page">{content}</section>
  return <>
    {open && <div className="qs-assistant-floating-panel">{content}</div>}
    <button type="button" className={'qs-assistant-launcher ' + (open ? 'is-open' : '')} onClick={() => setOpen(value => !value)} aria-label={open ? 'Close QueueSense assistant' : 'Open QueueSense assistant'}>
      {open ? <Minimize2 size={20}/> : <><MessageCircle size={20}/><span>Hospital Help</span></>}
    </button>
  </>
}
