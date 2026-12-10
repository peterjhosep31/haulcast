import { describe, expect, it } from 'vitest'
import { sampleLine } from '../lib/heatFocus'
import { makeCheckpoint, makeHeatmapCell, makeRoute } from '../test-utils'
import type { HeatmapCell } from '../types/trip'
import {
  checkpointsGeoJson,
  heatmapGeoJson,
  heatmapLatitude,
  linesBounds,
  previewGeoJson,
  routeTagPositions,
  routesBounds,
  routesGeoJson,
} from './geojson'

describe('geojson', () => {
  const a = makeRoute('A', {
    geometry: [[-105, 41], [-107, 41], [-110, 41], [-112, 41]],
    checkpoints: [makeCheckpoint({ index: 0, level: 3 }), makeCheckpoint({ index: 1, level: null, weather: null, factors: null })],
  })
  const b = makeRoute('B', { geometry: [[-105, 41], [-107, 40], [-110, 40], [-112, 41]] })

  it('draws each route as one line, keyed by its id', () => {
    const data = routesGeoJson([a, b])
    expect(data.features.map((f) => f.properties.id)).toEqual(['A', 'B'])
    expect(data.features[0].geometry.coordinates).toHaveLength(4)
  })

  it('marks checkpoints without a forecast with level -1', () => {
    const levels = checkpointsGeoJson([a]).features.map((f) => f.properties.level)
    expect(levels).toEqual([3, -1])
  })

  it('puts checkpoints at [lon, lat]', () => {
    expect(checkpointsGeoJson([a]).features[0].geometry.coordinates).toEqual([-105, 41])
  })

  it('bounds every route, and nothing when there are none', () => {
    expect(routesBounds([a, b])).toEqual([[-112, 40], [-105, 41]])
    expect(routesBounds([])).toBeNull()
  })

  it('places a route tag where the routes differ, not where they overlap', () => {
    const tags = routeTagPositions([a, b])
    // Both routes share the first and last point; the tags go on the stretch where they part.
    expect([-107, -110]).toContain(tags.A[0])
    expect([-107, -110]).toContain(tags.B[0])
  })

  it('does not pile the tags of routes that run together on one spot', () => {
    // Three routes on the same road but for a short detour each: each tag keeps its distance.
    const road = (detour: number): [number, number][] => {
      const line: [number, number][] = []
      for (let i = 0; i <= 100; i++) line.push([-105 + i * 0.1, 41 + (i > 40 && i < 60 ? detour : 0)])
      return line
    }
    const tags = routeTagPositions([makeRoute('A', { geometry: road(0) }), makeRoute('B', { geometry: road(0.3) }), makeRoute('C', { geometry: road(-0.3) })])
    const spots = [tags.A, tags.B, tags.C]
    for (let i = 0; i < spots.length; i++) {
      for (let j = i + 1; j < spots.length; j++) {
        expect(Math.hypot(spots[i][0] - spots[j][0], spots[i][1] - spots[j][1])).toBeGreaterThan(0.25)
      }
    }
  })

  it('draws the preview as one line with the route id', () => {
    const preview = {
      origin: { name: 'A', lat: 41, lon: -105 },
      destination: { name: 'B', lat: 40, lon: -112 },
      departure: '2026-12-10T10:00:00Z',
      route: { id: 'A', distance_mi: 400, duration_s: 20000, arrival: '2026-12-10T16:00:00Z', geometry: [[-105, 41], [-112, 41]] as [number, number][] },
    }
    const data = previewGeoJson(preview)
    expect(data.features).toHaveLength(1)
    expect(data.features[0].geometry.coordinates).toEqual(preview.route.geometry)
    expect(data.features[0].properties).toEqual({ id: 'A' })
  })

  it('finds the box of any set of lines, or none', () => {
    expect(linesBounds([[[-105, 41], [-112, 38]], [[-100, 45]]])).toEqual([[-112, 38], [-100, 45]])
    expect(linesBounds([])).toBeNull()
    expect(routesBounds([a, b])).toEqual(linesBounds([a.geometry, b.geometry]))
  })

  describe('heatmap', () => {
    const cells: HeatmapCell[] = [
      makeHeatmapCell(41, -105, [0.1, 0.5, null, ...Array.from({ length: 46 }, () => 0.2)]),
      makeHeatmapCell(40, -106, Array.from({ length: 49 }, () => 0.9)),
    ]

    it('has one point per cell with a property for each hour', () => {
      const data = heatmapGeoJson(cells)
      expect(data.features).toHaveLength(2)
      expect(data.features[0].geometry.coordinates).toEqual([-105, 41])
      expect(Object.keys(data.features[1].properties)).toHaveLength(49)
      expect(data.features[0].properties.h0).toBe(0.1)
      expect(data.features[0].properties.h48).toBe(0.2)
    })

    it('leaves out the hours with no forecast', () => {
      const properties = heatmapGeoJson(cells).features[0].properties
      expect('h2' in properties).toBe(false)
      expect(Object.keys(properties)).toHaveLength(48)
    })

    it('marks the points that lie on each route', () => {
      // A road along latitude 41 through the first cell; the second cell is a degree south (~69 miles).
      const road: [number, number][] = [[-106, 41], [-104, 41]]
      const data = heatmapGeoJson(cells, { A: sampleLine(road), B: sampleLine([[-106, 45], [-104, 45]]) }, 15)
      expect(data.features[0].properties.near_A).toBe(1)
      expect(data.features[1].properties.near_A).toBe(0)
      expect(data.features[0].properties.near_B).toBe(0)
      expect(Object.keys(data.features[1].properties)).toHaveLength(51)
    })

    it('adds no route properties when no routes are given', () => {
      expect(Object.keys(heatmapGeoJson(cells).features[0].properties).some((key) => key.startsWith('near_'))).toBe(false)
    })

    it('finds the average latitude, with a default for no cells', () => {
      expect(heatmapLatitude(cells)).toBe(40.5)
      expect(heatmapLatitude([])).toBe(39)
    })
  })
})
