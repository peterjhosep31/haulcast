import { describe, expect, it } from 'vitest'
import { makeCheckpoint, makeRoute } from '../test-utils'
import { truckAt } from './truckPosition'

// A straight east-west road of 100 miles with a checkpoint every 50 miles.
const route = makeRoute('A', {
  geometry: [[-105, 41], [-104.5, 41], [-104, 41]],
  checkpoints: [
    makeCheckpoint({ index: 0, mile: 0, eta: '2026-12-10T10:00:00Z' }),
    makeCheckpoint({ index: 1, mile: 50, eta: '2026-12-10T11:00:00Z' }),
    makeCheckpoint({ index: 2, mile: 100, eta: '2026-12-10T13:00:00Z' }),
  ],
})
const at = (iso: string) => Date.parse(iso)

describe('truckAt', () => {
  it('waits at the origin before departure', () => {
    const truck = truckAt(route, at('2026-12-10T08:00:00Z'))
    expect(truck).toMatchObject({ status: 'before', mile: 0, position: [-105, 41] })
  })

  it('stays at the destination after arriving', () => {
    const truck = truckAt(route, at('2026-12-11T08:00:00Z'))
    expect(truck).toMatchObject({ status: 'arrived', mile: 100, position: [-104, 41] })
  })

  it('moves along the road at the speed of each stretch', () => {
    // Half an hour into the first stretch (1 h for 50 mi): mile 25.
    expect(truckAt(route, at('2026-12-10T10:30:00Z'))?.mile).toBeCloseTo(25)
    // The second stretch is slower (2 h for 50 mi): one hour in, mile 75.
    const truck = truckAt(route, at('2026-12-10T12:00:00Z'))
    expect(truck?.status).toBe('driving')
    expect(truck?.mile).toBeCloseTo(75)
    expect(truck?.position[0]).toBeCloseTo(-104.5 + 0.25, 1)
  })

  it('is at a checkpoint exactly at its ETA', () => {
    expect(truckAt(route, at('2026-12-10T11:00:00Z'))?.mile).toBeCloseTo(50)
  })

  it('returns nothing for a route with too little data', () => {
    expect(truckAt(makeRoute('B', { checkpoints: [makeCheckpoint()] }), 0)).toBeNull()
  })

  it('reports miles on the scale of the route distance shown on its card', () => {
    const longer = { ...route, distance_mi: 110 }
    const truck = truckAt(longer, at('2026-12-10T11:00:00Z'))
    expect(truck?.totalMiles).toBeCloseTo(110)
    expect(truck?.mile).toBeCloseTo(55)
    // The position on the line does not change with the scale.
    expect(truck?.position[0]).toBeCloseTo(-104.5, 1)
  })
})

describe('truckAt with legal rests', () => {
  // The same road, with a 10-hour rest at mile 50 (11:00 to 21:00): the last stretch starts at 21:00.
  const rest = { kind: 'off_duty' as const, mile: 50, lat: 41, lon: -104.5, start: '2026-12-10T11:00:00Z', end: '2026-12-10T21:00:00Z' }
  const withRest = makeRoute('A', {
    geometry: [[-105, 41], [-104.5, 41], [-104, 41]],
    rests: [rest],
    checkpoints: [
      makeCheckpoint({ index: 0, mile: 0, eta: '2026-12-10T10:00:00Z' }),
      makeCheckpoint({ index: 1, mile: 50, eta: '2026-12-10T11:00:00Z' }),
      makeCheckpoint({ index: 2, mile: 100, eta: '2026-12-10T23:00:00Z' }),
    ],
  })

  it('stands still during the rest, at the rest stop', () => {
    const truck = truckAt(withRest, at('2026-12-10T16:00:00Z'))
    expect(truck).toMatchObject({ status: 'resting', mile: 50, position: [-104.5, 41], rest })
  })

  it('drives again when the rest is over, at the speed of the road', () => {
    // The last 50 miles take 2 h of driving: one hour after the rest, mile 75.
    expect(truckAt(withRest, at('2026-12-10T22:00:00Z'))?.mile).toBeCloseTo(75)
    expect(truckAt(withRest, at('2026-12-10T21:00:00Z'))?.status).toBe('driving')
  })

  it('arrives when the last checkpoint is reached', () => {
    expect(truckAt(withRest, at('2026-12-10T23:00:00Z'))?.status).toBe('arrived')
  })

  it('is at the rest stop when the rest starts', () => {
    expect(truckAt(withRest, at('2026-12-10T11:00:00Z'))?.status).toBe('resting')
    expect(truckAt(withRest, at('2026-12-10T10:30:00Z'))?.mile).toBeCloseTo(25)
  })

  it('does not slow the truck down before the rest', () => {
    // A rest inside the first stretch (mile 25, at 10:30): the checkpoint at mile 50 comes 1 h of driving
    // plus the rest after departure; half an hour of driving in, the truck is at mile 25.
    const inside = makeRoute('A', {
      geometry: [[-105, 41], [-104.5, 41], [-104, 41]],
      rests: [{ ...rest, mile: 25, start: '2026-12-10T10:30:00Z', end: '2026-12-10T11:00:00Z' }],
      checkpoints: [
        makeCheckpoint({ index: 0, mile: 0, eta: '2026-12-10T10:00:00Z' }),
        makeCheckpoint({ index: 1, mile: 50, eta: '2026-12-10T11:30:00Z' }),
        makeCheckpoint({ index: 2, mile: 100, eta: '2026-12-10T13:30:00Z' }),
      ],
    })
    expect(truckAt(inside, at('2026-12-10T10:30:00Z'))?.status).toBe('resting')
    expect(truckAt(inside, at('2026-12-10T11:15:00Z'))?.mile).toBeCloseTo(37.5)
  })
})
