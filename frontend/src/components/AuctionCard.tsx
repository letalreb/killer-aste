import clsx from 'clsx'
import { useNavigate } from 'react-router-dom'
import type { Auction } from '../types/api'
import {
  isPublicSale,
  formatCurrency,
  formatDate,
  getROI,
  getRiskScore,
  resolveRiskGrade,
  getOverallScore,
  propertyTypeLabel,
} from '../utils/formatters'
import { RiskBadge } from './RiskBadge'
import { FavoriteButton } from './FavoriteButton'
import { LowConfidenceBadge, PriceDropBadge, ReverifyBadge, VerificationLine } from './DataTrust'

interface Props {
  readonly auction: Auction
  readonly rank: number
  /** Profile-quiz match reasons, shown when a profile is active. */
  readonly profileReasons?: string[]
}

function ROIChip({ roi }: { roi: number | null }) {
  if (roi == null) return <span className="text-slate-500 text-sm">—</span>
  const cls =
    roi >= 30
      ? 'text-emerald-700 font-bold'
      : roi >= 20
      ? 'text-emerald-600 font-semibold'
      : roi >= 10
      ? 'text-amber-700 font-semibold'
      : 'text-slate-600'
  return <span className={clsx('text-xl tabular-nums', cls)}>{roi.toFixed(1)}%</span>
}

function ScoreRing({ score }: { score: number }) {
  const stroke = score >= 70 ? '#34d399' : score >= 50 ? '#fbbf24' : '#64748b'
  const r = 16
  const c = 2 * Math.PI * r
  const filled = Math.max(0, Math.min(100, score)) / 100
  return (
    <div className="relative w-11 h-11" role="img" aria-label={`Score complessivo ${score} su 100`}>
      <svg viewBox="0 0 40 40" className="w-11 h-11 -rotate-90">
        <circle cx="20" cy="20" r={r} fill="none" stroke="#e2e8f0" strokeWidth="4" />
        <circle
          cx="20" cy="20" r={r} fill="none" stroke={stroke} strokeWidth="4"
          strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - filled)}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-sm font-black tabular-nums text-slate-900">
        {score}
      </span>
    </div>
  )
}

