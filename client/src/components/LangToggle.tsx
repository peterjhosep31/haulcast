import { setLang, t, useLang } from '../i18n'

/** Switches between English and Spanish. The button names the language it switches to. */
export function LangToggle() {
  const lang = useLang()
  const next = lang === 'es' ? 'en' : 'es'
  const label = lang === 'es' ? t('Switch to English') : t('Switch to Spanish')
  return (
    <button type="button" className="icon-button icon-button--text" onClick={() => setLang(next)} aria-label={label} title={label} lang={next}>
      {next.toUpperCase()}
    </button>
  )
}
