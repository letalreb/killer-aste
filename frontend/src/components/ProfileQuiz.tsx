import { useState } from 'react'
import {
  buildProfile,
  type QuizAnswers,
  type QuizProfile,
} from '../utils/profileQuiz'

interface Option {
  value: string
  label: string
  hint: string
}

interface Question {
  key: keyof QuizAnswers
  title: string
  options: Option[]
}

const QUESTIONS: Question[] = [
  {
    key: 'goal',
    title: 'Tra 12 mesi, quale foto vuoi vedere?',
    options: [
      { value: 'home', label: 'Le chiavi di casa mia', hint: 'Prima casa, pronta e pulita' },
      { value: 'second', label: 'Io in terrazza, weekend lungo', hint: 'Seconda casa, uso personale' },
      { value: 'rent', label: "L'inquilino che mi paga il mutuo", hint: 'Rendimento da affitto' },
      { value: 'flip', label: 'Il cartello VENDUTO con margine', hint: 'Rivendita rapida' },
    ],
  },
  {
    key: 'tradeoff',
    title: 'Stesso budget, puoi prenderne una sola:',
    options: [
      { value: 'small_central', label: 'Piccola, centrale, pronta', hint: 'Posizione e stato vincono' },
      { value: 'big_suburb', label: 'Grande, periferia, da sistemare', hint: 'Spazio e prezzo vincono' },
      { value: 'lifestyle', label: 'In paese di mare o montagna, vista inclusa', hint: 'Lifestyle vince' },
      { value: 'anywhere_deal', label: "Ovunque, purché sia l'affare del mese", hint: 'Lo sconto vince su tutto' },
    ],
  },
  {
    key: 'dealbreaker',
    title: 'Quale difetto ti fa dire no anche a −50%?',
    options: [
      { value: 'occupied', label: 'Occupato da liberare', hint: 'Niente sfratti da gestire' },
      { value: 'renovation', label: 'Ristrutturazione pesante', hint: 'Niente cantieri veri' },
      { value: 'unknown_zone', label: 'Zona che non conosco', hint: 'Solo territorio familiare' },
      { value: 'long_times', label: 'Tempi lunghi e incerti', hint: 'Solo scadenze vicine' },
      { value: 'none', label: 'Nessuno, se i numeri tornano', hint: 'Accetto quasi tutto' },
    ],
  },
  {
    key: 'budget',
    title: "Se domani esce l'affare giusto, quanto metti sul tavolo senza aspettare un mutuo lungo?",
    options: [
      { value: '50k', label: 'Fino a 50.000 €', hint: 'Liquidità pronta' },
      { value: '120k', label: '50–120.000 €', hint: 'Liquidità pronta' },
      { value: '250k', label: '120–250.000 €', hint: 'Liquidità pronta' },
      { value: 'over', label: 'Oltre 250.000 €', hint: 'Budget ampio' },
      { value: 'yield', label: 'Dipende dal rendimento', hint: 'Decidono i numeri' },
    ],
  },
  {
    key: 'discount',
    title: 'Che sconto sul valore di mercato ti fa muovere subito?',
    options: [
      { value: 'clean20', label: '−20%, ma tutto pulito e pronto', hint: 'Prudente' },
      { value: 'hassle35', label: '−35%, con qualche rogna gestibile', hint: 'Calcolatore' },
      { value: 'deep50', label: '−50% o più: accetto quasi tutto', hint: 'Cacciatore di distress' },
      { value: 'monthly_yield', label: 'Non guardo lo sconto, guardo quanto rende al mese', hint: 'Reddituale' },
    ],
  },
]

interface Props {
  onComplete: (profile: QuizProfile) => void
  onClose: () => void
}

const LEVEL_NAMES = ['Novizio', 'Esploratore', 'Cacciatore', 'Stratega', 'Radar umano']
const XP_PER_QUESTION = 20
const CONFETTI_COLORS = ['#059669', '#14b8a6', '#f59e0b', '#38bdf8', '#a3e635']

