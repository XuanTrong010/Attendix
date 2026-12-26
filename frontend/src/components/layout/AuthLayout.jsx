import { BookOpen, CheckCircle2, ScanFace, ShieldCheck } from 'lucide-react'
import { BRAND } from '../../config/brand.js'
import { AttendixMark } from '../ui/index.js'
import { ServiceStatus } from './Header.jsx'
import { ThemeSwitcher } from './ThemeSwitcher.jsx'

const features = [
  {
    icon: ScanFace,
    title: 'Điểm danh AI',
    description: 'Nhận diện khuôn mặt hỗ trợ xác nhận chuyên cần.',
  },
  {
    icon: BookOpen,
    title: 'Quản lý đào tạo',
    description: 'Theo dõi lớp học, môn học và lịch sử điểm danh.',
  },
  {
    icon: ShieldCheck,
    title: 'Bảo mật dữ liệu',
    description: 'Quản lý hồ sơ khuôn mặt trong hệ thống thống nhất.',
  },
]

const previewBars = [58, 72, 66, 84, 78, 90]

function AcademicPortalPreview() {
  return (
    <div className="cc-portal-preview" aria-hidden="true">
      <div className="cc-portal-preview-head">
        <span className="cc-portal-preview-title">Tổng quan đào tạo</span>
        <span className="cc-portal-preview-tag">Học kỳ hiện tại</span>
      </div>

      <div className="cc-portal-preview-grid">
        <div className="cc-portal-preview-tile cc-portal-preview-tile--chart">
          <span className="cc-portal-preview-label">Chuyên cần</span>
          <div className="cc-portal-preview-bars">
            {previewBars.map((height, index) => (
              <span
                key={index}
                className="cc-portal-preview-bar"
                style={{ height: `${height}%` }}
              />
            ))}
          </div>
        </div>

        <div className="cc-portal-preview-tile">
          <span className="cc-portal-preview-label">Lớp học</span>
          <div className="cc-portal-preview-lines">
            <span className="cc-portal-preview-track">
              <span className="cc-portal-preview-fill" style={{ width: '82%' }} />
            </span>
            <span className="cc-portal-preview-track">
              <span className="cc-portal-preview-fill" style={{ width: '68%' }} />
            </span>
          </div>
        </div>

        <div className="cc-portal-preview-tile">
          <span className="cc-portal-preview-label">Hồ sơ khuôn mặt</span>
          <span className="cc-portal-preview-status">
            <CheckCircle2 size={14} />
            <span>Đã xác thực</span>
          </span>
        </div>
      </div>
    </div>
  )
}

export function AuthLayout({ children }) {
  return (
    <div className="cc-auth-shell">
      <a className="skip-link" href="#main">Đến biểu mẫu đăng nhập</a>

      <aside className="cc-auth-brand-panel" aria-label={`Giới thiệu ${BRAND.name}`}>
        <div className="cc-auth-brand-top">
          <div className="cc-auth-university">
            <span className="cc-qnu-badge">
              <img
                src="/qnu-logo.png"
                alt="Logo Trường Đại học Quy Nhơn"
                width="44"
                height="44"
                className="cc-qnu-logo"
              />
            </span>
            <div className="cc-auth-university-copy">
              <span className="cc-auth-university-vi">TRƯỜNG ĐẠI HỌC QUY NHƠN</span>
              <span className="cc-auth-university-en">QUY NHON UNIVERSITY</span>
            </div>
          </div>

          <div className="cc-auth-brand-lockup">
            <span className="cc-brand-mark" aria-hidden="true">
              <AttendixMark size={40} />
            </span>
            <div>
              <strong className="cc-auth-brand-name">{BRAND.name}</strong>
              <span className="cc-auth-brand-sub">{BRAND.descriptionVi}</span>
            </div>
          </div>

          <div className="cc-auth-copy">
            <h1>
              Nền tảng điểm danh dành cho
              <br />
              giáo dục đại học.
            </h1>
            <p>
              Kết nối công nghệ AI với công tác giảng dạy và quản lý đào tạo, giúp theo dõi chuyên cần, quản lý hồ sơ khuôn mặt và tối ưu quy trình điểm danh trong nhà trường.
            </p>
          </div>

          <ul className="cc-auth-features">
            {features.map(({ icon: Icon, title, description }) => (
              <li key={title} className="cc-auth-feature-item">
                <span className="cc-auth-feature-icon" aria-hidden="true">
                  <Icon size={16} />
                </span>
                <div className="cc-auth-feature-copy">
                  <strong>{title}</strong>
                  <p>{description}</p>
                </div>
              </li>
            ))}
          </ul>

          <AcademicPortalPreview />
        </div>

        <footer className="cc-auth-brand-footer">
          <ServiceStatus />
          <span className="cc-auth-brand-caption">Lưu trữ cục bộ · SQLite</span>
        </footer>
      </aside>

      <div className="cc-auth-main-wrap">
        <header className="cc-auth-mobile-header">
          <div className="cc-auth-mobile-university">
            <span className="cc-qnu-badge cc-qnu-badge--sm">
              <img
                src="/qnu-logo.png"
                alt="Logo Trường Đại học Quy Nhơn"
                width="26"
                height="26"
                className="cc-qnu-logo"
              />
            </span>
            <div className="cc-auth-mobile-university-copy">
              <span className="cc-auth-university-vi">TRƯỜNG ĐẠI HỌC QUY NHƠN</span>
              <span className="cc-auth-university-en">QUY NHON UNIVERSITY</span>
            </div>
          </div>
          <div className="cc-auth-mobile-bar">
            <div className="cc-auth-mobile-brand">
              <span className="cc-brand-mark" aria-hidden="true">
                <AttendixMark size={34} />
              </span>
              <div className="cc-auth-mobile-copy">
                <strong>{BRAND.name}</strong>
                <small>{BRAND.descriptionVi}</small>
              </div>
            </div>
            <div className="cc-auth-mobile-actions">
              <ServiceStatus />
              <ThemeSwitcher variant="surface" />
            </div>
          </div>
        </header>

        <div className="cc-auth-desktop-toolbar">
          <ThemeSwitcher variant="surface" />
        </div>

        <main className="cc-auth-main" id="main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  )
}
