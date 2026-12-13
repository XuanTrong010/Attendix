export const BRAND = Object.freeze({
  name: 'Attendix',
  fullName: 'Attendix – AI Attendance System',
  shortTagline: 'Điểm danh thông minh',
  descriptionVi: 'Hệ thống điểm danh thông minh bằng AI.',
  descriptionEn: 'AI-Powered Attendance System',
  sloganVi: 'Điểm danh thông minh – Quản lý hiệu quả.',
  sloganEn: 'Smart Recognition. Smart Attendance.',
  previousName: 'CampusCheck',
  accentColor: '#6366F1',
  faviconPath: '/favicon.svg',
  logoPath: '/attendix-logo.svg',
})

export const DOCUMENT_TITLES = Object.freeze({
  '/': 'Tổng quan',
  '/diem-danh': 'Điểm danh trực tiếp',
  '/diem-danh/kiem-thu': 'Kiểm thử nhận diện',
  '/sinh-vien': 'Quản lý sinh viên',
  '/lop-hoc': 'Quản lý lớp học',
  '/mon-hoc': 'Quản lý môn học',
  '/lich-su': 'Lịch sử điểm danh',
  '/tai-khoan': 'Quản lý tài khoản',
  '/duyet-tai-khoan': 'Duyệt tài khoản',
  '/duyet-khuon-mat': 'Duyệt khuôn mặt',
  '/yeu-cau-lop': 'Yêu cầu vào lớp',
  '/lop-cua-toi': 'Lớp của tôi',
  '/khuon-mat': 'Đăng ký khuôn mặt',
})

export function formatDocumentTitle(pageTitle) {
  if (!pageTitle || pageTitle === BRAND.name) return BRAND.fullName
  return `${pageTitle} | ${BRAND.name}`
}
