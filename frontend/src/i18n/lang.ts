// Dil durumu, çeviri ve dile uygun sayı biçimi. Kütüphane yok: sözlük + Intl.
import { createContext, createElement, Fragment, useContext, type ReactNode } from 'react'
import { en, tr, type Key } from './messages'

export type Lang = 'en' | 'tr'
export const LANGS: Lang[] = ['tr', 'en']
const STORE = 'nabiz.lang'
const LOCALE: Record<Lang, string> = { en: 'en-US', tr: 'tr-TR' }
const DICT: Record<Lang, Record<string, string>> = { en, tr }

function stored(): Lang {
  try { return localStorage.getItem(STORE) === 'tr' ? 'tr' : 'en' } catch { return 'en' }
}

// Biçimlendiriciler bileşen dışından da çağrıldığı için geçerli dil modülde tutulur
let current: Lang = stored()
export const currentLang = () => current

export function applyLang(lang: Lang) {
  current = lang
  try { localStorage.setItem(STORE, lang) } catch { /* gizli sekme: hatırlanmaz, sorun değil */ }
  document.documentElement.lang = lang
  document.title = translate('app.title')
}

type Vars = Record<string, string | number>

/** Anahtarı geçerli dile çevirir; {ad} yer tutucularını doldurur, n=1 ise varsa tekil biçimi seçer. */
export function translate(key: Key, vars?: Vars): string {
  const dict = DICT[current]
  let k: string = key
  const n = vars?.n
  if (typeof n === 'number' && `${key}_one` in dict && new Intl.PluralRules(LOCALE[current]).select(n) === 'one') k = `${key}_one`
  const s = dict[k] ?? en[key]
  return vars ? s.replace(/\{(\w+)\}/g, (m, v: string) => (v in vars ? String(vars[v]) : m)) : s
}

/** Sözlükte olabilecek dinamik anahtar (ör. "base.TRN"); yoksa yedek metin. */
export function maybe(key: string, fallback: string, vars?: Vars): string {
  return key in en ? translate(key as Key, vars) : fallback
}

/** Yer tutucuya bileşen (ör. vurgulu sayı) koymak için: metni parçalara böler. */
export function rich(key: Key, nodes: Record<string, ReactNode>, n?: number): ReactNode[] {
  const s = translate(key, n === undefined ? undefined : { n })
  return s.split(/(\{\w+\})/).filter(Boolean).map((part, i) => {
    const m = /^\{(\w+)\}$/.exec(part)
    return createElement(Fragment, { key: i }, m && m[1] in nodes ? nodes[m[1]] : part)
  })
}

const formats = new Map<string, Intl.NumberFormat>()
function nf(digits: number, percent: boolean) {
  const id = `${current}|${digits}|${percent}`
  let f = formats.get(id)
  if (!f) {
    f = new Intl.NumberFormat(LOCALE[current], { style: percent ? 'percent' : 'decimal', minimumFractionDigits: digits, maximumFractionDigits: digits })
    formats.set(id, f)
  }
  return f
}

/** 0.943 -> "94.3%" (EN) / "%94,3" (TR) */
export const pct = (v: number, digits = 0) => nf(digits, true).format(v)
export const num = (v: number, digits = 1) => nf(digits, false).format(v)
export const signed = (v: number, digits = 1) => `${v > 0 ? '+' : v < 0 ? '−' : '±'}${num(Math.abs(v), digits)}`

export const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: current, setLang: applyLang })

/** Bileşenler dil değişince yeniden çizilsin diye bağlama abone olur. */
export function useLang() {
  const { lang, setLang } = useContext(LangContext)
  return { lang, setLang, t: translate }
}
