import { useCallback, useMemo, useRef, useState, type RefObject } from 'react'
import { reversePlace } from '../api/places'
import { asApiError } from '../api/client'
import { locationFailureMessage, type LocationFailure } from '../lib/geolocation'
import { inServiceArea, placeAtPoint } from '../lib/places'
import { refusalMessage } from '../lib/picking'
import type { PlaceSuggestion } from '../types/trip'
import type { PlaceSink } from './useMapPicker'

export interface MyLocation {
  /** Waiting for the browser's position, or for the name of that point. */
  locating: boolean
  /** Why the last try failed. */
  note: string | null
  /** Sets the trip's origin to where the driver is now. */
  locate: () => void
  /** Drops a try still waiting, e.g. when the driver goes on to pick on the map. */
  cancel: () => void
}

/**
 * The origin as "where I am now": the browser asks the driver for permission, the position is
 * named after its town by the server (like a click on the map) and the form takes it as the
 * origin. The position is only used for that: it is not kept anywhere.
 */
export function useMyLocation(sink: RefObject<PlaceSink | null>): MyLocation {
  const [locating, setLocating] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  // An answer that arrives after a newer try, or after cancelling, is dropped.
  const attempt = useRef(0)

  const cancel = useCallback(() => {
    attempt.current += 1
    setLocating(false)
  }, [])

  const locate = useCallback(() => {
    const mine = ++attempt.current
    const fail = (failure: LocationFailure) => {
      if (attempt.current !== mine) return
      setLocating(false)
      setNote(locationFailureMessage(failure))
    }
    const finish = (place: PlaceSuggestion) => {
      if (attempt.current !== mine) return
      sink.current?.setPlace('origin', place)
      setLocating(false)
      setNote(null)
    }

    setNote(null)
    if (!navigator.geolocation) return fail('unsupported')
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (attempt.current !== mine) return
        const { latitude: lat, longitude: lon } = coords
        if (!inServiceArea(lat, lon)) return fail('outside')
        reversePlace(lat, lon).then(finish, (error: unknown) => {
          if (attempt.current !== mine) return
          const refusal = refusalMessage(asApiError(error))
          // The point is the problem (no town near it): say so. Any other failure of the naming
          // service still leaves a usable origin, the coordinates.
          if (refusal === null) return finish(placeAtPoint(lat, lon))
          setLocating(false)
          setNote(refusal)
        })
      },
      (error) => fail(error.code === 1 || error.code === 3 ? error.code : 2),
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 60_000 },
    )
  }, [sink])

  return useMemo(() => ({ locating, note, locate, cancel }), [locating, note, locate, cancel])
}
