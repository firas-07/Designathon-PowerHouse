import { useQuery } from '@tanstack/react-query'
import { BookOpen, Bell, ClipboardCheck, FileText, Grid2x2, LayoutDashboard, LogOut, MessageCircle, PanelLeftClose, PanelLeftOpen, Pencil, Table2, TriangleAlert, Upload, Users, Radio, CircleCheckBig } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'

import { api } from '../api/client'
import type { Dashboard, Role } from '../api/types'
import { useAuth } from '../auth'
import HexawareLogo from '../components/HexawareLogo'

interface Item { to: string; label: string; icon: ReactNode; badge?: number }

const TITLES: Record<string, string> = {
  '/dashboard': 'Dashboard', '/circulars': 'Compliance Notice', '/upload': 'Upload Compliance Notice', '/review': 'Review Queue', '/gaps': 'Gaps & Actions',
  '/policy-updates': 'Policy Updates', '/ask': 'Ask Hexa Guard', '/tasks': 'My Tasks', '/policies': 'Published policies',
  '/admin/users': 'Users & Roles', '/admin/policies': 'Policy Library', '/admin/controls': 'Control Register', '/admin/sources': 'Sources & Settings',
}
const ROLE_LABEL: Record<Role, string> = { compliance_officer: 'Compliance Officer', employee: 'Employee', admin: 'Admin' }