export function ProfileQuiz({ onComplete, onClose }: Props) {
  const [step, setStep] = useState(0)
  const [answers, setAnswers] = useState<Partial<QuizAnswers>>({})
  const [revealed, setRevealed] = useState<QuizProfile | null>(null)
  const question = QUESTIONS[step]
  const answered = Object.keys(answers).length
  const xp = (revealed ? QUESTIONS.length : answered) * XP_PER_QUESTION
  const level = Math.min(LEVEL_NAMES.length, Math.floor(xp / XP_PER_QUESTION) + (revealed ? 0 : 1))

  function choose(value: string) {
    const next = { ...answers, [question.key]: value } as QuizAnswers
    setAnswers(next)
    if (step + 1 < QUESTIONS.length) {
      setStep(step + 1)
    } else {
      setRevealed(buildProfile(next))
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <button
        type="button"
        aria-label="Chiudi questionario"
        className="absolute inset-0 bg-slate-900/50 w-full cursor-default"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Questionario profilo"
        className="relative w-full sm:max-w-lg bg-white rounded-t-3xl sm:rounded-3xl shadow-2xl p-5 sm:p-7 max-h-[92vh] overflow-y-auto"
      >
        <div className="flex items-center justify-between gap-3">
          <p className="text-[11px] font-black uppercase tracking-[0.2em] text-emerald-700">
            {revealed
              ? 'Profilo sbloccato'
              : `Livello ${level} · ${LEVEL_NAMES[level - 1]} — domanda ${step + 1} di ${QUESTIONS.length}`}
          </p>
          <span
            className="text-[11px] font-black text-emerald-800 bg-emerald-100 border border-emerald-200 rounded-full px-2.5 py-1"
            aria-label={`${xp} punti esperienza su ${QUESTIONS.length * XP_PER_QUESTION}`}
          >
            {xp} XP
          </span>
          <button
            onClick={onClose}
            aria-label="Chiudi"
            className="text-slate-400 hover:text-slate-900 p-1 transition-colors"
          >
            ✕
          </button>
        </div>

        <div
          className="h-2.5 mt-3 rounded-full bg-slate-200 overflow-hidden"
          role="progressbar"
          aria-valuenow={xp}
          aria-valuemin={0}
          aria-valuemax={QUESTIONS.length * XP_PER_QUESTION}
          aria-label="Progresso questionario"
        >
          <div
            className="h-full rounded-full bg-gradient-to-r from-emerald-600 to-teal-500 transition-all duration-500"
            style={{ width: `${(xp / (QUESTIONS.length * XP_PER_QUESTION)) * 100}%` }}
          />
        </div>

        {revealed ? (
          <div className="relative mt-6 text-center">
            <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 flex justify-center gap-3">
              {CONFETTI_COLORS.concat(CONFETTI_COLORS).map((c, i) => (
                <span
                  key={i}
                  className="quiz-confetti-dot inline-block w-2 h-2 rounded-[2px]"
                  style={{ background: c, animationDelay: `${i * 70}ms` }}
                />
              ))}
            </div>
            <div className="quiz-badge rounded-3xl border border-emerald-200 bg-gradient-to-br from-emerald-50 via-white to-teal-50 px-5 py-7 shadow-card">
              <div aria-hidden className="mx-auto w-16 h-16 rounded-full bg-gradient-to-br from-emerald-600 to-teal-500 text-white flex items-center justify-center text-2xl font-black shadow-lg">
                {revealed.name.charAt(0)}
              </div>
              <p className="text-[11px] font-black uppercase tracking-[0.22em] text-emerald-700 mt-4">
                Badge sbloccato · {xp} XP
              </p>
              <h2 className="text-2xl font-black text-slate-900 tracking-tight mt-1">
                {revealed.name}
              </h2>
              <p className="text-sm text-slate-600 mt-2">{revealed.tagline}</p>
            </div>
            <button
              onClick={() => onComplete(revealed)}
              className="mt-5 w-full rounded-full bg-emerald-700 hover:bg-emerald-800 active:scale-[0.99] transition-all text-white text-sm font-black px-4 py-3 shadow"
            >
              Vedi la mia shortlist
            </button>
            <button
              onClick={() => { setRevealed(null); setStep(0); setAnswers({}) }}
              className="mt-3 text-xs font-semibold text-slate-500 hover:text-slate-900 transition-colors"
            >
              Rifai le domande
            </button>
          </div>
        ) : (
          <div key={question.key} className="quiz-step">
            <h2 className="text-xl sm:text-2xl font-black text-slate-900 tracking-tight mt-5">
              {question.title}
            </h2>
            <p className="text-xs text-slate-500 mt-1">+{XP_PER_QUESTION} XP per risposta. Nessuna risposta sbagliata.</p>

            <div className="grid gap-2.5 mt-5">
              {question.options.map((o) => (
                <button
                  key={o.value}
                  onClick={() => choose(o.value)}
                  className="text-left rounded-2xl border border-slate-200 bg-slate-50 hover:border-emerald-400 hover:bg-emerald-50 hover:-translate-y-px active:scale-[0.99] transition-all px-4 py-3.5"
                >
                  <span className="block text-sm sm:text-base font-bold text-slate-900">{o.label}</span>
                  <span className="block text-xs text-slate-500 mt-0.5">{o.hint}</span>
                </button>
              ))}
            </div>

            <div className="flex items-center justify-between mt-5">
              {step > 0 ? (
                <button
                  onClick={() => setStep(step - 1)}
                  className="text-xs font-semibold text-slate-500 hover:text-slate-900 transition-colors"
                >
                  ← Indietro
                </button>
              ) : (
                <span />
              )}
              <p className="text-[11px] text-slate-400">5 domande, shortlist su misura.</p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
