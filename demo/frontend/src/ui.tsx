import { useEffect, useRef, type ReactNode } from 'react'
import { motion } from 'framer-motion'
import { X, type LucideIcon } from 'lucide-react'
import type { StateDetail } from './types'

export const percent = (n: number | null) => (n == null ? '—' : Math.round(n * 1000) / 10 + '%')
export const score = (n: number) => n.toFixed(3)
export const problem = (e: unknown) => (e instanceof Error ? e.message : 'Request failed')
export const strategyIds = ['none', 'S', 'S_wide', 'L', 'Z', 'M']

export function stateLabel(s: StateDetail) {
  return s.target_doc_id
    ? [s.target_doc_id, s.mask_id, s.strategy, s.tau_used == null ? '' : 'τ ' + score(s.tau_used)]
        .filter(Boolean)
        .join(' · ')
    : 'Initial state'
}
export function Modal({
  title,
  icon: Icon,
  close,
  children,
  compact = false,
}: {
  title: string
  icon: LucideIcon
  close: () => void
  children: ReactNode
  compact?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    const old = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      dialog.close()
      document.body.style.overflow = old
    }
  }, [])
  return (
    <dialog
      ref={ref}
      className={compact ? 'compact' : ''}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <motion.section
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
      >
        <div className="panel-title">
          <h2>
            <Icon />
            {title}
          </h2>
          <button aria-label="Close" className="icon" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </motion.section>
    </dialog>
  )
}