export function AuctionCard({ auction, rank, profileReasons }: Props) {
  const navigate = useNavigate()
  const roi = getROI(auction)
  const riskScore = getRiskScore(auction)
  const riskGrade = resolveRiskGrade(auction)
  const overallScore = getOverallScore(auction)
  const prop = auction.property

  return (
    <article
      onClick={() => navigate(`/auctions/${auction.id}`)}
      className="group relative overflow-hidden radar-panel p-4 sm:p-5 cursor-pointer transition-all hover:-translate-y-0.5 hover:border-emerald-300 border-t-4 border-t-emerald-500 hover:shadow-glow active:scale-[0.99]"
    >
      {/* Header row */}
      <div className="flex items-start justify-between gap-2 mb-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[10px] font-black text-emerald-950 bg-emerald-600 text-white rounded-full px-1.5 py-0.5 flex-shrink-0 tabular-nums">#{rank}</span>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-xs text-slate-600 font-medium">
                {propertyTypeLabel(prop?.property_type)}
              </span>
              {prop?.area_sqm && (
                <span className="text-[10px] text-slate-400">{prop.area_sqm} m²</span>
              )}
            </div>
            <div className="text-sm font-semibold text-slate-900 truncate mt-0.5">
              {prop?.city ?? '—'}
              {prop?.province ? (
                <span className="text-slate-500 font-normal ml-1">({prop.province})</span>
              ) : null}
            </div>
            {prop?.address && (
              <div className="text-xs text-slate-400 truncate">{prop.address}</div>
            )}
          </div>
        </div>

        {/* Score + favourite — stacked, no overlap */}
        <div className="flex flex-col items-center gap-1.5 flex-shrink-0">
          <FavoriteButton
            item={{
              id: auction.id,
              label: `${prop?.city ?? '—'}${prop?.province ? ` (${prop.province})` : ''}`,
              base_price: auction.base_price ? Number(auction.base_price) : undefined,
              roi: roi ?? undefined,
            }}
            size="sm"
          />
          <ScoreRing score={overallScore} />
        </div>
      </div>

      {/* Price row */}
      <div className="grid grid-cols-2 gap-2 mb-3 p-3 rounded-xl bg-slate-100 border border-surface-border/60">
        <div>
          <div className="text-[10px] text-slate-400 uppercase tracking-wide">Base asta</div>
          <div className="text-sm font-semibold text-slate-900 tabular-nums">
            {formatCurrency(auction.base_price)}
          </div>
        </div>
        <div>
          {(() => {
            const val = auction.valuations?.[0]
            const mv = val?.market_value
            const assumed = val?.assumptions?.market_value_assumed || Boolean(val?.assumptions?.market_value_source)
            return (
              <>
                <div className="text-[10px] text-slate-400 uppercase tracking-wide">
                  Valore mercato{assumed ? ' ~' : ''}
                </div>
                <div className="text-sm font-medium text-slate-800 tabular-nums">
                  {mv != null ? formatCurrency(Number(mv)) : '—'}
                </div>
              </>
            )
          })()}
        </div>
      </div>

      {/* Profile-quiz match: why this auction is in your shortlist */}
      {profileReasons && profileReasons.length > 0 && (
        <p className="mb-3 rounded-lg bg-emerald-50 border border-emerald-200 px-2.5 py-1.5 text-[11px] font-semibold text-emerald-800">
          Per te: {profileReasons.join(' · ')}
        </p>
      )}

      {/* Data-trust badges: price drop, stale verification, low ROI confidence */}
      <div className="flex flex-wrap items-center gap-1.5 mb-3 empty:hidden">
        <PriceDropBadge auction={auction} />
        <ReverifyBadge auction={auction} />
        <LowConfidenceBadge assumptions={auction.valuations?.[0]?.assumptions} />
      </div>

      {/* Metrics row */}
      <div className="flex items-center justify-between">
        <div>
          <div className="text-[10px] text-slate-400 uppercase tracking-wide mb-0.5">ROI stimato</div>
          <ROIChip roi={roi} />
        </div>
        <div className="text-right">
          <div className="text-[10px] text-slate-400 uppercase tracking-wide mb-1">Rischio</div>
          <RiskBadge grade={riskGrade} score={riskScore} small />
        </div>
        <div className="text-right">
          <div className="text-[10px] text-slate-400 uppercase tracking-wide mb-0.5">Data</div>
          <div className="text-xs text-slate-600">{formatDate(auction.auction_date)}</div>
        </div>
      </div>

      {/* Verification freshness */}
      <div className="mt-2.5">
        <VerificationLine auction={auction} />
      </div>

      {/* Footer: court + partecipa */}
      <div className="mt-2 pt-2 border-t border-surface-border flex items-center justify-between gap-2">
        <div className="text-[10px] text-slate-400 truncate min-w-0 flex items-center gap-1.5">
          {isPublicSale(auction) && (
            <span className="flex-shrink-0 px-1.5 py-0.5 rounded bg-sky-50 border border-sky-300 text-sky-700">
              Ente pubblico
            </span>
          )}
          <span className="truncate">{auction.court ?? ''}</span>
        </div>
        <a
          href={
            isPublicSale(auction) && auction.source_url
              ? auction.source_url
              : `https://www.google.com/search?q=${encodeURIComponent(
                  ['asta', prop?.city, prop?.address].filter(Boolean).join(' ')
                )}`
          }
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="flex-shrink-0 flex items-center gap-1 text-[10px] text-slate-500 hover:text-emerald-700 transition-colors"
        >
          <svg className="w-3 h-3" viewBox="0 0 24 24" fill="currentColor">
            <path d="M21.35 11.1H12.18V13.83H18.69C18.36 17.64 15.19 19.27 12.19 19.27C8.36 19.27 5 16.25 5 12C5 7.9 8.2 4.73 12.2 4.73C15.29 4.73 17.1 6.7 17.1 6.7L19 4.72C19 4.72 16.56 2 12.1 2C6.42 2 2.03 6.8 2.03 12C2.03 17.05 6.16 22 12.25 22C17.6 22 21.5 18.33 21.5 12.91C21.5 11.76 21.35 11.1 21.35 11.1Z"/>
          </svg>
          Partecipa
        </a>
      </div>
    </article>
  )
}
