import { useFavoritesStore, type FavoriteItem } from '../store/favoritesStore'

interface Props {
  readonly item: FavoriteItem
  readonly size?: 'sm' | 'md'
}

export function FavoriteButton({ item, size = 'md' }: Props) {
  const { has, isFull, toggle, maxFavorites } = useFavoritesStore()
  const isFav = has(item.id)
  const full = isFull()
  const atLimit = !isFav && full

  const dim = size === 'sm' ? 'w-7 h-7' : 'w-8 h-8'
  const icon = size === 'sm' ? 'w-3.5 h-3.5' : 'w-4 h-4'

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation()
        e.preventDefault()
        void toggle(item)
      }}
      title={
        isFav
          ? 'Rimuovi dai preferiti'
          : atLimit
          ? `Limite di ${maxFavorites} preferiti raggiunto — vedi i piani`
          : 'Aggiungi ai preferiti'
      }
      className={`
        ${dim} rounded-full flex items-center justify-center transition-all
        ${isFav
          ? 'bg-rose-500/20 border border-rose-500/50 text-rose-400 hover:bg-rose-500/30'
          : atLimit
          ? 'bg-amber-900/30 border border-amber-700/50 text-amber-400 hover:bg-amber-900/50'
          : 'bg-slate-800/60 border border-surface-border text-slate-500 hover:text-rose-400 hover:border-rose-500/50 hover:bg-rose-500/10'
        }
      `}
      aria-pressed={isFav}
      aria-label={isFav ? 'Rimuovi dai preferiti' : atLimit ? 'Limite preferiti raggiunto, vedi i piani' : 'Aggiungi ai preferiti'}
    >
      <svg
        className={icon}
        fill={isFav ? 'currentColor' : 'none'}
        viewBox="0 0 24 24"
        stroke="currentColor"
        strokeWidth={2}
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"
        />
      </svg>
    </button>
  )
}
