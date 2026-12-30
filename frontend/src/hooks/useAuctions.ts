import { useState, useEffect, useCallback, useRef } from 'react'
import { auctionsApi, type AuctionFilters } from '../api/auctions'
import { isAbortError } from '../api/client'
import { toApiFilters } from '../utils/filters'
import type { Auction, FilterState } from '../types/api'

const PAGE_SIZE = 200

function pageFilters(f: FilterState, page: number): AuctionFilters {
  return {
    ...toApiFilters(f),
    sort_by: f.sortBy === 'score' ? 'roi' : f.sortBy,
    page,
    page_size: PAGE_SIZE,
  }
}

export function useAuctions(filters: FilterState) {
  const [items, setItems] = useState<Auction[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [hasMore, setHasMore] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const pageRef = useRef(1)
  const filtersRef = useRef(filters)
  filtersRef.current = filters
  // One controller for the "current" request: starting a new one (filter
  // change, refresh, next page) aborts whatever is still in flight.
  const abortRef = useRef<AbortController | null>(null)

  const filtersKey = JSON.stringify(filters)

  const fetchFirstPage = useCallback(async () => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    pageRef.current = 1
    setItems([])
    setHasMore(true)
    setError(null)
    setLoading(true)
    setLoadingMore(false)
    try {
      const data = await auctionsApi.list(
        pageFilters(filtersRef.current, 1),
        controller.signal,
      )
      if (controller.signal.aborted) return
      setItems(data)
      setHasMore(data.length === PAGE_SIZE)
    } catch (err) {
      if (!isAbortError(err)) setError('Impossibile caricare le aste. Riprova.')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    void fetchFirstPage()
    return () => abortRef.current?.abort()
  // filtersKey is the stable serialized representation of filters
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtersKey, fetchFirstPage])

  const loadMore = useCallback(async () => {
    if (loadingMore || loading || !hasMore) return
    const nextPage = pageRef.current + 1
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setLoadingMore(true)
    try {
      const data = await auctionsApi.list(
        pageFilters(filtersRef.current, nextPage),
        controller.signal,
      )
      if (controller.signal.aborted) return
      setItems((prev) => [...prev, ...data])
      setHasMore(data.length === PAGE_SIZE)
      pageRef.current = nextPage
    } catch (err) {
      if (!isAbortError(err)) setError('Errore nel caricamento di ulteriori aste.')
    } finally {
      if (!controller.signal.aborted) setLoadingMore(false)
    }
  }, [loadingMore, loading, hasMore])

  const refresh = useCallback(() => {
    void fetchFirstPage()
  }, [fetchFirstPage])

  return { items, loading, loadingMore, hasMore, loadMore, error, refresh }
}
