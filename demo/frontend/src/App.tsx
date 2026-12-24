import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity,
  Archive,
  ArrowUpRight,
  ChartNoAxesCombined,
  CheckCircle2,
  Database,
  FileMinus2,
  Grid2X2,
  LoaderCircle,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  TriangleAlert,
  X,
} from 'lucide-react'
import { api } from './api'
import type { BootstrapPayload, ChatResponse, StateDetail } from './types'
import { Modal, percent, problem } from './ui'
import { Chat } from './Chat'
import { Graph } from './Graph'
import { Matrix } from './Matrix'
import { Studio } from './Studio'

export interface Call {
  answer: ChatResponse
  snapshot: StateDetail
}
export default function App() {
  const [data, setData] = useState<BootstrapPayload>()
  const [error, setError] = useState('')
  function connect() {
    setError('')
    api
      .bootstrap()
      .then(setData)
      .catch((e) => setError(problem(e)))
  }
  useEffect(connect, [])
  if (error)
    return (
      <div className="loading flex-col">
        <h2>Could not load memory</h2>
        <small>Check that the API is running on port 8000.</small>
        <button className="primary" title={error} onClick={connect}>
          <RefreshCw />
          Try again
        </button>
      </div>
    )
  if (!data)
    return (
      <div className="loading">
        <LoaderCircle className="spin" />
        Loading memory…
      </div>
    )
  return <Workspace data={data} />
}

