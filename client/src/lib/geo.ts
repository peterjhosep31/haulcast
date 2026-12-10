import type { LngLat } from '../types/trip'

const EARTH_RADIUS_MI = 3958.8

export function haversineMi(a: LngLat, b: LngLat): number {
  const toRad = (degrees: number) => (degrees * Math.PI) / 180
  const dLat = toRad(b[1] - a[1])
  const dLon = toRad(b[0] - a[0])
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a[1])) * Math.cos(toRad(b[1])) * Math.sin(dLon / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(h)))
}

/** The point a fraction (0 to 1) of the way along a line, measured by distance. */
export function pointAlong(line: LngLat[], fraction: number): LngLat {
  if (line.length === 0) throw new Error('A line needs at least one point.')
  if (line.length === 1 || fraction <= 0) return line[0]
  if (fraction >= 1) return line[line.length - 1]

  const lengths = line.slice(1).map((point, i) => haversineMi(line[i], point))
  const total = lengths.reduce((sum, length) => sum + length, 0)
  let remaining = fraction * total

  for (let i = 0; i < lengths.length; i++) {
    if (remaining <= lengths[i] || i === lengths.length - 1) {
      const t = lengths[i] === 0 ? 0 : Math.min(1, remaining / lengths[i])
      const [x0, y0] = line[i]
      const [x1, y1] = line[i + 1]
      return [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t]
    }
    remaining -= lengths[i]
  }
  return line[line.length - 1]
}
