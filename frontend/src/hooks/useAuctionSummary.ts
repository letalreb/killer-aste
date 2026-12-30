import { useEffect, useState } from 'react'
import { auctionsApi } from '../api/auctions'
import { isAbortError } from '../api/client'
import { toApiFilters } from '../utils/filters'
import type { AuctionSummary, FilterState } from '../types/api'

interface SummaryState {
  summary: AuctionSummary | null
  loading: boolean
  /** True when the endpoint failed: caller must label KPIs as partial. */
  failed: boolean
}

/**
 * Honest KPIs: aggregates from /auctions/stats/summary over ALL auctions
 * matching the current filters. On failure `failed` is set so the UI can
 * fall back to loaded-items stats, clearly labelled as partial.
 */
export function useAuctionSummary(filters: FilterState, refreshKey = 0): SummaryState {
  const [state, setState] = useState<SummaryState>({
    summary: null,
    loading: true,
    failed: false,
  })
  const filtersKey = JSON.stringify(filters)

  useEffect(() => {
    const controller = new AbortController()
    // Clear stale numbers: never show KPIs computed for other filters.
    setState({ summary: null, loading: true, failed: false })
    auctionsApi
      .getSummary(toApiFilters(JSON.parse(filtersKey) as FilterState), controller.signal)
      .then((summary) => {
        if (!controller.signal.aborted) {
          setState({ summary, loading: false, failed: false })
        }
      })
      .catch((err) => {
        if (!isAbortError(err)) {
          setState({ summary: null, loading: false, failed: true })
        }
      })
    return () => controller.abort()
  }, [filtersKey, refreshKey])

  return state
}
