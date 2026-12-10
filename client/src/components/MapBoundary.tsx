import { Component, type ReactNode } from 'react'
import { t } from '../i18n'

interface Props {
  children: ReactNode
}

/**
 * If the map cannot start (no WebGL, or its code failed to download) the rest
 * of the page keeps working: the form and the route cards need no map.
 */
export class MapBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="map map--loading" role="alert">
        <p className="map__failure">
          {t('The map could not be loaded. It needs WebGL, which this browser may not have, or the map code failed to download. The routes and their risk are still listed in the panel.')}
        </p>
        <button type="button" className="button" onClick={() => window.location.reload()}>
          {t('Reload')}
        </button>
      </div>
    )
  }
}
