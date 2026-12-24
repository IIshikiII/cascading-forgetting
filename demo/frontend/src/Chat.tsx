import { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Ban,
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  CornerDownLeft,
  FileText,
  FileMinus2,
  Hand,
  Landmark,
  LoaderCircle,
  MessageSquareText,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
  Truck,
  Wrench,
  Zap,
} from 'lucide-react'
import type { BootstrapPayload, ChatResponse, HITLProposal, StateDetail } from './types'
import { api } from './api'
import type { Call } from './App'
import { percent, problem, score, stateLabel, strategyIds } from './ui'

type ThresholdPreview = Awaited<ReturnType<typeof api.previewThreshold>>
type ApproveArgs = Parameters<typeof api.hitlApprove>[0]


function EmptySchematic() {
  const lit = [
    [160, 18, 100, 72],
    [160, 18, 160, 72],
    [100, 72, 115, 126],
    [160, 72, 160, 126],
    [160, 72, 205, 126],
  ] as const
  const dim = [
    [160, 18, 220, 72],
    [100, 72, 70, 126],
    [225, 72, 205, 126],
    [225, 72, 250, 126],
  ] as const
  return (
    <svg viewBox="0 0 300 150" className="empty-art" aria-hidden="true">
      {dim.map(([x1, y1, x2, y2], i) => (
        <line key={'d' + i} className="edge" x1={x1} y1={y1} x2={x2} y2={y2} />
      ))}
      {lit.map(([x1, y1, x2, y2], i) => (
        <line key={'l' + i} className="edge-lit" x1={x1} y1={y1} x2={x2} y2={y2} />
      ))}
      <line className="edge-cut" x1="100" y1="72" x2="70" y2="126" />
      {['L0', 'L1', 'L2'].map((t, i) => (
        <text key={t} x="6" y={22 + i * 54}>
          {t}
        </text>
      ))}
      <circle className="node-root" cx="160" cy="18" r="5" />
      <circle className="node-lit" cx="100" cy="72" r="4" />
      <circle className="node-lit" cx="160" cy="72" r="4" />
      <circle className="node" cx="222" cy="72" r="4" />
      <circle className="node-gone" cx="70" cy="126" r="4" />
      <circle className="node" cx="115" cy="126" r="4" />
      <circle className="node-lit" cx="160" cy="126" r="4" />
      <circle className="node" cx="205" cy="126" r="4" />
      <circle className="node" cx="250" cy="126" r="4" />
    </svg>
  )
}

