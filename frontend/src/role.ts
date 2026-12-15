// Demo rol seçimi (Faz 7, C1/C2): gerçek giriş yok, ekranda "demo" olarak etiketlenir. İz kaydına rol yazılır.
import { createContext, useContext } from 'react'

export type Role = 'planner' | 'manager'
export const ROLES: Role[] = ['planner', 'manager']
export const ROLE_STORE = 'nabiz.role'

/** Kayıtlı değer yoksa veya tanınmıyorsa uzman. */
/** Rolün açılış ekranı (C2): uzman filo özetiyle, yönetici yönetici özetiyle başlar. */
export const HOME: Record<Role, string> = { planner: '/', manager: '/summary' }

export const initialRole = (stored: string | null): Role => (stored === 'manager' ? 'manager' : 'planner')

export const RoleContext = createContext<{ role: Role; setRole: (r: Role) => void }>({ role: 'planner', setRole: () => {} })
export const useRole = () => useContext(RoleContext)
