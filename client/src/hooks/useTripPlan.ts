import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import { planTrip } from '../api/trips'
import type { TripPlan, TripRequest } from '../types/trip'

export type PlanStatus = 'idle' | 'loading' | 'error' | 'success'

interface PlanState {
  status: PlanStatus
  /** The last successful plan. It stays on screen while the next one loads. */
  plan: TripPlan | null
  error: ApiError | null
}

const INITIAL: PlanState = { status: 'idle', plan: null, error: null }

export function useTripPlan() {
  const [state, setState] = useState<PlanState>(INITIAL)
  const current = useRef<AbortController | null>(null)

  // Sending a new request cancels the one still in flight.
  const submit = useCallback(async (request: TripRequest) => {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    setState((previous) => ({ ...previous, status: 'loading', error: null }))

    try {
      const plan = await planTrip(request, controller.signal)
      if (!controller.signal.aborted) setState({ status: 'success', plan, error: null })
    } catch (error) {
      if (controller.signal.aborted) return
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError('unexpected', 'Something unexpected happened. Please try again.')
      setState((previous) => ({ ...previous, status: 'error', error: apiError }))
    }
  }, [])

  useEffect(() => () => current.current?.abort(), [])

  return { ...state, submit }
}
