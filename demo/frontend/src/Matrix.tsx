import { useState } from 'react'
import { Check, CircleDot, Grid2X2, LoaderCircle, Trash2, Undo2 } from 'lucide-react'
import type { BootstrapPayload, MatrixSnapshot, MatrixCellSummary } from './types'
import { Modal, percent, problem, score, strategyIds } from './ui'

const labels = {
  safe: 'Safe',
  danger: 'Risk',
  collateral: 'Collateral loss',
  initial: 'Initial state',
}
export function Matrix({
  data,
  matrix,
  current,
  choose,
  pending,
  reset,
}: {
  data: BootstrapPayload
  matrix: MatrixSnapshot
  current: string
  choose: (id: string) => void
  pending: string
  reset: () => Promise<void>
}) {
  const [dialog, setDialog] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [hover, setHover] = useState<MatrixCellSummary>()
  const initial = matrix.initial
  function cell(c: MatrixCellSummary, custom = false) {
    const active = current === c.state_id
    const Icon = pending === c.state_id ? LoaderCircle : active ? Check : CircleDot
    return (
      <button
        className={'cell ' + c.cell_status}
        key={c.state_id}
        aria-pressed={active}
        aria-label={[
          c.target_doc_id,
          c.mask_id,
          c.strategy,
          labels[c.cell_status],
          'DR',
          percent(c.dr),
          'targets',
          c.targets_removed_count,
          'other',
          c.collateral_removed_count,
        ].join(' ')}
        onMouseEnter={() => setHover(c)}
        onMouseLeave={() => setHover(undefined)}
        onFocus={() => setHover(c)}
        onBlur={() => setHover(undefined)}
        onClick={() => {
          setHover(undefined)
          choose(c.state_id)
        }}
      >
        {custom && (
          <code>
            {c.target_doc_id} · {c.mask_id} · {c.strategy} {c.tau_used != null && '· τ ' + score(c.tau_used)}
          </code>
        )}
        <span>
          <Icon className={pending === c.state_id ? 'spin' : ''} />
          {percent(c.dr)}
        </span>
        <small>
          {c.targets_removed_count}/{c.collateral_removed_count}
        </small>
      </button>
    )
  }
  return (
    <>
      <div className="panel-title">
        <h2>
          <Grid2X2 />
          State matrix
        </h2>
        <button
          className="secondary"
          aria-pressed={current === initial.state_id}
          onClick={() => choose(initial.state_id)}
        >
          <Undo2 />
          Initial state (28/28)
        </button>
      </div>
      <div className="matrix-body">
        <div className="legend">
          {(['danger', 'safe', 'collateral'] as const).map((k) => (
            <span key={k}>
              <i className={'dot ' + k} />
              {labels[k]}
            </span>
          ))}
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Visible graph</th>
                {strategyIds.map((id) => {
                  const spec = data.strategies.find((s) => s.id === id)
                  return (
                    <th key={id} title={spec?.formula + ' · ' + spec?.description} className={'s-' + id}>
                      {id}
                    </th>
                  )
                })}
              </tr>
            </thead>
            <tbody>
              {matrix.rows.map((row) => (
                <tr key={row.mask_id}>
                  <th title={row.description}>
                    <b>{row.short_name}</b>
                    <code>{row.mask_id}</code>
                  </th>
                  {strategyIds.map((id) => (
                    <td key={id}>{cell(row.cells[id])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="summary">
          {hover ? (
            <>
              {hover.mask_id} · {hover.strategy} · {labels[hover.cell_status]} · DR {percent(hover.dr)} · CDR{' '}
              {percent(hover.cdr)} · Removed {hover.targets_removed_count} of {hover.targets_total_count}{' '}
              targets, other records {hover.collateral_removed_count}
            </>
          ) : (
            'Each cell shows the target removal rate and counts of removed records (target / other).'
          )}
        </div>
        {!!matrix.custom_states.length && (
          <>
            <div className="custom-title">
              <h3>Custom states</h3>
              <button
                className="secondary"
                disabled={!!pending}
                onClick={() => {
                  setError('')
                  setDialog(true)
                }}
              >
                <Trash2 />
                Reset
              </button>
            </div>
            <div className="custom">{matrix.custom_states.map((c) => cell(c, true))}</div>
          </>
        )}
      </div>
      {dialog && (
        <Modal compact title="Clear custom states?" icon={Trash2} close={() => !busy && setDialog(false)}>
          <div className="modal-body">
            <p>
              This clears all custom states ({matrix.custom_states.length}). The preset matrix
              will remain available.
            </p>
            {error && <p className="error">{error}</p>}
            <div className="flex gap-3 justify-end">
              <button className="secondary" disabled={busy} onClick={() => setDialog(false)}>
                Cancel
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={async () => {
                  setBusy(true)
                  try {
                    await reset()
                    setDialog(false)
                  } catch (e) {
                    setError(problem(e))
                  } finally {
                    setBusy(false)
                  }
                }}
              >
                Reset
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}
