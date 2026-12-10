import type { ApiError } from '../api/client'
import type { HeatmapStatus as Status } from '../hooks/useHeatmap'
import { t } from '../i18n'

interface Props {
  status: Status
  loaded: number
  total: number
  error: ApiError | null
  onRetry: () => void
}

/** Progress of the heatmap, which arrives in chunks after the plan. Nothing once it is complete. */
export function HeatmapStatus({ status, loaded, total, error, onRetry }: Props) {
  if (status === 'done') return null
  const count = t('{loaded} of {total} points', { loaded, total })

  if (status === 'loading') {
    return (
      <p className="heat-status" aria-busy="true">
        {t('Loading the heatmap: {count}', { count })}
      </p>
    )
  }
  if (status === 'waiting') {
    return (
      <p className="heat-status heat-status--warn" role="status">
        {t('The weather service reached its limit. The heatmap continues by itself in about a minute ({count}).', { count })}
      </p>
    )
  }
  return (
    <p className="heat-status heat-status--error" role="alert">
      <span>
        {t(error?.message ?? 'The heatmap could not be loaded.')} {t('{count} loaded.', { count })}
      </span>
      <button type="button" className="heat-status__retry" onClick={onRetry}>
        {t('Retry')}
      </button>
    </p>
  )
}