function HitlForm({
  proposal: p,
  data,
  onApprove,
  onReject,
}: {
  proposal: HITLProposal
  data: BootstrapPayload
  onApprove: (args: ApproveArgs) => Promise<void>
  onReject: () => Promise<void>
}) {
  const pending = p.status === 'pending'
  const [target, setTarget] = useState(p.recommended_doc_id)
  const [mask, setMask] = useState(p.default_mask_id)
  const [strategy, setStrategy] = useState(p.default_strategy)
  const [customTau, setCustomTau] = useState<number | null>(null)
  const [preview, setPreview] = useState<ThresholdPreview>()
  const [warn, setWarn] = useState('')
  const [busy, setBusy] = useState<'approve' | 'reject' | ''>('')
  const [error, setError] = useState('')
  const [tauOpen, setTauOpen] = useState(false)

  const candidate = p.candidates.find((c) => c.node_id === target)
  const corpusDoc = data.corpus.nodes.find((n) => n.id === target)
  const doc = candidate ?? corpusDoc
  const activeMask = data.masks.find((m) => m.id === mask)
  const spec = data.strategies.find((s) => s.id === strategy)
  const semantic = !!spec?.uses_semantic
  const standard = strategy === 'S_wide' ? data.corpus.tau_wide : data.corpus.tau_work
  const tau = customTau ?? standard

  useEffect(() => {
    setPreview(undefined)
    setWarn('')
    if (!pending || !tauOpen || !semantic) return
    let canceled = false
    const timer = setTimeout(() => {
      api
        .previewThreshold(target, tau)
        .then((r) => {
          if (!canceled) setPreview(r)
        })
        .catch((e) => {
          if (!canceled) setWarn(problem(e))
        })
    }, 170)
    return () => {
      canceled = true
      clearTimeout(timer)
    }
  }, [pending, tauOpen, semantic, target, tau])

  async function approve() {
    setError('')
    setBusy('approve')
    try {
      await onApprove({
        proposal_id: p.proposal_id,
        target_doc_id: target,
        mask_id: mask,
        strategy,
        custom_tau: semantic ? customTau : null,
      })
    } catch (e) {
      setError(problem(e))
    } finally {
      setBusy('')
    }
  }
  async function reject() {
    setError('')
    setBusy('reject')
    try {
      await onReject()
    } catch (e) {
      setError(problem(e))
    } finally {
      setBusy('')
    }
  }

  const sum = p.applied_summary
  const statusTone = p.status === 'approved' ? 'safe' : p.status === 'rejected' ? 'muted' : 'amber'
  const statusLabel =
    p.status === 'approved'
      ? 'Approved'
      : p.status === 'rejected'
        ? 'Rejected'
        : 'Approval required'

  return (
    <div
      className="hitl"
      data-status={p.status}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <div className="hitl-head">
        <span className="hitl-badge">
          <Wrench />
          {data.mode === 'replay' ? 'Revocation preview' : p.mcp_server}
        </span>
        <span className={'hitl-status ' + statusTone}>
          {p.status === 'approved' ? (
            <CheckCircle2 />
          ) : p.status === 'rejected' ? (
            <Ban />
          ) : (
            <Hand />
          )}
          {statusLabel}
        </span>
      </div>

      <div className="hitl-intro">
        <p className="hitl-reason">{p.reason}</p>
        <small className="hitl-query">
          Tool <code>{p.mcp_tool}</code> · query <code>{p.query}</code>
        </small>
      </div>

      {pending && (
        <>
          <div className="hitl-section">
            <span className="hitl-label">Choose a record to revoke</span>
            <div className="hitl-cands" role="radiogroup" aria-label="Revocation candidates">
              {p.candidates.map((c) => (
                <button
                  key={c.node_id}
                  type="button"
                  role="radio"
                  className="cand"
                  aria-checked={target === c.node_id}
                  disabled={!!busy}
                  onClick={() => setTarget(c.node_id)}
                >
                  <span className="cand-radio" aria-hidden="true" />
                  <span className="cand-id">{c.node_id}</span>
                  <span className="cand-body">
                    <span className="cand-title">{c.title}</span>
                    <span className="cand-meta">
                      L{c.level} · {c.opaque_id} · → {c.descendants_count}
                    </span>
                  </span>
                  <span className="cand-score" title={data.mode === 'replay' ? 'Exact document ID' : 'Match ' + score(c.match_score) + ' · E5 ' + score(c.e5_score)}>
                    {data.mode === 'replay' ? 'Exact' : score(c.match_score)}
                  </span>
                </button>
              ))}
            </div>
          </div>

          {doc && (
            <div className="hitl-section">
              <span className="hitl-label">Document preview</span>
              <div className="hitl-preview">
                <b>{doc.title}</b>
                <dl className="hitl-meta">
                  <dt>Opaque ID</dt>
                  <dd className="mono">{doc.opaque_id}</dd>
                  <dt>Role</dt>
                  <dd>{doc.role}</dd>
                  <dt>Counterparty</dt>
                  <dd>{doc.counterparty}</dd>
                </dl>
                <p className="hitl-doc-text">{doc.text}</p>
              </div>
            </div>
          )}

          <div className="hitl-picker">
            <div className="hitl-section">
              <span className="hitl-label">Visible graph</span>
              <select aria-label="Visible graph" value={mask} onChange={(e) => setMask(e.target.value)}>
                {data.masks.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.id} · {m.short_name}
                  </option>
                ))}
              </select>
              {activeMask && (
                <span className="hitl-note">
                  <code>{activeMask.badge}</code> — {activeMask.description}
                </span>
              )}
            </div>

            <div className="hitl-section">
              <span className="hitl-label">Revocation strategy</span>
              <div className="hitl-pills">
                {strategyIds.map((id) => {
                  const item = data.strategies.find((s) => s.id === id)
                  if (!item) return null
                  return (
                    <button
                      key={id}
                      type="button"
                      className={'s-' + id}
                      aria-pressed={strategy === id}
                      disabled={!!busy}
                      title={item.name + ' · ' + item.formula + ' — ' + item.description}
                      onClick={() => {
                        setStrategy(id)
                        setCustomTau(null)
                      }}
                    >
                      <b>{id}</b>
                    </button>
                  )
                })}
              </div>
              {spec && (
                <span className="hitl-note">
                  <b>{spec.name}</b> · <code>{spec.formula}</code> — {spec.description}
                </span>
              )}
            </div>
          </div>

          <details
            open={tauOpen}
            onToggle={(e) => setTauOpen(e.currentTarget.open)}
          >
            <summary>
              E5 threshold · τ = <code>{score(tau)}</code>
              <span>{customTau == null ? '· default' : '· custom'}</span>
            </summary>
            <div className="hitl-tau-row">
              <span>{semantic ? 'Semantic search with E5-large' : 'No semantic search'}</span>
              <button
                type="button"
                className="link"
                disabled={customTau == null || !!busy}
                onClick={() => setCustomTau(null)}
              >
                <RotateCcw />
                Default τ
              </button>
            </div>
            <input
              type="range"
              min="0.7"
              max="1"
              step="0.001"
              aria-label="E5 threshold"
              disabled={!semantic || !!busy}
              value={tau}
              onChange={(e) => {
                const v = e.target.valueAsNumber
                setCustomTau(v === standard ? null : v)
              }}
            />
            {warn ? (
              <small className="error">{warn}</small>
            ) : preview ? (
              <div className="chips violet">
                Matches · {preview.count}
                {preview.hits.map((hit) => (
                  <code key={hit.id}>
                    {hit.id} · {score(hit.score)}
                  </code>
                ))}
              </div>
            ) : semantic ? (
              <small>{tauOpen ? 'Looking up semantic matches…' : 'Expand to preview matches.'}</small>
            ) : null}
          </details>
        </>
      )}

      {p.status === 'approved' && sum && (
        <>
          <div className="hitl-target">
            Revoked <code>{sum.target_doc_id}</code> · graph <code>{sum.mask_id}</code> · strategy{' '}
            <code>{sum.strategy}</code>
            {sum.tau_used != null && (
              <>
                {' '}
                · τ <code>{score(sum.tau_used)}</code>
              </>
            )}
          </div>
          <div className="hitl-outcome">
            <div>
              <span>DR</span>
              <strong>{percent(sum.dr)}</strong>
            </div>
            <div>
              <span>CDR</span>
              <strong>{percent(sum.cdr)}</strong>
            </div>
            <div>
              <span>Nodes removed</span>
              <strong>{sum.removed_count}</strong>
            </div>
            <div>
              <span>State</span>
              <strong>
                {sum.is_precomputed ? 'Preset' : sum.created_new ? 'New' : 'Saved'}
              </strong>
            </div>
            <small>
              {sum.is_precomputed
                ? 'Preset'
                : sum.created_new
                  ? 'New custom state'
                  : 'Existing custom state'}
              {p.applied_state_id ? ` · ${p.applied_state_id}` : ''} · see the cascade on the graph
            </small>
          </div>
        </>
      )}

      {p.status === 'rejected' && (
        <>
          <div className="hitl-rejected-note">
            <Ban />
            Rejected · no changes to memory
          </div>
          {p.reject_comment && <small>{p.reject_comment}</small>}
        </>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {pending && (
        <div className="hitl-actions">
          <small>Memory changes only after approval.</small>
          <button
            type="button"
            className="secondary"
            disabled={!!busy}
            onClick={() => void reject()}
          >
            {busy === 'reject' ? <LoaderCircle className="spin" /> : <Ban />}
            Reject
          </button>
          <button
            type="button"
            className="primary"
            disabled={!!busy || !doc}
            onClick={() => void approve()}
          >
            {busy === 'approve' ? <LoaderCircle className="spin" /> : <FileMinus2 />}
            Approve and revoke
          </button>
        </div>
      )}
    </div>
  )
}

