import { useCallback, useEffect, useRef, useState } from 'react'
import { pingServer } from '../api/health'
import { waitForServer } from '../lib/serverWake'

/** checking: first moments · waking: slow to answer, probably waking up · unreachable: gave up */
export type ServerStatus = 'checking' | 'ready' | 'waking' | 'unreachable'

/** An answer from the server counts as fresh for this long (it sleeps after 15 minutes). */
const FRESH_MS = 5 * 60_000

/**
 * Knows whether the server is up. It asks as soon as the page opens, which also
 * starts waking a sleeping server while the user fills in the form.
 */
export function useServerStatus() {
  const [status, setStatus] = useState<ServerStatus>('checking')
  const inFlight = useRef<Promise<boolean> | null>(null)
  const lastAnswer = useRef(0)

  const verify = useCallback((): Promise<boolean> => {
    if (inFlight.current) return inFlight.current
    const check = waitForServer({
      ping: () => pingServer(),
      onWaking: () => setStatus('waking'),
    })
      .then((result) => {
        if (result === 'ready') lastAnswer.current = Date.now()
        setStatus(result === 'ready' ? 'ready' : 'unreachable')
        return result === 'ready'
      })
      .finally(() => {
        inFlight.current = null
      })
    inFlight.current = check
    return check
  }, [])

  useEffect(() => {
    void verify()
  }, [verify])

  /** Resolves true once the server answers (at once if it did a moment ago), false if it never does. */
  const ensureReady = useCallback(
    (signal?: AbortSignal): Promise<boolean> => {
      if (Date.now() - lastAnswer.current < FRESH_MS) return Promise.resolve(true)
      const check = verify()
      if (!signal) return check
      return new Promise((resolve, reject) => {
        if (signal.aborted) return reject(signal.reason)
        signal.addEventListener('abort', () => reject(signal.reason), { once: true })
        check.then(resolve, reject)
      })
    },
    [verify],
  )

  /** A request just failed to reach the server: the next one checks again first. */
  const forget = useCallback(() => {
    lastAnswer.current = 0
  }, [])

  return { status, ensureReady, forget }
}
