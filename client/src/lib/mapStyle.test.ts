import type { StyleSpecification } from 'maplibre-gl'
import { describe, expect, it } from 'vitest'
import { darkenColor, darkenStyle, parseColor } from './mapStyle'

const lightness = (color: string) => {
  const [r, g, b] = parseColor(color)!
  return (Math.max(r, g, b) + Math.min(r, g, b)) / 2 / 255
}

describe('parseColor', () => {
  it('reads hex, rgb and hsl notations', () => {
    expect(parseColor('#fff')).toEqual([255, 255, 255, 1])
    expect(parseColor('#336699')).toEqual([51, 102, 153, 1])
    expect(parseColor('rgb(242, 243, 240)')).toEqual([242, 243, 240, 1])
    expect(parseColor('rgba(255,255,255,0.7)')).toEqual([255, 255, 255, 0.7])
    const [r, g, b, a] = parseColor('hsla(0, 0%, 85%, 0.53)')!
    expect([Math.round(r), Math.round(g), Math.round(b), a]).toEqual([217, 217, 217, 0.53])
  })

  it('returns null for anything else', () => {
    expect(parseColor('transparent')).toBeNull()
    expect(parseColor('not a colour')).toBeNull()
  })
})

describe('darkenColor', () => {
  it('turns light land dark', () => {
    expect(lightness(darkenColor('rgb(242,243,240)', 'surface'))).toBeLessThan(0.2)
  })

  it('keeps roads lighter than the land', () => {
    const land = lightness(darkenColor('rgb(242,243,240)', 'surface'))
    expect(lightness(darkenColor('#ffffff', 'line'))).toBeGreaterThan(land)
  })

  it('makes dark text light and its white halo dark', () => {
    expect(lightness(darkenColor('#333', 'text'))).toBeGreaterThan(0.7)
    expect(lightness(darkenColor('#fff', 'halo'))).toBeLessThan(0.2)
  })

  it('keeps the transparency and leaves non-colours alone', () => {
    expect(darkenColor('rgba(255,255,255,0.7)', 'halo')).toContain(', 0.7)')
    expect(darkenColor('transparent', 'surface')).toBe('transparent')
  })
})

describe('darkenStyle', () => {
  const style = {
    version: 8,
    sources: {},
    layers: [
      { id: 'background', type: 'background', paint: { 'background-color': 'rgb(242,243,240)' } },
      { id: 'road', type: 'line', source: 's', paint: { 'line-color': '#fff', 'line-width': 2 } },
      {
        id: 'label',
        type: 'symbol',
        source: 's',
        paint: { 'text-color': '#333', 'text-halo-color': ['interpolate', ['linear'], ['zoom'], 5, '#fff', 10, '#eee'] },
      },
      { id: 'plain', type: 'fill', source: 's' },
    ],
  } as unknown as StyleSpecification

  it('darkens every colour, including those inside expressions', () => {
    const dark = darkenStyle(style)
    const paint = (id: string) => (dark.layers.find((layer) => layer.id === id) as { paint: Record<string, unknown> }).paint
    expect(lightness(paint('background')['background-color'] as string)).toBeLessThan(0.2)
    expect(lightness(paint('label')['text-color'] as string)).toBeGreaterThan(0.7)
    const halo = paint('label')['text-halo-color'] as unknown[]
    expect(halo.slice(0, 3)).toEqual(['interpolate', ['linear'], ['zoom']])
    expect(lightness(halo[4] as string)).toBeLessThan(0.2)
  })

  it('keeps non-colour paint values and does not change the original', () => {
    const dark = darkenStyle(style)
    expect((dark.layers[1] as { paint: Record<string, unknown> }).paint['line-width']).toBe(2)
    expect(dark.layers[3]).toBe(style.layers[3])
    expect((style.layers[0] as { paint: Record<string, unknown> }).paint['background-color']).toBe('rgb(242,243,240)')
  })
})
