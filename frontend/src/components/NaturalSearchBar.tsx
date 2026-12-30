import { useEffect, useRef, useState } from 'react'
import { aiSearchApi } from '../api/aiSearch'
import { errorStatus, isAbortError } from '../api/client'
import { DEFAULT_FILTERS } from '../utils/filters'
import type { FilterState, NlSearchFilters, NlSearchResponse } from '../types/api'

interface Props {
  readonly filters: FilterState
  readonly onChange: (f: FilterState) => void
}

const RISK_LEVELS = ['low', 'medium', 'high', 'critical'] as const

/** Merge parsed NL filters onto the current filter state. */
export function applyNlFilters(current: FilterState, nl: NlSearchFilters): FilterState {
  const next = { ...current }
  if (nl.province) next.province = nl.province
  if (nl.city) next.city = nl.city
  if (nl.property_type) next.propertyType = nl.property_type
  if (nl.min_rooms != null) next.minRooms = nl.min_rooms
  if (nl.min_area_sqm != null) next.minAreaSqm = nl.min_area_sqm
  if (nl.max_price != null) next.maxPrice = nl.max_price
  if (nl.min_price != null) next.minPrice = nl.min_price
  if (nl.min_roi != null) next.minRoi = nl.min_roi
  if (
    nl.max_risk_grade &&
    (RISK_LEVELS as readonly string[]).includes(nl.max_risk_grade)
  ) {
    next.riskLevel = nl.max_risk_grade as FilterState['riskLevel']
  }
  if (nl.has_elevator != null) next.hasElevator = nl.has_elevator
  if (nl.has_parking != null) next.hasParking = nl.has_parking
  if (nl.has_garden != null) next.hasGarden = nl.has_garden
  if (nl.origin === 'court' || nl.origin === 'public') next.origin = nl.origin
  if (nl.days_ahead != null && nl.days_ahead > 0) {
    next.daysAhead = nl.days_ahead
    next.showPast = false
  }
  return next
}

/** Reset the FilterState field(s) behind a chip key coming from the API. */
function removeChipFilter(current: FilterState, key: string): FilterState {
  const d = DEFAULT_FILTERS
  switch (key) {
    case 'province': return { ...current, province: d.province }
    case 'city': return { ...current, city: d.city }
    case 'property_type': return { ...current, propertyType: d.propertyType }
    case 'min_rooms': return { ...current, minRooms: d.minRooms }
    case 'min_area_sqm': return { ...current, minAreaSqm: d.minAreaSqm }
    case 'max_price': return { ...current, maxPrice: d.maxPrice }
    case 'min_price': return { ...current, minPrice: d.minPrice }
    case 'min_roi': return { ...current, minRoi: d.minRoi }
    case 'max_risk_grade': return { ...current, riskLevel: d.riskLevel }
    case 'has_elevator': return { ...current, hasElevator: d.hasElevator }
    case 'has_parking': return { ...current, hasParking: d.hasParking }
    case 'has_garden': return { ...current, hasGarden: d.hasGarden }
    case 'origin': return { ...current, origin: d.origin }
    case 'days_ahead': return { ...current, daysAhead: d.daysAhead, showPast: d.showPast }
    default: return current
  }
}

export function NaturalSearchBar({ filters, onChange }: Props) {
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<NlSearchResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const filtersRef = useRef(filters)
  filtersRef.current = filters

  useEffect(() => () => abortRef.current?.abort(), [])

  const submit = async () => {
    const q = query.trim()
    if (!q || loading) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setLoading(true)
    setError(null)
    try {
      const data = await aiSearchApi.parse(q, controller.signal)
      if (controller.signal.aborted) return
      setResult(data)
      onChange(applyNlFilters(filtersRef.current, data.filters ?? {}))
    } catch (err) {
      if (isAbortError(err)) return
      // 402: the API client already opened the upgrade modal.
      if (errorStatus(err) === 402) {
        setError('Hai raggiunto il limite di ricerche in linguaggio naturale del tuo piano.')
      } else {
        setError('Ricerca non riuscita. Riprova o usa i filtri manuali.')
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  const removeChip = (key: string) => {
    setResult((r) => (r ? { ...r, chips: r.chips.filter((c) => c.key !== key) } : r))
    onChange(removeChipFilter(filtersRef.current, key))
  }

  return (
    <section
      aria-label="Ricerca in linguaggio naturale"
      className="bg-surface-card border border-surface-border rounded-xl p-3 sm:p-4 space-y-3"
    >
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <label htmlFor="nl-search" className="sr-only">
          Descrivi l’asta che cerchi
        </label>
        <input
          id="nl-search"
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Descrivi cosa cerchi: es. trilocali a Milano sotto 200.000 €, ROI almeno 15%, con ascensore"
          className="flex-1 min-w-0 bg-slate-900 border border-surface-border rounded-lg px-3 py-2.5 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-700"
        />
        <button
          type="submit"
          disabled={loading || !query.trim()}
          className="flex-shrink-0 px-4 py-2.5 rounded-lg bg-emerald-700 hover:bg-emerald-600 disabled:opacity-40 text-white text-sm font-semibold transition-colors"
        >
          {loading ? 'Interpreto…' : 'Cerca'}
        </button>
      </form>

      {error && (
        <p className="text-sm text-red-400" role="alert">
          ⚠ {error}
        </p>
      )}

      {result && (
        <div className="space-y-2">
          <p className="text-sm text-slate-300">
            {result.interpretation}
            <span className="ml-2 text-[10px] uppercase tracking-wider text-slate-600">
              {result.source === 'llm' ? 'Interpretata con AI' : 'Interpretazione automatica'}
            </span>
          </p>

          {result.chips.length > 0 && (
            <div className="flex items-center gap-2 flex-wrap">
              {result.chips.map((chip) => (
                <span
                  key={chip.key}
                  className="inline-flex items-center gap-1.5 bg-emerald-900/30 border border-emerald-700/50 rounded-full pl-3 pr-2 py-1 text-xs text-emerald-200"
                >
                  {chip.label}
                  <button
                    type="button"
                    onClick={() => removeChip(chip.key)}
                    className="text-emerald-400/70 hover:text-emerald-100 transition-colors leading-none"
                    aria-label={`Rimuovi filtro ${chip.label}`}
                  >
                    ×
                  </button>
                </span>
              ))}
              <span className="text-[11px] text-slate-600">
                Puoi modificare i valori nei filtri qui sotto.
              </span>
            </div>
          )}

          {result.ambiguities.length > 0 && (
            <div className="rounded-lg border border-amber-800/50 bg-amber-900/20 px-3 py-2 text-xs text-amber-300 space-y-1">
              {result.ambiguities.map((a) => (
                <p key={a}>⚠ {a}</p>
              ))}
            </div>
          )}

          {result.unsupported.length > 0 && (
            <div className="rounded-lg border border-slate-700 bg-slate-900/60 px-3 py-2 text-xs text-slate-400">
              <span className="font-semibold text-slate-300">Non supportato (ignorato): </span>
              {result.unsupported.join('; ')}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
