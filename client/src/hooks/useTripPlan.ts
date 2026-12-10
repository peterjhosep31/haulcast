import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, asApiError } from '../api/client'
import { planTrip, previewTrip } from '../api/trips'
import type { TripPlan, TripPreview, TripRequest } from '../types/trip'

export type PlanStatus = 'idle' | 'loading' | 'error' | 'success'

interface PlanState {
  status: PlanStatus
  /** The last successful plan. It stays on screen while the next one loads. */
  plan: TripPlan | null
  /** While loading: the first route of the new trip, which arrives before the plan. */
  preview: TripPreview | null
  error: ApiError | null
  /** The last trip asked for, to plan it again with other options. */
  request: TripRequest | null
}

const INITIAL: PlanState = { status: 'idle', plan: null, preview: null, error: null, request: null }

interface Server {
  /** Resolves true when the server is up (waking it if needed), false if it never answers. */
  ensureReady: (signal: AbortSignal) => Promise<boolean>
  /** Called when a request could not reach the server. */
  forget: () => void
}

export function useTripPlan(server: Server) {
  const [state, setState] = useState<PlanState>(INITIAL)
  const current = useRef<AbortController | null>(null)
  const { ensureReady, forget } = server

  // Sending a new request cancels the one still in flight.
  const submit = useCallback(
    async (request: TripRequest) => {
      current.current?.abort()
      const controller = new AbortController()
      current.current = controller
      const { signal } = controller
      setState((previous) => ({ ...previous, status: 'loading', preview: null, error: null, request }))

      try {
        if (!(await ensureReady(signal))) {
          throw new ApiError('server_unreachable', 'The server is not answering. Please try again in a minute.')
        }

        // The first route comes back long before the plan: it is drawn while the rest is worked out.
        // It is only a preview, so a failure here is left for the plan to report.
        previewTrip(request, signal)
          .then((preview) => {
            if (!signal.aborted) setState((previous) => (previous.status === 'loading' ? { ...previous, preview } : previous))
          })
          .catch(() => {})

        const plan = await planTrip(request, signal)
        if (!signal.aborted) setState({ status: 'success', plan, preview: null, error: null, request })
      } catch (error) {
        if (signal.aborted) return
        const apiError = asApiError(error)
        if (apiError.code === 'network' || apiError.code === 'timeout') forget()
        setState((previous) => ({ ...previous, status: 'error', preview: null, error: apiError }))
      }
    },
    [ensureReady, forget],
  )

  /** Stops waiting for the plan: back to what was on screen before. */
  const cancel = useCallback(() => {
    current.current?.abort()
    setState((previous) => ({
      ...previous,
      status: previous.plan ? 'success' : 'idle',
      preview: null,
      error: null,
    }))
  }, [])

  useEffect(() => () => current.current?.abort(), [])

  return { ...state, submit, cancel }
}
