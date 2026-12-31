import { useEffect, useId, useRef, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { Eye, EyeOff, LockKeyhole, RefreshCw, Terminal } from 'lucide-react'
import { api, sessionExpiredEvent } from '../api.js'
import { useAction, useQuery } from '../hooks/remote.js'
import { Alert, Button, Card, ErrorState, Input, Loading, Modal, StatusBadge } from './ui/index.js'
import { AuthLayout } from './layout/AuthLayout.jsx'

const setupCommand = '.\\.venv\\Scripts\\python.exe -m backend.app.setup_security'

const actions = {
  login: {
    title: 'Đăng nhập tài khoản',
    description: 'Sử dụng tên đăng nhập quản trị/giảng viên hoặc email sinh viên đã được phê duyệt.',
    button: 'Đăng nhập',
  },
  register: {
    title: 'Đăng ký tài khoản sinh viên',
    description: 'Thông tin đăng ký sẽ chờ Quản trị viên xác minh và phê duyệt trước khi đăng nhập. Không cần mã kích hoạt.',
    button: 'Gửi đăng ký',
  },
  'registration-status': {
    title: 'Kiểm tra trạng thái đăng ký',
    description: 'Nhập email và mật khẩu đã đăng ký để xem kết quả phê duyệt hoặc lý do từ chối.',
    button: 'Kiểm tra trạng thái',
  },
}

const statusToneMap = {
  active: { tone: 'success', label: 'Đang hoạt động' },
  pending: { tone: 'warning', label: 'Chờ duyệt' },
  rejected: { tone: 'danger', label: 'Đã từ chối' },
  disabled: { tone: 'danger', label: 'Vô hiệu hóa' },
}

export function useSession() {
  const query = useQuery('/auth/session')
  const [override, setOverride] = useState(undefined)
  const [notice, setNotice] = useState('')
  const { busy, error, run, clearError } = useAction()

  useEffect(() => {
    const expired = () => setOverride(null)
    window.addEventListener(sessionExpiredEvent, expired)
    return () => window.removeEventListener(sessionExpiredEvent, expired)
  }, [])

  return {
    active: override === undefined ? query.data : override,
    loading: override === undefined && query.loading,
    error: override === undefined && query.error?.status !== 401 ? query.error : null,
    refresh: query.refresh,
    busy,
    logoutError: error,
    notice,
    login: (result) => {
      clearError()
      setNotice('')
      setOverride(result)
    },
    logout: () => run(() => api('/auth/logout', { method: 'POST' }), () => setOverride(null)),
    passwordChanged: () => {
      setNotice('Đã đổi mật khẩu thành công. Vui lòng đăng nhập lại bằng mật khẩu mới.')
      setOverride(null)
    },
  }
}

function PasswordInput({
  label,
  name,
  autoComplete,
  minLength,
  maxLength = 256,
  required = true,
  disabled = false,
  placeholder,
  helperText,
  error,
  value,
  onChange,
}) {
  const [visible, setVisible] = useState(false)
  const id = useId()
  const hintId = helperText ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const describedBy = [errorId, hintId].filter(Boolean).join(' ') || undefined
  const controlledProps = value !== undefined ? { value, onChange } : {}

  return (
    <div className="field ds-field">
      <label htmlFor={id} className="field-label ds-field-label">
        {label}
        {required && <span className="ds-required" aria-hidden="true"> *</span>}
      </label>
      <div className="cc-password-wrap">
        <input
          id={id}
          name={name}
          type={visible ? 'text' : 'password'}
          className="input ds-input cc-password-input"
          autoComplete={autoComplete}
          minLength={minLength}
          maxLength={maxLength}
          required={required}
          disabled={disabled}
          placeholder={placeholder}
          aria-invalid={Boolean(error) || undefined}
          aria-describedby={describedBy}
          {...controlledProps}
        />
        <button
          type="button"
          className="cc-password-toggle"
          disabled={disabled}
          aria-label={visible ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
          aria-pressed={visible}
          onClick={() => setVisible((value) => !value)}
        >
          {visible ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
        </button>
      </div>
      {error && <p id={errorId} className="field-error ds-field-error" role="alert">{error}</p>}
      {!error && helperText && <p id={hintId} className="ds-field-hint">{helperText}</p>}
    </div>
  )
}

export function PasswordEditor({ onClose, onChanged }) {
  const { busy, error, run, clearError } = useAction()
  const [mismatch, setMismatch] = useState(false)

  function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const current_password = form.get('current_password')
    const new_password = form.get('new_password')
    if (new_password !== form.get('confirm_password')) {
      setMismatch(true)
      return
    }
    run(() => api('/auth/password', { method: 'PUT', body: { current_password, new_password } }), onChanged)
  }

  return (
    <Modal
      title="Đổi mật khẩu"
      description="Tối thiểu 12 ký tự. Phiên hiện tại sẽ đăng xuất sau khi lưu để đảm bảo an toàn."
      onClose={onClose}
      busy={busy}
      size="sm"
    >
      <form
        className="dialog-body edit-form"
        onSubmit={submit}
        onChange={() => {
          clearError()
          setMismatch(false)
        }}
      >
        <PasswordInput
          label="Mật khẩu hiện tại"
          name="current_password"
          autoComplete="current-password"
          disabled={busy}
          error={error?.fields?.current_password}
        />
        <PasswordInput
          label="Mật khẩu mới"
          name="new_password"
          autoComplete="new-password"
          minLength={12}
          disabled={busy}
          helperText="Sử dụng ít nhất 12 ký tự."
          error={error?.fields?.new_password}
        />
        <PasswordInput
          label="Nhập lại mật khẩu mới"
          name="confirm_password"
          autoComplete="new-password"
          minLength={12}
          disabled={busy}
          error={mismatch ? 'Hai mật khẩu mới không khớp.' : undefined}
        />
        {error && <ErrorState>{error.message}</ErrorState>}
        <div className="dialog-actions">
          <Button variant="secondary" disabled={busy} onClick={onClose}>Hủy</Button>
          <Button type="submit" loading={busy}>Lưu mật khẩu</Button>
        </div>
      </form>
    </Modal>
  )
}

export function AuthForm({ mode, onLogin, sessionNotice }) {
  const status = useQuery('/auth/status')
  const { busy, error, run, clearError } = useAction()
  const [notice, setNotice] = useState('')
  const [registrationStatus, setRegistrationStatus] = useState('')
  const [loginUsername, setLoginUsername] = useState('')
  const [loginPassword, setLoginPassword] = useState('')
  const userTouchedLoginRef = useRef(false)
  const demoAppliedRef = useRef(false)
  const { title, description, button } = actions[mode]
  const configured = status.data?.configured
  const disabled = busy || configured === false

  // Reset autofill guards cleanly when returning to the login tab
  useEffect(() => {
    if (mode === 'login') {
      userTouchedLoginRef.current = false
      demoAppliedRef.current = false
    }
  }, [mode])

  // Auto-fill isolated Demo Account credentials on login screen without cookies, localStorage, or password manager.
  // Never overwrites user input once edited, and never auto-submits.
  useEffect(() => {
    if (mode !== 'login') return
    const demo = status.data?.demo_autofill
    if (!demo?.enabled || !demo.username || !demo.password) return
    if (userTouchedLoginRef.current || demoAppliedRef.current) return
    setLoginUsername(demo.username)
    setLoginPassword(demo.password)
    demoAppliedRef.current = true
  }, [mode, status.data])

  function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    const body = Object.fromEntries(new FormData(form))
    run(() => api(`/auth/${mode}`, { method: 'POST', body }), (result) => {
      if (mode === 'login') {
        onLogin(result)
      } else if (mode === 'registration-status') {
        const messages = {
          pending: 'Tài khoản đang chờ Quản trị viên xác minh và phê duyệt.',
          active: 'Tài khoản đã được duyệt và đang hoạt động. Bạn có thể đăng nhập ngay bằng mật khẩu đã đăng ký.',
          rejected: 'Đăng ký đã bị từ chối.',
          disabled: 'Tài khoản đã bị vô hiệu hóa. Vui lòng liên hệ nhà trường.',
        }
        setRegistrationStatus(result.status)
        setNotice(`${messages[result.status] || 'Liên hệ nhà trường để kiểm tra.'}${result.reason ? ` Lý do: ${result.reason}` : ''}`)
        form.elements.password.value = ''
      } else {
        form.reset()
        setNotice(
          mode === 'register'
            ? 'Đã gửi đăng ký thành công. Tài khoản đang CHỜ DUYỆT. Sau khi Quản trị viên xác minh và kích hoạt, bạn có thể đăng nhập ngay.'
            : '',
        )
      }
    })
  }

  const regStatusMeta = statusToneMap[registrationStatus] ?? { tone: 'warning', label: registrationStatus }

  return (
    <AuthLayout>
      <Card className="cc-auth-card" padding="lg">
        <nav className="cc-auth-tabs" aria-label="Chế độ xác thực">
          <NavLink to="/dang-nhap" className={({ isActive }) => `cc-auth-tab ${isActive || mode === 'login' ? 'cc-auth-tab--active' : ''}`.trim()}>
            Đăng nhập
          </NavLink>
          <NavLink to="/dang-ky" className={({ isActive }) => `cc-auth-tab ${isActive ? 'cc-auth-tab--active' : ''}`.trim()}>
            Đăng ký SV
          </NavLink>
          <NavLink to="/trang-thai-dang-ky" className={({ isActive }) => `cc-auth-tab ${isActive || mode === 'registration-status' ? 'cc-auth-tab--active' : ''}`.trim()}>
            Trạng thái
          </NavLink>
        </nav>

        <header className="cc-auth-card-head">
          <h2>{title}</h2>
          <p>{description}</p>
        </header>

        <form
          className="cc-auth-form"
          onSubmit={submit}
          onChange={() => {
            setNotice('')
            setRegistrationStatus('')
            clearError()
          }}
        >
          {status.loading && <Loading>Đang kiểm tra cấu hình hệ thống…</Loading>}

          {configured === false && (
            <Alert
              tone="warning"
              title="Chưa khởi tạo tài khoản quản trị"
              action={
                <Button variant="secondary" size="sm" leftIcon={RefreshCw} onClick={status.refresh}>
                  Kiểm tra lại
                </Button>
              }
            >
              <p>Quản trị viên mở PowerShell tại thư mục dự án Attendix và chạy lệnh sau để đặt mật khẩu ban đầu:</p>
              <div className="cc-setup-cmd">
                <Terminal size={14} aria-hidden="true" />
                <code>{setupCommand}</code>
              </div>
            </Alert>
          )}

          {mode === 'register' && (
            <>
              <Input
                label="Mã sinh viên"
                name="student_code"
                placeholder="Ví dụ: SV240101"
                maxLength={30}
                required
                disabled={disabled}
                error={error?.fields?.student_code}
              />
              <Input
                label="Họ và tên"
                name="full_name"
                placeholder="Nhập đầy đủ họ và tên"
                autoComplete="name"
                maxLength={150}
                required
                disabled={disabled}
                error={error?.fields?.full_name}
              />
            </>
          )}

          {mode === 'login' ? (
            <Input
              key="login-username"
              label="Tên đăng nhập hoặc Email"
              name="username"
              placeholder="Nhập tên đăng nhập hoặc email sinh viên"
              autoComplete="username"
              maxLength={254}
              required
              disabled={disabled}
              value={loginUsername}
              onChange={(event) => {
                userTouchedLoginRef.current = true
                setLoginUsername(event.target.value)
              }}
              error={error?.fields?.username}
            />
          ) : (
            <Input
              key={`${mode}-email`}
              label="Email"
              name="email"
              type="email"
              placeholder="sinhvien@campus.edu.vn"
              autoComplete="email"
              maxLength={254}
              required
              disabled={disabled}
              error={error?.fields?.email}
            />
          )}

          <PasswordInput
            key={`${mode}-password`}
            label="Mật khẩu"
            name="password"
            placeholder={mode === 'register' ? 'Tối thiểu 12 ký tự' : 'Nhập mật khẩu'}
            autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
            minLength={mode === 'register' ? 12 : 1}
            disabled={disabled}
            value={mode === 'login' ? loginPassword : undefined}
            onChange={
              mode === 'login'
                ? (event) => {
                    userTouchedLoginRef.current = true
                    setLoginPassword(event.target.value)
                  }
                : undefined
            }
            helperText={mode === 'register' ? 'Mật khẩu cần có ít nhất 12 ký tự.' : undefined}
            error={error?.fields?.password}
          />

          {mode === 'registration-status' && notice && (
            <div className="cc-reg-status-box" role="status">
              <StatusBadge tone={regStatusMeta.tone}>{regStatusMeta.label}</StatusBadge>
              <p>{notice}</p>
            </div>
          )}

          {mode !== 'registration-status' && (notice || (mode === 'login' && sessionNotice)) && (
            <Alert tone="success">{notice || sessionNotice}</Alert>
          )}

          {error && <ErrorState>{error.message}</ErrorState>}

          <Button
            type="submit"
            size="lg"
            className="cc-auth-submit"
            leftIcon={LockKeyhole}
            loading={busy}
            disabled={disabled || status.loading}
          >
            {button}
          </Button>
        </form>
      </Card>
    </AuthLayout>
  )
}
