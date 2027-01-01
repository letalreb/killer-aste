import clsx from 'clsx'
import type { RiskGrade } from '../utils/formatters'

const config: Record<RiskGrade, { label: string; cls: string }> = {
  low: {
    label: 'BASSO',
    cls: 'bg-emerald-50 text-emerald-600 border-emerald-300',
  },
  medium: {
    label: 'MEDIO',
    cls: 'bg-amber-50 text-amber-700 border-amber-300',
  },
  high: {
    label: 'ALTO',
    cls: 'bg-orange-50 text-orange-700 border-orange-300',
  },
  critical: {
    label: 'CRITICO',
    cls: 'bg-red-50 text-red-600 border-red-300',
  },
}

interface Props {
  grade: RiskGrade
  /** Optional 0–100 risk score shown next to the grade. */
  score?: number | null
  small?: boolean
}

export function RiskBadge({ grade, score, small }: Props) {
  const { label, cls } = config[grade]
  return (
    <span
      className={clsx(
        'inline-flex items-center border rounded font-semibold tracking-wider',
        small ? 'px-1.5 py-0.5 text-[10px]' : 'px-2 py-1 text-xs',
        cls
      )}
    >
      {label}
      {score != null && Number.isFinite(score) && (
        <span className="ml-1 opacity-70 tabular-nums">{Math.round(score)}</span>
      )}
    </span>
  )
}
