import { useElapsedSeconds } from '../hooks/useElapsedSeconds'
import type { ServerStatus } from '../hooks/useServerStatus'
import { formatDuration, formatMiles } from '../lib/format'
import type { TripPreview } from '../types/trip'
import { t } from '../i18n'

interface Props {
  loading: boolean
  server: ServerStatus
  preview: TripPreview | null
  onCancel: () => void
}

/** What is going on while a trip is planned, and while a sleeping server wakes up. */
export function PlanStatus({ loading, server, preview, onCancel }: Props) {
  const seconds = useElapsedSeconds(loading)
  const waking = server === 'waking' || (loading && server === 'checking')

  let text: string | null = null
  if (loading && waking) {
    text = t('Waiting for the server to wake up. Free hosting puts it to sleep when it is idle, and waking it takes about a minute.')
  } else if (loading && preview) {
    const { distance_mi, duration_s } = preview.route
    text = t('Route A found: {miles}, {time}. Now comparing it with other routes and checking the forecast along each one.', {
      miles: formatMiles(distance_mi),
      time: formatDuration(duration_s),
    })
  } else if (loading) {
    text = t('Planning your trip: finding routes and checking the forecast along each one.')
  } else if (server === 'waking') {
    text = t('Waking up the server. Free hosting puts it to sleep when it is idle, and waking it takes about a minute. You can fill in the trip meanwhile.')
  } else if (server === 'unreachable') {
    text = t('The server is not answering. Press Plan trip to try again.')
  }

  if (!text) return <div className="status" role="status" aria-live="polite" />
  return (
    <div className={`status${server === 'unreachable' && !loading ? ' status--error' : ''}`}>
      <p role="status" aria-live="polite">
        {text}
      </p>
      {loading && (
        <p className="status__wait">
          <span aria-hidden="true">
            {seconds} s{seconds >= 10 && !waking ? `: ${t('long trips can take up to a minute')}` : ''}
          </span>
          <button type="button" className="status__cancel" onClick={onCancel}>
            {t('Cancel')}
          </button>
        </p>
      )}
    </div>
  )
}
