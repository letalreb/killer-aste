import { useNavigate } from 'react-router-dom'
import { GoogleLogin } from '@react-oauth/google'
import { authApi } from '../api/auth'
import { useAuthStore } from '../store/authStore'
import { useState } from 'react'

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? ''

const ERROR_KEY = 'ka-login-error'

function persistError(msg: string) {
  sessionStorage.setItem(ERROR_KEY, msg)
}
function clearPersistedError() {
  sessionStorage.removeItem(ERROR_KEY)
}

export function LoginPage() {
  const navigate = useNavigate()
  const setAuth = useAuthStore((s) => s.setAuth)
  const [error, setError] = useState<string | null>(() => sessionStorage.getItem(ERROR_KEY))
  const [loading, setLoading] = useState(false)

  const showError = (msg: string) => {
    persistError(msg)
    setError(msg)
  }

  const handleSuccess = async (credential: string) => {
    setLoading(true)
    clearPersistedError()
    setError(null)
    try {
      const res = await authApi.googleLogin(credential)
      setAuth(res.access_token, res.user)
      navigate('/', { replace: true })
    } catch {
      showError('Accesso non riuscito. Riprova.')
    } finally {
      setLoading(false)
    }
  }

  const handleGoogleError = () => {
    showError(
      "Login Google non riuscito. Se l'errore persiste, l'origine di questa pagina potrebbe non essere autorizzata nella Google Cloud Console."
    )
  }

  const missingClientId = !GOOGLE_CLIENT_ID

  return (
    <div className="min-h-screen flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-5xl grid lg:grid-cols-[1.15fr_1fr] overflow-hidden rounded-[2rem] border border-emerald-100 bg-white shadow-[0_32px_80px_-32px_rgba(6,78,59,.35)]">
        {/* Brand / positioning */}
        <section className="relative p-8 sm:p-12 flex flex-col justify-between gap-10 overflow-hidden bg-gradient-to-br from-emerald-50 via-teal-50 to-white">
          <div aria-hidden className="pointer-events-none absolute -right-24 -top-24 w-72 h-72 rounded-full border border-emerald-300/50" />
          <div aria-hidden className="pointer-events-none absolute -right-10 -top-10 w-44 h-44 rounded-full border border-emerald-400/50" />
          <div aria-hidden className="pointer-events-none absolute right-10 top-10 w-3 h-3 rounded-full bg-emerald-400 shadow-glow" />
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-emerald-300 to-emerald-600 flex items-center justify-center shadow-glow">
              <span className="text-emerald-950 text-base font-black tracking-tight">KA</span>
            </div>
            <div>
              <p className="font-bold text-slate-900 tracking-tight leading-none">Killer Aste</p>
              <p className="text-[11px] uppercase tracking-[0.22em] text-slate-500 mt-1">Radar ROI / rischio</p>
            </div>
          </div>
          <div>
            <p className="radar-eyebrow mb-4">Aste immobiliari, senza rumore</p>
            <h1 className="text-3xl sm:text-5xl font-black text-slate-900 tracking-tight leading-[1.05]">
              Non 70.000 aste.<br />
              <span className="text-emerald-700">Le 20 che meritano</span><br />
              una due diligence.
            </h1>
            <p className="text-slate-600 text-sm sm:text-base mt-5 max-w-md leading-relaxed">
              ROI stimato, rischio scomponibile, ribassi e freschezza dei dati:
              ogni opportunità con il suo perché, prima che tu spenda un euro.
            </p>
          </div>
          <ul className="grid grid-cols-3 gap-3 text-center">
            {[
              ['ROI', 'stimato e spiegato'],
              ['Rischio', 'score trasparente'],
              ['Dati', 'verificati e datati'],
            ].map(([k, v]) => (
              <li key={k} className="rounded-2xl border border-emerald-100 bg-white/80 px-2 py-3 shadow-sm">
                <p className="text-emerald-700 font-bold text-sm">{k}</p>
                <p className="text-[11px] text-slate-500 mt-0.5">{v}</p>
              </li>
            ))}
          </ul>
        </section>

        {/* Sign-in */}
        <section className="border-t lg:border-t-0 lg:border-l border-emerald-100 bg-white p-8 sm:p-12 flex flex-col justify-center">
          <h2 className="text-xl font-bold text-slate-900">Accedi alla piattaforma</h2>
          <p className="text-slate-600 text-sm mt-2 mb-8 leading-relaxed">
            Entra con Google per vedere ranking, preferiti e schede complete.
          </p>

          {missingClientId && (
            <div className="mb-4 px-3 py-2 rounded-lg bg-amber-50 border border-amber-300 text-amber-700 text-xs">
              ⚠ <strong>VITE_GOOGLE_CLIENT_ID</strong> non configurato. Il login Google non è disponibile.
            </div>
          )}

          {error && (
            <div className="mb-4 px-3 py-2 rounded-lg bg-red-50 border border-red-300 text-red-600 text-xs leading-relaxed flex items-start gap-2">
              <span className="flex-1">{error}</span>
              <button
                onClick={() => { clearPersistedError(); setError(null) }}
                className="flex-shrink-0 text-red-600 hover:text-red-600 leading-none mt-0.5"
                aria-label="Chiudi"
              >
                ✕
              </button>
            </div>
          )}

          {loading ? (
            <div className="flex items-center justify-center py-3">
              <div className="w-5 h-5 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
            </div>
          ) : (
            <div className="flex justify-center lg:justify-start">
              <GoogleLogin
                onSuccess={(res) => {
                  if (res.credential) handleSuccess(res.credential)
                }}
                onError={handleGoogleError}
                theme="outline"
                shape="rectangular"
                size="large"
                text="continue_with"
                locale="it"
              />
            </div>
          )}

          <p className="text-slate-400 text-xs mt-10 leading-relaxed">
            Stime informative basate su fonti ufficiali e pubbliche: non sono
            consulenza finanziaria né intermediazione. Verifica sempre avviso
            e perizia prima di offrire.
          </p>
        </section>
      </div>
    </div>
  )
}
