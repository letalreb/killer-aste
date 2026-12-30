import type { FilterState } from '../types/api'
import { formatCurrency, propertyTypeLabel } from '../utils/formatters'
import { DEFAULT_FILTERS } from '../utils/filters'

interface Chip {
  label: string
  onRemove: () => void
}

interface Props {
  readonly filters: FilterState
  readonly onChange: (f: FilterState) => void
}

const RISK_LABELS: Record<string, string> = {
  low: 'Basso',
  medium: 'Medio',
  high: 'Alto',
  critical: 'Critico',
}

export function countActiveFilters(filters: FilterState): number {
  let n = 0
  if (filters.minRoi > 0) n++
  if (filters.riskLevel !== 'all') n++
  if (filters.city) n++
  if (filters.province) n++
  if (filters.minPrice > 0) n++
  if (filters.maxPrice > 0) n++
  if (filters.origin !== 'all') n++
  if (filters.showPast) n++
  else if (filters.daysAhead !== DEFAULT_FILTERS.daysAhead) n++
  if (filters.propertyType) n++
  if (filters.minRooms > 0) n++
  if (filters.minAreaSqm > 0) n++
  if (filters.hasElevator != null) n++
  if (filters.hasParking != null) n++
  if (filters.hasGarden != null) n++
  return n
}

export function ActiveFilters({ filters, onChange }: Props) {
  const set = <K extends keyof FilterState>(key: K, value: FilterState[K]) =>
    onChange({ ...filters, [key]: value })

  const chips: Chip[] = []

  if (filters.origin !== 'all') {
    chips.push({
      label: filters.origin === 'public' ? 'Solo enti pubblici' : 'Solo tribunali',
      onRemove: () => set('origin', 'all'),
    })
  }
  if (filters.showPast) {
    chips.push({ label: 'Incluse date passate', onRemove: () => set('showPast', false) })
  } else if (filters.daysAhead !== DEFAULT_FILTERS.daysAhead) {
    const label = filters.daysAhead === 7 ? '7 giorni'
      : filters.daysAhead === 90 ? '3 mesi'
        : filters.daysAhead === 365 ? '1 anno'
          : `${filters.daysAhead} giorni`
    chips.push({
      label: `Periodo: prossimi ${label}`,
      onRemove: () =>
        onChange({ ...filters, daysAhead: DEFAULT_FILTERS.daysAhead, showPast: false }),
    })
  }

  if (filters.minRoi > 0)
    chips.push({ label: `ROI ≥ ${filters.minRoi}%`, onRemove: () => set('minRoi', 0) })

  if (filters.riskLevel !== 'all')
    chips.push({
      label: `Rischio max: ${RISK_LABELS[filters.riskLevel] ?? filters.riskLevel}`,
      onRemove: () => set('riskLevel', 'all'),
    })

  if (filters.city)
    chips.push({ label: `Città: ${filters.city}`, onRemove: () => set('city', '') })

  if (filters.province)
    chips.push({ label: `Provincia: ${filters.province}`, onRemove: () => set('province', '') })

  if (filters.propertyType)
    chips.push({
      label: `Tipologia: ${propertyTypeLabel(filters.propertyType)}`,
      onRemove: () => set('propertyType', ''),
    })

  if (filters.minRooms > 0)
    chips.push({ label: `Vani ≥ ${filters.minRooms}`, onRemove: () => set('minRooms', 0) })

  if (filters.minAreaSqm > 0)
    chips.push({ label: `Superficie ≥ ${filters.minAreaSqm} m²`, onRemove: () => set('minAreaSqm', 0) })

  const amenity = (
    key: 'hasElevator' | 'hasParking' | 'hasGarden',
    label: string,
  ) => {
    const v = filters[key]
    if (v != null) {
      chips.push({
        label: v ? label : `Senza ${label.toLowerCase()}`,
        onRemove: () => set(key, null),
      })
    }
  }
  amenity('hasElevator', 'Ascensore')
  amenity('hasParking', 'Posto auto')
  amenity('hasGarden', 'Giardino')

  if (filters.minPrice > 0)
    chips.push({ label: `Min: ${formatCurrency(filters.minPrice)}`, onRemove: () => set('minPrice', 0) })

  if (filters.maxPrice > 0)
    chips.push({ label: `Max: ${formatCurrency(filters.maxPrice)}`, onRemove: () => set('maxPrice', 0) })

  if (!chips.length) return null

  return (
    <div className="flex items-center gap-2 flex-wrap">
      {chips.map((chip) => (
        <span
          key={chip.label}
          className="inline-flex items-center gap-1.5 bg-slate-800 border border-slate-700 rounded-full pl-3 pr-2 py-1 text-xs text-slate-300"
        >
          {chip.label}
          <button
            onClick={chip.onRemove}
            className="text-slate-500 hover:text-slate-200 transition-colors leading-none"
            aria-label={`Rimuovi filtro ${chip.label}`}
          >
            ×
          </button>
        </span>
      ))}
      <button
        onClick={() => onChange({ ...DEFAULT_FILTERS, sortBy: filters.sortBy })}
        className="text-xs text-slate-500 hover:text-slate-300 transition-colors ml-1"
      >
        Azzera tutto
      </button>
    </div>
  )
}
