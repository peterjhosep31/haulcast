import type { CSSProperties, ReactNode } from 'react'
import { formatDateTime } from '../lib/format'
import { hourLabel, hourTimeMs, lastHour, tripWindow } from '../lib/forecast'
import type { TruckState } from '../lib/truckPosition'
import type { Conditions, Route, TripPlan } from '../types/trip'
import { CheckpointWeatherLine } from './CheckpointWeather'
import { t } from '../i18n'

interface Props {
  plan: TripPlan
  /** The selected route: the truck and the trip's time span follow it. */
  route: Route | undefined
  hour: number
  playing: boolean
  truck: TruckState | null
  /** The weather where the truck is at the slider's time; null while it is not known. */
  truckWeather: Conditions | null
  /** The heatmap is still arriving, so a missing value may still come. */
  weatherLoading: boolean
  outsideWindow: boolean
  onChange: (hour: number) => void
  onTogglePlay: () => void
  /** Shown above the slider: the heatmap's loading progress. */
  children?: ReactNode
}

function truckText(route: Route | undefined, truck: TruckState | null): string | null {
  if (!route || !truck) return null
  if (truck.status === 'before') return t('Truck on route {id}: not departed yet', { id: route.id })
  if (truck.status === 'arrived') return t('Truck on route {id}: arrived', { id: route.id })
  if (truck.status === 'resting') {
    const rest = truck.rest?.kind === 'off_duty' ? t('10-hour rest') : t('30-minute break')
    return t('Truck on route {id}: {rest} at mile {mile} of {total}', {
      id: route.id,
      rest,
      mile: Math.round(truck.mile),
      total: Math.round(truck.totalMiles),
    })
  }
  return t('Truck on route {id}: mile {mile} of {total}', {
    id: route.id,
    mile: Math.round(truck.mile),
    total: Math.round(truck.totalMiles),
  })
}

/** The forecast clock: moves the heatmap through the next 48 hours. */
export function TimeSlider({
  plan,
  route,
  hour,
  playing,
  truck,
  truckWeather,
  weatherLoading,
  outsideWindow,
  onChange,
  onTogglePlay,
  children,
}: Props) {
  const last = lastHour(plan)
  const time = formatDateTime(new Date(hourTimeMs(plan, hour)).toISOString())
  const window = route ? tripWindow(plan, route) : null
  const trackStyle = window ? ({ '--from': window.from, '--span': window.span } as CSSProperties) : undefined
  const ticks = [0, 12, 24, 36, 48].filter((tick) => tick <= last)
  const status = truckText(route, truck)

  return (
    <div className="slider" role="group" aria-label={t('Forecast time')}>
      {children}
      <div className="slider__top">
        <button
          type="button"
          className="slider__play"
          onClick={onTogglePlay}
          aria-label={playing ? t('Pause the forecast') : t('Play the forecast')}
        >
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            {playing ? <path d="M3 2h4v12H3zM9 2h4v12H9z" /> : <path d="M3 1.5v13l11-6.5z" />}
          </svg>
        </button>
        <p className="slider__time">
          <strong>{time}</strong>
          <span>{hourLabel(hour)}</span>
        </p>
      </div>

      <div className="slider__track" style={trackStyle}>
        {window && <span className="slider__trip" aria-hidden="true" />}
        <input
          className="slider__range"
          type="range"
          min={0}
          max={last}
          step={1}
          value={hour}
          onChange={(event) => onChange(Number(event.target.value))}
          aria-label={t('Hours from now')}
          aria-valuetext={`${time}, ${hourLabel(hour)}`}
        />
      </div>

      <div className="slider__ticks" aria-hidden="true">
        {ticks.map((tick) => (
          <span key={tick}>{tick === 0 ? t('now') : `+${tick} h`}</span>
        ))}
      </div>

      {status && <p className="slider__truck">{status}</p>}
      {truck && (
        <p className="slider__weather">
          <span className="slider__where">{t('At the truck')}</span>
          {truckWeather ? (
            <CheckpointWeatherLine conditions={truckWeather} />
          ) : (
            <span className="slider__none">{weatherLoading ? t('Loading the weather…') : t('No forecast here')}</span>
          )}
        </p>
      )}
      {window && <p className="slider__key">{t('The dark band on the slider is when route {id} is being driven.', { id: route?.id ?? '' })}</p>}
      <p className="slider__key">
        {t('The shading is the weather at this hour. Each route is rated with the weather at the hour the truck reaches each point, so a shaded patch can differ from its summary.')}
      </p>
      {outsideWindow && (
        <p className="slider__notice">{t('This trip departs after the 48-hour forecast, so the slider starts at now.')}</p>
      )}
    </div>
  )
}
