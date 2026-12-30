import { apiClient } from './client'
import type { BillingMe, BillingPlan } from '../types/api'

export const billingApi = {
  plans: async (): Promise<BillingPlan[]> => {
    const { data } = await apiClient.get<BillingPlan[]>('/api/v1/billing/plans')
    return data
  },
  me: async (): Promise<BillingMe> => {
    const { data } = await apiClient.get<BillingMe>('/api/v1/billing/me')
    return data
  },
}
