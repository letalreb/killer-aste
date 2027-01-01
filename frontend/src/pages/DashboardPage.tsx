import { lazy, Suspense, useState, useMemo, useCallback, useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Header } from '../components/Header'
import { KPIBox } from '../components/KPIBox'
import { AuctionCard } from '../components/AuctionCard'
import { FilterPanel } from '../components/FilterPanel'
import { ActiveFilters, countActiveFilters } from '../components/ActiveFilters'
import { NaturalSearchBar } from '../components/NaturalSearchBar'
import { ProfileQuiz } from '../components/ProfileQuiz'
import { RadarLanes } from '../components/RadarLanes'
import {
  filtersFromAnswers,
  isExcludedByProfile,
  nextRelaxStep,
  loadStoredProfile,
  scoreForProfile,
  storeProfile,
  type QuizProfile,
} from '../utils/profileQuiz'
import { useAuctions } from '../hooks/useAuctions'
import { useAuctionSummary } from '../hooks/useAuctionSummary'
import { useDebouncedValue } from '../hooks/useDebouncedValue'
import { useFavoritesStore } from '../store/favoritesStore'
import { formatCurrency, formatRelative, getROI } from '../utils/formatters'
import {
  DEFAULT_FILTERS,
  filtersFromSearchParams,
  filtersToSearchParams,
} from '../utils/filters'
import type { FilterState } from '../types/api'

// Leaflet is heavy: load the map only when the user switches to map view.
const MapView = lazy(() =>
  import('../components/MapView').then((m) => ({ default: m.MapView })),
)

