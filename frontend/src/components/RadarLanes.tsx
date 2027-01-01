import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { auctionsApi } from '../api/auctions'
import type { Auction } from '../types/api'
import {
  formatCurrency,
  formatPriceDrop,
  getOverallScore,
  getROI,
  getRiskScore,
  priceDropPct,
  propertyTypeLabel,
  resolveRiskGrade,
} from '../utils/formatters'
import { RiskBadge } from './RiskBadge'

/** Days until auction date/deadline (fractional), null when unknown. */
export function daysUntil(auction: Auction, now = Date.now()): number | null {
  const iso = auction.auction_deadline ?? auction.auction_date
  if (!iso) return null
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return null
  return (t - now) / 86_400_000
}

export function countdownLabel(auction: Auction, now = Date.now()): string {
  const d = daysUntil(auction, now)
  if (d == null) return 'Data da definire'
  if (d < 0) return 'Scaduta'
  if (d < 1) {
    const h = Math.max(1, Math.round(d * 24))
    return h === 1 ? 'Tra 1 ora' : `Tra ${h} ore`
  }
  const days = Math.ceil(d)
  return days === 1 ? 'Domani' : `Tra ${days} giorni`
}

function reasonLine(a: Auction, kind: 'closing' | 'drop' | 'profile'): string {
  const roi = getROI(a)
  const drop = priceDropPct(a)
  const risk = getRiskScore(a)
  if (kind === 'closing') {
    if (roi != null) return `ROI ${roi.toFixed(1)}% · rischio ${risk}/100 · ${countdownLabel(a).toLowerCase()}`
    return `ROI non disponibile · score ${getOverallScore(a)} · rischio ${risk}/100`
  }
  if (kind === 'drop' && drop != null && drop > 0) {
    return `Ribasso ${formatPriceDrop(drop)} dal primo prezzo osservato`
  }
  if (roi != null) return `Nel tuo profilo · ROI ${roi.toFixed(1)}% · rischio ${risk}/100`
  return `Nel tuo profilo · score ${getOverallScore(a)} · ROI non disponibile`
}

