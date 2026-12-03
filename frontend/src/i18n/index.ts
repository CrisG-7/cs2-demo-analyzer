import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import en from './en.json'
import { HTML_LANG, type Locale, initialLocale, saveLocale } from './locale'
import zh from './zh.json'

// 页面语言标记和浏览器标签页标题跟随当前语言。
function syncDocument(locale: Locale) {
  document.documentElement.lang = HTML_LANG[locale]
  document.title = i18n.t('app.name')
}

i18n.on('languageChanged', (language) => syncDocument(language as Locale))

void i18n.use(initReactI18next).init({
  resources: { zh: { translation: zh }, en: { translation: en } },
  lng: initialLocale(),
  supportedLngs: ['zh', 'en'],
  fallbackLng: false,
  interpolation: { escapeValue: false },
})

export function switchLocale(locale: Locale): void {
  if (locale === i18n.language) return
  saveLocale(locale)
  void i18n.changeLanguage(locale)
}

export default i18n
