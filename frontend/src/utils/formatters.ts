import { format, formatDistanceToNow } from 'date-fns'
import { it } from 'date-fns/locale'
import type { Auction } from '../types/api'

export function formatCurrency(value?: number | string | null): string {
  if (value == null) return '—'
  const n = Number(value)
  if (isNaN(n)) return '—'
  return new Intl.NumberFormat('it-IT', {
    style: 'currency',
    currency: 'EUR',
    maximumFractionDigits: 0,
  }).format(n)
}

export function formatPct(value?: number | string | null): string {
  if (value == null) return '—'
  const n = Number(value)
  if (isNaN(n)) return '—'
  return `${n.toFixed(1)}%`
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—'
  try {
    return format(new Date(iso), 'dd MMM yyyy', { locale: it })
  } catch {
    return '—'
  }
}

export function formatRelative(iso?: string | null): string {
  if (!iso) return '—'
  try {
    return formatDistanceToNow(new Date(iso), { addSuffix: true, locale: it })
  } catch {
    return '—'
  }
}

export function getROI(auction: Auction): number | null {
  const v = auction.valuations?.[0]?.roi_percentage
  if (v == null) return null
  const n = Number(v)
  return isNaN(n) ? null : n
}

export function getRiskScore(auction: Auction): number {
  // Prefer the server-computed score; fall back to summing flag contributions.
  if (auction.risk_score != null && Number.isFinite(Number(auction.risk_score))) {
    return Math.min(100, Math.max(0, Number(auction.risk_score)))
  }
  if (!auction.risk_flags?.length) return 0
  return Math.min(
    100,
    auction.risk_flags.reduce((acc, f) => acc + Number(f.score_contribution ?? 0), 0)
  )
}

export type RiskGrade = 'low' | 'medium' | 'high' | 'critical'

export function getRiskGrade(score: number): RiskGrade {
  if (score < 30) return 'low'
  if (score < 60) return 'medium'
  if (score < 80) return 'high'
  return 'critical'
}

const RISK_GRADES: readonly string[] = ['low', 'medium', 'high', 'critical']

/** Server risk_grade when present and valid, otherwise derived from the score. */
export function resolveRiskGrade(auction: Auction): RiskGrade {
  if (auction.risk_grade && RISK_GRADES.includes(auction.risk_grade)) {
    return auction.risk_grade as RiskGrade
  }
  return getRiskGrade(getRiskScore(auction))
}

export function getOverallScore(auction: Auction): number {
  const roi = getROI(auction) ?? 0
  const risk = getRiskScore(auction)
  const roiScore = Math.min(70, (roi / 35) * 70)
  const safetyScore = Math.max(0, 30 * (1 - risk / 100))
  return Math.round(roiScore + safetyScore)
}

export function propertyTypeLabel(type?: string): string {
  const map: Record<string, string> = {
    apartment: 'Appartamento',
    villa: 'Villa',
    commercial: 'Commerciale',
    land: 'Terreno',
    industrial: 'Industriale',
    garage: 'Garage',
    other: 'Altro',
  }
  return map[type ?? ''] ?? type ?? '—'
}

export function auctionTypeLabel(type?: string): string {
  const map: Record<string, string> = {
    judicial: 'Vendita Giudiziaria',
    voluntary: 'Vendita Volontaria',
    online: 'Asta Online',
    other: 'Altro',
  }
  return map[type ?? ''] ?? type ?? '—'
}

/** Sales published by public bodies (Gazzetta Ufficiale, ente pages) rather
 * than courts (PVP, and specialist portals such as Fallco mirroring them). */
export function isPublicSale(auction: { source?: string }): boolean {
  return Boolean(auction.source) && auction.source !== 'pvp' && auction.source !== 'fallco' && auction.source !== 'boe'
}

// ── Data trust: verification freshness & price drop ─────────────────────────

/** Finite number from an API value that may arrive as a string, else null. */
export function toFiniteNumber(value?: number | string | null): number | null {
  if (value == null || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

/**
 * Italian relative freshness label, e.g. "verificata 3 ore fa",
 * "verificata ieri", "mai verificata" (null/invalid timestamp).
 */
export function formatVerifiedAgo(iso?: string | null, now: Date = new Date()): string {
  if (!iso) return 'mai verificata'
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) return 'mai verificata'
  const diffMs = Math.max(0, now.getTime() - then)
  const minutes = Math.floor(diffMs / 60_000)
  if (minutes < 1) return 'verificata ora'
  if (minutes < 60) return minutes === 1 ? 'verificata 1 minuto fa' : `verificata ${minutes} minuti fa`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return hours === 1 ? 'verificata 1 ora fa' : `verificata ${hours} ore fa`
  const days = Math.floor(hours / 24)
  if (days === 1) return 'verificata ieri'
  if (days < 30) return `verificata ${days} giorni fa`
  const months = Math.floor(days / 30)
  if (months < 12) return months === 1 ? 'verificata 1 mese fa' : `verificata ${months} mesi fa`
  const years = Math.floor(months / 12)
  return years === 1 ? 'verificata 1 anno fa' : `verificata ${years} anni fa`
}

/**
 * Freshness label for an auction, distinguishing legacy payloads (fields
 * absent entirely → unknown, not "never") from an explicit null timestamp
 * (backend knows it was never verified).
 */
export function verificationLabel(auction: Auction): string {
  if (auction.last_verified_at === undefined && auction.verification_state === undefined) {
    return 'Verifica non disponibile'
  }
  if (!auction.last_verified_at && auction.verification_state === 'verified') {
    return 'Verificata (data non disponibile)'
  }
  const label = formatVerifiedAgo(auction.last_verified_at)
  return label.charAt(0).toUpperCase() + label.slice(1)
}

const STALE_STATES: readonly string[] = ['stale', 'missing', 'unverified']
export const VERIFICATION_STALE_AFTER_MS = 7 * 24 * 60 * 60 * 1000

/** True when the listing should be flagged "Da riverificare". Legacy payloads
 * without any verification fields are unknown, so they are not flagged. */
export function needsReverification(auction: Auction, now: Date = new Date()): boolean {
  if (auction.verification_state && STALE_STATES.includes(auction.verification_state)) return true
  if (auction.last_verified_at === null) return true
  if (auction.last_verified_at) {
    const then = new Date(auction.last_verified_at).getTime()
    if (Number.isNaN(then)) return true
    return now.getTime() - then > VERIFICATION_STALE_AFTER_MS
  }
  return false
}

/** Price drop vs first observed price (%), from the API field when present,
 * otherwise derived from first/current price. Null when unknown. */
export function priceDropPct(auction: Auction): number | null {
  const fromApi = toFiniteNumber(auction.price_drop_pct)
  if (fromApi != null) return fromApi
  const first = toFiniteNumber(auction.first_base_price)
  const current = toFiniteNumber(auction.base_price)
  if (first != null && current != null && first > 0) {
    return ((first - current) / first) * 100
  }
  return null
}

/** "−25%" / "−12,5%" with Italian decimal comma. */
export function formatPriceDrop(pct: number): string {
  const formatted = pct.toLocaleString('it-IT', { maximumFractionDigits: 1 })
  return `−${formatted}%`
}
