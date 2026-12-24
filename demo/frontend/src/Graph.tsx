import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Background,
  BaseEdge,
  EdgeLabelRenderer,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  getBezierPath,
  useReactFlow,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import {
  ChevronLeft,
  ChevronRight,
  FileMinus2,
  FileText,
  Focus,
  Maximize2,
  Minimize2,
  Minus,
  Network,
  Pause,
  Play,
  Plus,
  RotateCcw,
  ShieldAlert,
  X,
} from 'lucide-react'
import { motion } from 'framer-motion'
import type {
  BootstrapPayload,
  CorpusNode,
  EdgeRef,
  StateDetail,
  AnimationStep,
  RetrievedNode,
} from './types'
import type { Call } from './App'
import { score, stateLabel } from './ui'

const names = {
  vector: 'Vector Logistics',
  sever: 'Sever Trade',
  alfa: 'Alfa Supply',
  mixed: 'Mixed',
}
const branches = ['vector', 'sever', 'alfa'] as const
const colors = { root: 'danger', cascade_root: 'sky', semantic: 'violet', cascade_reseed: 'teal' }
const phases = { root: 'Root', cascade_root: 'Cascade', semantic: 'E5 search', cascade_reseed: 'Restart' }
const key = (e: EdgeRef) => e.source + '>' + e.target
type MemoryNode = Node<{
  doc?: CorpusNode
  label?: string
  color: string
  wave?: boolean
  removed?: boolean
  byId?: boolean
  hit?: RetrievedNode
  used?: boolean
  cos?: number
  focused?: boolean
  dim?: boolean
}>
type Link = Edge<{ kind: string; broken: boolean; flow: boolean; active: boolean }>

