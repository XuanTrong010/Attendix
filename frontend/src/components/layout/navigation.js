import {
  BookOpen,
  ClipboardCheck,
  GraduationCap,
  History,
  LayoutDashboard,
  ScanFace,
  ShieldCheck,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react'
import { BRAND, DOCUMENT_TITLES } from '../../config/brand.js'

export const ROLE_HOME = {
  admin: '/',
  teacher: '/lop-hoc',
  student: '/lop-cua-toi',
}

export const ROLE_LABELS = {
  admin: 'Quản trị viên',
  teacher: 'Giảng viên',
  student: 'Sinh viên',
}

export const AUTH_MODES = {
  '/dang-nhap': 'login',
  '/dang-ky': 'register',
  '/trang-thai-dang-ky': 'registration-status',
  '/kich-hoat': 'registration-status',
}

export const AUTH_TITLES = {
  login: 'Đăng nhập',
  register: 'Đăng ký sinh viên',
  'registration-status': 'Trạng thái đăng ký',
}

export const NAV_ITEMS = [
  { path: '/', title: 'Tổng quan', icon: LayoutDashboard, group: 'overview', roles: ['admin', 'teacher'] },
  { path: '/lop-hoc', title: 'Lớp sinh hoạt', icon: BookOpen, group: 'academic', roles: ['admin', 'teacher'] },
  { path: '/mon-hoc', title: 'Môn học', icon: GraduationCap, group: 'academic', roles: ['admin'] },
  { path: '/sinh-vien', title: 'Sinh viên', icon: Users, group: 'academic', roles: ['admin', 'teacher'] },
  { path: '/diem-danh', title: 'Điểm danh', icon: ClipboardCheck, group: 'attendance', roles: ['admin', 'teacher'] },
  { path: '/lich-su', title: 'Lịch sử điểm danh', icon: History, group: 'attendance', roles: ['admin', 'teacher'] },
  { path: '/tai-khoan', title: 'Tài khoản', icon: ShieldCheck, group: 'admin', roles: ['admin'] },
  { path: '/duyet-tai-khoan', title: 'Duyệt tài khoản', icon: UserCheck, group: 'admin', roles: ['admin'] },
  { path: '/duyet-khuon-mat', title: 'Duyệt khuôn mặt', icon: ScanFace, group: 'admin', roles: ['admin'] },
  { path: '/yeu-cau-lop', title: 'Yêu cầu vào lớp', icon: UserPlus, group: 'admin', roles: ['admin', 'teacher'] },
  { path: '/lop-cua-toi', title: 'Lớp của tôi', icon: BookOpen, group: 'student', roles: ['student'] },
  { path: '/khuon-mat', title: 'Đăng ký khuôn mặt', icon: ScanFace, group: 'student', roles: ['student'] },
]

const GROUP_LABELS = {
  overview: 'Tổng quan',
  academic: 'Đào tạo',
  attendance: 'Điểm danh',
  admin: 'Quản trị & phê duyệt',
  student: 'Không gian sinh viên',
}

const GROUP_ORDER = ['overview', 'academic', 'attendance', 'admin', 'student']

const MOBILE_BOTTOM_PATHS = {
  admin: ['/', '/diem-danh', '/sinh-vien', '/tai-khoan'],
  teacher: ['/', '/diem-danh', '/lop-hoc', '/lich-su'],
  student: ['/lop-cua-toi', '/khuon-mat'],
}

const MOBILE_SHORT_LABELS = {
  '/': 'Tổng quan',
  '/diem-danh': 'Điểm danh',
  '/sinh-vien': 'Sinh viên',
  '/tai-khoan': 'Tài khoản',
  '/lop-hoc': 'Lớp học',
  '/lich-su': 'Lịch sử',
  '/lop-cua-toi': 'Lớp học',
  '/khuon-mat': 'Khuôn mặt',
}

export function getMobileBottomNavItems(role) {
  if (!role) return []
  const allowedByPath = new Map(
    NAV_ITEMS.filter((item) => item.roles.includes(role)).map((item) => [item.path, item]),
  )
  const preferred = MOBILE_BOTTOM_PATHS[role] ?? []
  return preferred
    .map((path) => allowedByPath.get(path))
    .filter(Boolean)
    .map((item) => ({
      ...item,
      shortTitle: MOBILE_SHORT_LABELS[item.path] ?? item.title,
    }))
}

export function getNavigationGroups(role) {
  if (!role) return []
  const allowed = NAV_ITEMS.filter((item) => item.roles.includes(role))
  return GROUP_ORDER
    .map((groupId) => ({
      id: groupId,
      label: role === 'teacher' && groupId === 'admin' ? 'Yêu cầu lớp' : GROUP_LABELS[groupId],
      items: allowed.filter((item) => item.group === groupId),
    }))
    .filter((group) => group.items.length > 0)
}

export function getPageTitle(currentPath, role) {
  if (!role) {
    const mode = AUTH_MODES[currentPath] || 'login'
    return AUTH_TITLES[mode]
  }
  if (currentPath === '/diem-danh/kiem-thu') return 'Kiểm thử nhận diện'
  return NAV_ITEMS.find((item) => item.path === currentPath)?.title ?? BRAND.name
}

export function getDocumentTitle(currentPath, role) {
  if (!role) {
    const mode = AUTH_MODES[currentPath] || 'login'
    return AUTH_TITLES[mode]
  }
  return DOCUMENT_TITLES[currentPath] ?? getPageTitle(currentPath, role)
}

export function getBreadcrumbs(currentPath, role) {
  if (!role) return []
  const homePath = ROLE_HOME[role] || '/'
  if (currentPath === '/diem-danh/kiem-thu') {
    return [
      { label: BRAND.name, to: homePath },
      { label: 'Điểm danh', to: '/diem-danh' },
      { label: 'Kiểm thử nhận diện' },
    ]
  }
  const current = NAV_ITEMS.find((item) => item.path === currentPath)
  if (!current) {
    return [
      { label: BRAND.name, to: homePath },
      { label: 'Không tìm thấy trang' },
    ]
  }
  const groupLabel = role === 'teacher' && current.group === 'admin'
    ? 'Yêu cầu lớp'
    : GROUP_LABELS[current.group]
  if (current.path === homePath) {
    return [
      { label: BRAND.name },
      { label: current.title },
    ]
  }
  return [
    { label: BRAND.name, to: homePath },
    ...(groupLabel && groupLabel !== current.title ? [{ label: groupLabel }] : []),
    { label: current.title },
  ]
}
