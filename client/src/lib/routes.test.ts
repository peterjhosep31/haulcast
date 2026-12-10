import { describe, expect, it } from 'vitest'
import { makePlan, makeRoute } from '../test-utils'
import { compareToBest, routeById, similarRoutes } from './routes'

describe('compareToBest', () => {
  const best = makeRoute('A', { duration_s: 36_000, miles: { low: 100 } })

  it('says what a faster route costs', () => {
    const faster = makeRoute('B', { duration_s: 34_500, miles: { low: 60, severe: 40 } })
    expect(compareToBest(faster, best)).toBe('25 min faster, but 40 more Severe miles')
  })

  it('says what a slower route gains', () => {
    const safer = makeRoute('B', { duration_s: 37_500 })
    const risky = makeRoute('A', { miles: { low: 60, high: 40 } })
    expect(compareToBest(safer, risky)).toBe('40 fewer High miles, but 25 min slower')
  })

  it('does not report differences below a minute or half a mile', () => {
    const same = makeRoute('B', { duration_s: 36_030, miles: { low: 100 } })
    expect(compareToBest(same, best)).toBe('Similar to the recommended route')
  })

  it('mentions a higher average risk when the route is faster', () => {
    const faster = makeRoute('B', { duration_s: 33_000 })
    faster.summary.average_risk = 0.23
    expect(compareToBest(faster, best)).toBe('50 min faster, but higher average risk')
  })

  it('flags a route that crosses No Travel conditions', () => {
    const blocked = makeRoute('B', { miles: { low: 80, no_travel: 20 } })
    expect(compareToBest(blocked, best)).toContain('rosses No Travel conditions')
  })
})

describe('similarRoutes', () => {
  const route = (id: string, miles: number, minutes: number) =>
    makeRoute(id, { duration_s: minutes * 60, miles: { low: miles } })

  it('groups routes that are nearly the same trip, and says how far apart they are', () => {
    // Maplewood to Saint Cloud: 74 mi / 91 min, 75 mi / 94 min, 83 mi / 100 min.
    const groups = similarRoutes([route('A', 74, 91), route('B', 75, 94), route('C', 83, 100)])
    expect(groups).toEqual([{ ids: ['A', 'B'], miles: 1, seconds: 180 }])
    // 74 mi / 97 min and 76.8 mi / 99 min: a few miles apart is still the same trip.
    expect(similarRoutes([route('A', 74, 97), route('C', 76.8, 99), route('B', 76, 110)])).toEqual([
      { ids: ['A', 'C'], miles: expect.closeTo(2.8), seconds: 120 },
    ])
  })

  it('joins a route that is close to any route of a group', () => {
    const groups = similarRoutes([route('A', 100, 100), route('B', 101, 103), route('C', 102.5, 106)])
    expect(groups).toHaveLength(1)
    expect(groups[0].ids).toEqual(['A', 'B', 'C'])
    expect(groups[0].miles).toBeCloseTo(2.5)
    expect(groups[0].seconds).toBe(360)
  })

  it('finds nothing in routes that really differ', () => {
    expect(similarRoutes([route('A', 439, 374), route('B', 624, 578), route('C', 507, 545)])).toEqual([])
    expect(similarRoutes([route('A', 100, 100)])).toEqual([])
  })

  it('does not call two routes alike when only one of length or time is close', () => {
    expect(similarRoutes([route('A', 100, 100), route('B', 100.5, 140)])).toEqual([])
    expect(similarRoutes([route('A', 100, 100), route('B', 140, 101)])).toEqual([])
  })
})

describe('routeById', () => {
  const plan = makePlan({ routes: [makeRoute('A'), makeRoute('B')] })

  it('finds a route of the plan', () => {
    expect(routeById(plan, 'B')?.id).toBe('B')
  })

  it('finds nothing without a plan, an id, or a matching route', () => {
    expect([routeById(null, 'A'), routeById(plan, null), routeById(plan, undefined), routeById(plan, 'Z')]).toEqual([
      undefined,
      undefined,
      undefined,
      undefined,
    ])
  })
})
