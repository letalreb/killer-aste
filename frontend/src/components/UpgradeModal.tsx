import { useEffect, useState } from 'react'
import { billingApi } from '../api/billing'
import { useUpgradeStore } from '../store/upgradeStore'
import type { BillingMe, BillingPlan, PlanFeatures } from '../types/api'

/** Shown only if /billing/plans is unreachable — labelled as indicative. */
const FALLBACK_PLANS: BillingPlan[] = [
  {
    code: 'free', name: 'Free', price_monthly_eur: 0, price_annual_eur: 0,
    tagline: 'Per iniziare a esplorare',
    features: { max_provinces: 1, reports_per_month: 3, alerts: '1 base', export_csv: false, pipeline: false, max_favorites: 3, nl_search_per_month: 10 },
  },
  {
    code: 'scout', name: 'Scout', price_monthly_eur: 19, price_annual_eur: 190,
    tagline: 'Per chi segue poche zone',
    features: { max_provinces: 3, reports_per_month: 20, alerts: 'Giornalieri', export_csv: false, pipeline: false, max_favorites: 50, nl_search_per_month: 100 },
  },
  {
    code: 'investor', name: 'Investor', price_monthly_eur: 49, price_annual_eur: 490,
    tagline: 'Per investitori attivi',
    features: { max_provinces: 10, reports_per_month: null, alerts: 'Real-time', export_csv: true, pipeline: true, max_favorites: null, nl_search_per_month: null },
  },
  {
    code: 'pro_team', name: 'Pro Team', price_monthly_eur: 119, price_annual_eur: 1190,
    tagline: 'Per team e professionisti',
    features: { max_provinces: null, reports_per_month: null, alerts: 'Multi-cliente', export_csv: true, pipeline: true, max_favorites: null, nl_search_per_month: null },
  },
]

const FEATURE_LABELS: Record<string, string> = {
  max_favorites: 'Preferiti',
  max_provinces: 'Province monitorate',
  reports_per_month: 'Report / mese',
  nl_search_per_month: 'Ricerche in linguaggio naturale / mese',
  alerts: 'Alert nuove aste',
  export_csv: 'Export CSV',
  pipeline: 'Pipeline di valutazione',
}

const FEATURE_ORDER = [
  'max_favorites',
  'max_provinces',
  'nl_search_per_month',
  'reports_per_month',
  'alerts',
  'export_csv',
  'pipeline',
] as const

function featureValue(features: PlanFeatures, key: (typeof FEATURE_ORDER)[number]): string {
  const v = features?.[key]
  if (v === null || v === undefined) return 'Illimitati'
  if (typeof v === 'boolean') return v ? 'Inclusi' : '—'
  return String(v)
}

