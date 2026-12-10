import type { ApiError } from '../api/client'
import type { HeatmapStatus as Status } from '../hooks/useHeatmap'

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
  const count = `${loaded} of ${total} points`

  if (status === 'loading') {
    return (
      <p className="heat-status" aria-busy="true">
        Loading the heatmap: {count}
      </p>
    )
  }
  if (status === 'waiting') {
    return (
      <p className="heat-status heat-status--warn" role="status">
        The weather service reached its limit. The heatmap continues by itself in about a minute ({count}).
      </p>
    )
  }
  return (
    <p className="heat-status heat-status--error" role="alert">
      <span>
        {error?.message ?? 'The heatmap could not be loaded.'} {count} loaded.
      </span>
      <button type="button" className="heat-status__retry" onClick={onRetry}>
        Retry
      </button>
    </p>
  )
}
