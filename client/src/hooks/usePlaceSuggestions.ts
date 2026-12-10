import { useEffect, useState } from 'react'
import { suggestPlaces } from '../api/places'
import { canSuggest, normalizeQuery } from '../lib/suggestions'
import type { PlaceSuggestion } from '../types/trip'

/** Wait for a pause in the typing before asking: not one request per key. */
const DEBOUNCE_MS = 250
const MAX_CACHED = 100

// Typing and deleting go back over the same texts: those answers are kept.
const answers = new Map<string, PlaceSuggestion[]>()

function remember(query: string, items: PlaceSuggestion[]) {
  if (answers.size >= MAX_CACHED) answers.delete(answers.keys().next().value as string)
  answers.set(query, items)
}

interface Latest {
  query: string
  items: PlaceSuggestion[]
  failed: boolean
}

/**
 * Cities matching `text`. While a new answer is on its way the previous one stays,
 * so the list does not blink on every key.
 */
export function usePlaceSuggestions(text: string, enabled: boolean) {
  const query = enabled && canSuggest(text) ? normalizeQuery(text) : ''
  const key = query.toLowerCase()
  const cached = query ? answers.get(key) : undefined
  const [latest, setLatest] = useState<Latest | null>(null)

  useEffect(() => {
    if (!query || answers.has(key)) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      suggestPlaces(query, controller.signal)
        .then((items) => {
          remember(key, items)
          setLatest({ query: key, items, failed: false })
        })
        .catch(() => {
          // Aborted because the text changed, or the service is down: typing the whole place still works.
          if (!controller.signal.aborted) setLatest({ query: key, items: [], failed: true })
        })
    }, DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query, key])

  if (!query) return { items: [] as PlaceSuggestion[], loading: false, failed: false }
  if (cached) return { items: cached, loading: false, failed: false }
  const answered = latest?.query === key
  return {
    items: latest && !latest.failed ? latest.items : [],
    loading: !answered,
    failed: answered && latest.failed,
  }
}
