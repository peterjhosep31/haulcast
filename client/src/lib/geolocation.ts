import { t } from '../i18n'

/** `GeolocationPositionError.code` values, and "this browser has no geolocation". */
export type LocationFailure = 1 | 2 | 3 | 'unsupported' | 'outside'

/** Why the driver's position could not be used, and what they can do about it. */
export function locationFailureMessage(failure: LocationFailure): string {
  switch (failure) {
    case 1:
      return t('Location permission was denied. Allow it in your browser, or type the origin.')
    case 3:
      return t('Finding your location took too long. Try again, or type the origin.')
    case 'unsupported':
      return t('This browser cannot tell where you are. Type the origin instead.')
    case 'outside':
      return t('You are outside the US and Canada, where Haulcast plans routes. Type the origin instead.')
    default:
      return t('Your location is not available right now. Try again, or type the origin.')
  }
}
