import type { MapPicker } from '../hooks/useMapPicker'
import { FIELD_LETTER, pickInstruction } from '../lib/picking'
import { t } from '../i18n'

/** Over the map while a trip's end is being picked: which point to click, and a way out. */
export function PickBanner({ picker }: { picker: MapPicker }) {
  const { target, locating, note, cancel } = picker
  if (!target) return null
  return (
    <div className="pick-banner" role="status">
      <span className="pick-banner__letter" aria-hidden="true">
        {FIELD_LETTER[target.field]}
      </span>
      <div className="pick-banner__text">
        <p>{locating ? t('Finding the nearest town…') : pickInstruction(target)}</p>
        {note && <p className="pick-banner__note">{note}</p>}
      </div>
      <button type="button" className="pick-banner__cancel" onClick={cancel}>
        {t('Cancel')}
      </button>
    </div>
  )
}
