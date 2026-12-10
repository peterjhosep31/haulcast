import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { asApiError } from '../api/client'
import { reversePlace } from '../api/places'
import { targetAfterPick, refusalMessage, type PickTarget } from '../lib/picking'
import { inServiceArea, placeAtPoint } from '../lib/places'
import type { PlaceField, PlaceSuggestion } from '../types/trip'
import { t } from '../i18n'

/** What the picker fills in: the trip form. */
export interface PlaceSink {
  setPlace: (field: PlaceField, place: PlaceSuggestion) => void
}

export interface MapPicker {
  /** The end the next click on the map sets, or null when the map is not picking. */
  target: PickTarget | null
  /** Looking up the name of the point just clicked. */
  locating: boolean
  /** Why the last click was refused. */
  note: string | null
  /** Starts picking `field`; with `both`, the destination follows the origin. */
  start: (field: PlaceField, both?: boolean) => void
  cancel: () => void
  /** A click on the map at this point. */
  pick: (lat: number, lon: number) => void
}

/**
 * Picking the ends of a trip on the map: first A, then B. A click is named after its town by
 * the server; when the server cannot be asked the trip still uses the coordinates, and when
 * the point is the problem (the sea, another country) the click is refused and the same end
 * stays waiting.
 */
export function useMapPicker(sink: RefObject<PlaceSink | null>): MapPicker {
  const [target, setTarget] = useState<PickTarget | null>(null)
  const [locating, setLocating] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  // A name that arrives after the picking was cancelled, or after a newer click, is dropped.
  const lookup = useRef(0)

  const cancel = useCallback(() => {
    lookup.current += 1
    setTarget(null)
    setLocating(false)
    setNote(null)
  }, [])

  const start = useCallback((field: PlaceField, both = false) => {
    lookup.current += 1
    setTarget({ field, both })
    setLocating(false)
    setNote(null)
  }, [])

  const pick = useCallback(
    (lat: number, lon: number) => {
      if (!target || locating) return
      if (!inServiceArea(lat, lon)) {
        setNote(t('Pick a point in the US or Canada.'))
        return
      }
      const mine = ++lookup.current
      const finish = (place: PlaceSuggestion) => {
        if (lookup.current !== mine) return
        sink.current?.setPlace(target.field, place)
        setLocating(false)
        setNote(null)
        setTarget(targetAfterPick(target))
      }
      setLocating(true)
      setNote(null)
      reversePlace(lat, lon).then(finish, (error: unknown) => {
        if (lookup.current !== mine) return
        const refusal = refusalMessage(asApiError(error))
        if (refusal === null) return finish(placeAtPoint(lat, lon))
        setLocating(false)
        setNote(refusal)
      })
    },
    [target, locating, sink],
  )

  useEffect(() => {
    if (!target) return
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && cancel()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [target, cancel])

  return useMemo(() => ({ target, locating, note, start, cancel, pick }), [target, locating, note, start, cancel, pick])
}
