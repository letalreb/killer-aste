import { apiClient } from './client'
import type { Auction, AuctionStats, AuctionSummary } from '../types/api'

export interface AuctionFilters {
  status?: string
  province?: string
  city?: string
  min_roi?: number
  min_price?: number
  max_price?: number
  max_risk_grade?: string
  sort_by?: string
  days_ahead?: number
  show_past?: boolean
  origin?: 'court' | 'public'
  property_type?: string
  min_rooms?: number
  min_area_sqm?: number
  has_elevator?: boolean
  has_parking?: boolean
  has_garden?: boolean
  page?: number
  page_size?: number
}

export const auctionsApi = {
  list: async (filters: AuctionFilters = {}, signal?: AbortSignal): Promise<Auction[]> => {
    const { data } = await apiClient.get<Auction[]>('/api/v1/auctions', {
      params: filters,
      signal,
    })
    return data
  },

  getById: async (id: string): Promise<Auction> => {
    const { data } = await apiClient.get<Auction>(`/api/v1/auctions/${id}`)
    return data
  },

  getStats: async (): Promise<AuctionStats> => {
    const { data } = await apiClient.get<AuctionStats>('/api/v1/auctions/stats')
    return data
  },

  /** Aggregates over ALL auctions matching the filters (not just the loaded page). */
  getSummary: async (
    filters: AuctionFilters = {},
    signal?: AbortSignal,
  ): Promise<AuctionSummary> => {
    const { page: _page, page_size: _pageSize, sort_by: _sortBy, ...params } = filters
    const { data } = await apiClient.get<AuctionSummary>('/api/v1/auctions/stats/summary', {
      params,
      signal,
    })
    return data
  },
}
