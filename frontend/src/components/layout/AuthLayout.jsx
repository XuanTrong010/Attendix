import { ClipboardCheck, Database, ShieldCheck } from 'lucide-react'
import { BRAND } from '../../config/brand.js'
import { AttendixMark } from '../ui/index.js'
import { ServiceStatus } from './Header.jsx'

const highlights = [
  {
    icon: ClipboardCheck,
    title: 'Điểm danh linh hoạt',
    description: 'Hỗ trợ nhận diện khuôn mặt qua camera kết hợp rà soát và xác nhận thủ công.',
  },
  {
    icon: ShieldCheck,
    title: 'Phân quyền theo vai trò',
    description: 'Tách bạch rõ phạm vi thao tác của Quản trị viên, Giảng viên và Sinh viên.',
  },
  {
    icon: Database,
    title: 'Lưu trữ cục bộ bảo mật',
    description: 'Quản lý danh sách lớp, buổi học và lịch sử chuyên cần tập trung trên SQLite.',
  },
]

export function AuthLayout({ children }) {
  return (
    <div className="cc-auth-shell">
      <a className="skip-link" href="#main">Đến biểu mẫu đăng nhập</a>

      <aside className="cc-auth-brand-panel" aria-label={`Giới thiệu ${BRAND.name}`}>
        <div className="cc-auth-brand-top">
          <div className="cc-auth-brand-lockup">
            <span className="cc-brand-mark cc-brand-mark--lg" aria-hidden="true">
              <AttendixMark size={44} />
            </span>
            <div>
              <strong className="cc-auth-brand-name">{BRAND.name}</strong>
              <span className="cc-auth-brand-sub">{BRAND.descriptionVi}</span>
            </div>
          </div>

          <div className="cc-auth-copy">
            <h1>{BRAND.sloganVi}</h1>
            <p>
              Nền tảng hỗ trợ nhà trường tổ chức lớp sinh hoạt, theo dõi chuyên cần và quản trị hồ sơ khuôn mặt trên cùng một hệ thống thống nhất.
            </p>
          </div>

          <ul className="cc-auth-highlights">
            {highlights.map(({ icon: Icon, title, description }) => (
              <li key={title} className="cc-auth-highlight-item">
                <span className="cc-auth-highlight-icon" aria-hidden="true">
                  <Icon size={18} />
                </span>
                <div>
                  <strong>{title}</strong>
                  <p>{description}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <footer className="cc-auth-brand-footer">
          <ServiceStatus inverted />
          <span className="cc-auth-brand-caption">Lưu trữ cục bộ · SQLite</span>
        </footer>
      </aside>

      <div className="cc-auth-main-wrap">
        <header className="cc-auth-mobile-header">
          <div className="cc-auth-mobile-brand">
            <span className="cc-brand-mark" aria-hidden="true">
              <AttendixMark size={38} />
            </span>
            <div>
              <strong>{BRAND.name}</strong>
              <small>{BRAND.shortTagline}</small>
            </div>
          </div>
          <ServiceStatus inverted />
        </header>

        <main className="cc-auth-main" id="main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  )
}
