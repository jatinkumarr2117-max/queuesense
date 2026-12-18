import { useState } from 'react'

import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Bell,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  Clock3,
  FileHeart,
  Gauge,
  HeartPulse,
  LayoutDashboard,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  Stethoscope,
  Users,
  X,
  Zap,
} from 'lucide-react'

import './App.css'

type Page =
  | 'Dashboard'
  | 'Patient Intake'
  | 'Patient Queue'
  | 'Triage Results'
  | 'Emergency Alerts'
  | 'Nurse Review'
  | 'Model Evaluation'
  | 'Safety Rules'
  | 'Settings'

const navigation = [
  {
    section: 'WORKSPACE',
    items: [
      { name: 'Dashboard' as Page, icon: LayoutDashboard },
      { name: 'Patient Intake' as Page, icon: ClipboardList },
      { name: 'Patient Queue' as Page, icon: Users },
      { name: 'Triage Results' as Page, icon: Activity },
    ],
  },
  {
    section: 'CLINICAL OPERATIONS',
    items: [
      { name: 'Emergency Alerts' as Page, icon: AlertTriangle },
      { name: 'Nurse Review' as Page, icon: Stethoscope },
    ],
  },
  {
    section: 'SYSTEM',
    items: [
      { name: 'Model Evaluation' as Page, icon: Gauge },
      { name: 'Safety Rules' as Page, icon: ShieldCheck },
      { name: 'Settings' as Page, icon: Settings },
    ],
  },
]

const pageDescriptions: Record<Page, string> = {
  Dashboard: 'A real-time overview of outpatient department operations.',
  'Patient Intake': 'Register a patient and record their initial observations.',
  'Patient Queue': 'Review patients awaiting clinical assessment.',
  'Triage Results': 'Review assessments returned by the triage system.',
  'Emergency Alerts': 'Review alerts received from the connected system.',
  'Nurse Review': 'Review cases requiring human assessment.',
  'Model Evaluation': 'Monitor model performance and evaluation metrics.',
  'Safety Rules': 'Review the triage safety and escalation framework.',
  Settings: 'Manage your workspace preferences.',
}

function App() {
  const [activePage, setActivePage] = useState<Page>('Dashboard')
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const changePage = (page: Page) => {
    setActivePage(page)
    setSidebarOpen(false)
  }

  return (
    <div className="app-shell">

      {/* SIDEBAR */}

      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>

        <div className="brand">
          <div className="brand-mark">
            <HeartPulse size={25} />
          </div>

          <div className="brand-text">
            <h1>Queue<span>Sense</span></h1>
            <p>INTELLIGENT OPD TRIAGE</p>
          </div>

          <button
            className="mobile-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X size={20} />
          </button>
        </div>

        <div className="hospital-card">
          <div className="hospital-icon">
            <Stethoscope size={19} />
          </div>

          <div>
            <strong>Hospital Workspace</strong>
            <span>Outpatient Department</span>
          </div>

          <ChevronDown size={15} />
        </div>

        <nav className="navigation">

          {navigation.map((group) => (
            <div className="nav-group" key={group.section}>

              <p className="nav-heading">{group.section}</p>

              {group.items.map((item) => {
                const Icon = item.icon
                const active = activePage === item.name

                return (
                  <button
                    key={item.name}
                    className={`nav-item ${active ? 'active' : ''}`}
                    onClick={() => changePage(item.name)}
                    aria-current={active ? 'page' : undefined}
                  >
                    <Icon size={19} strokeWidth={1.8} />

                    <span>{item.name}</span>

                    {item.name === 'Emergency Alerts' && (
                      <span className="nav-indicator" />
                    )}
                  </button>
                )
              })}

            </div>
          ))}

        </nav>

        <div className="sidebar-bottom">

          <div className="human-review-card">
            <div className="review-icon">
              <ShieldCheck size={19} />
            </div>

            <div>
              <strong>Human oversight</strong>
              <p>
                Clinical decisions remain with qualified healthcare
                professionals.
              </p>
            </div>
          </div>

          <div className="profile">
            <div className="profile-avatar">Q</div>

            <div className="profile-info">
              <strong>Hospital Workspace</strong>
              <span>Clinical Dashboard</span>
            </div>

            <Settings size={18} />
          </div>

        </div>

      </aside>

      {/* MOBILE OVERLAY */}

      {sidebarOpen && (
        <button
          className="sidebar-overlay"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close sidebar"
        />
      )}

      {/* MAIN AREA */}

      <main className="main-area">

        {/* TOPBAR */}

        <header className="topbar">

          <div className="topbar-left">

            <button
              className="menu-button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={22} />
            </button>

            <div className="breadcrumb">
              <span>Workspace</span>
              <span className="breadcrumb-divider">/</span>
              <strong>{activePage}</strong>
            </div>

          </div>

          <div className="topbar-right">

            <div className="system-status">
              <span className="status-dot" />
              <span>Frontend ready</span>
            </div>

            <button
              className="icon-button"
              aria-label="Search"
              title="Search"
              onClick={() => changePage('Patient Queue')}
            >
              <Search size={19} />
            </button>

            <button
              className="icon-button notification-button"
              aria-label="Notifications"
              title="Emergency alerts"
              onClick={() => changePage('Emergency Alerts')}
            >
              <Bell size={19} />
            </button>

            <div className="topbar-date">
              <CalendarDays size={17} />
              <span>OPD Workspace</span>
            </div>

          </div>

        </header>

        {/* PAGE CONTENT */}

        <div className="page-content">

          <div className="page-heading">

            <div>
              <div className="eyebrow">
                <span className="eyebrow-line" />
                CLINICAL OPERATIONS
              </div>

              <h2>{activePage}</h2>

              <p>{pageDescriptions[activePage]}</p>
            </div>

            <div className="heading-actions">

              <div className="date-badge">
                <CalendarDays size={16} />
                <span>Hospital workspace</span>
              </div>

              {activePage === 'Patient Intake' && (
                <button className="primary-button">
                  <Users size={17} />
                  New patient
                </button>
              )}

            </div>

          </div>

          {activePage === 'Dashboard' ? (
            <Dashboard onNavigate={changePage} />
          ) : (
            <ComingSoon page={activePage} />
          )}

          <footer className="app-footer">

            <div>
              <span className="footer-dot" />
              QueueSense Clinical Support System
            </div>

            <span>
              Clinician-assisting software · Human oversight required
            </span>

          </footer>

        </div>

      </main>

    </div>
  )
}

