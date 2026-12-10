import { formatDateTime, formatDuration, formatMiles } from '../lib/format'
import type { TripPreview } from '../types/trip'
import { t } from '../i18n'

/** The first route, shown in the panel while the plan comparing three routes is worked out. */
export function PreviewCard({ preview }: { preview: TripPreview }) {
  const { route } = preview
  return (
    <div className="results" aria-busy="true">
      <section aria-labelledby="preview-title">
        <h2 id="preview-title" className="places">
          {preview.origin.name} → {preview.destination.name}
        </h2>
        <p className="places__meta">{t('Departs {time}', { time: formatDateTime(preview.departure) })}</p>
      </section>
      <article className="card card--selected">
        <header className="card__header">
          <span className="tag-letter" aria-hidden="true">
            {route.id}
          </span>
          <strong>{t('Route {id}', { id: route.id })}</strong>
          <span className="pill">{t('Comparing with other routes…')}</span>
        </header>
        <p className="card__stats">
          <strong>{formatMiles(route.distance_mi)}</strong> · <strong>{formatDuration(route.duration_s)}</strong>
        </p>
        <p className="card__arrival">{t('Arrives {time}', { time: formatDateTime(route.arrival) })}</p>
      </article>
    </div>
  )
}
