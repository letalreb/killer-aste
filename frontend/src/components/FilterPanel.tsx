import type { FilterState } from '../types/api'

interface Props {
  readonly filters: FilterState
  readonly onChange: (f: FilterState) => void
}

const SORT_OPTIONS: { value: FilterState['sortBy']; label: string }[] = [
  { value: 'date',  label: 'Data asta' },
  { value: 'roi',   label: 'ROI %' },
  { value: 'score', label: 'Punteggio' },
  { value: 'price', label: 'Prezzo' },
]

const RISK_OPTIONS: { value: FilterState['riskLevel']; label: string }[] = [
  { value: 'all',    label: 'Tutti' },
  { value: 'low',    label: 'Basso' },
  { value: 'medium', label: 'Medio' },
  { value: 'high',   label: 'Alto' },
  { value: 'critical', label: 'Critico' },
]

const PROPERTY_TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: '', label: 'Tutte le tipologie' },
  { value: 'apartment', label: 'Appartamento' },
  { value: 'villa', label: 'Villa' },
  { value: 'commercial', label: 'Commerciale' },
  { value: 'land', label: 'Terreno' },
  { value: 'industrial', label: 'Industriale' },
  { value: 'garage', label: 'Garage' },
  { value: 'other', label: 'Altro' },
]

const INPUT_CLS =
  'mt-1 w-full bg-surface-card border border-surface-border rounded px-3 py-2 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-700'

const ORIGIN_OPTIONS: { value: FilterState['origin']; label: string }[] = [
  { value: 'all',    label: 'Tutte' },
  { value: 'court',  label: 'Tribunali' },
  { value: 'public', label: 'Enti pubblici' },
]

const PERIOD_OPTIONS: { days: number | null; label: string }[] = [
  { days: 7,    label: '7 gg' },
  { days: 30,   label: '30 gg' },
  { days: 90,   label: '3 mesi' },
  { days: 365,  label: '1 anno' },
  { days: null, label: 'Tutte' },
]

