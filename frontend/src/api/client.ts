import axios from 'axios'
import { useAuthStore } from '../store/authStore'
import { useUpgradeStore, upgradeContextFromDetail } from '../store/upgradeStore'
import type { UpgradeRequiredDetail } from '../types/api'

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '',
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
})

apiClient.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

apiClient.interceptors.response.use(
  (r) => r,
  (error) => {
    if (error.response?.status === 401) {
      useAuthStore.getState().logout()
      window.location.href = '/login'
    }
    // Any paywalled feature: open the upgrade modal with the server context.
    if (error.response?.status === 402) {
      const detail = error.response?.data?.detail as UpgradeRequiredDetail | undefined
      if (detail?.code === 'upgrade_required') {
        useUpgradeStore.getState().openUpgrade(upgradeContextFromDetail(detail))
      } else {
        useUpgradeStore.getState().openUpgrade()
      }
    }
    return Promise.reject(error)
  }
)

/** True when the error is an aborted (superseded) request — ignore silently. */
export function isAbortError(error: unknown): boolean {
  if (axios.isCancel(error)) return true
  const e = error as { code?: string; name?: string } | null
  return e?.code === 'ERR_CANCELED' || e?.name === 'CanceledError' || e?.name === 'AbortError'
}

export function errorStatus(error: unknown): number | undefined {
  return (error as { response?: { status?: number } } | null)?.response?.status
}
