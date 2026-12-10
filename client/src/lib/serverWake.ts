export type WakeResult = 'ready' | 'unreachable'

export interface WakeOptions {
  /** Asks the server if it is up. It must resolve (true/false) in a bounded time. */
  ping: () => Promise<boolean>
  /** Called once if the server has not answered after `slowAfterMs`: it is probably waking up. */
  onWaking?: () => void
  /** The server counts as slow after this long without an answer. */
  slowAfterMs?: number
  /** Pause between two attempts. */
  retryMs?: number
  /** Stop trying after this long. A free Render instance takes about a minute to wake. */
  giveUpMs?: number
}

/**
 * Waits for the server to answer. A free server sleeps after 15 minutes without
 * traffic and takes about a minute to wake: the first request must not look like
 * a failure, so this keeps asking and tells the caller when it is clearly waking.
 */
export async function waitForServer({
  ping,
  onWaking,
  slowAfterMs = 2_000,
  retryMs = 3_000,
  giveUpMs = 90_000,
}: WakeOptions): Promise<WakeResult> {
  const startedAt = Date.now()
  const slow = setTimeout(() => onWaking?.(), slowAfterMs)
  try {
    for (;;) {
      if (await ping()) return 'ready'
      if (Date.now() - startedAt >= giveUpMs) return 'unreachable'
      await new Promise((resolve) => setTimeout(resolve, retryMs))
    }
  } finally {
    clearTimeout(slow)
  }
}