export function FilterPanel({ filters, onChange }: Props) {
  const set = <K extends keyof FilterState>(key: K, value: FilterState[K]) =>
    onChange({ ...filters, [key]: value })

  const setPeriod = (days: number | null) => {
    if (days === null) {
      onChange({ ...filters, showPast: true, daysAhead: 30 })
    } else {
      onChange({ ...filters, showPast: false, daysAhead: days })
    }
  }

  const activePeriod = filters.showPast ? null : filters.daysAhead

  return (
    <aside className="w-full lg:w-60 flex-shrink-0 space-y-5">

      {/* Fonte */}
      <div>
        <span className="filter-label">Fonte</span>
        <div className="grid grid-cols-3 gap-1 mt-1" role="group" aria-label="Fonte">
          {ORIGIN_OPTIONS.map((o) => (
            <button
              key={o.value}
              onClick={() => set('origin', o.value)}
              aria-pressed={filters.origin === o.value}
              className={`px-2 py-1.5 text-xs rounded border transition-colors ${
                filters.origin === o.value
                  ? 'bg-emerald-700/30 border-emerald-600 text-emerald-300'
                  : 'border-surface-border text-slate-400 hover:text-slate-200 hover:border-slate-600'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
      </div>

      {/* Periodo */}
      <div>
        <span className="filter-label">Periodo</span>
        <div className="grid grid-cols-3 gap-1 mt-1" role="group" aria-label="Periodo">
          {PERIOD_OPTIONS.map((o) => (
            <button
              key={o.label}
              onClick={() => setPeriod(o.days)}
              aria-pressed={activePeriod === o.days}
              className={`px-2 py-1.5 text-xs rounded border transition-colors ${
                activePeriod === o.days
                  ? 'bg-emerald-700/30 border-emerald-600 text-emerald-300'
                  : 'border-surface-border text-slate-400 hover:text-slate-200 hover:border-slate-600'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
      </div>

      {/* Ordina per */}
      <div>
        <span className="filter-label">Ordina per</span>
        <div className="grid grid-cols-2 gap-1 mt-1" role="group" aria-label="Ordina per">
          {SORT_OPTIONS.map((o) => (
            <button
              key={o.value}
              onClick={() => set('sortBy', o.value)}
              aria-pressed={filters.sortBy === o.value}
              className={`px-2 py-1.5 text-xs rounded border transition-colors ${
                filters.sortBy === o.value
                  ? 'bg-emerald-700/30 border-emerald-600 text-emerald-300'
                  : 'border-surface-border text-slate-400 hover:text-slate-200 hover:border-slate-600'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
      </div>

      {/* Rischio */}
      <div>
        <span className="filter-label">Rischio massimo</span>
        <div className="grid grid-cols-2 gap-1 mt-1" role="group" aria-label="Rischio massimo">
          {RISK_OPTIONS.map((o) => (
            <button
              key={o.value}
              onClick={() => set('riskLevel', o.value)}
              aria-pressed={filters.riskLevel === o.value}
              className={`px-2 py-1.5 text-xs rounded border transition-colors ${
                filters.riskLevel === o.value
                  ? 'bg-emerald-700/30 border-emerald-600 text-emerald-300'
                  : 'border-surface-border text-slate-400 hover:text-slate-200 hover:border-slate-600'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
      </div>

      {/* ROI minimo */}
      <div>
        <label htmlFor="filter-roi" className="filter-label">
          ROI minimo ({filters.minRoi}%)
        </label>
        <input
          id="filter-roi"
          type="range"
          min={0}
          max={50}
          step={5}
          value={filters.minRoi}
          onChange={(e) => set('minRoi', Number(e.target.value))}
          className="w-full mt-2 accent-emerald-500"
        />
        <div className="flex justify-between text-[10px] text-slate-600 mt-0.5">
          <span>0%</span>
          <span>50%</span>
        </div>
      </div>

      {/* Città */}
      <div>
        <label htmlFor="filter-city" className="filter-label">
          Città
        </label>
        <input
          id="filter-city"
          type="text"
          placeholder="es. Milano"
          value={filters.city}
          onChange={(e) => set('city', e.target.value)}
          className={INPUT_CLS}
        />
      </div>

      {/* Provincia */}
      <div>
        <label htmlFor="filter-province" className="filter-label">
          Provincia
        </label>
        <input
          id="filter-province"
          type="text"
          placeholder="es. MI"
          value={filters.province}
          onChange={(e) => set('province', e.target.value)}
          className={INPUT_CLS}
        />
      </div>

      {/* Tipologia */}
      <div>
        <label htmlFor="filter-property-type" className="filter-label">
          Tipologia
        </label>
        <select
          id="filter-property-type"
          value={filters.propertyType}
          onChange={(e) => set('propertyType', e.target.value)}
          className={INPUT_CLS}
        >
          {PROPERTY_TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
          {filters.propertyType &&
            !PROPERTY_TYPE_OPTIONS.some((o) => o.value === filters.propertyType) && (
              <option value={filters.propertyType}>{filters.propertyType}</option>
            )}
        </select>
      </div>

      {/* Vani / superficie minimi */}
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor="filter-rooms" className="filter-label">
            Vani min
          </label>
          <input
            id="filter-rooms"
            type="number"
            min={0}
            placeholder="es. 3"
            value={filters.minRooms || ''}
            onChange={(e) => set('minRooms', Number(e.target.value))}
            className={INPUT_CLS}
          />
        </div>
        <div>
          <label htmlFor="filter-area" className="filter-label">
            m² min
          </label>
          <input
            id="filter-area"
            type="number"
            min={0}
            placeholder="es. 80"
            value={filters.minAreaSqm || ''}
            onChange={(e) => set('minAreaSqm', Number(e.target.value))}
            className={INPUT_CLS}
          />
        </div>
      </div>

      {/* Dotazioni */}
      <div>
        <span className="filter-label">Dotazioni</span>
        <div className="mt-1 space-y-1.5">
          {(
            [
              ['hasElevator', 'Ascensore'],
              ['hasParking', 'Posto auto / garage'],
              ['hasGarden', 'Giardino'],
            ] as const
          ).map(([key, label]) => (
            <label
              key={key}
              className="flex items-center gap-2 text-sm text-slate-300 cursor-pointer"
            >
              <input
                type="checkbox"
                checked={filters[key] === true}
                onChange={(e) => set(key, e.target.checked ? true : null)}
                className="accent-emerald-500"
              />
              {label}
              {filters[key] === false && (
                <span className="text-[11px] text-amber-400">(escluso dalla ricerca)</span>
              )}
            </label>
          ))}
        </div>
      </div>

      {/* Prezzo min / max */}
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor="filter-price-min" className="filter-label">
            Prezzo min (€)
          </label>
          <input
            id="filter-price-min"
            type="number"
            placeholder="es. 50000"
            value={filters.minPrice || ''}
            onChange={(e) => set('minPrice', Number(e.target.value))}
            className={INPUT_CLS}
          />
        </div>
        <div>
          <label htmlFor="filter-price" className="filter-label">
            Prezzo max (€)
          </label>
          <input
            id="filter-price"
            type="number"
            placeholder="es. 200000"
            value={filters.maxPrice || ''}
            onChange={(e) => set('maxPrice', Number(e.target.value))}
            className={INPUT_CLS}
          />
        </div>
      </div>
    </aside>
  )
}