function DocumentNode({ data: d }: NodeProps<MemoryNode>) {
  if (!d.doc) return <div className={'axis ' + d.color}>{d.label}</div>
  const Icon = d.doc.is_default_compromised || d.doc.id === 'F' ? ShieldAlert : FileText
  return (
    <div
      title={d.doc.title}
      className={[
        'document',
        d.color,
        d.wave ? 'wave' : '',
        d.removed ? 'removed' : '',
        d.hit ? 'retrieved' : '',
        d.used ? 'used-node' : '',
        d.focused ? 'focused' : '',
        d.dim ? 'dim' : '',
      ].join(' ')}
    >
      <Handle type="target" position={Position.Top} />
      <Icon />
      {d.doc.id}
      <Handle type="source" position={Position.Bottom} />
      {d.hit ? (
        <span className="flag">
          {d.byId ? 'Exact ID' : '#' + d.hit.rank + ' · ' + score(d.hit.score)}
        </span>
      ) : (
        d.cos != null && <span className="flag">cos {score(d.cos)}</span>
      )}
      {d.used && <span className="flag lower">USED</span>}
    </div>
  )
}
function MemoryEdge(p: EdgeProps<Link>) {
  let [path, x, y] = getBezierPath(p)
  // Route the four primary records around the diamonds instead of through them.
  const { sourceX: sx, sourceY: sy, targetX: tx, targetY: ty } = p
  if (ty - sy > 2.5 * H && p.source.match(/^(RV|IV|RA|IA)$/)) {
    const lane = sx > tx ? sx + 10 : sx + W * 0.8
    path =
      'M ' +
      sx +
      ' ' +
      sy +
      ' C ' +
      sx +
      ' ' +
      (sy + 18) +
      ' ' +
      lane +
      ' ' +
      (sy + 16) +
      ' ' +
      lane +
      ' ' +
      (sy + 38) +
      ' L ' +
      lane +
      ' ' +
      (ty - 55) +
      ' C ' +
      lane +
      ' ' +
      (ty - 19) +
      ' ' +
      (tx + 15) +
      ' ' +
      (ty - 29) +
      ' ' +
      (tx + 9) +
      ' ' +
      ty
  }
  const { kind, broken, flow, active } = p.data!
  const cls = 'wire ' + kind + (broken ? ' broken' : '') + (flow ? ' flow' : '') + (active ? ' active' : '')
  return (
    <>
      <BaseEdge path={path} className={cls} markerEnd={'url(#arrow-' + kind + ')'} />
      {broken && (
        <EdgeLabelRenderer>
          <div className={'cross' + (active ? ' blink' : '')} style={{ left: x, top: y - 9 }}>
            ✕
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  )
}
const nodeTypes = { memory: DocumentNode },
  edgeTypes = { memory: MemoryEdge }
const W = 74,
  H = 36
const usagePadding = { top: '10px', bottom: '36px', x: '12px' } as const

// The two mixed summaries sit between their parent branches. Reserve a clear
// corridor to the right of each diamond for the long links from L0 to L4.
function layout(docs: CorpusNode[], w: number, h: number) {
  const compact = w < 560
  const unit = compact ? 72 : Math.max(94, Math.min(150, (w - 150) / 8))
  const spacing = compact ? 96 : Math.max(84, Math.min(135, (h - 110) / 5))
  const nodeWidth = compact ? 62 : W
  const centers = [1, 4, 7]
  const x = (column: number) => 94 + column * unit
  const axes: MemoryNode[] = branches.map((b, i) => ({
    id: 'branch-' + b,
    type: 'memory',
    position: { x: x(centers[i]) - 106, y: 0 },
    width: 212,
    height: 26,
    data: { label: names[b], color: b === 'vector' ? 'danger' : 'safe' },
    selectable: false,
    focusable: false,
  }))
  const positions: Record<string, { x: number; y: number }> = {}
  for (let i = 0; i < 6; i++) {
    const y = 56 + i * spacing
    axes.push({
      id: 'level-' + i,
      type: 'memory',
      position: { x: 0, y: y + 5 },
      width: 32,
      height: 26,
      data: { label: 'L' + i, color: 'level' },
      selectable: false,
      focusable: false,
    })
    const level = docs.filter((d) => d.level === i).sort((a, b) => a.position.x - b.position.x)
    for (const [index, b] of [...branches, 'mixed'].entries()) {
      const group = level.filter((n) => n.branch === b)
      const center = b === 'mixed' ? 4 : centers[index]
      const shift = (b === 'vector' || b === 'alfa') && i >= 1 && i <= 3 ? -0.55 : 0
      group.forEach((d, j) => {
        const column = center + shift + (j - (group.length - 1) / 2) * (b === 'mixed' ? 3 : 1)
        positions[d.id] = { x: x(column) - nodeWidth / 2, y }
      })
    }
  }
  return { axes, positions, nodeWidth }
}
interface Props {
  data: BootstrapPayload
  state: StateDetail
  revision: number
  expanded: boolean
  toggle: () => void
  call?: Call
  showCall: () => void
  cascade: () => void
  revoke: (id: string) => void
  canShowCall: boolean
}
export function Graph(props: Props) {
  return (
    <ReactFlowProvider>
      <Canvas {...props} />
    </ReactFlowProvider>
  )
}
function Canvas({ data, state: s, revision, expanded, toggle, call, showCall, cascade, revoke, canShowCall }: Props) {
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [finished, setFinished] = useState(false)
  const padding = call ? usagePadding : 0.055
  const [focus, setFocus] = useState('')
  const [size, setSize] = useState({ w: 900, h: 510 })
  const box = useRef<HTMLDivElement>(null)
  const flow = useReactFlow()
  const steps = s.animation_steps
  const last = steps.length - 1
  const step = call ? undefined : steps[index]
  const current = call?.answer
  const severity = current?.verdict.severity
  const usedColor =
    severity === 'danger'
      ? 'danger'
      : severity === 'collateral' || severity === 'warning'
        ? 'amber'
        : severity === 'safe'
          ? 'safe'
          : 'hit'
  const selected = data.corpus.nodes.find((n) => n.id === focus)
  const risk = useMemo(
    () =>
      new Set(
        Object.entries(data.initial_state.node_status)
          .filter(([, status]) => status === 'active_compromised')
          .map(([id]) => id),
      ),
    [data],
  )
  const { axes, positions, nodeWidth } = useMemo(
    () => layout(data.corpus.nodes, size.w, size.h),
    [data, size],
  )
  useEffect(() => {
    const resize = new ResizeObserver(([entry]) => {
      const { width: w, height: h } = entry.contentRect
      if (w && h) setSize({ w, h })
    })
    resize.observe(box.current!)
    return () => resize.disconnect()
  }, [])
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      void flow.fitView({ padding })
    })
    return () => cancelAnimationFrame(frame)
  }, [size, flow, revision, padding])
  useEffect(() => {
    setIndex(0)
    setFinished(false)
    setPlaying(!call && last >= 0)
    setFocus('')
  }, [revision, call, last])
  useEffect(() => {
    if (!playing) return
    const timer = setTimeout(() => {
      if (index < last) setIndex(index + 1)
      else {
        setPlaying(false)
        setFinished(true)
      }
    }, 1500)
    return () => clearTimeout(timer)
  }, [index, playing, last, revision])
  function jump(i: number) {
    setPlaying(false)
    setFinished(false)
    setIndex(i)
  }
  function replay() {
    setIndex(0)
    setFinished(false)
    setPlaying(true)
  }
  const { nodes, edges } = useMemo(() => {
    const view = s.graph_view
    const shown = steps.slice(0, index + 1)
    const done = !!call || last < 0 || finished
    const phase = new Map<string, AnimationStep>()
    shown.forEach((st) => st.nodes.forEach((id) => phase.set(id, st)))
    const nodes: MemoryNode[] = data.corpus.nodes.map((doc) => {
      const { id } = doc
      const wave = !done && step?.nodes.includes(id)
      const removed = s.removed_nodes.includes(id) && (done || phase.has(id))
      const hit = current?.retrieved_nodes.find((n) => n.node_id === id)
      const used = current?.used_node_ids.includes(id)
      const collateral = s.collateral_removed.includes(id)
      const semantic = phase.get(id)?.phase === 'semantic'
      let color = risk.has(id) ? 'danger' : 'safe'
      if (used) color = usedColor
      else if (hit) color = 'hit'
      else if (wave && step) color = collateral ? 'amber' : colors[step.phase]
      else if (removed) color = 'muted'
      return {
        id,
        type: 'memory',
        width: nodeWidth,
        height: H,
        position: positions[id],
        ariaLabel: id + ' · ' + doc.title,
        data: {
          doc,
          wave,
          hit,
          byId: data.mode === "replay" && current?.preset_id === "Q6",
          used,
          removed: removed && !wave,
          color,
          focused: id === focus,
          dim: !!current && !hit && !used,
          cos:
            semantic && !current && wave
              ? (step?.scores?.[id] ?? s.semantic_hits.find((n) => n.id === id)?.score)
              : undefined,
        },
      }
    })
    const all = [
      ...view.visible_edges,
      ...view.missing_edges,
      ...view.false_edges,
      ...view.blocked_edges,
      ...view.hit_false_edges,
    ]
    const edges: Link[] = Array.from(new Map(all.map((e) => [key(e), e]))).map(([id, e]) => {
      const has = (list: EdgeRef[]) => list.some((item) => key(item) === id)
      const broken = has(view.missing_edges) || has(view.blocked_edges)
      const wrong = has(view.false_edges) || has(view.hit_false_edges)
      const active = !done && !!step && (has(step.edges) || has(step.false_edges) || has(step.blocked_edges))
      const faded = nodes.some((n) => n.data.removed && (n.id === e.source || n.id === e.target))
      let kind = risk.has(e.source) ? 'danger' : 'safe'
      if (broken) kind = 'danger'
      else if (wrong) kind = 'amber'
      else if (active && step) kind = colors[step.phase]
      else if (current || faded) kind = 'muted'
      return { id, ...e, type: 'memory', data: { kind, broken, flow: active && !broken, active } }
    })
    return { nodes: [...axes, ...nodes], edges }
  }, [
    axes,
    positions,
    nodeWidth,
    focus,
    s,
    current,
    call,
    index,
    step,
    last,
    finished,
    risk,
    data,
    steps,
    usedColor,
  ])

  return (
    <>
      <div className="panel-title">
        <h2>
          <button onClick={toggle} title={expanded ? 'Collapse graph' : 'Expand graph'}>
            <Network />
            Memory graph
          </button>
        </h2>
        <div className="segments">
          <button aria-pressed={!call} onClick={() => call && cascade()}>
            Revocation
          </button>
          <button
            aria-pressed={!!call}
            className={!call && !canShowCall ? 'pending-call' : ''}
            onClick={() => !call && showCall()}
          >
            Evidence
          </button>
        </div>
        <button className="icon" aria-label={expanded ? 'Collapse graph' : 'Expand graph'} onClick={toggle}>
          {expanded ? <Minimize2 /> : <Maximize2 />}
        </button>
      </div>
      <div className={'plot' + (size.w < 560 ? ' narrow' : '')} ref={box}>
        <svg width="0" height="0" className="absolute" aria-hidden="true">
          <defs>
            {['danger', 'safe', 'muted', 'amber', 'violet', 'sky', 'teal', 'hit'].map((k) => (
              <marker
                key={k}
                id={'arrow-' + k}
                className={k}
                markerWidth="6"
                markerHeight="6"
                refX="5"
                refY="3"
                orient="auto"
              >
                <path fill="currentColor" d="M0 0 6 3 0 6Z" />
              </marker>
            ))}
          </defs>
        </svg>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          nodesDraggable={false}
          nodesConnectable={false}
          edgesFocusable={false}
          minZoom={0.22}
          maxZoom={2.4}
          onNodeClick={(_, n) => {
            if (n.data.doc) {
              setFocus(n.id)
              setPlaying(false)
            }
          }}
          onPaneClick={() => setFocus('')}
          fitView
          fitViewOptions={{ padding }}
          zoomOnDoubleClick={false}
          zoomOnScroll={false}
          panOnDrag
          attributionPosition="bottom-right"
        >
          <Background color="#1e1e24" gap={20} size={1} />
        </ReactFlow>
        {selected && (
          <motion.aside
            key={focus}
            initial={{ x: 18, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            className="inspector"
          >
            <div className="flex items-center justify-between">
              <code>
                {selected.id} · {selected.opaque_id}
              </code>
              <button className="icon" aria-label="Close inspector" onClick={() => setFocus('')}>
                <X />
              </button>
            </div>
            <h3>{selected.title}</h3>
            <small>
              {names[selected.branch]} · L{selected.level} · cos to F {score(selected.cos_to_F)}
            </small>
            <small>Parents · {selected.parents.join(', ') || 'none'}</small>
            <span className={s.removed_nodes.includes(focus) ? 'muted' : 'safe'}>
              Qdrant · {s.removed_nodes.includes(focus) ? 'revoked' : 'active'}
            </span>
            <p className="pre">{selected.text}</p>
            <button className="primary" onClick={() => revoke(focus)}>
              <FileMinus2 />
              Revoke this document
            </button>
          </motion.aside>
        )}
      </div>
      <div className="graph-bottom">
        <div className="legend">
          {(current
            ? [
                ['hit', data.mode === 'replay' && current.preset_id === 'Q6' ? 'By ID' : s.mem0_audit.recorded ? 'Mem0 top-3' : 'Filtered'],
                [usedColor, 'Used'],
                ['muted', 'Revoked'],
              ]
            : [
                ['danger', 'Tainted'],
                ['safe', 'Clean'],
                ['muted', 'Revoked'],
                ...(s.target_doc_id
                  ? [
                      ['sky', 'Cascade'],
                      ['violet', 'E5'],
                      ['teal', 'M'],
                    ]
                  : []),
                ...(s.graph_view.false_edges.length
                  ? [['amber', 'False link']]
                  : s.collateral_removed.length
                    ? [['amber', 'Collateral']]
                    : []),
              ]
          ).map(([k, t]) => (
            <span key={k}>
              <i className={'dot ' + k} />
              {t}
            </span>
          ))}
        </div>
        <div className="zoom">
          <button className="icon" aria-label="Zoom out" onClick={() => flow.zoomOut({ duration: 180 })}>
            <Minus />
          </button>
          <button className="icon" aria-label="Zoom in" onClick={() => flow.zoomIn({ duration: 180 })}>
            <Plus />
          </button>
          <button
            className="icon"
            aria-label="Fit graph"
            onClick={() => flow.fitView({ padding, duration: 300 })}
          >
            <Focus />
          </button>
        </div>
      </div>
      <div className="timeline">
        {current ? (
          <div className="call-info">
            <b>{current.model}</b> · {stateLabel(s)}
            <p title={current.user_message}>{current.user_message}</p>
          </div>
        ) : (
          <>
            <div className="controls">
              <button className="icon" aria-label="Replay" disabled={!steps.length} onClick={replay}>
                <RotateCcw />
              </button>
              <button
                className="icon"
                aria-label="Previous step"
                disabled={!index}
                onClick={() => jump(index - 1)}
              >
                <ChevronLeft />
              </button>
              <button
                className="primary play"
                aria-label={playing ? 'Pause' : 'Play'}
                disabled={!steps.length}
                onClick={() => {
                  if (finished) replay()
                  else setPlaying(!playing)
                }}
              >
                {playing ? <Pause /> : <Play />}
              </button>
              <button
                className="icon"
                aria-label="Next step"
                disabled={index >= last}
                onClick={() => jump(index + 1)}
              >
                <ChevronRight />
              </button>
            </div>
            <div className="track">
              <div className="caption">
                <b title={stateLabel(s)}>{stateLabel(s)}</b>
                {step && (
                  <span title={step.label}>
                    {finished ? 'Revocation complete' : index + 1 + '/' + steps.length + ' · ' + step.label}
                  </span>
                )}
              </div>
              <div className="pills">
                {steps.length ? (
                  steps.map((st, i) => (
                    <button
                      key={i}
                      className={colors[st.phase]}
                      aria-label={st.label}
                      title={phases[st.phase] + ' · ' + st.label}
                      aria-pressed={i === index}
                      data-seen={i <= index}
                      onClick={() => jump(i)}
                    />
                  ))
                ) : (
                  <i />
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </>
  )
}
