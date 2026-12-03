// 语言代码和数据库 users.locale 一致。
export type Locale = 'zh' | 'en'

const STORAGE_KEY = 'locale'

// 页面 lang 标记：中文写 zh-CN，英文写 en。
export const HTML_LANG: Record<Locale, string> = { zh: 'zh-CN', en: 'en' }

function isLocale(value: unknown): value is Locale {
  return value === 'zh' || value === 'en'
}

// 浏览器首选语言以 zh 开头（包括繁体）用中文，其他都用英文。
export function localeFromBrowser(preferred: string | undefined): Locale {
  return preferred?.toLowerCase().startsWith('zh') ? 'zh' : 'en'
}

// 浏览器禁止保存时，读写 localStorage 会抛错；此时当作没有保存过。
export function readSavedLocale(): Locale | null {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY)
    return isLocale(saved) ? saved : null
  } catch {
    return null
  }
}

export function saveLocale(locale: Locale): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, locale)
  } catch {
    // 保存不了也能切换，只是下次打开重新按浏览器语言显示。
  }
}

export function initialLocale(): Locale {
  return readSavedLocale() ?? localeFromBrowser(navigator.languages?.[0] ?? navigator.language)
}
