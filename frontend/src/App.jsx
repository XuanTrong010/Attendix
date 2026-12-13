import { Suspense, lazy, useEffect } from 'react'
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { formatDocumentTitle } from './config/brand.js'
import {
  AttendixMark,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Loading,
  SkeletonCard,
  SkeletonTable,
  ToastProvider,
  buttonClass,
} from './components/ui/index.js'
import {
  AUTH_MODES,
  AppLayout,
  ROLE_HOME,
  getBreadcrumbs,
  getDocumentTitle,
  getPageTitle,
} from './components/layout/index.js'
import { AuthForm, useSession } from './components/admin-area.jsx'

const DevShowcase = import.meta.env.DEV ? lazy(() => import('./pages/DevShowcase.jsx')) : null

const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const Students = lazy(() => import('./pages/Students.jsx'))
const Classes = lazy(() => import('./pages/Classes.jsx'))
const Attendance = lazy(() => import('./pages/Attendance.jsx'))
const FrameTest = lazy(() => import('./pages/FrameTest.jsx'))
const AttendanceHistory = lazy(() => import('./pages/History.jsx'))
const Subjects = lazy(() => import('./components/academic-catalog.jsx').then((m) => ({ default: m.Subjects })))
const AccountManagement = lazy(() => import('./pages/Accounts.jsx').then((m) => ({ default: m.AccountManagement })))
const RegistrationApprovals = lazy(() => import('./pages/Accounts.jsx').then((m) => ({ default: m.RegistrationApprovals })))
const ClassRequests = lazy(() => import('./pages/Accounts.jsx').then((m) => ({ default: m.ClassRequests })))
const StudentClass = lazy(() => import('./pages/Accounts.jsx').then((m) => ({ default: m.StudentClass })))
const FaceReviewQueue = lazy(() => import('./pages/FaceRegistration.jsx').then((m) => ({ default: m.FaceReviewQueue })))
const StudentFaceRegistration = lazy(() => import('./pages/FaceRegistration.jsx').then((m) => ({ default: m.StudentFaceRegistration })))
const RemoteCameraSender = lazy(() => import('./pages/RemoteCameraSender.jsx'))

const routeRegistry = [
  { path: '/khuon-mat', component: StudentFaceRegistration, roles: ['student'] },
  { path: '/duyet-khuon-mat', component: FaceReviewQueue, roles: ['admin'] },
  { path: '/', component: Dashboard, roles: ['admin', 'teacher'] },
  { path: '/sinh-vien', component: Students, roles: ['admin', 'teacher'] },
  { path: '/lop-hoc', component: Classes, roles: ['admin', 'teacher'] },
  { path: '/mon-hoc', component: Subjects, roles: ['admin'] },
  { path: '/diem-danh', component: Attendance, roles: ['admin', 'teacher'] },
  { path: '/lich-su', component: AttendanceHistory, roles: ['admin', 'teacher'] },
  { path: '/tai-khoan', component: AccountManagement, roles: ['admin'] },
  { path: '/duyet-tai-khoan', component: RegistrationApprovals, roles: ['admin'] },
  { path: '/yeu-cau-lop', component: ClassRequests, roles: ['admin', 'teacher'] },
  { path: '/lop-cua-toi', component: StudentClass, roles: ['student'] },
]

function RouteFallback() {
  return (
    <div className="cc-page" aria-busy="true" aria-label="Đang tải trang">
      <SkeletonCard lines={2} />
      <Card padding="md">
        <SkeletonTable columns={4} rows={5} />
      </Card>
    </div>
  )
}

export default function App() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const session = useSession()
  const role = session.active?.role
  const currentPath = pathname.replace(/\/+$/, '').toLowerCase() || '/'
  const mode = AUTH_MODES[currentPath] || 'login'
  const title = getPageTitle(currentPath, role)
  const documentTitle = getDocumentTitle(currentPath, role)
  const breadcrumbs = getBreadcrumbs(currentPath, role)

  function signedIn(active) {
    session.login(active)
    if (currentPath === '/' || AUTH_MODES[currentPath] || active.role === 'student') {
      navigate(ROLE_HOME[active.role], { replace: true })
    }
  }

  useEffect(() => {
    document.title = formatDocumentTitle(documentTitle)
    window.scrollTo(0, 0)
  }, [pathname, documentTitle])

  if (currentPath === '/remote-camera/join') {
    return (
      <ToastProvider>
        <Suspense fallback={<div className="cc-session-screen"><Loading>Đang tải Remote Vision…</Loading></div>}>
          <RemoteCameraSender />
        </Suspense>
      </ToastProvider>
    )
  }

  if (import.meta.env.DEV && DevShowcase && currentPath === '/__dev/design-system') {
    return (
      <ToastProvider>
        <Suspense fallback={<div className="cc-session-screen"><Loading>Đang tải Design System…</Loading></div>}>
          <DevShowcase />
        </Suspense>
      </ToastProvider>
    )
  }

  if (session.loading) {
    return (
      <ToastProvider>
        <div className="cc-session-screen">
          <Card className="cc-session-card" padding="lg">
            <span className="cc-brand-mark cc-brand-mark--lg" aria-hidden="true">
              <AttendixMark size={44} />
            </span>
            <Loading size="md">Đang kiểm tra phiên đăng nhập…</Loading>
          </Card>
        </div>
      </ToastProvider>
    )
  }

  if (session.error) {
    return (
      <ToastProvider>
        <div className="cc-session-screen">
          <Card className="cc-session-card" padding="lg">
            <span className="cc-brand-mark cc-brand-mark--lg" aria-hidden="true">
              <AttendixMark size={44} />
            </span>
            <ErrorState title="Không thể xác minh phiên đăng nhập">{session.error.message}</ErrorState>
            <Button variant="secondary" onClick={session.refresh}>Thử lại</Button>
          </Card>
        </div>
      </ToastProvider>
    )
  }

  if (!role) {
    return (
      <ToastProvider>
        <AuthForm key={mode} mode={mode} onLogin={signedIn} sessionNotice={session.notice} />
      </ToastProvider>
    )
  }

  return (
    <ToastProvider>
      <AppLayout role={role} title={title} breadcrumbs={breadcrumbs} session={session}>
        <Suspense fallback={<RouteFallback />}>
          <Routes>
            {Object.keys(AUTH_MODES).map((path) => (
              <Route key={path} path={path} element={<Navigate replace to={ROLE_HOME[role]} />} />
            ))}
            {routeRegistry.map(({ path, component: Page, roles }) => (
              <Route
                key={path}
                path={path}
                element={
                  roles.includes(role)
                    ? <Page role={role} canManageUnassigned={role === 'admin'} />
                    : <Navigate replace to={ROLE_HOME[role]} />
                }
              />
            ))}
            <Route
              path="/diem-danh/kiem-thu"
              element={role === 'admin' ? <FrameTest role={role} /> : <Navigate replace to={ROLE_HOME[role]} />}
            />
            <Route
              path="*"
              element={
                <EmptyState title="Không tìm thấy trang" description="Đường dẫn không tồn tại hoặc không thuộc quyền truy cập hiện tại.">
                  <Link className={buttonClass()} to={ROLE_HOME[role]}>Về trang chính</Link>
                </EmptyState>
              }
            />
          </Routes>
        </Suspense>
      </AppLayout>
    </ToastProvider>
  )
}
