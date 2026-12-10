import type { PlaceField } from '../types/trip'

/** What the next click on the map sets. `both`: after the origin, go on to the destination. */
export interface PickTarget {
  field: PlaceField
  both: boolean
}

export const FIELD_LETTER: Record<PlaceField, string> = { origin: 'A', destination: 'B' }

const FIELD_NAME: Record<PlaceField, string> = { origin: 'origin', destination: 'destination' }

/** The point picked, the target is done: the destination follows the origin only when both were asked for. */
export function targetAfterPick(target: PickTarget): PickTarget | null {
  return target.field === 'origin' && target.both ? { field: 'destination', both: false } : null
}

export function pickInstruction(target: PickTarget): string {
  const first = `Click the map to set the ${FIELD_NAME[target.field]} (${FIELD_LETTER[target.field]}).`
  return target.both ? `${first} Then you will pick the destination (B).` : first
}

/**
 * Why the server refused to name a point, when it is the point that is the problem (the sea,
 * another country). Any other failure returns null: the trip can still use the coordinates.
 */
export function refusalMessage(error: { code: string; status: number; message: string }): string | null {
  if (error.code === 'place_not_found') return error.message
  if (error.status === 400) return 'Pick a point in the US or Canada.'
  return null
}