function Dashboard({ onNavigate }: { onNavigate: (page: Page) => void }) {

  const metrics = [
    {
      title: 'Total Visits',
      value: '--',
      description: 'Awaiting backend connection',
      icon: Users,
      color: 'emerald',
    },
    {
      title: 'Waiting Patients',
      value: '--',
      description: 'Live queue data unavailable',
      icon: Clock3,
      color: 'champagne',
    },
    {
      title: 'Priority Cases',
      value: '--',
      description: 'Awaiting triage API',
      icon: AlertCircle,
      color: 'red',
    },
    {
      title: 'Nurse Review',
      value: '--',
      description: 'Awaiting review data',
      icon: ShieldCheck,
      color: 'purple',
    },
  ]

  return (
    <div className="dashboard-content">

      {/* CONNECTION STATUS */}

      <section className="connection-banner">

        <div className="connection-icon">
          <Activity size={21} />
        </div>

        <div className="connection-copy">
          <strong>QueueSense frontend initialized</strong>

          <p>
            Backend integration is pending. Dashboard information will
            populate when connected services provide verified data.
          </p>
        </div>

        <div className="connection-label">
          <span />
          API pending
        </div>

      </section>

      {/* METRICS */}

      <section className="metrics-grid">

        {metrics.map((metric) => {
          const Icon = metric.icon

          return (
            <article className="metric-card" key={metric.title}>

              <div className="metric-top">
                <span>{metric.title}</span>

                <div className={`metric-icon ${metric.color}`}>
                  <Icon size={20} />
                </div>
              </div>

              <div className="metric-value">{metric.value}</div>

              <div className="metric-description">
                {metric.description}
              </div>

              <div className="metric-bottom-line" />

            </article>
          )
        })}

      </section>

      {/* MAIN GRID */}

      <section className="dashboard-grid">

        {/* PATIENT QUEUE */}

        <article className="panel queue-panel">

          <div className="panel-header">

            <div>
              <div className="panel-title">
                <Users size={19} />
                <h3>Patient Queue</h3>
              </div>

              <p>Outpatient queue overview</p>
            </div>

            <button
              className="text-button"
              onClick={() => onNavigate('Patient Queue')}
            >
              View queue
              <ArrowRight size={16} />
            </button>

          </div>

          <div className="empty-state">

            <div className="empty-icon">
              <ClipboardList size={27} />
            </div>

            <h4>No live queue data</h4>

            <p>
              Patient records will appear here after the queue API
              is connected.
            </p>

            <button
              className="text-button"
              onClick={() => onNavigate('Patient Intake')}
            >
              Open patient intake
              <ArrowRight size={15} />
            </button>

          </div>

          <div className="panel-footer">
            <span>Queue source</span>
            <strong>Backend integration pending</strong>
          </div>

        </article>

        {/* TRIAGE DISTRIBUTION */}

        <article className="panel distribution-panel">

          <div className="panel-header">

            <div>
              <div className="panel-title">
                <Gauge size={19} />
                <h3>Triage Distribution</h3>
              </div>

              <p>Five-level classification overview</p>
            </div>

            <span className="live-label">API PENDING</span>

          </div>

          <div className="triage-levels">

            {[
              { level: 1, name: 'Resuscitation', color: '#FF3B4E' },
              { level: 2, name: 'Emergent', color: '#FF7545' },
              { level: 3, name: 'Urgent', color: '#F5B942' },
              { level: 4, name: 'Less Urgent', color: '#4CA6E8' },
              { level: 5, name: 'Non-Urgent', color: '#19C995' },
            ].map((item) => (

              <div className="triage-row" key={item.level}>

                <div className="triage-name">

                  <span
                    className="triage-dot"
                    style={{ background: item.color }}
                  />

                  <strong>Level {item.level}</strong>

                  <span>{item.name}</span>

                </div>

                <strong className="triage-count">--</strong>

              </div>

            ))}

          </div>

          <div className="panel-footer">
            <span>Classification data</span>
            <strong>Awaiting API</strong>
          </div>

        </article>

      </section>

      {/* LOWER GRID */}

      <section className="dashboard-grid bottom-grid">

        {/* EMERGENCY MONITORING */}

        <article className="panel emergency-panel">

          <div className="panel-header">

            <div>
              <div className="panel-title">
                <AlertTriangle size={19} />
                <h3>Emergency Monitoring</h3>
              </div>

              <p>Critical alerts and escalation overview</p>
            </div>

            <span className="live-label">FEED PENDING</span>

          </div>

          <div className="emergency-empty">

            <div className="emergency-symbol">
              <Zap size={24} />
            </div>

            <div>
              <h4>Emergency feed not connected</h4>

              <p>
                Alerts will appear here when verified information
                is received from the connected system.
              </p>
            </div>

          </div>

          <button
            className="text-button"
            onClick={() => onNavigate('Emergency Alerts')}
          >
            Open emergency alerts
            <ArrowRight size={15} />
          </button>

        </article>

        {/* SAFETY FRAMEWORK */}

        <article className="panel safety-panel">

          <div className="panel-header">

            <div>
              <div className="panel-title">
                <ShieldCheck size={19} />
                <h3>Safety Framework</h3>
              </div>

              <p>Project safety requirements</p>
            </div>

            <CheckCircle2 size={19} className="safety-check" />

          </div>

          <div className="safety-list">

            <div>
              <ShieldCheck size={17} />
              <span>Human clinical oversight</span>
              <strong>Required</strong>
            </div>

            <div>
              <AlertCircle size={17} />
              <span>ABSTAIN escalation pathway</span>
              <strong>Required</strong>
            </div>

            <div>
              <HeartPulse size={17} />
              <span>Red-flag review</span>
              <strong>Required</strong>
            </div>

          </div>

          <p className="safety-note">
            This interface supports clinical workflows and does not
            independently make clinical decisions.
          </p>

          <button
            className="text-button"
            onClick={() => onNavigate('Safety Rules')}
          >
            Review safety framework
            <ArrowRight size={15} />
          </button>

        </article>

      </section>

      {/* MODEL EVALUATION */}

      <section className="panel evaluation-panel">

        <div className="panel-header">

          <div>
            <div className="panel-title">
              <Gauge size={19} />
              <h3>Model Performance</h3>
            </div>

            <p>Official H1 evaluation metrics</p>
          </div>

          <span className="live-label">METRICS PENDING</span>

        </div>

        <div className="evaluation-grid">

          {[
            'Primary Score',
            'Emergency Recall',
            'Department Accuracy',
            'Red-Flag Micro F1',
          ].map((metric) => (

            <div className="evaluation-metric" key={metric}>

              <span>{metric}</span>

              <strong>--</strong>

              <small>Awaiting evaluation results</small>

            </div>

          ))}

        </div>

        <div className="evaluation-info">
          <ShieldCheck size={16} />

          Emergency recall receives a 20% weight in the official
          primary score.
        </div>

        <button
          className="text-button"
          onClick={() => onNavigate('Model Evaluation')}
        >
          View model evaluation
          <ArrowRight size={15} />
        </button>

      </section>

    </div>
  )
}

function ComingSoon({ page }: { page: Page }) {

  return (
    <section className="panel coming-soon">

      <div className="coming-icon">
        <FileHeart size={32} />
      </div>

      <span className="eyebrow">QUEUESENSE MODULE</span>

      <h3>{page}</h3>

      <p>
        The interface for this module will be implemented next.
        It will follow the project requirements and use actual
        backend or model responses where applicable.
      </p>

      <div className="coming-status">
        <span />
        Development in progress
      </div>

    </section>
  )
}

export default App