function LaneCard({ auction, kind }: { auction: Auction; kind: 'closing' | 'drop' | 'profile' }) {
  const navigate = useNavigate()
  const roi = getROI(auction)
  const drop = priceDropPct(auction)
  const d = daysUntil(auction)
  const urgent = d != null && d >= 0 && d <= 5
  const score = getOverallScore(auction)
  const r = 15
  const c = 2 * Math.PI * r
  return (
    <article
      onClick={() => navigate(`/auctions/${auction.id}`)}
      className={`snap-start shrink-0 w-[270px] sm:w-[300px] cursor-pointer rounded-3xl border bg-white p-4 shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-lg active:scale-[0.99] ${
        urgent ? 'border-red-200 ring-1 ring-red-100' : 'border-emerald-100'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <span
          className={`rounded-full px-2 py-0.5 text-[11px] font-black ${
            urgent ? 'bg-red-600 text-white' : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
          }`}
        >
          {countdownLabel(auction)}
        </span>
        <div className="relative h-10 w-10 shrink-0" role="img" aria-label={`Score ${score} su 100`}>
          <svg viewBox="0 0 36 36" className="h-10 w-10 -rotate-90">
            <circle cx="18" cy="18" r={r} fill="none" stroke="#e2e8f0" strokeWidth="4" />
            <circle
              cx="18" cy="18" r={r} fill="none"
              stroke={score >= 70 ? '#059669' : score >= 50 ? '#f59e0b' : '#64748b'}
              strokeWidth="4" strokeLinecap="round"
              strokeDasharray={c} strokeDashoffset={c * (1 - Math.max(0, Math.min(100, score)) / 100)}
            />
          </svg>
          <span className="absolute inset-0 flex items-center justify-center text-xs font-black text-slate-900">{score}</span>
        </div>
      </div>
      <h3 className="mt-2 truncate text-sm font-black text-slate-900">
        {auction.property?.city ?? '—'}
        {auction.property?.province ? <span className="font-normal text-slate-500"> ({auction.property.province})</span> : null}
      </h3>
      <p className="truncate text-xs text-slate-500">
        {propertyTypeLabel(auction.property?.property_type)}
        {auction.property?.area_sqm ? ` · ${auction.property.area_sqm} m²` : ''}
        {auction.property?.address ? ` · ${auction.property.address}` : ''}
      </p>
      <div className="mt-3 flex items-end justify-between gap-2">
        <div>
          <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Base asta</div>
          <div className="text-base font-black tabular-nums text-slate-900">{formatCurrency(auction.base_price)}</div>
        </div>
        <div className="text-right">
          <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400">ROI</div>
          <div className={`text-base font-black tabular-nums ${roi != null && roi >= 20 ? 'text-emerald-700' : 'text-slate-700'}`}>
            {roi != null ? `${roi.toFixed(1)}%` : 'n.d.'}
          </div>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <RiskBadge grade={resolveRiskGrade(auction)} score={getRiskScore(auction)} small />
        {drop != null && drop > 0 && (
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-black text-emerald-800">
            {formatPriceDrop(drop)}
          </span>
        )}
      </div>
      <p className="mt-2 line-clamp-2 text-[11px] font-semibold leading-snug text-slate-600">{reasonLine(auction, kind)}</p>
    </article>
  )
}

function Lane({
  title, subtitle, auctions, kind, empty,
}: {
  title: string
  subtitle: string
  auctions: Auction[]
  kind: 'closing' | 'drop' | 'profile'
  empty?: string
}) {
  if (auctions.length === 0 && !empty) return null
  return (
    <section aria-label={title}>
      <div className="mb-2 flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-0.5">
        <h2 className="text-base sm:text-lg font-black tracking-tight text-slate-900">{title}</h2>
        <p className="text-xs text-slate-500">{subtitle}</p>
      </div>
      {auctions.length === 0 ? (
        <p className="rounded-3xl border border-dashed border-slate-300 bg-white/70 px-4 py-5 text-sm text-slate-500">{empty}</p>
      ) : (
        <div className="flex snap-x snap-mandatory gap-3 overflow-x-auto pb-2 [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {auctions.map((a) => <LaneCard key={a.id} auction={a} kind={kind} />)}
        </div>
      )}
    </section>
  )
}

interface Props {
  /** Profile shortlist already ranked by the dashboard (empty without profile). */
  readonly profileAuctions: Auction[]
  readonly hasProfile: boolean
}

/**
 * Radar home lanes. Closing lane is server-side: days_ahead=5 + sort ROI
 * (ROI nulls last; cards declare ROI n.d. and fall back to score in the
 * reason line). Drops lane reuses the score-sorted 90-day window and keeps
 * only real observed drops. Independent from dashboard filters on purpose:
 * this is the daily habit surface, filters live below.
 */
export function RadarLanes({ profileAuctions, hasProfile }: Props) {
  const [closing, setClosing] = useState<Auction[] | null>(null)
  const [upcoming, setUpcoming] = useState<Auction[]>([])
  const [drops, setDrops] = useState<Auction[]>([])

  useEffect(() => {
    const controller = new AbortController()
    void (async () => {
      try {
        const [closingData, dropsData] = await Promise.all([
          auctionsApi.list({ days_ahead: 5, sort_by: 'roi', page: 1, page_size: 12 }, controller.signal),
          auctionsApi.list({ days_ahead: 90, sort_by: 'score', page: 1, page_size: 50 }, controller.signal),
        ])
        if (controller.signal.aborted) return
        setClosing(closingData)
        setDrops(
          dropsData
            .filter((a) => (priceDropPct(a) ?? 0) > 0)
            .sort((x, y) => (priceDropPct(y) ?? 0) - (priceDropPct(x) ?? 0))
            .slice(0, 12),
        )
        if (closingData.length === 0) {
          const next = await auctionsApi.list(
            { days_ahead: 30, sort_by: 'date', page: 1, page_size: 12 },
            controller.signal,
          )
          if (!controller.signal.aborted) setUpcoming(next)
        }
      } catch {
        if (!controller.signal.aborted) setClosing([])
      }
    })()
    return () => controller.abort()
  }, [])

  const profileLane = useMemo(() => profileAuctions.slice(0, 12), [profileAuctions])

  if (closing === null) {
    return <div className="h-44 animate-pulse rounded-3xl border border-surface-border bg-surface-card" aria-busy="true" />
  }

  return (
    <div className="space-y-5">
      {closing.length > 0 ? (
        <Lane
          title="⏰ Ultima chiamata"
          subtitle="Scadono entro 5 giorni, ordinate per ROI decrescente. Rischio sempre in evidenza."
          auctions={closing}
          kind="closing"
        />
      ) : (
        <>
          <Lane
            title="⏰ Ultima chiamata"
            subtitle="Scadono entro 5 giorni, ordinate per ROI decrescente."
            auctions={[]}
            kind="closing"
            empty="Nessuna asta in scadenza nei prossimi 5 giorni. Ecco le prossime scadenze:"
          />
          <Lane
            title="Prossime scadenze"
            subtitle="Entro 30 giorni, in ordine di data."
            auctions={upcoming}
            kind="closing"
            empty="Nessuna scadenza nei prossimi 30 giorni nei dati caricati."
          />
        </>
      )}
      <Lane
        title="📉 Ribassi freschi"
        subtitle="Prezzo base sceso rispetto alla prima osservazione, ribasso maggiore prima."
        auctions={drops}
        kind="drop"
      />
      {hasProfile && (
        <Lane
          title="🎯 Per te"
          subtitle="La shortlist del tuo profilo, già ordinata per match."
          auctions={profileLane}
          kind="profile"
        />
      )}
    </div>
  )
}
