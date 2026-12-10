import type { StyleSpecification } from 'maplibre-gl'
import { useEffect, useState } from 'react'
import { darkenStyle } from '../lib/mapStyle'
import type { Theme } from '../lib/theme'

/** A light, keyless base map: it stays quiet so the risk colours are what stand out. */
export const LIGHT_STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'

/** Used when the base map cannot be downloaded: routes and risk still show on a plain background. */
export const plainStyle = (theme: Theme): StyleSpecification => ({
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': theme === 'dark' ? '#171d23' : '#e6eaed' } }],
})

// The dark map is the light one with its colours turned: it is downloaded once and kept.
let darkStyle: Promise<StyleSpecification> | null = null
const loadDarkStyle = () =>
  (darkStyle ??= fetch(LIGHT_STYLE_URL)
    .then((response) => {
      if (!response.ok) throw new Error(`Base map style: HTTP ${response.status}`)
      return response.json() as Promise<StyleSpecification>
    })
    .then(darkenStyle)
    .catch((error) => {
      darkStyle = null // try again the next time the dark theme is chosen
      throw error
    }))

/**
 * The style to give the map for a theme. The light theme uses the style's address as it always did;
 * the dark theme shows a plain dark background until the darkened style has arrived.
 */
export function useBaseStyle(theme: Theme, failed: boolean): string | StyleSpecification {
  const [dark, setDark] = useState<StyleSpecification | null>(null)
  const [darkFailed, setDarkFailed] = useState(false)

  useEffect(() => {
    if (theme !== 'dark' || dark || failed) return
    let current = true
    loadDarkStyle().then(
      (style) => current && setDark(style),
      () => current && setDarkFailed(true),
    )
    return () => {
      current = false
    }
  }, [theme, dark, failed])

  if (failed) return plainStyle(theme)
  if (theme === 'light') return LIGHT_STYLE_URL
  return dark && !darkFailed ? dark : plainStyle('dark')
}
