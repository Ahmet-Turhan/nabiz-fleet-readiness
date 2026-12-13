import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { applyLang, currentLang, LangContext, type Lang } from './lang'

export default function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setState] = useState<Lang>(currentLang)
  // modül durumu render'dan önce güncellenir; böylece biçimlendiriciler yeni dili görür
  const setLang = useCallback((l: Lang) => { applyLang(l); setState(l) }, [])
  useEffect(() => { applyLang(lang) }, [lang])
  return <LangContext.Provider value={{ lang, setLang }}>{children}</LangContext.Provider>
}