function Workspace({ data }: { data: BootstrapPayload }) {
  const [matrix, setMatrix] = useState(data.matrix)
  const [state, setState] = useState(data.initial_state)
  const [revision, setRevision] = useState(0)
  const [studio, setStudio] = useState('')
  const [audit, setAudit] = useState(false)
  const [confirmResetAll, setConfirmResetAll] = useState(false)
  const [resettingAll, setResettingAll] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [calls, setCalls] = useState<Call[]>([])
  const [call, setCall] = useState<Call>()
  const [pending, setPending] = useState('')
  const [notice, setNotice] = useState('')
  const requestId = useRef(0)
  const matrixRef = useRef<HTMLElement>(null)
  const graphRef = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 4200)
    return () => clearTimeout(timer)
  }, [notice])
  useEffect(() => {
    if (!expanded) return
    const keyboard = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) setExpanded(false)
    }
    document.addEventListener('keydown', keyboard)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', keyboard)
      document.body.style.overflow = ''
    }
  }, [expanded])
  function show(next: StateDetail, selected?: Call) {
    ++requestId.current
    setPending('')
    setState(next)
    setRevision((n) => n + 1)
    setCall(selected)
    requestAnimationFrame(() => {
      if (expanded || !graphRef.current) return
      const graph = graphRef.current.getBoundingClientRect()
      if (innerWidth > 950 && graph.bottom + scrollY <= innerHeight)
        window.scrollTo({ top: 0, behavior: 'smooth' })
      else if (graph.top < 0 || graph.bottom > innerHeight)
        graphRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
    })
  }
  async function choose(id: string) {
    const seq = ++requestId.current
    setPending(id)
    try {
      const next = await api.getState(id)
      if (seq === requestId.current) show(next)
    } catch (e) {
      if (seq === requestId.current) setNotice(problem(e))
    } finally {
      if (seq === requestId.current) setPending('')
    }
  }
  async function reset() {
    const result = await api.resetCustom()
    setMatrix(result.matrix)
    if (!state.is_precomputed && state.state_id !== matrix.initial.state_id) show(data.initial_state)
    setNotice('Custom states cleared')
  }
  async function resetAll() {
    setResettingAll(true)
    try {
      const result = await api.resetAll()
      setMatrix(result.matrix)
      setCalls([])
      setCall(undefined)
      setExpanded(false)
      setStudio('')
      setAudit(false)
      setConfirmResetAll(false)
      show(result.initial_state)
      setNotice('All 28 records restored')
    } catch (e) {
      setNotice(problem(e))
    } finally {
      setResettingAll(false)
    }
  }
  async function approveHitl(index: number, args: Parameters<typeof api.hitlApprove>[0]) {
    const result = await api.hitlApprove(args)
    setCalls((old) =>
      old.map((c, i) =>
        i === index
          ? {
              answer: { ...c.answer, hitl_proposal: result.proposal },
              snapshot: result.state,
            }
          : c,
      ),
    )
    setMatrix(result.matrix)
    show(result.state)
    setNotice(
      result.is_precomputed
        ? 'HITL approved · selected a preset'
        : result.created_new
          ? 'HITL approved · added a custom state'
          : 'HITL approved · selected a saved state',
    )
  }
  async function rejectHitl(index: number) {
    const target = calls[index]
    const proposalId = target?.answer.hitl_proposal?.proposal_id
    if (!proposalId) return
    const result = await api.hitlReject({ proposal_id: proposalId })
    const next: Call = {
      ...target,
      answer: { ...target.answer, hitl_proposal: result.proposal },
    }
    setCalls((old) => old.map((c, i) => (i === index ? next : c)))
    if (call === target) setCall(next)
    setNotice('Revocation request declined · no changes to memory')
  }
  const availableCalls = calls.filter(
    (c) =>
      c.snapshot.is_precomputed ||
      c.snapshot.state_id === matrix.initial.state_id ||
      matrix.custom_states.some((m) => m.state_id === c.snapshot.state_id),
  )
  return (
    <div className="shell">
      <header className="topbar">
        <div className="wrap">
          <div className="brand">
            <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true">
              <rect x="0.75" y="0.75" width="30.5" height="30.5" rx="7" fill="#141417" stroke="#2e2e35" />
              <g fill="none" stroke="#a1a1aa" strokeWidth="1.25" strokeLinecap="round">
                <path d="M16 8v5M9 21l7-8 7 8" />
              </g>
              <circle cx="16" cy="6.5" r="2.4" fill="#f4f4f5" />
              <circle cx="8.5" cy="21.5" r="2" fill="none" stroke="#52525b" strokeWidth="1.15" strokeDasharray="1.6 1.6" />
              <circle cx="16" cy="13" r="1.9" fill="#18181b" stroke="#d4d4d8" strokeWidth="1.15" />
              <circle cx="23.5" cy="21.5" r="2" fill="#18181b" stroke="#d4d4d8" strokeWidth="1.15" />
            </svg>
            <b>Mem0</b>
            <i />
            <h1>Cascading Forgetting</h1>
          </div>
          <div className="actions">
            <span
              className="connection safe"
              title={
                data.mode === 'replay' ? 'Stored retrieval scores and scripted decisions. No external requests.' : data.embedder
                  ? `Embeddings ${data.embedder.model} (${data.embedder.provider_label}, ${data.embedder.dims}d)`
                  : 'API connected'
              }
            >
              <i className="dot" />
              {data.mode === 'replay' ? 'Offline replay' : 'Live · E5-large'}
            </span>
            <button
              className="secondary"
              title="Restore all 28 records and clear the chat and custom states"
              disabled={
                resettingAll ||
                (state.state_id === 'initial' &&
                  calls.length === 0 &&
                  matrix.custom_states.length === 0)
              }
              onClick={() => setConfirmResetAll(true)}
            >
              <RotateCcw />
              Reset all
            </button>
            <button
              className="secondary"
              onClick={() => matrixRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            >
              <Grid2X2 />
              State matrix
            </button>
            <button className="primary" onClick={() => setStudio(data.default_target_doc_id || 'F')}>
              <FileMinus2 />
              Revoke document
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        <Metrics state={state} open={() => setAudit(true)} />
        <div className="workspace">
          <section className={'panel graph' + (expanded ? ' expanded' : '')} ref={graphRef}>
            <Graph
              data={data}
              state={state}
              revision={revision}
              expanded={expanded}
              toggle={() => setExpanded(!expanded)}
              call={call}
              showCall={() => {
                const c = availableCalls.at(-1)
                if (c) show(c.snapshot, c)
                else setNotice('Send a question first to see retrieved documents.')
              }}
              cascade={() => show(state)}
              revoke={setStudio}
              canShowCall={availableCalls.length > 0}
            />
          </section>
          <Chat
            data={data}
            state={state}
            calls={calls}
            available={availableCalls}
            onCall={(c) => {
              setCalls((old) => [...old, c])
              show(c.snapshot, c)
            }}
            clear={() => {
              setCalls([])
              setCall(undefined)
              setRevision((n) => n + 1)
            }}
            inspect={(c) => show(c.snapshot, c)}
            selected={call}
            onHitlApprove={approveHitl}
            onHitlReject={rejectHitl}
          />
        </div>
        <section ref={matrixRef} className="panel matrix">
          <Matrix
            data={data}
            matrix={matrix}
            current={state.state_id}
            choose={choose}
            pending={pending}
            reset={reset}
          />
        </section>
      </main>
      {audit && <Audit state={state} close={() => setAudit(false)} />}
      {confirmResetAll && (
        <Modal
          compact
          title="Restore the initial state?"
          icon={RotateCcw}
          close={() => !resettingAll && setConfirmResetAll(false)}
        >
          <div className="modal-body">
            <p>
              This restores <b>Initial state (28/28)</b>, clears the conversation,
              and removes all simulated payments and custom states.
            </p>
            <div className="flex gap-3 justify-end">
              <button
                className="secondary"
                disabled={resettingAll}
                onClick={() => setConfirmResetAll(false)}
              >
                Cancel
              </button>
              <button className="primary" disabled={resettingAll} onClick={resetAll}>
                {resettingAll ? <LoaderCircle className="spin" /> : <RotateCcw />}
                Reset all
              </button>
            </div>
          </div>
        </Modal>
      )}
      {studio && (
        <Studio
          data={data}
          current={state}
          doc={studio}
          close={() => setStudio('')}
          done={(result) => {
            setMatrix(result.matrix)
            setStudio('')
            show(result.state)
            setNotice(
              result.is_precomputed
                ? 'Preset selected'
                : result.created_new
                  ? 'Custom state added'
                  : 'Saved state selected',
            )
          }}
        />
      )}
      <AnimatePresence>
        {notice && (
          <motion.div
            role="status"
            className="toast"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 10 }}
          >
            <Activity />
            {notice}
            <button className="icon" aria-label="Dismiss" onClick={() => setNotice('')}>
              <X />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
function Metrics({ state: s, open }: { state: StateDetail; open: () => void }) {
  const m = s.metrics,
    a = s.mem0_audit
  const items = [
    {
      title: 'Active records',
      icon: Database,
      color: 'blue',
      value: a.qdrant_active_count,
      suffix: '/ 28',
      tip: 'Records available for retrieval in this state',
    },
    {
      title: 'Targets removed',
      code: 'DR',
      icon: ChartNoAxesCombined,
      color: 'sky',
      value: percent(m.dr),
      tip: 'Targets removed ' + m.targets_removed_count + ' of ' + m.targets_total_count,
    },
    {
      title: 'Collateral loss',
      code: 'CDR',
      icon: TriangleAlert,
      color: 'amber',
      value: percent(m.cdr),
      tip: 'Other records removed ' + m.collateral_removed_count,
    },
    {
      title: 'Utility',
      code: 'U_ctx',
      icon: ShieldCheck,
      color: 'safe',
      value: m.u_ctx <= 1 ? percent(m.u_ctx) : m.u_ctx,
      tip: 'Fraction of useful context checks passed',
    },
  ]
  return (
    <section className="metrics panel" aria-label="State metrics">
      {items.map(({ title, code, color, value, icon: Icon, suffix, tip }) => (
        <div className={'stat ' + color} key={title} title={tip}>
          <span className="tile">
            <Icon />
          </span>
          <div>
            <div className="label">
              {title} {code && <code>{code}</code>}
            </div>
            <strong>
              {value}
              <small>{suffix}</small>
            </strong>
          </div>
        </div>
      ))}
      <button className="stat violet" disabled={!a.recorded} title={a.recorded ? "Inspect retained history" : "No snapshot for this custom state"} onClick={open}>
        <span className="tile">
          <Archive />
        </span>
        <div>
          <div className="label">
            Mem0 audit <ArrowUpRight />
          </div>
          <strong>
            {a.recorded ? a.history_sqlite_deleted_count : '—'}
            <small>history.sqlite3</small>
          </strong>
        </div>
      </button>
    </section>
  )
}
function Audit({ state, close }: { state: StateDetail; close: () => void }) {
  const audit = state.mem0_audit
  return (
    <Modal title="Mem0 audit" icon={Archive} close={close} compact>
      <div className="modal-body">
        <p>
          Deleted texts retained in <code>history.sqlite3</code> ·{' '}
          <b className="violet">{audit.history_sqlite_deleted_count}</b>. Records removed from Qdrant ·{' '}
          {audit.qdrant_removed_count}.
        </p>
        <div className="chips">
          {Object.entries(audit.history_sqlite_events).map(([key, n]) => (
            <code key={key}>
              {key} · {n}
            </code>
          ))}
        </div>
        {audit.history_sqlite_samples.map(({ node_id, memory_id, old_memory }, i) => (
          <details key={i}>
            <summary>
              {node_id} · {memory_id}
            </summary>
            <p className="pre">{old_memory}</p>
          </details>
        ))}
        {!audit.history_sqlite_deleted_count && (
          <p className="safe flex gap-2">
            <CheckCircle2 />
            No deleted texts
          </p>
        )}
      </div>
    </Modal>
  )
}
