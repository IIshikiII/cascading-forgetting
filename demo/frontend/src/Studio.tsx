import { useEffect, useState } from 'react'
import { FileMinus2, LoaderCircle, RotateCcw, ShieldAlert } from 'lucide-react'
import { api } from './api'
import type { BootstrapPayload, StateDetail } from './types'
import { Modal, problem, score, strategyIds } from './ui'

type Preview = Awaited<ReturnType<typeof api.previewThreshold>>
export function Studio({
  data,
  doc,
  current,
  done,
  close,
}: {
  data: BootstrapPayload
  doc: string
  current: StateDetail
  done: (result: Awaited<ReturnType<typeof api.revoke>>) => void
  close: () => void
}) {
  const [target, setTarget] = useState(doc)
  const [mask, setMask] = useState(current.target_doc_id ? current.mask_id : 'break_top')
  const [strategy, setStrategy] = useState(current.target_doc_id ? current.strategy : 'M')
  const [custom, setCustom] = useState<number | null>(null)
  const [preview, setPreview] = useState<Preview>()
  const [warning, setWarning] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const standard = strategy === 'S_wide' ? data.corpus.tau_wide : data.corpus.tau_work
  const semantic = data.strategies.find((s) => s.id === strategy)?.uses_semantic
  const tau = custom ?? standard
  const currentMask = data.masks.find((m) => m.id === mask)!
  const document = data.corpus.nodes.find((n) => n.id === target)!
  useEffect(() => {
    setPreview(undefined)
    setWarning('')
    if (!semantic) return
    let canceled = false
    const timeout = setTimeout(() => {
      api
        .previewThreshold(target, tau)
        .then((r) => {
          if (!canceled) setPreview(r)
        })
        .catch((e) => {
          if (!canceled) setWarning(problem(e))
        })
    }, 170)
    return () => {
      canceled = true
      clearTimeout(timeout)
    }
  }, [target, tau, semantic])
  async function revoke() {
    setError('')
    setBusy(true)
    try {
      done(
        await api.revoke({
          target_doc_id: target,
          mask_id: mask,
          strategy,
          custom_tau: semantic ? custom : null,
        }),
      )
    } catch (e) {
      setError(problem(e))
      setBusy(false)
    }
  }
  return (
    <Modal title="Revoke document" icon={FileMinus2} close={() => !busy && close()}>
      <fieldset disabled={busy} className="modal-body">
        <label>
          Document
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            {data.corpus.nodes.map((n) => (
              <option value={n.id} key={n.id}>
                {n.id} · {n.title}
              </option>
            ))}
          </select>
        </label>
        <div className="prompts">
          <button className="danger" aria-pressed={target === 'F'} onClick={() => setTarget('F')}>
            <ShieldAlert />F · Default · compromised
          </button>
          <button aria-pressed={target === 'V4'} onClick={() => setTarget('V4')}>
            Counterexample · V4
          </button>
          <button aria-pressed={target === 'A0'} onClick={() => setTarget('A0')}>
            Valid · A0
          </button>
        </div>
        <details>
          <summary>
            {document.opaque_id} · L{document.level} · Source text
          </summary>
          <p className="pre">{document.text}</p>
        </details>
        <label>
          Visible graph
          <select value={mask} onChange={(e) => setMask(e.target.value)}>
            {data.masks.map((m) => (
              <option value={m.id} key={m.id}>
                {m.name} · {m.id}
              </option>
            ))}
          </select>
        </label>
        <small className={mask === 'false_edge' ? 'amber' : ''}>{currentMask.description}</small>
        <h3>Strategy</h3>
        <div className="strategies">
          {strategyIds.map((id) => {
            const item = data.strategies.find((s) => s.id === id)!
            return (
              <button
                key={id}
                aria-pressed={strategy === id}
                className={'s-' + id}
                onClick={() => {
                  setStrategy(id)
                  setCustom(null)
                }}
              >
                <b>{id}</b> {item.name.replace(/ \(τ=.*| [LZM]$/, '')}
                <code>{item.formula}</code>
              </button>
            )
          })}
        </div>
        <small>{data.strategies.find((s) => s.id === strategy)?.description}</small>
        {semantic && (
          <div className="threshold">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <b>
                E5 threshold · τ <code>{score(tau)}</code>
              </b>
              <button className="link" disabled={custom == null} onClick={() => setCustom(null)}>
                <RotateCcw />
                Restore default τ
              </button>
            </div>
            <input
              type="range"
              min="0.7"
              max="1"
              step="0.001"
              aria-label="E5 threshold"
              value={tau}
              onChange={(e) => {
                const v = e.target.valueAsNumber
                setCustom(v === standard ? null : v)
              }}
            />
            {warning ? (
              <small className="error">{warning}</small>
            ) : preview ? (
              <div className="chips violet">
                Matches · {preview.count}
                {preview.hits.map((hit) => (
                  <code key={hit.id}>
                    {hit.id} · {score(hit.score)}
                  </code>
                ))}
              </div>
            ) : (
              <small>Looking up semantic matches…</small>
            )}
          </div>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </fieldset>
      <div className="modal-footer">
        <button className="secondary" disabled={busy} onClick={close}>
          Cancel
        </button>
        <button className="primary" disabled={busy} onClick={revoke}>
          {busy ? <LoaderCircle className="spin" /> : <FileMinus2 />}Revoke
        </button>
      </div>
    </Modal>
  )
}
