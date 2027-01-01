export interface Property {
  id: string
  external_id: string
  source: string
  address?: string
  city?: string
  province?: string
  postal_code?: string
  property_type: string
  area_sqm?: number
  floor?: number
  rooms?: number
  market_value_estimate?: number
  latitude?: number
  longitude?: number
  /** exact = from source; municipality/province = declared centroid fallback */
  coordinate_precision?: 'exact' | 'municipality' | 'province' | null
  encumbrances?: string
  condition_notes?: string
  created_at: string
  updated_at: string
}

export type ValuationConfidence = 'high' | 'medium' | 'low'

export interface ValuationAssumptions {
  market_value_assumed?: boolean
  market_value_source?: string
  market_value_estimated?: boolean
  market_value_period?: string | null
  market_value_eur_sqm?: number
  market_value_scope?: string
  market_value_confidence?: string
  confidence?: ValuationConfidence | null
  confidence_reasons?: string[] | null
  area_assumed?: boolean
  assumed_area_sqm?: number | string | null
  [key: string]: unknown
}

export interface Valuation {
  id: string
  auction_id: string
  market_value?: number
  purchase_price?: number
  total_acquisition_cost?: number
  net_profit_estimate?: number
  roi_percentage?: number
  payback_years?: number
  assumptions?: ValuationAssumptions
  created_at: string
}

export type VerificationState = 'verified' | 'stale' | 'missing' | 'unverified'

/** One observation in the (detail-only) price history timeline. */
export interface PriceHistoryEntry {
  observed_at: string
  base_price?: number | string | null
  minimum_bid?: number | string | null
  status?: string | null
  auction_date?: string | null
  change_type?: string | null
}

export type RiskSeverity = 'low' | 'medium' | 'high' | 'critical'

export interface RiskFlag {
  id: string
  flag_type: string
  severity: RiskSeverity
  score_contribution?: number
  description: string
  extra?: Record<string, unknown>
}

export interface Auction {
  id: string
  external_id: string
  source: string
  court?: string
  procedure_number?: string
  auction_type: string
  status: string
  base_price?: number
  minimum_bid?: number
  bid_increment?: number
  deposit_required?: number
  auction_date?: string
  auction_deadline?: string
  source_url?: string
  property?: Property
  valuations: Valuation[]
  risk_flags: RiskFlag[]
  /** Server-computed risk (newer backend); null/absent on older payloads. */
  risk_score?: number | null
  risk_grade?: string | null
  risk_breakdown?: Record<string, unknown> | null
  // ── Data-trust / price-history fields (newer backend; absent on old payloads) ──
  /** ISO timestamp of the last source verification; null = never verified. */
  last_verified_at?: string | null
  verification_state?: VerificationState | null
  /** First observed base price. */
  first_base_price?: number | string | null
  /** Drop vs first observed price, e.g. 25.0 means −25%. */
  price_drop_pct?: number | string | null
  price_change_count?: number | null
  last_price_change_at?: string | null
  /** Detail payloads only. */
  price_history?: PriceHistoryEntry[] | null
  created_at: string
  updated_at: string
}

/** GET /api/v1/auctions/stats/summary — aggregates over ALL matching auctions. */
export interface AuctionSummary {
  total: number
  by_source?: Record<string, number>
  median_roi: number | null
  best_roi: number | null
  median_base_price: number | null
  latest_update: string | null
}

export interface AuctionStats {
  [status: string]: number
}

export type UserRole = 'standard' | 'premium' | 'admin'

export interface User {
  sub: string
  email: string
  name: string
  picture?: string
  role: UserRole
  max_favorites: number
}

export interface AuthResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface FilterState {
  minRoi: number
  riskLevel: 'all' | 'low' | 'medium' | 'high' | 'critical'
  city: string
  province: string
  minPrice: number
  maxPrice: number
  sortBy: 'roi' | 'date' | 'price' | 'score'
  showPast: boolean
  daysAhead: number
  origin: 'all' | 'court' | 'public'
  propertyType: string
  minRooms: number
  minAreaSqm: number
  /** null = indifferent, true/false = required present/absent. */
  hasElevator: boolean | null
  hasParking: boolean | null
  hasGarden: boolean | null
}

// ── Billing / plans ──────────────────────────────────────────────────────────

export type PlanCode = 'free' | 'scout' | 'investor' | 'pro_team'

export interface PlanFeatures {
  /** null = unlimited */
  max_provinces: number | null
  reports_per_month: number | null
  alerts: boolean | number | string | null
  export_csv: boolean
  pipeline: boolean
  max_favorites: number | null
  nl_search_per_month: number | null
}

export interface BillingPlan {
  code: PlanCode
  name: string
  price_monthly_eur: number
  price_annual_eur: number
  tagline?: string
  features: PlanFeatures
}

export interface BillingMe {
  plan: BillingPlan
  entitlements: PlanFeatures
  subscription: {
    status: string
    current_period_end?: string | null
  } | null
}

/** Body of a 402 response: { detail: UpgradeRequiredDetail } */
export interface UpgradeRequiredDetail {
  code: 'upgrade_required'
  feature?: string
  current_plan?: string
  required_plan?: string
  message?: string
}

// ── Natural-language search ──────────────────────────────────────────────────

export interface NlSearchFilters {
  province?: string
  city?: string
  property_type?: string
  min_rooms?: number
  min_area_sqm?: number
  max_price?: number
  min_price?: number
  min_roi?: number
  max_risk_grade?: string
  has_elevator?: boolean
  has_parking?: boolean
  has_garden?: boolean
  origin?: string
  days_ahead?: number
}

export interface NlSearchChip {
  key: string
  label: string
  value: string | number | boolean
}

export interface NlSearchResponse {
  filters: NlSearchFilters
  interpretation: string
  ambiguities: string[]
  unsupported: string[]
  source: 'deterministic' | 'llm'
  chips: NlSearchChip[]
}
