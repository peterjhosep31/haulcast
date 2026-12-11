import {
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from 'react'
import type { ApiError } from '../api/client'
import { formatLoadInput, formatWeight, loadDigits, localInputToIso, localZoneName, nextFullHour, toLocalInputValue } from '../lib/format'
import { pinsOf } from '../lib/places'
import { PlaceInput } from './PlaceInput'
import { EMPTY_TRUCK_LB, LEGAL_GROSS_LB, MAX_LOAD_LB, grossWeight } from '../lib/truck'
import { INTERVALS, validate, type FormErrors, type FormValues } from '../lib/validation'
import type { IntervalMi, Pins, PlaceField, PlaceSuggestion, TripRequest } from '../types/trip'
import { t } from '../i18n'

/** What the map can do to the form: set one end of the trip from a click. */
export interface TripFormHandle {
  setPlace: (field: PlaceField, place: PlaceSuggestion) => void
}

interface Props {
  loading: boolean
  /** The last error from the server, shown next to the field it is about. */
  serverError: ApiError | null
  onSubmit: (request: TripRequest) => void
  ref?: Ref<TripFormHandle>
  /** The end the map is waiting for a click on, if any. */
  picking: PlaceField | null
  /** Starts picking an end on the map; with `both`, the destination follows the origin. */
  onPickOnMap: (field: PlaceField, both?: boolean) => void
  /** The places picked so far, as points for the map's markers. */
  onPinsChange: (pins: Pins) => void
  /** Sets the origin to where the driver is. `locating` while it is being found; `locationNote` if it failed. */
  onUseMyLocation: () => void
  locating: boolean
  locationNote: string | null
}

// A real trip along I-80, where wind is common: a good first thing to try.
function defaultValues(): FormValues {
  return {
    origin: 'Cheyenne, WY',
    destination: 'Salt Lake City, UT',
    departure: toLocalInputValue(nextFullHour()),
    load_lb: '42000',
    interval_mi: 25,
  }
}

const FIELDS: readonly (keyof FormValues)[] = ['origin', 'destination', 'departure', 'load_lb', 'interval_mi']

const isField = (name: string): name is keyof FormValues => (FIELDS as readonly string[]).includes(name)

function serverFieldErrors(error: ApiError | null): FormErrors {
  const errors: FormErrors = {}
  if (!error) return errors
  for (const [name, messages] of Object.entries(error.fields ?? {})) {
    if (isField(name) && messages[0]) errors[name] = t(messages[0])
  }
  if (error.field && isField(error.field)) errors[error.field] = t(error.message)
  return errors
}

const pointOf = (place: PlaceSuggestion | null, text: string): [number, number] | undefined =>
  place && place.label === text.trim() ? [place.lat, place.lon] : undefined

export function TripForm({
  loading,
  serverError,
  onSubmit,
  ref,
  picking,
  onPickOnMap,
  onPinsChange,
  onUseMyLocation,
  locating,
  locationNote,
}: Props) {
  const [values, setValues] = useState(defaultValues)
  // Read the risk table's wind as the stronger of the wind and its gusts. Off: the sustained wind, as the table says.
  const [gusts, setGusts] = useState(false)
  // The cities picked from the suggestions. A city typed by hand has no entry: the server looks it up.
  const [picked, setPicked] = useState<Record<PlaceField, PlaceSuggestion | null>>({ origin: null, destination: null })
  const [submitted, setSubmitted] = useState(false)
  // Fields edited since the current server error, whose server message no longer applies.
  const [edited, setEdited] = useState<{ error: ApiError | null; fields: Set<string> }>({
    error: null,
    fields: new Set(),
  })
  const formRef = useRef<HTMLFormElement>(null)
  const loadRef = useRef<HTMLInputElement>(null)
  // How many digits sat before the caret when the load was edited, to put the caret back after the separators move.
  const loadCaret = useRef<number | null>(null)

  const zone = useMemo(() => localZoneName(), [])
  const load = Number(values.load_lb)
  const hasLoad = values.load_lb.trim() !== '' && !Number.isNaN(load)
  const overweight = hasLoad && grossWeight(load) > LEGAL_GROSS_LB

  const clientErrors = submitted ? validate(values) : {}
  const editedFields = edited.error === serverError ? edited.fields : new Set<string>()
  const fromServer = serverFieldErrors(serverError)
  const errors: FormErrors = { ...clientErrors }
  for (const [name, message] of Object.entries(fromServer)) {
    if (!editedFields.has(name) && !errors[name as keyof FormValues]) errors[name as keyof FormValues] = message
  }
  const hasFieldError = Object.keys(fromServer).length > 0
  const generalError = serverError && !hasFieldError ? t(serverError.message) : null

  function update<K extends keyof FormValues>(name: K, value: FormValues[K]) {
    setValues((previous) => ({ ...previous, [name]: value }))
    setEdited((previous) => {
      const fields = previous.error === serverError ? new Set(previous.fields) : new Set<string>()
      fields.add(name)
      return { error: serverError, fields }
    })
  }

  const onText = (name: 'departure') => (event: ChangeEvent<HTMLInputElement>) => update(name, event.target.value)

  function onLoadChange(event: ChangeEvent<HTMLInputElement>) {
    const { value, selectionStart } = event.target
    loadCaret.current = value.slice(0, selectionStart ?? value.length).replace(/\D/g, '').length
    update('load_lb', loadDigits(value))
  }

  // The arrows step the load by 500 lb, as the number field's spinner did. Backspace or Delete next to a thousands
  // separator removes the neighbouring digit instead of doing nothing.
  function onLoadKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault()
      const step = event.key === 'ArrowUp' ? 500 : -500
      update('load_lb', String(Math.min(MAX_LOAD_LB, Math.max(1, (hasLoad ? load : 0) + step))))
      return
    }
    const { value, selectionStart, selectionEnd } = event.currentTarget
    if ((event.key !== 'Backspace' && event.key !== 'Delete') || selectionStart !== selectionEnd || selectionStart === null) return
    const next = event.key === 'Backspace' ? selectionStart - 1 : selectionStart
    if (next < 0 || next >= value.length || /\d/.test(value[next])) return
    event.preventDefault()
    const digitsBefore = value.slice(0, next).replace(/\D/g, '').length
    const remove = event.key === 'Backspace' ? digitsBefore - 1 : digitsBefore
    const digits = values.load_lb
    if (remove < 0 || remove >= digits.length) return
    loadCaret.current = remove
    update('load_lb', loadDigits(digits.slice(0, remove) + digits.slice(remove + 1)))
  }

  useLayoutEffect(() => {
    const input = loadRef.current
    const digits = loadCaret.current
    if (!input || digits === null) return
    loadCaret.current = null
    let seen = 0
    let position = 0
    while (position < input.value.length && seen < digits) {
      if (/\d/.test(input.value[position])) seen += 1
      position += 1
    }
    input.setSelectionRange(position, position)
  })

  function changePicked(next: Record<PlaceField, PlaceSuggestion | null>) {
    setPicked(next)
    onPinsChange(pinsOf(next))
  }

  function onPlaceText(name: PlaceField, text: string) {
    update(name, text)
    // Editing a picked city makes it a typed one again.
    if (picked[name] && picked[name].label !== text) changePicked({ ...picked, [name]: null })
  }

  function onPlacePick(name: PlaceField, place: PlaceSuggestion) {
    update(name, place.label)
    changePicked({ ...picked, [name]: place })
  }

  useImperativeHandle(ref, () => ({ setPlace: onPlacePick }))

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    const problems = validate(values)
    const first = FIELDS.find((name) => problems[name])
    if (first) {
      ;(formRef.current?.elements.namedItem(first) as HTMLElement | null)?.focus()
      return
    }
    onSubmit({
      origin: values.origin.trim(),
      destination: values.destination.trim(),
      origin_point: pointOf(picked.origin, values.origin),
      destination_point: pointOf(picked.destination, values.destination),
      departure: localInputToIso(values.departure),
      load_lb: Number(values.load_lb),
      include_gusts: gusts,
      interval_mi: values.interval_mi,
    })
  }

  return (
    <form ref={formRef} className="form" onSubmit={handleSubmit} noValidate>
      <Field
        id="origin"
        label={t('Origin')}
        error={errors.origin}
        hint={locating ? t('Finding your location…') : (locationNote ?? undefined)}
        live
      >
        <div className="place-row">
          <PlaceInput
            id="origin"
            value={values.origin}
            picked={picked.origin}
            placeholder={t('Start typing a city (e.g. Dallas)')}
            invalid={!!errors.origin}
            describedBy={errors.origin ? 'origin-error' : undefined}
            onChange={(text) => onPlaceText('origin', text)}
            onPick={(place) => onPlacePick('origin', place)}
          />
          <LocateButton busy={locating} onLocate={onUseMyLocation} />
          <MapPinButton field="origin" active={picking === 'origin'} onPick={() => onPickOnMap('origin')} />
        </div>
      </Field>

      <Field id="destination" label={t('Destination')} error={errors.destination}>
        <div className="place-row">
          <PlaceInput
            id="destination"
            value={values.destination}
            picked={picked.destination}
            placeholder={t('Start typing a city (e.g. Denver)')}
            invalid={!!errors.destination}
            describedBy={errors.destination ? 'destination-error' : undefined}
            onChange={(text) => onPlaceText('destination', text)}
            onPick={(place) => onPlacePick('destination', place)}
          />
          <MapPinButton field="destination" active={picking === 'destination'} onPick={() => onPickOnMap('destination')} />
        </div>
      </Field>

      <button
        type="button"
        className="map-pick"
        onClick={() => onPickOnMap('origin', true)}
      >
        <PinIcon /> {t('Choose A and B on the map')}
      </button>

      <Field
        id="departure"
        label={t('Departure')}
        error={errors.departure}
        hint={t('Your time zone ({zone}). The forecast is read for the time the truck reaches each point.', { zone })}
      >
        <div className="departure-row">
          <input
            id="departure"
            name="departure"
            type="datetime-local"
            value={values.departure}
            onChange={onText('departure')}
            aria-invalid={!!errors.departure}
            aria-describedby={errors.departure ? 'departure-error' : 'departure-hint'}
          />
          <button type="button" className="now-button" onClick={() => update('departure', toLocalInputValue(new Date()))}>
            {t('Now')}
          </button>
        </div>
      </Field>

      <div className="form__row">
        <Field id="load_lb" label={t('Load (lb)')} error={errors.load_lb}>
          <input
            ref={loadRef}
            id="load_lb"
            name="load_lb"
            type="text"
            inputMode="numeric"
            autoComplete="off"
            value={formatLoadInput(values.load_lb)}
            onChange={onLoadChange}
            onKeyDown={onLoadKeyDown}
            aria-invalid={!!errors.load_lb}
            aria-describedby={errors.load_lb ? 'load_lb-error' : 'load_lb-hint'}
          />
        </Field>

        <Field id="interval_mi" label={t('Weather point every')}>
          <select
            id="interval_mi"
            name="interval_mi"
            value={values.interval_mi}
            onChange={(event) => update('interval_mi', Number(event.target.value) as IntervalMi)}
          >
            {INTERVALS.map((miles) => (
              <option key={miles} value={miles}>
                {t('{miles} miles', { miles })}
              </option>
            ))}
          </select>
        </Field>
      </div>

      {hasLoad && (
        <p id="load_lb-hint" className={overweight ? 'notice notice--warning' : 'hint'}>
          {overweight
            ? t('Gross weight {gross} is over the {limit} legal limit (max load {max}). The trip is still planned.', {
                gross: formatWeight(grossWeight(load)),
                limit: formatWeight(LEGAL_GROSS_LB),
                max: formatWeight(LEGAL_GROSS_LB - EMPTY_TRUCK_LB),
              })
            : t('Gross weight {gross} with the empty truck ({empty}); legal limit {limit}.', {
                gross: formatWeight(grossWeight(load)),
                empty: formatWeight(EMPTY_TRUCK_LB),
                limit: formatWeight(LEGAL_GROSS_LB),
              })}
        </p>
      )}

      <label className="check">
        <input type="checkbox" checked={gusts} onChange={(event) => setGusts(event.target.checked)} aria-describedby="gusts-hint" />
        <span>{t('Count wind gusts as wind')}</span>
      </label>
      <p id="gusts-hint" className="hint">
        {t('The risk table speaks of wind. By default it reads the wind speed; with this on, a gust stronger than the wind is read instead.')}
      </p>

      {generalError && (
        <p className="notice notice--error" role="alert">
          {generalError}
        </p>
      )}

      <button className="button" type="submit" disabled={loading}>
        {loading ? t('Planning trip…') : t('Plan trip')}
      </button>
    </form>
  )
}

