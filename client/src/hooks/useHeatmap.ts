import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import { HEATMAP_CHUNK_SIZE, loadHeatmapChunk } from '../api/trips'
import { loadHeatmap } from '../lib/heatmapLoader'
import type { HeatmapCell, TripPlan } from '../types/trip'

/** loading: chunks arriving · waiting: the weather service's limit was reached · error: stopped, can be retried */
export type HeatmapStatus = 'loading' | 'waiting' | 'done' | 'error'

interface HeatmapState {
  plan: TripPlan | null
  cells: HeatmapCell[]
  status: HeatmapStatus
  error: ApiError | null
}

const NONE: HeatmapCell[] = []

/**
 * The heatmap's values for a plan, loaded chunk by chunk right after the plan
 * arrives. The state belongs to one plan: a new plan starts again from nothing.
 */
export function useHeatmap(plan: TripPlan | null) {
  const [state, setState] = useState<HeatmapState>({ plan: null, cells: NONE, status: 'done', error: null })
  const [attempt, setAttempt] = useState(0)
  // How far the plan's chunks got, to resume after an error instead of starting over.
  const progress = useRef<{ plan: TripPlan | null; next: number }>({ plan: null, next: 0 })

  const total = plan?.heatmap.cells.length ?? 0
  const current: HeatmapState =
    state.plan === plan
      ? state
      : { plan, cells: NONE, status: total > 0 ? 'loading' : 'done', error: null }

  useEffect(() => {
    if (!plan || plan.heatmap.cells.length === 0) return
    const controller = new AbortController()
    const from = progress.current.plan === plan ? progress.current.next : 0
    if (progress.current.plan !== plan) progress.current = { plan, next: 0 }

    const update = (change: (previous: HeatmapState) => Partial<HeatmapState>) =>
      setState((previous) => {
        const base: HeatmapState =
          previous.plan === plan ? previous : { plan, cells: NONE, status: 'loading', error: null }
        return { ...base, ...change(base) }
      })
    update((previous) => ({ status: 'loading', error: null, cells: previous.cells }))

    loadHeatmap({
      positions: plan.heatmap.cells,
      chunkSize: HEATMAP_CHUNK_SIZE,
      from,
      signal: controller.signal,
      fetchChunk: async (cells, signal) =>
        (await loadHeatmapChunk(cells, plan.heatmap.start, plan.load_lb, signal)).cells,
      onChunk: (cells, next) => {
        progress.current = { plan, next }
        update((previous) => ({ cells: [...previous.cells, ...cells], status: 'loading' }))
      },
      onWaiting: (waiting) => update(() => ({ status: waiting ? 'waiting' : 'loading' })),
    })
      .then(() => update(() => ({ status: 'done' })))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const apiError =
          error instanceof ApiError ? error : new ApiError('unexpected', 'Something unexpected happened.')
        update(() => ({ status: 'error', error: apiError }))
      })

    return () => controller.abort()
  }, [plan, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])

  return { cells: current.cells, status: current.status, error: current.error, total, retry }
}
