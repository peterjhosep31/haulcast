import type { StyleSpecification } from 'maplibre-gl'

type Rgba = [r: number, g: number, b: number, a: number]
type Hsla = [h: number, s: number, l: number, a: number]

const COLOR = /^(#[0-9a-f]{3,8}|rgba?\(.*\)|hsla?\(.*\))$/i

/** Which way a paint property's lightness is turned for the dark map. */
type Role = 'surface' | 'line' | 'text' | 'halo'

const clamp = (value: number, min = 0, max = 1) => Math.min(max, Math.max(min, value))

/** CSS colour text to RGBA (0-255, alpha 0-1), or null when it is not a colour this understands. */
export function parseColor(text: string): Rgba | null {
  const value = text.trim().toLowerCase()
  if (value.startsWith('#')) {
    const hex = value.slice(1)
    const full = hex.length <= 4 ? [...hex].map((c) => c + c).join('') : hex
    if (!/^[0-9a-f]{6}([0-9a-f]{2})?$/.test(full)) return null
    const n = (i: number) => parseInt(full.slice(i, i + 2), 16)
    return [n(0), n(2), n(4), full.length === 8 ? n(6) / 255 : 1]
  }
  const match = /^(rgba?|hsla?)\((.*)\)$/.exec(value)
  if (!match) return null
  const parts = match[2].split(/[\s,/]+/).filter(Boolean)
  if (parts.length < 3) return null
  const number = (part: string, scale = 1) => (part.endsWith('%') ? (parseFloat(part) / 100) * scale : parseFloat(part))
  const alpha = parts[3] === undefined ? 1 : number(parts[3])
  if (match[1].startsWith('rgb')) return [number(parts[0], 255), number(parts[1], 255), number(parts[2], 255), alpha]
  const [r, g, b] = hslToRgb(parseFloat(parts[0]), number(parts[1]), number(parts[2]))
  return [r, g, b, alpha]
}

function rgbToHsl([r, g, b, a]: Rgba): Hsla {
  const [R, G, B] = [r / 255, g / 255, b / 255]
  const max = Math.max(R, G, B)
  const min = Math.min(R, G, B)
  const l = (max + min) / 2
  if (max === min) return [0, 0, l, a]
  const d = max - min
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
  const h = max === R ? (G - B) / d + (G < B ? 6 : 0) : max === G ? (B - R) / d + 2 : (R - G) / d + 4
  return [h * 60, s, l, a]
}

function hslToRgb(h: number, s: number, l: number): [number, number, number] {
  const k = (n: number) => (n + h / 30) % 12
  const f = (n: number) => l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1))
  return [f(0) * 255, f(8) * 255, f(4) * 255]
}

/**
 * Turns a colour of the light map into its dark counterpart, keeping hue and transparency.
 * Surfaces invert (light land becomes dark land), roads stay a step lighter than the land,
 * text turns light and its halo dark.
 */
export function darkenColor(text: string, role: Role): string {
  const rgba = parseColor(text)
  if (!rgba) return text
  const [h, s, l, a] = rgbToHsl(rgba)
  const lightness =
    role === 'surface'
      ? 0.08 + (1 - l) * 0.84
      : role === 'line'
        ? 0.1 + l * 0.25
        : role === 'text'
          ? 0.95 - l * 0.55
          : 0.08 + (1 - l) * 0.12
  return `hsla(${Math.round(h)}, ${Math.round(clamp(s * 0.9) * 100)}%, ${Math.round(clamp(lightness) * 1000) / 10}%, ${Math.round(a * 100) / 100})`
}

const roleOf = (property: string): Role | null => {
  if (property === 'text-color') return 'text'
  if (property === 'text-halo-color') return 'halo'
  if (property === 'line-color') return 'line'
  if (property.endsWith('-color')) return 'surface'
  return null
}

function darkenValue(value: unknown, role: Role): unknown {
  if (typeof value === 'string') return COLOR.test(value.trim()) ? darkenColor(value, role) : value
  if (Array.isArray(value)) return value.map((item) => darkenValue(item, role))
  if (value && typeof value === 'object') {
    // Legacy "stops" functions keep their colours in a nested array.
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, darkenValue(item, role)]))
  }
  return value
}

/** A copy of a light MapLibre style with every colour turned dark. */
export function darkenStyle(style: StyleSpecification): StyleSpecification {
  const layers = style.layers.map((layer) => {
    const paint = (layer as { paint?: Record<string, unknown> }).paint
    if (!paint) return layer
    const darkened = Object.fromEntries(
      Object.entries(paint).map(([property, value]) => {
        const role = roleOf(property)
        return [property, role ? darkenValue(value, role) : value]
      }),
    )
    return { ...layer, paint: darkened } as typeof layer
  })
  return { ...style, layers }
}
