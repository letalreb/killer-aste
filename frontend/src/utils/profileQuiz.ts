import type { Auction, FilterState } from '../types/api'
import { DEFAULT_FILTERS } from './filters'
import { getROI, getRiskScore, toFiniteNumber } from './formatters'

/**
 * Profile quiz: 5 forced-choice questions → named profile, dashboard
 * filters and a weighted client-side ranking of the loaded auctions.
 *
 * Honest limits of the current data model:
 * - there is no "occupied" field on auctions, so the occupied deal-breaker
 *   maps to a low risk ceiling instead of a hard exclusion;
 * - discount vs market value is not stored directly, so D5 maps to a
 *   minimum estimated ROI (the closest available signal);
 * - sea/mountain/countryside is not classified, so the lifestyle answer
 *   boosts garden/area in ranking rather than filtering geography.
 */

export type QuizGoal = 'home' | 'second' | 'rent' | 'flip'
export type QuizTradeoff = 'small_central' | 'big_suburb' | 'lifestyle' | 'anywhere_deal'
export type QuizDealbreaker = 'occupied' | 'renovation' | 'unknown_zone' | 'long_times' | 'none'
export type QuizBudget = '50k' | '120k' | '250k' | 'over' | 'yield'
export type QuizDiscount = 'clean20' | 'hassle35' | 'deep50' | 'monthly_yield'

export interface QuizAnswers {
  goal: QuizGoal
  tradeoff: QuizTradeoff
  dealbreaker: QuizDealbreaker
  budget: QuizBudget
  discount: QuizDiscount
}

export type ProfileId = 'abitante' | 'seconda_casa' | 'affitto' | 'flipper' | 'squalo'

export interface QuizProfile {
  id: ProfileId
  name: string
  tagline: string
  answers: QuizAnswers
  createdAt: string
}

export const PROFILE_STORAGE_KEY = 'killer-aste-profile-quiz-v1'

const PROFILE_META: Record<ProfileId, { name: string; tagline: string }> = {
  abitante: {
    name: 'Abitante prudente',
    tagline: 'Casa libera e pronta, sconto pulito, rischio basso.',
  },
  seconda_casa: {
    name: 'Cacciatore di seconda casa',
    tagline: 'Mare, montagna o campagna: lifestyle prima, sconto subito dopo.',
  },
  affitto: {
    name: 'Cassaforte da affitto',
    tagline: 'Conta quanto rende ogni mese, non solo lo sconto.',
  },
  flipper: {
    name: 'Flipper da cantiere',
    tagline: 'Margine e rivendita: il lavoro non spaventa, i tempi sì.',
  },
  squalo: {
    name: 'Squalo dello sconto',
    tagline: 'Ovunque, quasi tutto: conta solo quanto crolla il prezzo.',
  },
}

export function deriveProfileId(a: QuizAnswers): ProfileId {
  if (a.dealbreaker === 'none' && a.discount === 'deep50' &&
      (a.tradeoff === 'anywhere_deal' || a.goal === 'flip')) {
    return 'squalo'
  }
  if (a.goal === 'rent' || a.discount === 'monthly_yield' || a.budget === 'yield') {
    return 'affitto'
  }
  if (a.goal === 'flip') return 'flipper'
  if (a.goal === 'second' || a.tradeoff === 'lifestyle') return 'seconda_casa'
  return 'abitante'
}

export function buildProfile(answers: QuizAnswers): QuizProfile {
  const id = deriveProfileId(answers)
  return { id, ...PROFILE_META[id], answers, createdAt: new Date().toISOString() }
}

const BUDGET_MAX: Record<QuizBudget, number> = {
  '50k': 50_000,
  '120k': 120_000,
  '250k': 250_000,
  over: 0,
  yield: 0,
}