function Field({
  id,
  label,
  error,
  hint,
  live,
  children,
}: {
  id: string
  label: string
  error?: string
  hint?: string
  /** The hint changes while the driver is on the form (a status), so a screen reader announces it. */
  live?: boolean
  children: ReactNode
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="field__error" role="alert">
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-hint`} className="hint" role={live ? 'status' : undefined}>
            {hint}
          </p>
        )
      )}
    </div>
  )
}

function LocateButton({ busy, onLocate }: { busy: boolean; onLocate: () => void }) {
  const text = t('Use my location as the origin')
  return (
    <button type="button" className="pin-button" aria-label={text} title={text} aria-busy={busy} disabled={busy} onClick={onLocate}>
      <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
      </svg>
    </button>
  )
}

function PinIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" className="pin-icon">
      <path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z" />
    </svg>
  )
}

/** Next to a place field: the next click on the map sets that end of the trip. */
function MapPinButton({ field, active, onPick }: { field: PlaceField; active: boolean; onPick: () => void }) {
  const text = field === 'origin' ? t('Pick the origin on the map') : t('Pick the destination on the map')
  return (
    <button
      type="button"
      className="pin-button"
      data-field={field}
      aria-pressed={active}
      aria-label={text}
      title={text}
      onClick={onPick}
    >
      <PinIcon />
    </button>
  )
}
