import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { waitForServer } from './serverWake'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('waitForServer', () => {
  it('is ready at once when the server answers, without saying it is waking', async () => {
    const onWaking = vi.fn()
    const result = await waitForServer({ ping: async () => true, onWaking })
    expect(result).toBe('ready')
    await vi.advanceTimersByTimeAsync(10_000)
    expect(onWaking).not.toHaveBeenCalled()
  })

  it('says the server is waking when it has not answered after 2 seconds, once', async () => {
    const onWaking = vi.fn()
    let attempts = 0
    const done = waitForServer({
      ping: async () => ++attempts > 4,
      onWaking,
    })
    await vi.advanceTimersByTimeAsync(1_900)
    expect(onWaking).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(200)
    expect(onWaking).toHaveBeenCalledTimes(1)

    await vi.advanceTimersByTimeAsync(20_000)
    expect(await done).toBe('ready')
    expect(onWaking).toHaveBeenCalledTimes(1)
    expect(attempts).toBe(5)
  })

  it('asks again every 3 seconds', async () => {
    const ping = vi.fn(async () => false)
    void waitForServer({ ping })
    await vi.advanceTimersByTimeAsync(0)
    expect(ping).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(3_000)
    expect(ping).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(3_000)
    expect(ping).toHaveBeenCalledTimes(3)
  })

  it('gives up after 90 seconds', async () => {
    const done = waitForServer({ ping: async () => false })
    await vi.advanceTimersByTimeAsync(95_000)
    expect(await done).toBe('unreachable')
  })

  it('does not say it is waking if it answered in time after a slow first try', async () => {
    const onWaking = vi.fn()
    const done = waitForServer({
      ping: () => new Promise<boolean>((resolve) => setTimeout(() => resolve(true), 1_500)),
      onWaking,
    })
    await vi.advanceTimersByTimeAsync(1_600)
    expect(await done).toBe('ready')
    await vi.advanceTimersByTimeAsync(5_000)
    expect(onWaking).not.toHaveBeenCalled()
  })
})
