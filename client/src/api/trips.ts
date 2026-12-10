import type { TripPlan, TripRequest } from '../types/trip'
import { apiPost } from './client'

export function planTrip(request: TripRequest, signal?: AbortSignal): Promise<TripPlan> {
  return apiPost<TripPlan>('/trips/plan/', request, signal)
}
