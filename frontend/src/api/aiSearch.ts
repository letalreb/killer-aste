import { apiClient } from './client'
import type { NlSearchResponse } from '../types/api'

export const aiSearchApi = {
  parse: async (query: string, signal?: AbortSignal): Promise<NlSearchResponse> => {
    const { data } = await apiClient.post<NlSearchResponse>(
      '/api/v1/ai/search/parse',
      { query },
      { signal },
    )
    return data
  },
}