export default function Shell() {
  const { user, personas, switchRole, switchTo, signOut, sso } = useAuth()
  const loc = useLocation()
  const [confirmOut, setConfirmOut] = useState(false)
  const [open, setOpen] = useState<boolean>(() => {
    try {
      const v = localStorage.getItem('hg.sidebar')
      return v ? v === '1' : window.innerWidth >= 900
    } catch {
      return true
    }
  })
  const toggle = () => setOpen((o) => { try { localStorage.setItem('hg.sidebar', o ? '0' : '1') } catch { /* ignore */ } return !o })
  const stayRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!confirmOut) return
    stayRef.current?.focus()
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') setConfirmOut(false) }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [confirmOut])
  const pending = useQuery({
    queryKey: ['dashboard'], queryFn: () => api.get<Dashboard>('/api/dashboard'), enabled: user?.role === 'compliance_officer', refetchInterval: 15000,
  })
  const tasks = useQuery({ queryKey: ['mytasks-count'], queryFn: () => api.get<unknown[]>('/api/my/tasks'), enabled: user?.role === 'employee', refetchInterval: 15000 })
  if (!user) return null

  const ic = (C: typeof FileText) => <C className="i" aria-hidden />
  const nav: Record<Role, { head: string; items: Item[] }> = {
    compliance_officer: {
      head: 'Compliance',
      items: [
        { to: '/dashboard', label: 'Dashboard', icon: ic(LayoutDashboard) },
        { to: '/circulars', label: 'Compliance Notice', icon: ic(FileText) },
        { to: '/upload', label: 'Upload Compliance Notice', icon: ic(Upload) },
        { to: '/review', label: 'Review Queue', icon: ic(ClipboardCheck), badge: pending.data?.pending_review },
        { to: '/gaps', label: 'Gaps & Actions', icon: ic(TriangleAlert) },
        { to: '/policy-updates', label: 'Policy Updates', icon: ic(Pencil) },
        { to: '/ask', label: 'Ask Hexa Guard', icon: ic(MessageCircle) },
      ],
    },
    employee: {
      head: 'My work',
      items: [
        { to: '/tasks', label: 'My Tasks', icon: ic(CircleCheckBig), badge: tasks.data?.length },
        { to: '/ask', label: 'Ask Hexa Guard', icon: ic(MessageCircle) },
      ],
    },
    admin: {
      head: 'Administration',
      items: [
        { to: '/admin/users', label: 'Users & Roles', icon: ic(Users) },
        { to: '/admin/policies', label: 'Policy Library', icon: ic(BookOpen) },
        { to: '/admin/controls', label: 'Control Register', icon: ic(Table2) },
        { to: '/admin/sources', label: 'Sources & Settings', icon: ic(Radio) },
      ],
    },
  }
  const section = nav[user.role]
  const crumb = TITLES[loc.pathname] ?? (loc.pathname.startsWith('/circulars/') ? 'Circular detail' : loc.pathname.startsWith('/obligations/') ? 'Obligation mapping' : '')
  const sameRole = personas.filter((p) => p.role === user.role)
  const initials = user.name.split(' ').map((w) => w[0]).slice(0, 2).join('')

  return (
    <div className={`app${open ? '' : ' nav-closed'}`} style={{ fontFamily: "Heebo, 'Helvetica Neue', Arial, sans-serif", color: '#040D43' }}>
      <div className="side">
        <nav className="sb" aria-label="Main" style={{ background: '#07125E', color: '#fff' }}>
          <div className="brand-row">
            <div className="brand" aria-label="Hexaware | Hexa Guard">
              <HexawareLogo height={13} color="#FFFFFF" />
              <span className="sep" aria-hidden />
              <span className="pn">Hexa Guard</span>
            </div>
            <button type="button" className="sb-menu" onClick={toggle} aria-label={open ? 'Collapse sidebar' : 'Expand sidebar'} aria-expanded={open} title={open ? 'Collapse sidebar' : 'Expand sidebar'}>{open ? <PanelLeftClose className="i" aria-hidden /> : <PanelLeftOpen className="i" aria-hidden />}</button>
          </div>
          <span className="nav-h">{section.head}</span>
          {section.items.map((it) => (
            <NavLink key={it.to} to={it.to} className={({ isActive }) => `nav ${isActive || (it.to === '/circulars' && loc.pathname.startsWith('/circulars/')) ? 'on' : ''}`}>
              {it.icon}<span className="nav-l">{it.label}</span>{it.badge ? <span className="badge" aria-label={`${it.badge} pending`}>{it.badge}</span> : null}
            </NavLink>
          ))}
          <div className="sb-foot">
            <span className="av" style={{ background: '#3C2CDA', borderColor: '#3C2CDA', color: '#fff' }}>{initials}</span>
            <div className="col" style={{ gap: 0, minWidth: 0, flex: 1 }}>
              <span style={{ fontSize: 13, fontWeight: 500 }}>{user.name}</span>
              <span style={{ fontSize: 12, color: 'rgba(255,255,255,.72)' }}>{user.title || ROLE_LABEL[user.role]}</span>
            </div>
            <button type="button" className="sb-out" onClick={() => setConfirmOut(true)} title="Sign out" aria-label="Sign out"><LogOut className="i" aria-hidden /></button>
          </div>
        </nav>
      </div>
      <main className="main">
        {!sso && <header className="top">
          <div className="row" style={{ gap: 10, minWidth: 0 }}>
            <span className="lbl">Hexa FinServ Ltd.</span><Grid2x2 className="i i-sm" style={{ color: '#8088A7' }} aria-hidden />
            <span className="mf" style={{ fontWeight: 500, fontSize: 14, color: '#07125E' }}>{crumb}</span>
          </div>
          <div className="row" style={{ gap: 16 }}>
            {!sso && <div className="row" style={{ gap: 8 }}>
              <span className="lbl">Demo · view as</span>
              <div className="seg" role="group" aria-label="Switch role">
                {(['compliance_officer', 'employee', 'admin'] as Role[]).map((r) => (
                  <a key={r} href="#" className={user.role === r ? 'on' : ''} onClick={(e) => { e.preventDefault(); if (user.role !== r) switchRole(r) }}>{ROLE_LABEL[r]}</a>
                ))}
              </div>
              {sameRole.length > 1 ? (
                <select className="in" style={{ width: 'auto', height: 34 }} aria-label="Signed-in person" value={user.id} onChange={(e) => switchTo(e.target.value)}>
                  {sameRole.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.title}</option>)}
                </select>
              ) : null}
            </div>}
            <span className="btn btn-g btn-sm" style={{ width: 36, padding: 0 }} aria-hidden><Bell className="i" /></span>
            <span className="av" aria-hidden>{initials}</span>
          </div>
        </header>}
        <div className="content"><Outlet /></div>
        {confirmOut && (
          <>
            <div className="scrim" style={{ zIndex: 40 }} onClick={() => setConfirmOut(false)} />
            <div role="alertdialog" aria-modal="true" aria-labelledby="so-t" aria-describedby="so-d" className="card card-b col"
              style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 'min(400px, calc(100% - 32px))', zIndex: 41, gap: 12 }}>
              <h2 id="so-t" className="ct">Sign out of Hexa Guard?</h2>
              <p id="so-d" className="small muted" style={{ margin: 0 }}>You will need to sign in again to continue. Anything already saved stays saved.</p>
              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button ref={stayRef} className="btn btn-g" onClick={() => setConfirmOut(false)}>Stay signed in</button>
                <button className="btn btn-p" onClick={() => { setConfirmOut(false); signOut() }}>Sign out</button>
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
