import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/client'
import { makeHeatmapCell } from '../test-utils'
import type { HeatmapCell, HeatmapPosition } from '../types/trip'
import { loadHeatmap } from './heatmapLoader'

const positions: HeatmapPosition[] = Array.from({ length: 7 }, (_, i) => ({ lat: 40 + i, lon: -105 }))
const cellsFor = (chunk: HeatmapPosition[]): HeatmapCell[] => chunk.map((p) => makeHeatmapCell(p.lat, p.lon, [0.1]))

function setup(fetchChunk: (cells: HeatmapPosition[], signal: AbortSignal) => Promise<HeatmapCell[]>) {
  const chunks: [number[], number][] = []
  const waiting: boolean[] = []
  const controller = new AbortController()
  const run = (extra: { from?: number; waitMs?: number } = {}) =>
    loadHeatmap({
      positions,
      chunkSize: 3,
      fetchChunk,
      onChunk: (cells, next) => chunks.push([cells.map((c) => c.lat), next]),
      onWaiting: (isWaiting) => waiting.push(isWaiting),
      signal: controller.signal,
      ...extra,
    })
  return { run, chunks, waiting, controller }
}

describe('loadHeatmap', () => {
  it('asks for the points in order, one chunk at a time', async () => {
    const asked: number[][] = []
    const { run, chunks } = setup(async (chunk) => {
      asked.push(chunk.map((c) => c.lat))
      return cellsFor(chunk)
    })
    await run()

    expect(asked).toEqual([[40, 41, 42], [43, 44, 45], [46]])
    expect(chunks.map(([, next]) => next)).toEqual([3, 6, 7])
  })

  it('does not start the next chunk until the last one is back', async () => {
    let inFlight = 0
    let most = 0
    const { run } = setup(async (chunk) => {
      most = Math.max(most, ++inFlight)
      await Promise.resolve()
      inFlight -= 1
      return cellsFor(chunk)
    })
    await run()
    expect(most).toBe(1)
  })

  it('resumes from a position', async () => {
    const { run, chunks } = setup(async (chunk) => cellsFor(chunk))
    await run({ from: 3 })
    expect(chunks.map(([lats]) => lats[0])).toEqual([43, 46])
  })

  it('waits when the weather limit is reached and then carries on with the same chunk', async () => {
    vi.useFakeTimers()
    let calls = 0
    const { run, chunks, waiting } = setup(async (chunk) => {
      calls += 1
      if (calls === 2) throw new ApiError('weather_limit', 'limit', 503, { retryAfterS: 60 })
      return cellsFor(chunk)
    })
    const done = run()
    await vi.advanceTimersByTimeAsync(59_000)
    expect(waiting).toEqual([true])
    expect(chunks).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(2_000)
    await done
    expect(waiting).toEqual([true, false])
    expect(chunks.map(([lats]) => lats[0])).toEqual([40, 43, 46])
    vi.useRealTimers()
  })

  it('gives up after waiting three times for the same chunk', async () => {
    vi.useFakeTimers()
    const { run } = setup(async () => {
      throw new ApiError('weather_limit', 'limit', 503)
    })
    const done = run({ waitMs: 1000 })
    const failed = expect(done).rejects.toMatchObject({ code: 'weather_limit' })
    await vi.advanceTimersByTimeAsync(10_000)
    await failed
    vi.useRealTimers()
  })

  it('stops at an error waiting cannot fix, keeping the chunks already loaded', async () => {
    let calls = 0
    const { run, chunks } = setup(async (chunk) => {
      calls += 1
      if (calls === 2) throw new ApiError('provider_unavailable', 'down', 502)
      return cellsFor(chunk)
    })
    await expect(run()).rejects.toMatchObject({ code: 'provider_unavailable' })
    expect(chunks).toHaveLength(1)
  })

  it('stops waiting as soon as it is aborted', async () => {
    vi.useFakeTimers()
    const { run, controller } = setup(async () => {
      throw new ApiError('weather_limit', 'limit', 503)
    })
    const done = run()
    const aborted = expect(done).rejects.toBeDefined()
    await vi.advanceTimersByTimeAsync(1_000)
    controller.abort()
    await aborted
    vi.useRealTimers()
  })
})