function median(values: number[]): number | null {
  if (values.length === 0) return null
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

const SKELETON_IDS = Array.from({ length: 6 }, (_, i) => `skeleton-${i}`)

type ViewMode = 'cards' | 'map'

export function DashboardPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  // Initial filters come from the URL so links are shareable/bookmarkable.
  const [filters, setFilters] = useState<FilterState>(() =>
    filtersFromSearchParams(searchParams),
  )
  const [showFilters, setShowFilters] = useState(false)
  const [viewMode, setViewMode] = useState<ViewMode>('cards')
  const [showOnlyFavorites, setShowOnlyFavorites] = useState(false)
  const [profile, setProfile] = useState<QuizProfile | null>(() => loadStoredProfile())
  const [showQuiz, setShowQuiz] = useState(false)
  const [relaxedLabels, setRelaxedLabels] = useState<string[]>([])

  // Debounce filter changes (city/text typing, sliders) before hitting the API.
  const debouncedFilters = useDebouncedValue(filters, 400)

  // Keep the URL in sync with the (debounced) filters, without reloading.
  const debouncedKey = JSON.stringify(debouncedFilters)
  useEffect(() => {
    const next = filtersToSearchParams(
      JSON.parse(debouncedKey) as FilterState,
    ).toString()
    if (next !== searchParams.toString()) {
      setSearchParams(next, { replace: true })
    }
    // searchParams intentionally omitted: we compare against the live value
    // and only write when the debounced filters actually changed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedKey, setSearchParams])

  const { items, loading, loadingMore, hasMore, loadMore, error, refresh } =
    useAuctions(debouncedFilters)

  const [summaryRefreshKey, setSummaryRefreshKey] = useState(0)
  const {
    summary,
    loading: summaryLoading,
    failed: summaryFailed,
  } = useAuctionSummary(debouncedFilters, summaryRefreshKey)

  const handleRefresh = useCallback(() => {
    refresh()
    setSummaryRefreshKey((k) => k + 1)
  }, [refresh])

  const favoriteItems = useFavoritesStore((s) => s.items)
  const favoriteIds = useMemo(() => new Set(favoriteItems.map((i) => i.id)), [favoriteItems])

  // Favorites filter applied client-side only (no backend trip needed).
  // With a quiz profile active, loaded auctions are re-ranked by the
  // profile-weighted score and deal-breaker exclusions are applied.
  const profileMatches = useMemo(() => {
    if (!profile) return null
    return new Map(items.map((a) => [a.id, scoreForProfile(a, profile)]))
  }, [items, profile])

  const auctions = useMemo(() => {
    let list = showOnlyFavorites ? items.filter((a) => favoriteIds.has(a.id)) : items
    if (profile && profileMatches) {
      list = list
        .filter((a) => !isExcludedByProfile(a, profile))
        .slice()
        .sort(
          (x, y) =>
            (profileMatches.get(y.id)?.score ?? 0) - (profileMatches.get(x.id)?.score ?? 0),
        )
    }
    return list
  }, [items, showOnlyFavorites, favoriteIds, profile, profileMatches])

  const handleQuizComplete = useCallback((p: QuizProfile) => {
    setProfile(p)
    storeProfile(p)
    setShowQuiz(false)
    setShowOnlyFavorites(false)
    setRelaxedLabels([])
    setFilters(filtersFromAnswers(p.answers))
  }, [])

  const handleClearProfile = useCallback(() => {
    setProfile(null)
    storeProfile(null)
    setRelaxedLabels([])
    setFilters(DEFAULT_FILTERS)
  }, [])

  // Progressive fallback: a profile shortlist must never be a dead end.
  // If the profile filters return nothing, relax one constraint at a time
  // (least important first) and tell the user what changed.
  useEffect(() => {
    if (!profile || loading || error || showOnlyFavorites) return
    if (items.length > 0) return
    if (JSON.stringify(debouncedFilters) !== JSON.stringify(filters)) return
    const step = nextRelaxStep(filters)
    if (!step) return
    setRelaxedLabels((prev) => [...prev, step.label])
    setFilters(step.filters)
  }, [profile, loading, error, showOnlyFavorites, items.length, filters, debouncedFilters])

  // Fallback KPIs computed on the loaded page only. Used exclusively when
  // the summary endpoint fails, and always labelled "sui N caricati".
  const fallbackKpis = useMemo(() => {
    if (items.length === 0) return null
    const rois = items.map((a) => getROI(a)).filter((r): r is number => r != null)
    const prices = items
      .map((a) => Number(a.base_price))
      .filter((price) => !Number.isNaN(price) && price > 0)
    return {
      medianRoi: median(rois),
      bestRoi: rois.length ? Math.max(...rois) : null,
      medianPrice: median(prices),
    }
  }, [items])

  // ── Infinite scroll sentinel ──────────────────────────────────────────────
  // Use a ref so the observer callback always sees the latest loadMore without
  // needing to recreate the observer every time loadMore changes identity.
  const loadMoreRef = useRef(loadMore)
  useEffect(() => { loadMoreRef.current = loadMore }, [loadMore])

  const observerRef = useRef<IntersectionObserver | null>(null)

  // Callback ref fires whenever the sentinel node mounts or unmounts,
  // ensuring the observer is attached even though the sentinel starts hidden.
  const sentinelRef = useCallback((node: HTMLDivElement | null) => {
    observerRef.current?.disconnect()
    if (!node) return
    observerRef.current = new IntersectionObserver(
      (entries) => { if (entries[0]?.isIntersecting) loadMoreRef.current() },
      { rootMargin: '200px' },
    )
    observerRef.current.observe(node)
  }, [])

  const setFiltersAndReset = useCallback((f: FilterState) => setFilters(f), [])

  const activeFilterCount = countActiveFilters(filters)

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      <Header />

      <main className="flex-1 max-w-[1400px] mx-auto w-full px-3 sm:px-4 lg:px-6 py-4 sm:py-6 space-y-4 sm:space-y-6">
        {/* Radar hero: positioning + freshness, numbers stay in the KPI row */}
        <section className="relative overflow-hidden rounded-[2rem] border border-emerald-100 bg-gradient-to-br from-emerald-600 via-teal-600 to-emerald-700 px-5 py-6 sm:px-8 sm:py-8 shadow-[0_24px_50px_-24px_rgba(6,95,70,.55)]">
          <div aria-hidden className="pointer-events-none absolute -right-16 -top-20 w-56 h-56 rounded-full border border-white/20" />
          <div aria-hidden className="pointer-events-none absolute -right-6 -top-10 w-32 h-32 rounded-full border border-white/30" />
          <p className="text-[11px] font-black uppercase tracking-[0.22em] text-emerald-100">Radar ROI / rischio</p>
          <h1 className="text-2xl sm:text-4xl font-black text-white tracking-tight mt-2 max-w-2xl">
            Le aste che meritano una due diligence, <span className="text-emerald-200">e perché</span>.
          </h1>
          <p className="text-sm text-emerald-50 mt-2 max-w-2xl leading-relaxed">
            Ranking per ROI stimato e rischio, con ribassi, confidenza e data di
            verifica su ogni scheda. Descrivi cosa cerchi o usa i filtri.
          </p>
          <button
            onClick={() => setShowQuiz(true)}
            className="mt-4 rounded-full bg-white text-emerald-800 text-sm font-black px-4 py-2 shadow hover:bg-emerald-50 active:scale-[0.98] transition-all"
          >
            {profile ? `Profilo: ${profile.name} — rifai le 5 domande` : 'Trova il mio profilo in 5 domande'}
          </button>
        </section>

        {/* Active quiz profile */}
        {profile && (
          <section className="flex flex-wrap items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3">
            <span className="text-sm font-black text-emerald-900">{profile.name}</span>
            <span className="text-xs text-emerald-800">{profile.tagline}</span>
            <span className="text-[11px] text-emerald-700">
              Shortlist filtrata e ordinata per il tuo profilo.
            </span>
            {relaxedLabels.length > 0 && (
              <span className="text-[11px] font-semibold text-amber-800 bg-amber-100 border border-amber-200 rounded-full px-2 py-0.5">
                Nessun match esatto: {relaxedLabels.join(' · ')}
              </span>
            )}
            <span className="ml-auto flex gap-2">
              <button
                onClick={() => setShowQuiz(true)}
                className="text-xs font-bold text-emerald-800 underline hover:text-emerald-950"
              >
                Rifai profilo
              </button>
              <button
                onClick={handleClearProfile}
                className="text-xs font-bold text-slate-500 underline hover:text-slate-900"
              >
                Rimuovi
              </button>
            </span>
          </section>
        )}

        {/* Radar lanes: closing / drops / profile shortlist */}
        <RadarLanes profileAuctions={profile ? auctions : []} hasProfile={Boolean(profile)} />

        {/* KPI row — server aggregates over ALL matching auctions.
            Fallback (summary endpoint down) is labelled as partial. */}
        {summaryLoading && !summary ? (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 sm:gap-3" aria-busy="true">
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                className="bg-surface-card border border-surface-border rounded-xl h-[92px] animate-pulse"
              />
            ))}
          </div>
        ) : summary ? (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 sm:gap-3">
            <KPIBox
              label="Aste totali"
              value={summary.total}
              sub={
                summary.by_source
                  ? Object.entries(summary.by_source)
                      .map(([src, n]) => `${src} ${n}`)
                      .join(' · ')
                  : summary.latest_update
                    ? `Aggiornato ${formatRelative(summary.latest_update)}`
                    : 'Con i filtri attuali'
              }
              accent="blue"
            />
            <KPIBox
              label="ROI mediano"
              value={summary.median_roi != null ? `${summary.median_roi.toFixed(1)}%` : '—'}
              sub="Su tutte le aste filtrate"
              accent="green"
            />
            <KPIBox
              label="Best ROI"
              value={summary.best_roi != null ? `${summary.best_roi.toFixed(1)}%` : '—'}
              sub="Su tutte le aste filtrate"
              accent="green"
            />
            <KPIBox
              label="Prezzo mediano"
              value={
                summary.median_base_price != null
                  ? formatCurrency(summary.median_base_price)
                  : '—'
              }
              sub="Base d'asta, tutte le filtrate"
              accent="amber"
            />
          </div>
        ) : summaryFailed && fallbackKpis ? (
          <div className="space-y-1.5">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 sm:gap-3">
              <KPIBox
                label="Aste caricate"
                value={items.length}
                sub={`Parziale: sui ${items.length} caricati`}
                accent="blue"
              />
              <KPIBox
                label="ROI mediano"
                value={fallbackKpis.medianRoi != null ? `${fallbackKpis.medianRoi.toFixed(1)}%` : '—'}
                sub={`Sui ${items.length} caricati`}
                accent="green"
              />
              <KPIBox
                label="Best ROI"
                value={fallbackKpis.bestRoi != null ? `${fallbackKpis.bestRoi.toFixed(1)}%` : '—'}
                sub={`Sui ${items.length} caricati`}
                accent="green"
              />
              <KPIBox
                label="Prezzo mediano"
                value={fallbackKpis.medianPrice != null ? formatCurrency(fallbackKpis.medianPrice) : '—'}
                sub={`Sui ${items.length} caricati`}
                accent="amber"
              />
            </div>
            <p className="text-[11px] text-amber-400/80">
              Statistiche complessive non disponibili: valori calcolati solo sulle{' '}
              {items.length} aste caricate, non sul totale.
            </p>
          </div>
        ) : null}

        {/* Natural-language search, above the manual filters */}
        <NaturalSearchBar filters={filters} onChange={setFiltersAndReset} />

        {/* Layout: sidebar + content */}
        <div className="flex gap-5 items-start">

          {/* Desktop filter sidebar */}
          {viewMode === 'cards' && (
            <div className="hidden lg:block sticky top-20 flex-shrink-0 radar-panel p-5 w-[17rem]">
              <FilterPanel filters={filters} onChange={setFiltersAndReset} />
            </div>
          )}

          {/* Main column */}
          <div className={`flex-1 min-w-0 space-y-3 ${viewMode === 'map' ? 'flex flex-col' : ''}`}>

            {/* Toolbar */}
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="text-sm text-slate-600">
                {loading ? (
                  <span className="animate-pulse">Caricamento…</span>
                ) : (
                  <>
                    <span className="font-medium text-slate-800">{auctions.length}</span>
                    <span className="text-slate-500">
                      {summary && !showOnlyFavorites
                        ? ` di ${summary.total} aste`
                        : ' aste'}
                    </span>
                    {hasMore && !showOnlyFavorites && (
                      <span className="text-slate-400 ml-1">— scorri per caricarne altre</span>
                    )}
                  </>
                )}
              </div>

              <div className="flex items-center gap-2">
                {favoriteIds.size > 0 && (
                  <button
                    onClick={() => setShowOnlyFavorites((v) => !v)}
                    aria-pressed={showOnlyFavorites}
                    className={`px-2.5 py-1.5 text-xs flex items-center gap-1.5 border rounded-lg transition-colors ${
                      showOnlyFavorites
                        ? 'bg-rose-500/20 border-rose-500/50 text-rose-600'
                        : 'border-surface-border text-slate-600 hover:text-slate-900 hover:border-slate-400'
                    }`}
                  >
                    <svg className="w-3.5 h-3.5" fill={showOnlyFavorites ? 'currentColor' : 'none'} viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z" />
                    </svg>
                    <span className="hidden sm:inline">Preferiti</span>
                    <span className="font-semibold">{favoriteIds.size}</span>
                  </button>
                )}

                {/* View toggle */}
                <div className="flex items-center border border-surface-border rounded-lg overflow-hidden">
                  <button
                    onClick={() => setViewMode('cards')}
                    aria-pressed={viewMode === 'cards'}
                    className={`px-2.5 py-1.5 text-xs flex items-center gap-1.5 transition-colors ${
                      viewMode === 'cards' ? 'bg-emerald-100 text-emerald-700' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 10h16M4 14h16M4 18h16" />
                    </svg>
                    <span className="hidden sm:inline">Card</span>
                  </button>
                  <button
                    onClick={() => setViewMode('map')}
                    aria-pressed={viewMode === 'map'}
                    className={`px-2.5 py-1.5 text-xs flex items-center gap-1.5 transition-colors border-l border-surface-border ${
                      viewMode === 'map' ? 'bg-emerald-100 text-emerald-700' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0021 18.382V7.618a1 1 0 00-.553-.894L15 4m0 13V4m0 0L9 7" />
                    </svg>
                    <span className="hidden sm:inline">Mappa</span>
                  </button>
                </div>

                <button
                  onClick={handleRefresh}
                  disabled={loading}
                  className="text-xs text-slate-500 hover:text-slate-900 px-2.5 py-1.5 border border-surface-border rounded-lg hover:border-slate-400 transition-colors disabled:opacity-40"
                >
                  ↻ Aggiorna
                </button>

                <button
                  onClick={() => setShowFilters(true)}
                  className="lg:hidden relative text-xs text-slate-800 px-2.5 py-1.5 border border-surface-border rounded-lg hover:border-slate-500 transition-colors flex items-center gap-1.5"
                >
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 4h18M7 12h10M10 20h4" />
                  </svg>
                  Filtri
                  {activeFilterCount > 0 && (
                    <span className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-emerald-500 text-white text-[9px] font-bold flex items-center justify-center">
                      {activeFilterCount}
                    </span>
                  )}
                </button>
              </div>
            </div>

            <ActiveFilters filters={filters} onChange={setFiltersAndReset} />

            {/* Error */}
            {error && (
              <div className="rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-red-600 text-sm flex items-center gap-2">
                <span>⚠</span>
                <span>{error}</span>
                <button onClick={handleRefresh} className="ml-auto text-xs underline opacity-70 hover:opacity-100">
                  Riprova
                </button>
              </div>
            )}

            {/* Loading skeleton */}
            {loading && viewMode === 'cards' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
                {SKELETON_IDS.map((id, i) => (
                  <div
                    key={id}
                    className="bg-surface-card border border-surface-border rounded-xl h-52 animate-pulse"
                    style={{ animationDelay: `${i * 50}ms` }}
                  />
                ))}
              </div>
            )}

            {loading && viewMode === 'map' && (
              <div className="h-[calc(100vh-280px)] rounded-xl bg-surface-card border border-surface-border animate-pulse" />
            )}

            {/* Empty state */}
            {!loading && !error && auctions.length === 0 && (
              <div className="text-center py-20 text-slate-400">
                <div className="text-5xl mb-4">🔍</div>
                <div className="text-sm text-slate-500 mb-3">
                  {profile
                    ? `Nessuna asta per il profilo ${profile.name}, nemmeno allargando i criteri. Prova a rifare le 5 domande o azzera i filtri.`
                    : 'Nessuna asta trovata con questi filtri.'}
                </div>
                {activeFilterCount > 0 && (
                  <button
                    onClick={() => setFiltersAndReset(DEFAULT_FILTERS)}
                    className="text-xs text-emerald-500 hover:text-emerald-700 underline"
                  >
                    Azzera i filtri
                  </button>
                )}
              </div>
            )}

            {/* Map view */}
            {!loading && viewMode === 'map' && auctions.length > 0 && (
              <div className="h-[calc(100vh-280px)] min-h-[480px] flex">
                <Suspense
                  fallback={
                    <div className="flex-1 rounded-xl bg-surface-card border border-surface-border animate-pulse" />
                  }
                >
                  <MapView auctions={auctions} />
                </Suspense>
              </div>
            )}

            {/* Cards + infinite scroll */}
            {viewMode === 'cards' && auctions.length > 0 && (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
                  {auctions.map((a, i) => (
                    <AuctionCard
                      key={a.id}
                      auction={a}
                      rank={i + 1}
                      profileReasons={profileMatches?.get(a.id)?.reasons}
                    />
                  ))}
                </div>

                {/* Sentinel — triggers loadMore via IntersectionObserver */}
                {!showOnlyFavorites && (
                  <div ref={sentinelRef} className="h-1" />
                )}

                {/* Spinner while fetching next page */}
                {loadingMore && (
                  <div className="flex justify-center py-6">
                    <div className="w-5 h-5 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
                  </div>
                )}

                {/* End-of-list message */}
                {!hasMore && !loadingMore && items.length > 0 && !showOnlyFavorites && (
                  <p className="text-center text-xs text-slate-400 py-4">
                    Tutte le {items.length} aste caricate
                  </p>
                )}
              </>
            )}
          </div>
        </div>
      </main>

      {showQuiz && (
        <ProfileQuiz onComplete={handleQuizComplete} onClose={() => setShowQuiz(false)} />
      )}

      {/* Mobile filter bottom sheet */}
      {showFilters && (
        <>
          <button
            type="button"
            aria-label="Chiudi filtri"
            className="fixed inset-0 bg-black/70 z-40 lg:hidden w-full cursor-default"
            onClick={() => setShowFilters(false)}
          />
          <div className="fixed bottom-0 left-0 right-0 z-50 bg-surface-card border-t border-surface-border rounded-t-2xl lg:hidden flex flex-col max-h-[85vh]">
            <div className="flex justify-center pt-2 pb-1 flex-shrink-0">
              <div className="w-10 h-1 rounded-full bg-slate-200" />
            </div>
            <div className="flex items-center justify-between px-5 py-3 border-b border-surface-border flex-shrink-0">
              <span className="text-sm font-semibold text-slate-900">
                Filtri
                {activeFilterCount > 0 && (
                  <span className="ml-2 text-xs text-emerald-600">({activeFilterCount} attivi)</span>
                )}
              </span>
              <button onClick={() => setShowFilters(false)} className="text-slate-500 hover:text-slate-900 transition-colors p-1">
                ✕
              </button>
            </div>
            <div className="overflow-y-auto flex-1 px-5 py-4">
              <FilterPanel filters={filters} onChange={setFiltersAndReset} />
            </div>
            <div className="px-5 py-4 border-t border-surface-border flex-shrink-0">
              <button
                onClick={() => setShowFilters(false)}
                className="w-full py-3 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white text-sm font-semibold transition-colors"
              >
                Vedi {summary ? summary.total : auctions.length} aste
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
