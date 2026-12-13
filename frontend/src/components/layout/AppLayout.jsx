import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { Header } from './Header.jsx'
import { MobileBottomNav } from './MobileBottomNav.jsx'
import { MobileNavigation, Sidebar } from './Sidebar.jsx'

const STORAGE_KEY = 'campuscheck:sidebar-collapsed'

const FocusModeContext = createContext({
  focusMode: false,
  setFocusMode: () => {},
  toggleFocusMode: () => {},
})

export function useFocusMode() {
  return useContext(FocusModeContext)
}

function readInitialCollapsed() {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

export function MainContent({ children }) {
  return (
    <main className="cc-main main" id="main" tabIndex={-1}>
      {children}
    </main>
  )
}

export function AppLayout({ role, title, breadcrumbs, session, children }) {
  const [collapsed, setCollapsed] = useState(readInitialCollapsed)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [focusMode, setFocusMode] = useState(false)

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, collapsed ? '1' : '0')
    } catch {
      // Ignore storage errors in private browsing modes
    }
  }, [collapsed])

  const toggleCollapse = useCallback(() => {
    setCollapsed((value) => !value)
  }, [])

  const toggleFocusMode = useCallback(() => {
    setFocusMode((value) => !value)
  }, [])

  const openMobile = useCallback(() => setMobileOpen(true), [])
  const closeMobile = useCallback(() => setMobileOpen(false), [])

  const focusContextValue = useMemo(
    () => ({ focusMode, setFocusMode, toggleFocusMode }),
    [focusMode, toggleFocusMode],
  )

  return (
    <FocusModeContext.Provider value={focusContextValue}>
      <div
        className={`cc-app-shell ${collapsed ? 'cc-app-shell--collapsed' : ''} ${focusMode ? 'cc-app-shell--focus' : ''}`.trim()}
      >
        <a className="skip-link" href="#main">Đến nội dung chính</a>
        <Sidebar role={role} collapsed={collapsed} />
        <div className="cc-workspace">
          <Header
            role={role}
            title={title}
            breadcrumbs={breadcrumbs}
            collapsed={collapsed}
            onToggleCollapse={toggleCollapse}
            mobileOpen={mobileOpen}
            onOpenMobile={openMobile}
            session={session}
          />
          <MainContent>{children}</MainContent>
        </div>
        <MobileNavigation open={mobileOpen} role={role} onClose={closeMobile} />
        <MobileBottomNav role={role} mobileOpen={mobileOpen} onOpenMore={openMobile} />
      </div>
    </FocusModeContext.Provider>
  )
}
