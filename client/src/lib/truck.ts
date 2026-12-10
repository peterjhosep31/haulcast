// The reference truck the server routes with (server/trips/domain/truck.py).
// Repeated here only so the form can show the gross weight before a plan exists.
export const EMPTY_TRUCK_LB = 35_000
export const LEGAL_GROSS_LB = 80_000
export const MAX_LOAD_LB = LEGAL_GROSS_LB

export function grossWeight(loadLb: number): number {
  return EMPTY_TRUCK_LB + loadLb
}
