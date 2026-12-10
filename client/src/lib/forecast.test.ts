import { describe, expect, it } from 'vitest'
import { makeCheckpoint, makePlan, makeRoute } from '../test-utils'
import { hourLabel, hourTimeMs, hoursSinceStart, initialHour, lastHour, tripWindow } from './forecast'

describe('forecast clock', () => {
  it('has 49 hours, from now to 48 h ahead', () => {
    expect(lastHour(makePlan())).toBe(48)
    expect(hourTimeMs(makePlan(), 0)).toBe(Date.parse('2026-12-10T08:00:00Z'))
    expect(hourTimeMs(makePlan(), 24)).toBe(Date.parse('2026-12-11T08:00:00Z'))
  })

  it('labels the hours from now', () => {
    expect(hourLabel(0)).toBe('now')
    expect(hourLabel(8)).toBe('now + 8 h')
  })

  it('starts at the departure hour when it is inside the forecast', () => {
    expect(initialHour(makePlan({ departure: '2026-12-10T10:30:00Z' }))).toEqual({ hour: 2, outsideWindow: false })
    expect(initialHour(makePlan({ departure: '2026-12-12T08:00:00Z' }))).toEqual({ hour: 48, outsideWindow: false })
  })

  it('starts at now, and says so, when the trip leaves after the forecast', () => {
    expect(initialHour(makePlan({ departure: '2026-12-13T08:00:00Z' }))).toEqual({ hour: 0, outsideWindow: true })
  })

  it('does not start before now when the departure is a few minutes ago', () => {
    expect(initialHour(makePlan({ departure: '2026-12-10T07:58:00Z' })).hour).toBe(0)
  })

  it('measures hours from the start of the heatmap', () => {
    expect(hoursSinceStart(makePlan(), '2026-12-10T09:30:00Z')).toBe(1.5)
  })

  it('marks when the route is driven, as a share of the track', () => {
    const route = makeRoute('A', {
      checkpoints: [
        makeCheckpoint({ eta: '2026-12-10T14:00:00Z' }), // hour 6
        makeCheckpoint({ eta: '2026-12-10T20:00:00Z' }), // hour 12
      ],
    })
    const window = tripWindow(makePlan({ routes: [route] }), route)
    expect(window?.from).toBeCloseTo(6 / 48)
    expect(window?.span).toBeCloseTo(6 / 48)
  })

  it('clips the trip band to the forecast', () => {
    const route = makeRoute('A', {
      checkpoints: [
        makeCheckpoint({ eta: '2026-12-11T20:00:00Z' }), // hour 36
        makeCheckpoint({ eta: '2026-12-13T08:00:00Z' }), // hour 72
      ],
    })
    const window = tripWindow(makePlan({ routes: [route] }), route)
    expect((window?.from ?? 0) + (window?.span ?? 0)).toBeCloseTo(1)
  })
})
