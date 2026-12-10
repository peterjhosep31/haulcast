import { describe, expect, it } from 'vitest'
import { makeCheckpoint, makePlan, makeRoute } from '../test-utils'
import { checkpointsGeoJson, heatmapGeoJson, heatmapLatitude, routeTagPositions, routesBounds, routesGeoJson } from './geojson'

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

  describe('heatmap', () => {
    const heatmap = makePlan({
      cells: [
        { lat: 41, lon: -105, index: [0.1, 0.5, null, ...Array.from({ length: 46 }, () => 0.2)] },
        { lat: 40, lon: -106, index: Array.from({ length: 49 }, () => 0.9) },
      ],
    }).heatmap

    it('has one point per cell with a property for each hour', () => {
      const data = heatmapGeoJson(heatmap)
      expect(data.features).toHaveLength(2)
      expect(data.features[0].geometry.coordinates).toEqual([-105, 41])
      expect(Object.keys(data.features[1].properties)).toHaveLength(49)
      expect(data.features[0].properties.h0).toBe(0.1)
      expect(data.features[0].properties.h48).toBe(0.2)
    })

    it('leaves out the hours with no forecast', () => {
      const properties = heatmapGeoJson(heatmap).features[0].properties
      expect('h2' in properties).toBe(false)
      expect(Object.keys(properties)).toHaveLength(48)
    })

    it('finds the average latitude, with a default for no cells', () => {
      expect(heatmapLatitude(heatmap)).toBe(40.5)
      expect(heatmapLatitude({ ...heatmap, cells: [] })).toBe(39)
    })
  })
})
