import { useCallback, useEffect, useState } from 'react'
import { DARK_QUERY, applyTheme, hasSavedTheme, initialTheme, otherTheme, saveTheme, type Theme } from '../lib/theme'

/**
 * The colour theme and a way to flip it. Until the driver picks one, the page follows the device
 * (and changes with it, e.g. at sunset); once they pick, their choice is kept. The page is themed
 * before the first paint (see main.tsx).
 */
export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  const [chosen, setChosen] = useState(() => hasSavedTheme())

  useEffect(() => applyTheme(theme), [theme])

  useEffect(() => {
    if (chosen || !window.matchMedia) return
    const query = window.matchMedia(DARK_QUERY)
    const follow = () => setTheme(query.matches ? 'dark' : 'light')
    query.addEventListener('change', follow)
    return () => query.removeEventListener('change', follow)
  }, [chosen])

  const toggle = useCallback(() => {
    const next = otherTheme(theme)
    setTheme(next)
    setChosen(true)
    saveTheme(next)
  }, [theme])

  return [theme, toggle]
}
