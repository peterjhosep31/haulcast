import type { LngLat } from '../types/trip'

const MILES_PER_DEGREE = 69

/** One point about every `stepMi` along a line, also across long straight segments: enough to measure distances to a road. */
export function sampleLine(line: LngLat[], stepMi = 1.5): LngLat[] {
  if (line.length === 0) return []
  const samples: LngLat[] = [line[0]]
  for (let i = 1; i < line.length; i++) {
    const [x0, y0] = line[i - 1]
    const [x1, y1] = line[i]
    const steps = Math.ceil(distanceMi(line[i - 1], line[i]) / stepMi)
    for (let k = 1; k <= steps; k++) {
      const t = k / steps
      samples.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t])
    }
  }
  return samples
}

/** Whether the point is within `maxMi` of the sampled line. */
export function isNearLine(point: LngLat, samples: LngLat[], maxMi: number): boolean {
  const limit = maxMi * maxMi
  for (const sample of samples) {
    if (distanceSqMi(point, sample) <= limit) return true
  }
  return false
}

// A flat-earth distance: exact enough over a few dozen miles, and far cheaper than haversine.
function distanceSqMi(a: LngLat, b: LngLat): number {
  const dx = (a[0] - b[0]) * Math.cos((((a[1] + b[1]) / 2) * Math.PI) / 180) * MILES_PER_DEGREE
  const dy = (a[1] - b[1]) * MILES_PER_DEGREE
  return dx * dx + dy * dy
}

function distanceMi(a: LngLat, b: LngLat): number {
  return Math.sqrt(distanceSqMi(a, b))
}
