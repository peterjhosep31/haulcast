import { useCallback, useEffect, useState } from 'react'
import { initialHour, lastHour } from '../lib/forecast'
import type { TripPlan } from '../types/trip'

/** Time between slider steps while playing: 48 hours take about 10 seconds. */
const STEP_MS = 200

interface Clock {
  plan: TripPlan | null
  hour: number
  playing: boolean
}

/**
 * The slider's hour and the Play button. The clock belongs to one plan: a new plan
 * starts again at its departure hour. Moving the slider by hand stops Play.
 */
export function useForecastClock(plan: TripPlan | null) {
  const [clock, setClock] = useState<Clock>({ plan: null, hour: 0, playing: false })

  const start = useCallback((): Clock => ({ plan, hour: plan ? initialHour(plan).hour : 0, playing: false }), [plan])
  const current = clock.plan === plan ? clock : start()
  const last = plan ? lastHour(plan) : 0

  const setHour = useCallback((hour: number) => setClock({ plan, hour, playing: false }), [plan])

  const togglePlay = useCallback(() => {
    setClock((previous) => {
      const base = previous.plan === plan ? previous : start()
      if (base.playing) return { ...base, playing: false }
      return { ...base, hour: base.hour >= last ? 0 : base.hour, playing: true }
    })
  }, [plan, last, start])

  useEffect(() => {
    if (!current.playing) return
    const timer = window.setInterval(() => {
      setClock((previous) => {
        if (previous.plan !== plan || !previous.playing) return previous
        if (previous.hour >= last) return { ...previous, playing: false }
        return { ...previous, hour: previous.hour + 1 }
      })
    }, STEP_MS)
    return () => window.clearInterval(timer)
  }, [current.playing, plan, last])

  return {
    hour: current.hour,
    playing: current.playing,
    outsideWindow: plan ? initialHour(plan).outsideWindow : false,
    setHour,
    togglePlay,
  }
}
