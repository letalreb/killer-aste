import clsx from 'clsx'
import type { Auction, PriceHistoryEntry, ValuationAssumptions } from '../types/api'
import {
  formatCurrency,
  formatDate,
  formatPriceDrop,
  formatVerifiedAgo,
  needsReverification,
  priceDropPct,
  toFiniteNumber,
  verificationLabel,
} from '../utils/formatters'

/** Green, prominent drop badge — shown only for a drop of at least 1%. */
export function PriceDropBadge({ auction }: { auction: Auction }) {
  const pct = priceDropPct(auction)
  if (pct == null || pct < 1) return null
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/50 text-emerald-700 text-[11px] font-bold tabular-nums">
      <svg className="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.5} aria-hidden="true">
        <path strokeLinecap="round" strokeLinejoin="round" d="M3 7l6 6 4-4 8 8M21 17v-6h-6" />
      </svg>
      {formatPriceDrop(pct)} dal primo prezzo
    </span>
  )
}

export function ReverifyBadge({ auction }: { auction: Auction }) {
  if (!needsReverification(auction)) return null
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/40 text-amber-700 text-[11px] font-semibold">
      Da riverificare
    </span>
  )
}

export function LowConfidenceBadge({ assumptions }: { assumptions?: ValuationAssumptions }) {
  if (assumptions?.confidence !== 'low') return null
  return (
    <span
      className="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/40 text-amber-700 text-[11px] font-semibold"
      title={assumptions.confidence_reasons?.join(' · ') || undefined}
    >
      ROI stimato · confidenza bassa
    </span>
  )
}

/** Freshness line with a status dot: green fresh, amber stale, grey unknown. */
export function VerificationLine({ auction, className }: { auction: Auction; className?: string }) {
  const stale = needsReverification(auction)
  const unknown =
    auction.last_verified_at === undefined && auction.verification_state === undefined
  return (
    <span className={clsx('inline-flex items-center gap-1.5 text-[11px]', stale ? 'text-amber-700' : 'text-slate-500', className)}>
      <span
        className={clsx(
          'w-1.5 h-1.5 rounded-full flex-shrink-0',
          stale ? 'bg-amber-400' : unknown ? 'bg-slate-600' : 'bg-emerald-400'
        )}
        aria-hidden="true"
      />
      {verificationLabel(auction)}
    </span>
  )
}

const CONFIDENCE_LABEL: Record<string, string> = {
  high: 'alta',
  medium: 'media',
  low: 'bassa',
}

/**
 * Confidence + assumed-area notes for a valuation. Renders nothing when the
 * backend sent neither (legacy payloads keep the previous look).
 */
export function ValuationTrustNote({
  assumptions,
  className,
}: {
  assumptions?: ValuationAssumptions
  className?: string
}) {
  const confidence = assumptions?.confidence
  const reasons = assumptions?.confidence_reasons?.filter(Boolean) ?? []
  const assumedArea = toFiniteNumber(assumptions?.assumed_area_sqm)
  const showArea = Boolean(assumptions?.area_assumed)
  const omiSource = assumptions?.market_value_source
  if (!confidence && !showArea && !omiSource) return null
  return (
    <div className={clsx('space-y-1 px-1', className)}>
      {confidence && (
        <p className={clsx('text-[11px]', confidence === 'low' ? 'text-amber-700' : 'text-slate-500')}>
          Confidenza stima ROI: {CONFIDENCE_LABEL[confidence] ?? confidence}
          {reasons.length > 0 ? ` — ${reasons.join(' · ')}` : ''}
        </p>
      )}
      {omiSource && (
        <p className="text-[11px] text-slate-500">
          Valore stimato da quotazioni {omiSource}
          {assumptions?.market_value_period ? ` (${assumptions.market_value_period})` : ''}
          {assumptions?.market_value_eur_sqm
            ? `: ~${Number(assumptions.market_value_eur_sqm).toLocaleString('it-IT')} €/m²`
            : ''}
          {assumptions?.market_value_scope === 'provincia' ? ', media provinciale' : ', mediana comunale'}
          . Indicazione di larga massima, non una perizia.
        </p>
      )}
      {showArea && (
        <p className="text-[11px] text-amber-500">
          Superficie non nota: costi stimati su ~{assumedArea != null ? `${assumedArea.toLocaleString('it-IT')} m²` : 'una superficie presunta'}.
        </p>
      )}
    </div>
  )
}

const CHANGE_TYPE_LABEL: Record<string, string> = {
  initial: 'Prima osservazione',
  first_seen: 'Prima osservazione',
  created: 'Prima osservazione',
  price_drop: 'Ribasso',
  drop: 'Ribasso',
  decrease: 'Ribasso',
  price_increase: 'Aumento prezzo',
  increase: 'Aumento prezzo',
  status_change: 'Cambio stato',
  auction_date_change: 'Cambio data asta',
  verified: 'Verifica senza variazioni',
  no_change: 'Verifica senza variazioni',
}

function changeTypeLabel(entry: PriceHistoryEntry): string {
  if (!entry.change_type) return 'Osservazione'
  return CHANGE_TYPE_LABEL[entry.change_type] ?? entry.change_type.replace(/_/g, ' ')
}