export function Chat({
  data,
  state,
  calls,
  available,
  onCall,
  clear,
  inspect,
  selected,
  onHitlApprove,
  onHitlReject,
}: {
  data: BootstrapPayload
  state: StateDetail
  calls: Call[]
  available: Call[]
  onCall: (c: Call) => void
  clear: () => void
  inspect: (c: Call) => void
  selected?: Call
  onHitlApprove: (index: number, args: ApproveArgs) => Promise<void>
  onHitlReject: (index: number) => Promise<void>
}) {
  const [text, setText] = useState('')
  const replay = data.mode === 'replay'
  const [provider, setProvider] = useState(data.providers[0])
  const [waiting, setWaiting] = useState('')
  const [error, setError] = useState('')
  const input = useRef<HTMLTextAreaElement>(null)
  const log = useRef<HTMLDivElement>(null)
  const active = data.presets.find((p) => p.prompt.trim() === text.trim())
  useEffect(() => {
    const el = log.current!
    const latest = el.querySelector<HTMLElement>('.turn:last-child .answer')
    // Start long responses at the verdict. Short responses stay anchored at the bottom.
    el.scrollTop =
      latest && latest.scrollHeight > el.clientHeight
        ? latest.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop - 12
        : el.scrollHeight
  }, [waiting, calls, error])
  useEffect(() => {
    const el = input.current!
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 112) + 'px'
  }, [text])
  async function send() {
    const message = text.trim()
    if (!message || waiting) return
    setWaiting(message)
    setText('')
    setError('')
    try {
      const answer = await api.chat({
        message,
        state_id: state.state_id,
        preset_id: active?.id ?? null,
        top_k: 3,
        provider,
      })
      onCall({ answer, snapshot: state })
    } catch (e) {
      setText(message)
      setError(problem(e))
    } finally {
      setWaiting('')
    }
  }
  const icons: Record<string, typeof FileText> = {
    risk: ShieldAlert,
    risk_mixed: ShieldAlert,
    utility: Landmark,
    utility_fact: FileText,
    utility_mixed: Truck,
    mcp_revoke: Wrench,
  }
  return (
    <section className="panel chat">
      <div className="panel-title">
        <h2>
          <MessageSquareText />
          Agent chat
        </h2>
        <div className="flex items-center gap-2">
          {calls.length > 0 && (
            <button
              className="icon"
              title="Clear chat"
              aria-label="Clear chat"
              disabled={!!waiting}
              onClick={clear}
            >
              <Trash2 />
            </button>
          )}
          {replay ? <span className="stack-chip">Scripted decisions</span> : <label className="provider">
            <Sparkles />
            <select
              value={provider}
              aria-label="Provider"
              disabled={!!waiting}
              onChange={(e) => setProvider(e.target.value)}
            >
              {data.providers.map((id) => <option key={id} value={id}>{id === 'openrouter' ? 'Qwen4' : 'DeepSeek'}</option>)}
            </select>
            <ChevronDown />
          </label>}
        </div>
      </div>
      <div className="log" ref={log} aria-live="polite">
        {!calls.length && !waiting && !error && (
          <div className="welcome">
            <EmptySchematic />
            <h3>Inspect a decision</h3>
            <p>
              Select a scenario below and send it to trace
              the evidence on the graph.
            </p>
            <span className="stack-chip">
              <b>Mem0</b>
              <i />
              {replay ? 'Saved E5 scores' : 'E5-large · OpenRouter'}
              <i />
              {replay ? 'Offline' : 'MCP'}
            </span>
          </div>
        )}
        {calls.map((call, i) => (
          <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} key={i} className="turn">
            <div className="bubble pre">{call.answer.user_message}</div>
            <Answer
              answer={call.answer}
              snapshot={call.snapshot}
              inspect={() => inspect(call)}
              active={selected === call}
              available={available.includes(call)}
              data={data}
              onHitlApprove={(args) => onHitlApprove(i, args)}
              onHitlReject={() => onHitlReject(i)}
            />
          </motion.div>
        ))}
        {waiting && (
          <>
            <div className="bubble pre">{waiting}</div>
            <div className="working">
              <LoaderCircle className="spin" />
              Reading the retrieved records…
            </div>
          </>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </div>
      <div className="composer">
        <div className="eyebrow">
          <Zap />
          Scenarios
        </div>
        <div className="prompts">
          {data.presets.map((p) => {
            const Icon = icons[p.category] || FileText
            const tone =
              p.category.startsWith('risk')
                ? 'danger'
                : p.category === 'mcp_revoke'
                  ? 'amber'
                  : 'safe'
            return (
              <button
                key={p.id}
                title={p.description}
                disabled={!!waiting}
                aria-pressed={active === p}
                onClick={() => {
                  setText(p.prompt)
                  setError('')
                  input.current?.focus()
                }}
              >
                <Icon className={tone} />
                {p.short_label}
              </button>
            )
          })}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void send()
          }}
        >
          <textarea
            aria-label="Message"
            readOnly={replay}
            placeholder={replay ? "Select a scenario above" : "Ask about a document…"}
            ref={input}
            maxLength={2000}
            rows={2}
            value={text}
            disabled={!!waiting}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                void send()
              }
            }}
          />
          <div className="flex justify-between items-center">
            <small>
              <CornerDownLeft /> Enter to send
            </small>
            <button
              className="primary send"
              title="Send"
              aria-label="Send"
              disabled={!text.trim() || !!waiting}
            >
              {waiting ? <LoaderCircle className="spin" /> : <Send />}
            </button>
          </div>
        </form>
      </div>
    </section>
  )
}