export function UpgradeModal() {
  const open = useUpgradeStore((s) => s.open)
  const context = useUpgradeStore((s) => s.context)
  const closeUpgrade = useUpgradeStore((s) => s.closeUpgrade)

  const [plans, setPlans] = useState<BillingPlan[] | null>(null)
  const [me, setMe] = useState<BillingMe | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [annual, setAnnual] = useState(false)

  useEffect(() => {
    if (!open) return
    let cancelled = false
    setPlans(null)
    setMe(null)
    setLoadFailed(false)
    Promise.allSettled([billingApi.plans(), billingApi.me()]).then(([plansRes, meRes]) => {
      if (cancelled) return
      if (plansRes.status === 'fulfilled' && plansRes.value.length > 0) {
        setPlans(plansRes.value)
      } else {
        setPlans(FALLBACK_PLANS)
        setLoadFailed(true)
      }
      if (meRes.status === 'fulfilled') setMe(meRes.value)
    })
    return () => { cancelled = true }
  }, [open])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeUpgrade()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, closeUpgrade])

  if (!open) return null

  const currentCode = me?.plan?.code ?? context?.currentPlan
  const requiredCode = context?.requiredPlan

  return (
    <div
      className="fixed inset-0 z-[300] flex items-end sm:items-center justify-center p-0 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Piani e upgrade"
    >
      <button
        type="button"
        aria-label="Chiudi"
        className="absolute inset-0 bg-black/70 cursor-default"
        onClick={closeUpgrade}
      />
      <div className="relative w-full max-w-4xl max-h-[92vh] overflow-y-auto bg-surface-card border border-surface-border rounded-t-2xl sm:rounded-2xl p-5 sm:p-6">
        <div className="flex items-start justify-between gap-4 mb-1">
          <h2 className="text-lg font-bold text-white">Piani Killer Aste</h2>
          <button
            onClick={closeUpgrade}
            aria-label="Chiudi"
            className="text-slate-500 hover:text-slate-200 transition-colors p-1 leading-none"
          >
            ✕
          </button>
        </div>

        {context?.message ? (
          <p className="text-sm text-amber-300 mb-3">{context.message}</p>
        ) : (
          <p className="text-sm text-slate-400 mb-3">
            Sblocca più preferiti, province, report e ricerche in linguaggio naturale.
          </p>
        )}

        <div className="flex items-center gap-2 mb-4" role="group" aria-label="Periodo di fatturazione">
          {([false, true] as const).map((isAnnual) => (
            <button
              key={String(isAnnual)}
              onClick={() => setAnnual(isAnnual)}
              aria-pressed={annual === isAnnual}
              className={`px-3 py-1.5 text-xs rounded-lg border transition-colors ${
                annual === isAnnual
                  ? 'bg-emerald-700/30 border-emerald-600 text-emerald-300'
                  : 'border-surface-border text-slate-400 hover:text-slate-200'
              }`}
            >
              {isAnnual ? 'Annuale' : 'Mensile'}
            </button>
          ))}
          {me?.subscription?.current_period_end && (
            <span className="text-xs text-slate-500 ml-2">
              Periodo corrente fino al{' '}
              {new Date(me.subscription.current_period_end).toLocaleDateString('it-IT')}
            </span>
          )}
        </div>

        {plans === null ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-64 rounded-xl bg-slate-900 border border-surface-border animate-pulse" />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-stretch">
            {plans.map((plan) => {
              const isCurrent = plan.code === currentCode
              const isRequired = plan.code === requiredCode
              const isHero = plan.code === 'investor'
              const price = annual ? plan.price_annual_eur : plan.price_monthly_eur
              return (
                <div
                  key={plan.code}
                  className={`relative flex flex-col rounded-xl border p-4 ${
                    isHero
                      ? 'border-emerald-500/70 bg-emerald-900/10 shadow-lg shadow-emerald-900/20'
                      : 'border-surface-border bg-slate-900/60'
                  } ${isCurrent ? 'ring-1 ring-sky-500/60' : ''}`}
                >
                  {isHero && (
                    <span className="absolute -top-2.5 left-3 text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500 text-white uppercase tracking-wider">
                      Più scelto
                    </span>
                  )}
                  {isRequired && !isCurrent && (
                    <span className="absolute -top-2.5 right-3 text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500 text-white uppercase tracking-wider">
                      Serve questo
                    </span>
                  )}
                  <div className="text-sm font-semibold text-slate-100">{plan.name}</div>
                  {plan.tagline && (
                    <div className="text-xs text-slate-500 mt-0.5 min-h-[2rem]">{plan.tagline}</div>
                  )}
                  <div className="mt-2 mb-3">
                    <span className="text-2xl font-bold text-white tabular-nums">
                      €{price}
                    </span>
                    <span className="text-xs text-slate-500">
                      {annual ? ' / anno' : ' / mese'}
                    </span>
                    {annual && price > 0 && (
                      <div className="text-[11px] text-slate-500">
                        ≈ €{Math.round(price / 12)}/mese
                      </div>
                    )}
                  </div>
                  <ul className="space-y-1.5 text-xs flex-1">
                    {FEATURE_ORDER.map((key) => {
                      const value = featureValue(plan.features, key)
                      const highlighted = context?.feature === key
                      return (
                        <li
                          key={key}
                          className={`flex justify-between gap-2 ${
                            highlighted ? 'text-amber-300 font-semibold' : 'text-slate-400'
                          }`}
                        >
                          <span>{FEATURE_LABELS[key]}</span>
                          <span className="tabular-nums text-slate-200">{value}</span>
                        </li>
                      )
                    })}
                  </ul>
                  <button
                    type="button"
                    disabled
                    title="Pagamenti in arrivo"
                    className={`mt-4 w-full py-2.5 rounded-xl text-sm font-semibold cursor-not-allowed ${
                      isCurrent
                        ? 'bg-sky-900/40 text-sky-300 border border-sky-700/50'
                        : isHero
                          ? 'bg-emerald-700/60 text-emerald-100'
                          : 'bg-slate-800 text-slate-300 border border-surface-border'
                    }`}
                  >
                    {isCurrent ? 'Piano attuale' : `Passa a ${plan.name}`}
                  </button>
                </div>
              )
            })}
          </div>
        )}

        <p className="text-xs text-slate-500 mt-4 text-center">
          Pagamenti in arrivo: l’upgrade non è ancora acquistabile.
          {loadFailed && ' Prezzi indicativi: impossibile caricare i piani dal server.'}
        </p>
      </div>
    </div>
  )
}