function TrustRow({
  label,
  value,
  large,
  accent,
}: {
  label: string
  value: string
  large?: boolean
  accent?: boolean
}) {
  return (
    <div className={clsx('flex justify-between border-b border-surface-border last:border-0', large ? 'py-2.5' : 'py-2')}>
      <span className={clsx('text-slate-500', large ? 'text-sm' : 'text-xs')}>{label}</span>
      <span
        className={clsx(
          'font-medium text-right max-w-[60%] tabular-nums',
          large ? 'text-sm' : 'text-xs',
          accent ? 'text-emerald-700 font-bold' : 'text-slate-900'
        )}
      >
        {value}
      </span>
    </div>
  )
}

/**
 * "Storico prezzo" section shared by drawer and detail page. Missing fields
 * (legacy payloads) render as "—" / "non disponibile", never as invented data;
 * the first price falls back to the earliest history observation when needed.
 */
export function PriceHistorySection({ auction, large }: { auction: Auction; large?: boolean }) {
  const history = [...(auction.price_history ?? [])].sort(
    (a, b) => new Date(b.observed_at).getTime() - new Date(a.observed_at).getTime()
  )
  const earliest = history.length > 0 ? history[history.length - 1] : undefined
  const firstPrice = toFiniteNumber(auction.first_base_price) ?? toFiniteNumber(earliest?.base_price)
  const currentPrice = toFiniteNumber(auction.base_price)
  const pct = priceDropPct(auction) ??
    (firstPrice != null && currentPrice != null && firstPrice > 0
      ? ((firstPrice - currentPrice) / firstPrice) * 100
      : null)
  const dropLabel =
    pct == null ? '—' : pct >= 1 ? `${formatPriceDrop(pct)} dal primo prezzo` : pct <= -1 ? `+${Math.abs(pct).toLocaleString('it-IT', { maximumFractionDigits: 1 })}% dal primo prezzo` : 'Nessun ribasso'
  const lastChange = auction.last_price_change_at
  const lastVerified = auction.last_verified_at

  return (
    <section>
      {large ? (
        <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">Storico prezzo</h2>
      ) : (
        <h3 className="section-title">Storico prezzo</h3>
      )}
      <div className={clsx('border border-surface-border overflow-hidden', large ? 'rounded-xl' : 'rounded-lg')}>
        <TrustRow large={large} label="Primo prezzo osservato" value={formatCurrency(firstPrice)} />
        <TrustRow large={large} label="Prezzo attuale" value={formatCurrency(currentPrice)} />
        <TrustRow large={large} label="Ribasso totale" value={dropLabel} accent={pct != null && pct >= 1} />
        <TrustRow
          large={large}
          label="Numero variazioni"
          value={auction.price_change_count != null ? String(auction.price_change_count) : '—'}
        />
        <TrustRow
          large={large}
          label="Ultima variazione"
          value={lastChange ? `${formatDate(lastChange)} (${formatVerifiedAgo(lastChange).replace('verificata', 'registrata')})` : '—'}
        />
        <TrustRow
          large={large}
          label="Ultima verifica"
          value={
            lastVerified
              ? `${formatDate(lastVerified)} (${formatVerifiedAgo(lastVerified)})`
              : verificationLabel(auction)
          }
        />
      </div>

      {history.length > 0 ? (
        <ol className="mt-3 space-y-0">
          {history.map((entry, i) => (
            <li key={`${entry.observed_at}-${i}`} className="relative flex gap-3 pb-3 last:pb-0">
              {i < history.length - 1 && (
                <span className="absolute left-[3px] top-3 bottom-0 w-px bg-surface-border" aria-hidden="true" />
              )}
              <span className="relative mt-1.5 w-[7px] h-[7px] rounded-full bg-slate-500 flex-shrink-0" aria-hidden="true" />
              <div className="min-w-0 flex-1 flex items-baseline justify-between gap-2">
                <div className="min-w-0">
                  <span className={clsx('text-slate-800 font-medium', large ? 'text-sm' : 'text-xs')}>
                    {changeTypeLabel(entry)}
                  </span>
                  <span className={clsx('text-slate-400 ml-2', large ? 'text-xs' : 'text-[11px]')}>
                    {formatDate(entry.observed_at)}
                  </span>
                  {(entry.status || entry.auction_date) && (
                    <div className="text-[11px] text-slate-400 truncate">
                      {entry.status ? `Stato: ${entry.status}` : ''}
                      {entry.status && entry.auction_date ? ' · ' : ''}
                      {entry.auction_date ? `Data asta: ${formatDate(entry.auction_date)}` : ''}
                    </div>
                  )}
                </div>
                <div className="text-right flex-shrink-0">
                  <div className={clsx('text-slate-900 font-semibold tabular-nums', large ? 'text-sm' : 'text-xs')}>
                    {formatCurrency(entry.base_price)}
                  </div>
                  {entry.minimum_bid != null && (
                    <div className="text-[11px] text-slate-400 tabular-nums">
                      min. {formatCurrency(entry.minimum_bid)}
                    </div>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <p className={clsx('text-slate-400 mt-2 px-1', large ? 'text-xs' : 'text-[11px]')}>
          Osservazioni storiche non disponibili per questa asta.
        </p>
      )}
    </section>
  )
}
