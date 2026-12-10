import { apiGet } from './client'

/** True when the server answers `/api/health/`. A server that is asleep fails or takes a long time. */
export async function pingServer(signal?: AbortSignal, timeoutMs = 10_000): Promise<boolean> {
  try {
    await apiGet('/health/', { signal, timeoutMs })
    return true
  } catch (error) {
    if (signal?.aborted) throw error
    return false
  }
}
