import type { AuctionFilters } from '../api/auctions'
import type { FilterState } from '../types/api'

export const DEFAULT_FILTERS: FilterState = {
  minRoi: 0,
  riskLevel: 'all',
  city: '',
  province: '',
  minPrice: 0,
  maxPrice: 0,
  sortBy: 'date',
  showPast: false,
  daysAhead: 180,
  origin: 'all',
  propertyType: '',
  minRooms: 0,
  minAreaSqm: 0,
  hasElevator: null,
  hasParking: null,
  hasGarden: null,
}

/** FilterState → query params shared by the list and the summary endpoint. */
export function toApiFilters(f: FilterState): AuctionFilters {
  return {
    min_roi: f.minRoi > 0 ? f.minRoi : undefined,
    max_risk_grade: f.riskLevel !== 'all' ? f.riskLevel : undefined,
    city: f.city.trim() || undefined,
    province: f.province.trim() || undefined,
    min_price: f.minPrice > 0 ? f.minPrice : undefined,
    max_price: f.maxPrice > 0 ? f.maxPrice : undefined,
    show_past: f.showPast ? true : undefined,
    days_ahead: f.showPast ? undefined : f.daysAhead,
    origin: f.origin !== 'all' ? f.origin : undefined,
    property_type: f.propertyType || undefined,
    min_rooms: f.minRooms > 0 ? f.minRooms : undefined,
    min_area_sqm: f.minAreaSqm > 0 ? f.minAreaSqm : undefined,
    has_elevator: f.hasElevator ?? undefined,
    has_parking: f.hasParking ?? undefined,
    has_garden: f.hasGarden ?? undefined,
  }
}

// ── URL search-params sync (only non-default values are written) ─────────────

const RISK_LEVELS = ['low', 'medium', 'high', 'critical'] as const
const SORTS = ['roi', 'date', 'price', 'score'] as const
const ORIGINS = ['court', 'public'] as const

function numParam(params: URLSearchParams, key: string): number {
  const n = Number(params.get(key))
  return Number.isFinite(n) && n > 0 ? n : 0
}

function boolParam(params: URLSearchParams, key: string): boolean | null {
  const v = params.get(key)
  if (v === 'true') return true
  if (v === 'false') return false
  return null
}

export function filtersFromSearchParams(params: URLSearchParams): FilterState {
  const risk = params.get('risk')
  const sort = params.get('sort')
  const origin = params.get('origin')
  const daysAhead = numParam(params, 'days_ahead')
  return {
    ...DEFAULT_FILTERS,
    minRoi: numParam(params, 'min_roi'),
    riskLevel: (RISK_LEVELS as readonly string[]).includes(risk ?? '')
      ? (risk as FilterState['riskLevel'])
      : 'all',
    city: params.get('city') ?? '',
    province: params.get('province') ?? '',
    minPrice: numParam(params, 'min_price'),
    maxPrice: numParam(params, 'max_price'),
    sortBy: (SORTS as readonly string[]).includes(sort ?? '')
      ? (sort as FilterState['sortBy'])
      : 'date',
    showPast: params.get('show_past') === 'true',
    daysAhead: daysAhead > 0 ? daysAhead : DEFAULT_FILTERS.daysAhead,
    origin: (ORIGINS as readonly string[]).includes(origin ?? '')
      ? (origin as FilterState['origin'])
      : 'all',
    propertyType: params.get('property_type') ?? '',
    minRooms: numParam(params, 'min_rooms'),
    minAreaSqm: numParam(params, 'min_area_sqm'),
    hasElevator: boolParam(params, 'has_elevator'),
    hasParking: boolParam(params, 'has_parking'),
    hasGarden: boolParam(params, 'has_garden'),
  }
}

export function filtersToSearchParams(f: FilterState): URLSearchParams {
  const p = new URLSearchParams()
  if (f.minRoi > 0) p.set('min_roi', String(f.minRoi))
  if (f.riskLevel !== 'all') p.set('risk', f.riskLevel)
  if (f.city.trim()) p.set('city', f.city.trim())
  if (f.province.trim()) p.set('province', f.province.trim())
  if (f.minPrice > 0) p.set('min_price', String(f.minPrice))
  if (f.maxPrice > 0) p.set('max_price', String(f.maxPrice))
  if (f.sortBy !== DEFAULT_FILTERS.sortBy) p.set('sort', f.sortBy)
  if (f.showPast) p.set('show_past', 'true')
  else if (f.daysAhead !== DEFAULT_FILTERS.daysAhead) p.set('days_ahead', String(f.daysAhead))
  if (f.origin !== 'all') p.set('origin', f.origin)
  if (f.propertyType) p.set('property_type', f.propertyType)
  if (f.minRooms > 0) p.set('min_rooms', String(f.minRooms))
  if (f.minAreaSqm > 0) p.set('min_area_sqm', String(f.minAreaSqm))
  if (f.hasElevator != null) p.set('has_elevator', String(f.hasElevator))
  if (f.hasParking != null) p.set('has_parking', String(f.hasParking))
  if (f.hasGarden != null) p.set('has_garden', String(f.hasGarden))
  return p
}
