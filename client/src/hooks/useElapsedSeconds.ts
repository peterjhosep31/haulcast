import { useEffect, useState } from 'react'

/** Whole seconds since `active` became true, counted again each time it does. */
export function useElapsedSeconds(active: boolean): number {
  const [elapsed, setElapsed] = useState({ since: 0, seconds: 0 })

  useEffect(() => {
    if (!active) return
    const since = Date.now()
    const timer = window.setInterval(
      () => setElapsed({ since, seconds: Math.floor((Date.now() - since) / 1000) }),
      1000,
    )
    return () => window.clearInterval(timer)
  }, [active])

  return active ? elapsed.seconds : 0
}
