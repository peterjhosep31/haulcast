import { ApiError } from '../api/client'
import type { HeatmapCell, HeatmapPosition } from '../types/trip'
import { wait } from './wait'

/** After the weather service's limit is reached its quota renews within a minute. */
export const LIMIT_WAIT_MS = 60_000
/** How many times in a row a chunk waits for the quota before giving up. */
const MAX_LIMIT_WAITS = 3

export interface HeatmapLoad {
  positions: HeatmapPosition[]
  chunkSize: number
  /** Index of the first position still to load: where to resume after an error. */
  from?: number
  fetchChunk: (cells: HeatmapPosition[], signal: AbortSignal) => Promise<HeatmapCell[]>
  /** Called with each chunk, in order, and the index of the next position to load. */
  onChunk: (cells: HeatmapCell[], next: number) => void
  /** True while waiting for the weather service's quota to renew. */
  onWaiting?: (waiting: boolean) => void
  signal: AbortSignal
  waitMs?: number
}

/**
 * Loads the heatmap one chunk at a time, so the map can draw the first points
 * while the rest arrive and the server never gets one big request.
 * Resolves when every position is loaded; rejects with the first error that
 * waiting cannot fix, or with the signal's reason if it is aborted.
 */
export async function loadHeatmap({
  positions,
  chunkSize,
  from = 0,
  fetchChunk,
  onChunk,
  onWaiting,
  signal,
  waitMs = LIMIT_WAIT_MS,
}: HeatmapLoad): Promise<void> {
  for (let start = from; start < positions.length; start += chunkSize) {
    const chunk = positions.slice(start, start + chunkSize)
    let waits = 0
    for (;;) {
      try {
        const cells = await fetchChunk(chunk, signal)
        onChunk(cells, start + chunk.length)
        break
      } catch (error) {
        const limit = error instanceof ApiError && error.code === 'weather_limit' ? error : null
        if (signal.aborted || !limit || waits >= MAX_LIMIT_WAITS) throw error
        waits += 1
        onWaiting?.(true)
        try {
          await wait(limit.retryAfterS ? limit.retryAfterS * 1000 : waitMs, signal)
        } finally {
          onWaiting?.(false)
        }
      }
    }
  }
}
