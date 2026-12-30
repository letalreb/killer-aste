import { create } from 'zustand'
import type { UpgradeRequiredDetail } from '../types/api'

export interface UpgradeContext {
  feature?: string
  currentPlan?: string
  requiredPlan?: string
  message?: string
}

interface UpgradeStore {
  open: boolean
  context: UpgradeContext | null
  openUpgrade: (context?: UpgradeContext) => void
  closeUpgrade: () => void
}

/**
 * Global upgrade-modal state. Opened explicitly (Header "Piani", favorites
 * limit) and automatically by the API client on any 402 upgrade_required.
 */
export const useUpgradeStore = create<UpgradeStore>()((set) => ({
  open: false,
  context: null,
  openUpgrade: (context) => set({ open: true, context: context ?? null }),
  closeUpgrade: () => set({ open: false, context: null }),
}))

export function upgradeContextFromDetail(
  detail: UpgradeRequiredDetail | undefined,
): UpgradeContext {
  return {
    feature: detail?.feature,
    currentPlan: detail?.current_plan,
    requiredPlan: detail?.required_plan,
    message: detail?.message,
  }
}