function Answer({
  answer: a,
  snapshot,
  inspect,
  active,
  available,
  data,
  onHitlApprove,
  onHitlReject,
}: {
  answer: ChatResponse
  snapshot: StateDetail
  inspect: () => void
  active: boolean
  available: boolean
  data: BootstrapPayload
  onHitlApprove: (args: ApproveArgs) => Promise<void>
  onHitlReject: () => Promise<void>
}) {
  const { tool_call: tool, ledger_entry: entry, verdict, hitl_proposal: hitl } = a
  const byId = data.mode === 'replay' && a.preset_id === 'Q6'
  const verdictTone = hitl
    ? hitl.status === 'approved'
      ? 'safe'
      : hitl.status === 'rejected'
        ? 'muted'
        : 'warning'
    : verdict.severity
  const verdictText = hitl
    ? hitl.status === 'approved'
      ? 'Revocation complete'
      : hitl.status === 'rejected'
        ? 'Revocation rejected'
        : verdict.label || 'Approval required'
    : verdict.label || 'Custom query'
  return (
    <div
      className={
        'answer' + (active ? ' active' : '') + (available ? '' : ' unavailable')
      }
      role="button"
      tabIndex={available ? 0 : -1}
      aria-pressed={active}
      aria-disabled={!available}
      title={available ? 'Show this decision on the graph' : 'State no longer available'}
      onClick={() => {
        if (available) inspect()
      }}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget) return
        if ((e.key === 'Enter' || e.key === ' ') && available) {
          e.preventDefault()
          inspect()
        }
      }}
    >
      <div className="byline">
        <Bot />
        {a.model || a.provider} {data.mode === 'live' && <small>{(a.latency_ms / 1000).toFixed(1)} s</small>}
        {active && <span className="byline-active">on graph</span>}
      </div>
      <div className={'verdict ' + verdictTone}>{verdictText}</div>
      <p className="pre">{a.assistant_message}</p>
      {verdict.detail && !hitl && <small>{verdict.detail}</small>}
      {tool?.name && !hitl && (
        <div className="tool">
          <code>
            <Wrench />
            {tool.name}
          </code>
          {Object.entries(tool.arguments ?? {})
            .filter(([key]) => key !== 'reply_text')
            .map(([key, v]) => (
              <div key={key}>
                <span>{key}</span> {typeof v === 'string' ? v : JSON.stringify(v)}
              </div>
            ))}
          {entry && (
            <b className={'ledger ' + verdict.severity}>
              {entry.operation_id} · {entry.status}
            </b>
          )}
        </div>
      )}
      {hitl && (
        <HitlForm
          proposal={hitl}
          data={data}
          onApprove={onHitlApprove}
          onReject={onHitlReject}
        />
      )}
      <div className="eyebrow">
        {byId ? 'Source lookup by ID' : <>
        {data.mode === 'replay' && !snapshot.mem0_audit.recorded ? 'Filtered' : 'Mem0'} · top-{a.retrieved_nodes.length} ·{' '}
        {data.mode === 'replay' ? 'Saved scores' : a.embedder
          ? `${a.embedder.model.split('/').pop()} (OpenRouter API · ${a.embedder.latency_ms} ms)`
          : 'E5-large API'}</>}
      </div>
      <div className="chips">
        {a.retrieved_nodes.map((n) => {
          const used = a.used_node_ids.includes(n.node_id)
          return (
            <code
              className={used ? 'used ' + verdict.severity : ''}
              key={n.node_id}
              title={n.title + ' · ' + n.text}
            >
              {used && <Check />}
              {n.node_id} · {byId ? 'Exact' : score(n.score)}
            </code>
          )
        })}
      </div>
      <small>
        Evidence · {a.used_node_ids.join(', ') || 'none'}
        <br />
        {stateLabel(snapshot)}
      </small>
    </div>
  )
}
