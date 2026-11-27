// DEMO sign-in: the role switcher stores which persona is "signed in" (sent as X-User-Email). Roles are enforced by the backend.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'

import type { Role, User } from './api/types'

const KEY = 'regpilot.user'
const SESSION = 'hexaguard.session'
const readSession = (): boolean => {
  try {
    return localStorage.getItem(SESSION) === '1'
  } catch {
    return false
  }
}
const writeSession = (on: boolean) => {
  try {
    if (on) localStorage.setItem(SESSION, '1')
    else localStorage.removeItem(SESSION)
  } catch {
    /* private mode: session resets on reload */
  }
}
// eslint-disable-next-line react-refresh/only-export-components
export const getUserEmail = (): string => {
  try {
    return localStorage.getItem(KEY) ?? ''
  } catch {
    return ''
  }
}
const setUserEmail = (email: string) => {
  try {
    localStorage.setItem(KEY, email)
  } catch {
    /* private mode: persona resets on reload */
  }
}

interface Ctx {
  user: User | undefined; personas: User[]; switchTo: (email: string) => void; switchRole: (role: Role) => void; loading: boolean
  signedIn: boolean; signIn: () => void; signOut: () => void; sso: boolean
}
const AuthCtx = createContext<Ctx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const nav = useNavigate()
  const cfg = useQuery({ queryKey: ['auth-config'], queryFn: async () => (await fetch('/api/auth/config')).json() as Promise<{ sso: boolean }>, staleTime: Infinity })
  const sso = cfg.data?.sso ?? false
  const personas = useQuery({ queryKey: ['personas'], enabled: cfg.isSuccess, queryFn: async () => (await fetch('/api/users')).json() as Promise<User[]> })
  const email = getUserEmail()
  const list = useMemo(() => personas.data ?? [], [personas.data])
  const user = useMemo(() => (sso ? list[0] : (list.find((u) => u.id === email) ?? list.find((u) => u.role === 'compliance_officer'))), [list, email, sso])

  const home = (r: Role) => (r === 'employee' ? '/tasks' : r === 'admin' ? '/admin/users' : '/dashboard')
  const switchTo = (e: string) => {
    setUserEmail(e)
    qc.clear()
    const u = list.find((x) => x.id === e)
    void qc.invalidateQueries()
    nav(u ? home(u.role) : '/')
  }
  const switchRole = (role: Role) => {
    const pick = role === 'employee' ? (list.find((u) => u.title === 'DPO') ?? list.find((u) => u.role === role)) : list.find((u) => u.role === role)
    if (pick) switchTo(pick.id)
  }
  // With SSO on (backend has AZURE_AD__* set) sign-in is Microsoft; otherwise "Sign in with SSO" opens a demo session
  // as the persona already selected (default: Compliance Officer). Replace with the IdP redirect later.
  const [signedIn, setSignedIn] = useState(readSession)
  const signIn = () => {
    if (sso) { window.location.assign('/api/auth/login'); return }
    writeSession(true)
    setSignedIn(true)
    nav(user ? home(user.role) : '/')
  }
  const signOut = () => {
    if (sso) {
      qc.clear()
      const go = (u?: string) => window.location.replace(u || '/login') // full reload: drops every cached page/user
      void fetch('/api/auth/logout', { method: 'POST' }).then((r) => r.json()).then((j: { logout_url?: string }) => go(j.logout_url)).catch(() => go())
      return
    }
    writeSession(false)
    setUserEmail('') // next sign-in starts as the default Compliance Officer again
    setSignedIn(false)
    qc.clear()
    nav('/login', { replace: true })
  }
  const value: Ctx = { user, personas: list, switchTo, switchRole, loading: cfg.isPending || (cfg.isSuccess && personas.isPending), signedIn: sso ? !!user : signedIn, signIn, signOut, sso }
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): Ctx {
  const c = useContext(AuthCtx)
  if (!c) throw new Error('useAuth outside AuthProvider')
  return c
}
