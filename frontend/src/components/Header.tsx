import { Link } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'
import { useUpgradeStore } from '../store/upgradeStore'

function TierBadge({ role }: { readonly role: string }) {
  if (role === 'admin') {
    return (
      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-700 border border-purple-500/30 uppercase tracking-wider">
        Admin
      </span>
    )
  }
  if (role === 'premium') {
    return (
      <span className="hidden sm:inline text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-700 border border-amber-500/30 uppercase tracking-wider">
        Premium
      </span>
    )
  }
  return (
    <span className="hidden sm:inline text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-200 text-slate-500 border border-slate-300 uppercase tracking-wider">
      Standard
    </span>
  )
}

export function Header() {
  const { user, logout } = useAuthStore()

  return (
    <header className="bg-white/90 backdrop-blur-xl border-b border-emerald-100 shadow-[0_1px_12px_rgba(6,78,59,.06)] px-4 sm:px-6 py-3 flex items-center justify-between sticky top-0 z-40">
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-emerald-300 to-emerald-600 flex items-center justify-center shadow-glow">
          <span className="text-emerald-950 text-xs font-black">KA</span>
        </div>
        <span className="font-semibold text-slate-900 text-sm tracking-tight">
          Killer Aste
        </span>
        <span className="hidden sm:inline text-slate-500 text-xs ml-1">
          Radar ROI / rischio
        </span>
      </div>

      <div className="flex items-center gap-3">
        {user?.role && <TierBadge role={user.role} />}
        <button
          onClick={() => useUpgradeStore.getState().openUpgrade()}
          className="text-xs px-3 py-1.5 rounded-full bg-emerald-600 text-white hover:bg-emerald-700 transition-colors font-bold"
        >
          Piani
        </button>
        {user?.role === 'admin' && (
          <Link
            to="/admin"
            className="text-xs px-2 py-1 rounded border border-purple-500/40 text-purple-700 hover:bg-purple-500/10 transition-colors"
          >
            Admin
          </Link>
        )}
        {user?.picture ? (
          <img
            src={user.picture}
            alt={user.name}
            className="w-7 h-7 rounded-full object-cover"
          />
        ) : (
          <div className="w-7 h-7 rounded-full bg-slate-200 flex items-center justify-center">
            <span className="text-slate-800 text-xs font-semibold">
              {user?.name?.[0]?.toUpperCase() ?? '?'}
            </span>
          </div>
        )}
        <span className="hidden sm:inline text-slate-800 text-sm">{user?.name}</span>
        <button
          onClick={logout}
          className="text-slate-500 hover:text-slate-900 text-xs px-2 py-1 rounded border border-surface-border hover:border-slate-400 transition-colors"
        >
          Esci
        </button>
      </div>
    </header>
  )
}
