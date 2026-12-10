import { describe, expect, it } from 'vitest'
import { makePlan, makeRoute } from '../test-utils'
import { compareToBest, routeById } from './routes'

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
