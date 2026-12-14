import { useCallback, useEffect, useState } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  BarChart3, CalendarCheck, ChevronRight, ClipboardList, HeartHandshake, LayoutDashboard, LogOut, Menu, ScrollText, Settings, UserPlus,
  UsersRound, X,
} from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import Logo from '../Logo'
import { logout, me } from './api'
import type { StaffUser } from './api'
import { BuddyPanel } from './BuddyGroups'
// Inside the LMS the side menu, the phone top bar and the page header are left out.
import { EMBEDDED } from './embedded'

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean }

// COMPASS (the buddy programme), GroundUp (the 4-week induction), then the set-up screens. The LMS
// builds its own side menu the same way and opens these pages inside it.
const SECTIONS: { title: string; items: NavItem[] }[] = [
  {
    title: 'COMPASS',
    items: [
      { to: '/hr', label: 'Home', icon: LayoutDashboard, end: true },
      { to: '/hr/joiners', label: 'Joiners', icon: UserPlus },
      { to: '/hr/buddies', label: 'Buddies', icon: HeartHandshake },
      { to: '/hr/clubs', label: 'Clubs', icon: UsersRound },
      { to: '/hr/reports', label: 'Reports', icon: BarChart3 },
    ],
  },
  {
    title: 'GroundUp',
    items: [
      { to: '/hr/induction', label: 'Induction setup', icon: CalendarCheck },
      { to: '/hr/induction-reports', label: 'Induction reports', icon: ClipboardList },
    ],
  },
  {
    title: 'Setup',
    items: [
      { to: '/hr/settings', label: 'Settings', icon: Settings },
      { to: '/hr/audit', label: 'Audit log', icon: ScrollText },
    ],
  },
]
const isOn = (n: NavItem, pathname: string) =>
  n.end ? pathname === n.to : pathname === n.to || pathname.startsWith(`${n.to}/`)


/** What the admin pages get from the layout: bumps whenever the buddy panel changed a buddy. */
export type LayoutContext = { buddyChanged: number }

function Nav({ user, onNavigate, onSignOut }: { user: StaffUser; onNavigate: () => void; onSignOut: () => void }) {
  const item = (n: NavItem) => (
    <NavLink
      key={n.to}
      to={n.to}
      end={n.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        `relative flex min-h-10 items-center gap-3 rounded-md px-3 text-sm font-medium transition ${
          isActive
            ? 'bg-brand-soft text-brand'
            : 'text-slate-600 hover:bg-slate-100 hover:text-ink'
        }`
      }
    >
      <n.icon size={18} aria-hidden />
      {n.label}
    </NavLink>
  )
  return (
    <div className="flex h-full flex-col">
      <nav className="flex-1 space-y-1 p-3" aria-label="Main">
        {SECTIONS.map((s, i) => (
          <div key={s.title}>
            <div className={`px-3 pb-1 ${i ? 'pt-6' : 'pt-2'} text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400`}>
              {s.title}
            </div>
            {s.items.map(item)}
          </div>
        ))}
      </nav>
      <div className="border-t border-slate-200 p-3">
        <div className="flex items-center gap-3 rounded-md px-3 py-2">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-soft text-sm font-semibold text-brand">
            {user.name.slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-ink">{user.name}</span>
            <span className="block text-xs text-slate-500">Program admin</span>
          </span>
          <button
            type="button"
            onClick={onSignOut}
            className="rounded-md p-2 text-slate-400 hover:bg-slate-100 hover:text-ink"
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut size={18} />
          </button>
        </div>
      </div>
    </div>
  )
}

export default function HrLayout() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [params, setParams] = useSearchParams()
  const [user, setUser] = useState<StaffUser | null>(null)
  const [menuOpen, setMenuOpen] = useState(false)
  const [buddyChanged, setBuddyChanged] = useState(0)
  // Any page opens a buddy by adding ?buddy=<id> to its address (see useOpenBuddy). Back closes it.
  const openBuddy = Number(params.get('buddy')) || null

  useEffect(() => {
    me().then(setUser).catch(() => navigate('/login', { replace: true }))
  }, [navigate])

  const closeBuddy = useCallback(() => {
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      p.delete('buddy')
      return p
    }, { replace: true })
  }, [setParams])

  if (!user) return <div className="p-10 text-center text-slate-500">Loading…</div>

  async function signOut() {
    await logout().catch(() => undefined)
    navigate('/login', { replace: true })
  }

  const section = SECTIONS.find((s) => s.items.some((n) => isOn(n, pathname))) ?? SECTIONS[0]
  const current = section.items.find((n) => isOn(n, pathname))

  if (EMBEDDED) {
    return (
      <div className="min-h-screen">
        <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet context={{ buddyChanged } satisfies LayoutContext} />
        </main>
        {openBuddy && (
          <BuddyPanel key={openBuddy} id={openBuddy} onClose={closeBuddy} onChanged={() => setBuddyChanged((n) => n + 1)} />
        )}
      </div>
    )
  }

  return (
    <div className="min-h-screen">
      {/* laptop: a fixed side menu */}
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex">
        <Link to="/hr" className="flex h-16 items-center border-b border-slate-200 px-5"><Logo /></Link>
        <Nav user={user} onNavigate={() => undefined} onSignOut={signOut} />
      </aside>

      {/* phone and tablet: a top bar, and the same menu sliding in from the left */}
      <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white px-4 lg:hidden">
        <button
          type="button"
          onClick={() => setMenuOpen(true)}
          className="-ml-2 rounded-md p-2 text-slate-600 hover:bg-slate-100"
          aria-label="Open menu"
        >
          <Menu size={22} />
        </button>
        <Link to="/hr"><Logo subtitle={false} /></Link>
        {current && <span className="ml-auto truncate text-sm font-medium text-slate-600">{current.label}</span>}
      </header>
      {menuOpen && (
        <div className="fixed inset-0 z-30 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="absolute inset-0 bg-ink/40" onClick={() => setMenuOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-72 max-w-[85%] flex-col bg-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4">
              <Logo subtitle={false} />
              <button type="button" onClick={() => setMenuOpen(false)} className="rounded-md p-2 text-slate-400 hover:bg-slate-100 hover:text-ink" aria-label="Close menu">
                <X size={20} />
              </button>
            </div>
            <Nav user={user} onNavigate={() => setMenuOpen(false)} onSignOut={signOut} />
          </div>
        </div>
      )}

      <main className="lg:pl-64">
        <div className="sticky top-0 z-10 hidden h-16 items-center justify-between border-b border-slate-200 bg-white px-8 lg:flex">
          <div className="flex items-center gap-2 text-sm">
            <span className="text-slate-400">{section.title}</span>
            <ChevronRight size={14} className="text-slate-300" aria-hidden />
            <span className="font-medium text-ink">{current?.label ?? 'Home'}</span>
          </div>
          <span className="text-sm text-slate-500">
            {new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
          </span>
        </div>
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet context={{ buddyChanged } satisfies LayoutContext} />
        </div>
      </main>
      {openBuddy && (
        <BuddyPanel key={openBuddy} id={openBuddy} onClose={closeBuddy} onChanged={() => setBuddyChanged((n) => n + 1)} />
      )}
    </div>
  )
}
