import type { PlaceSuggestion } from '../types/trip'
import { apiGet } from './client'

// Suggestions are a convenience: not worth waiting long for.
const SUGGEST_TIMEOUT_MS = 8_000

export async function suggestPlaces(query: string, signal?: AbortSignal): Promise<PlaceSuggestion[]> {
  const data = await apiGet<{ suggestions: PlaceSuggestion[] }>(`/places/suggest/?q=${encodeURIComponent(query)}`, {
    signal,
    timeoutMs: SUGGEST_TIMEOUT_MS,
  })
  return data.suggestions
}