/** Answers → existing dashboard filters (shareable via URL as usual). */
export function filtersFromAnswers(a: QuizAnswers): FilterState {
  const profile = deriveProfileId(a)
  const minRoiByDiscount: Record<QuizDiscount, number> = {
    clean20: 10,
    hassle35: 20,
    deep50: 30,
    monthly_yield: 15,
  }
  const riskByProfile: Record<ProfileId, FilterState['riskLevel']> = {
    abitante: 'low',
    seconda_casa: 'medium',
    affitto: 'medium',
    flipper: 'high',
    squalo: 'all',
  }
  return {
    ...DEFAULT_FILTERS,
    maxPrice: BUDGET_MAX[a.budget],
    minRoi: minRoiByDiscount[a.discount],
    riskLevel:
      a.dealbreaker === 'occupied' || a.discount === 'clean20'
        ? 'low'
        : riskByProfile[profile],
    daysAhead: a.dealbreaker === 'long_times' ? 30 : a.goal === 'flip' ? 60 : 90,
    minAreaSqm: a.tradeoff === 'big_suburb' ? 80 : 0,
    // lifestyle geography is not classified: no hard garden filter (data is
    // sparse and would empty the shortlist), ranking boost only.
    sortBy: profile === 'abitante' || profile === 'seconda_casa' ? 'score' : 'roi',
  }
}

function hasFlag(auction: Auction, types: string[]): boolean {
  return (auction.risk_flags ?? []).some((f) => types.includes(f.flag_type))
}

/** Hard client-side exclusions the API filters cannot express. */
export function isExcludedByProfile(auction: Auction, p: QuizProfile): boolean {
  if (p.answers.dealbreaker === 'renovation' &&
      hasFlag(auction, ['poor_condition', 'renovation_required'])) {
    return true
  }
  return false
}

export interface ProfileMatch {
  score: number
  reasons: string[]
}

/** Weighted ranking score (0-100ish) + human reasons in profile language. */
export function scoreForProfile(auction: Auction, p: QuizProfile): ProfileMatch {
  const a = p.answers
  const roi = getROI(auction) ?? 0
  const risk = getRiskScore(auction)
  const price = toFiniteNumber(auction.base_price)
  const drop = toFiniteNumber(auction.price_drop_pct) ?? 0
  const reasons: string[] = []

  const roiWeight = p.id === 'squalo' || p.id === 'flipper' ? 1.4 : p.id === 'affitto' ? 1.2 : 0.9
  const riskWeight = p.id === 'abitante' ? 0.7 : p.id === 'squalo' ? 0.15 : 0.4
  let score = Math.min(60, roi) * roiWeight - risk * riskWeight + Math.min(30, drop)

  if (roi >= 25) reasons.push(`ROI stimato ${roi.toFixed(0)}%`)
  if (drop >= 10) reasons.push(`ribasso −${drop.toFixed(0)}%`)
  if (risk < 30) reasons.push('rischio basso')

  const budgetMax = BUDGET_MAX[a.budget]
  if (budgetMax > 0 && price != null && price <= budgetMax) {
    score += 10
    reasons.push('nel tuo budget liquido')
  }
  if (a.tradeoff === 'big_suburb' && (auction.property?.area_sqm ?? 0) >= 100) {
    score += 8
    reasons.push(`${auction.property?.area_sqm} m²`)
  }
  if (a.tradeoff === 'lifestyle') {
    score += 4
  }
  if (hasFlag(auction, ['poor_condition', 'renovation_required'])) {
    if (p.id === 'flipper' || p.id === 'squalo') {
      score += 6
      reasons.push('da sistemare: margine potenziale')
    } else {
      score -= 12
    }
  }
  const deadline = auction.auction_deadline ?? auction.auction_date
  if (deadline) {
    const days = (new Date(deadline).getTime() - Date.now()) / 86_400_000
    if (days >= 0 && days <= 45) {
      score += a.dealbreaker === 'long_times' || a.goal === 'flip' ? 10 : 4
      reasons.push(`scadenza tra ${Math.max(0, Math.round(days))} giorni`)
    }
  }
  return { score, reasons: reasons.slice(0, 3) }
}

export function loadStoredProfile(): QuizProfile | null {
  try {
    const raw = localStorage.getItem(PROFILE_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as QuizProfile
    return parsed?.id && parsed?.answers ? parsed : null
  } catch {
    return null
  }
}

export function storeProfile(p: QuizProfile | null): void {
  try {
    if (p) localStorage.setItem(PROFILE_STORAGE_KEY, JSON.stringify(p))
    else localStorage.removeItem(PROFILE_STORAGE_KEY)
  } catch {
    // storage unavailable (private mode): profile lives in memory only
  }
}
