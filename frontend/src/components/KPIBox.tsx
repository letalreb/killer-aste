interface Props {
  label: string
  value: string | number
  sub?: string
  accent?: 'green' | 'amber' | 'red' | 'blue'
}

const accentMap = {
  green: 'text-emerald-700',
  amber: 'text-amber-700',
  red: 'text-red-600',
  blue: 'text-sky-700',
}
const barMap = {
  green: 'from-emerald-400 to-teal-500',
  amber: 'from-amber-400 to-orange-500',
  red: 'from-red-400 to-rose-500',
  blue: 'from-sky-400 to-blue-500',
}

export function KPIBox({ label, value, sub, accent = 'green' }: Props) {
  return (
    <div className="relative overflow-hidden radar-panel p-4 sm:p-5 flex flex-col gap-1">
      <span aria-hidden className={`absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r ${barMap[accent]}`} />
      <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">{label}</span>
      <span className={`text-2xl sm:text-3xl font-black tabular-nums tracking-tight ${accentMap[accent]}`}>{value}</span>
      {sub && <span className="text-xs text-slate-500">{sub}</span>}
    </div>
  )
}
