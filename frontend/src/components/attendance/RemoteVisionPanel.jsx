import { memo, useEffect, useState } from 'react'
import QRCode from 'qrcode'
import {
  Check,
  Copy,
  Laptop,
  QrCode,
  RefreshCw,
  ShieldAlert,
  Smartphone,
  Tablet,
  Unplug,
  Wifi,
  X,
} from 'lucide-react'
import {
  DEVICE_CATEGORY_LABELS,
  REMOTE_STATUS_META,
  buildPairingJoinUrl,
  formatPairingCode,
} from '../../utils/remote-vision.js'
import { Alert, Badge, Button, Dialog, ErrorState, StatusBadge, useToast } from '../ui/index.js'

function DeviceIcon({ category, size = 18 }) {
  if (category === 'phone') return <Smartphone size={size} aria-hidden="true" />
  if (category === 'tablet') return <Tablet size={size} aria-hidden="true" />
  return <Laptop size={size} aria-hidden="true" />
}

function CountdownBadge({ expiresAt }) {
  const [remaining, setRemaining] = useState(() => {
    const ms = Date.parse(expiresAt) - Date.now()
    return Number.isFinite(ms) ? Math.max(0, Math.ceil(ms / 1000)) : 0
  })

  useEffect(() => {
    const update = () => {
      const ms = Date.parse(expiresAt) - Date.now()
      setRemaining(Number.isFinite(ms) ? Math.max(0, Math.ceil(ms / 1000)) : 0)
    }
    update()
    const id = window.setInterval(update, 1000)
    return () => window.clearInterval(id)
  }, [expiresAt])

  const mins = String(Math.floor(remaining / 60)).padStart(2, '0')
  const secs = String(remaining % 60).padStart(2, '0')
  return (
    <Badge tone={remaining <= 30 ? 'danger' : 'neutral'} size="sm">
      {remaining > 0 ? `Hết hạn sau ${mins}:${secs}` : 'Đã hết hạn'}
    </Badge>
  )
}

export const RemoteVisionPanel = memo(function RemoteVisionPanel({
  open,
  onClose,
  remote,
  onUseRemoteSource,
}) {
  const toast = useToast()
  const [qrDataUrl, setQrDataUrl] = useState('')
  const [copied, setCopied] = useState(false)
  const [confirmReplace, setConfirmReplace] = useState(false)

  const joinUrl = remote.qrToken ? buildPairingJoinUrl(remote.qrToken) : ''

  useEffect(() => {
    let active = true
    if (!joinUrl) {
      setQrDataUrl('')
      return undefined
    }
    QRCode.toDataURL(joinUrl, {
      width: 224,
      margin: 2,
      errorCorrectionLevel: 'M',
      color: { dark: '#101114', light: '#FFFFFF' },
    })
      .then((url) => {
        if (active) setQrDataUrl(url)
      })
      .catch(() => {
        if (active) setQrDataUrl('')
      })
    return () => {
      active = false
    }
  }, [joinUrl])

  const statusMeta = REMOTE_STATUS_META[remote.status] || REMOTE_STATUS_META.idle
  const hasActiveDevice = ['approved', 'connecting', 'connected', 'reconnecting'].includes(remote.status)
  const isRequested = remote.status === 'requested'
  const isPending = remote.status === 'pending' && Boolean(remote.qrToken)

  async function handleCopyLink() {
    if (!joinUrl) return
    try {
      await navigator.clipboard.writeText(joinUrl)
      setCopied(true)
      toast.success('Đã sao chép liên kết ghép nối camera từ xa.')
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.info('Không thể tự sao chép; hãy quét QR hoặc nhập mã 6 chữ số.')
    }
  }

  async function handleGenerate(replaceExisting = false) {
    setConfirmReplace(false)
    try {
      await remote.createPairing({ replaceExisting })
    } catch {
      // Error surfaced via remote.error
    }
  }

  if (!open) return null

  return (
    <Dialog
      onClose={onClose}
      title="Attendix Remote Vision — Kết nối camera từ xa"
      description="Dùng camera điện thoại, máy tính bảng hoặc laptop khác để truyền video trực tiếp qua WebRTC vào hệ thống điểm danh AI."
      size="md"
    >
      <div className="cc-rv-panel">
        <div className="cc-rv-panel-status">
          <StatusBadge tone={statusMeta.tone}>{statusMeta.label}</StatusBadge>
          {remote.config.turnConfigured ? (
            <Badge tone="success" size="sm">
              {remote.config.turnProvider === 'cloudflare'
                ? 'Cloudflare TURN sẵn sàng'
                : 'Hỗ trợ TURN relay'}
            </Badge>
          ) : (
            <Badge tone="warning" size="sm">Chỉ STUN (cùng mạng Wi-Fi)</Badge>
          )}
        </div>

        {!remote.config.turnConfigured && (
          <Alert tone="info">
            Hệ thống chưa cấu hình TURN relay. Kết nối hoạt động tối ưu khi điện thoại và máy giảng viên dùng cùng mạng Wi-Fi; kết nối khác mạng/4G cần cấu hình Cloudflare TURN (miễn phí 1.000 GB/tháng) hoặc máy chủ TURN trên Railway.
          </Alert>
        )}

        {remote.error && <ErrorState>{remote.error}</ErrorState>}

        {isRequested && remote.pairing && (
          <div className="cc-rv-approval-card" role="region" aria-label="Yêu cầu phê duyệt thiết bị">
            <div className="cc-rv-approval-head">
              <span className="cc-rv-icon-circle">
                <DeviceIcon category={remote.pairing.device_category} />
              </span>
              <div>
                <strong>{remote.pairing.device_label || 'Thiết bị camera'}</strong>
                <span>
                  {DEVICE_CATEGORY_LABELS[remote.pairing.device_category] || 'Thiết bị camera'} · Đang chờ phê duyệt
                </span>
              </div>
            </div>
            <p className="cc-rv-approval-note">
              Tên thiết bị do máy gửi tự khai báo, không phải xác minh danh tính. Chỉ chấp nhận nếu bạn vừa quét mã hoặc nhập mã trên thiết bị của mình.
            </p>
            <div className="cc-rv-approval-actions">
              <Button
                leftIcon={Check}
                loading={remote.busy}
                onClick={async () => {
                  await remote.approve()
                  onUseRemoteSource?.()
                }}
              >
                Chấp nhận thiết bị
              </Button>
              <Button variant="danger" leftIcon={X} disabled={remote.busy} onClick={remote.reject}>
                Từ chối
              </Button>
            </div>
          </div>
        )}

        {isPending && (
          <div className="cc-rv-qr-grid">
            <div className="cc-rv-qr-box">
              {qrDataUrl ? (
                <img src={qrDataUrl} alt="Mã QR ghép nối Attendix Remote Vision" width={200} height={200} />
              ) : (
                <div className="cc-rv-qr-placeholder">
                  <QrCode size={42} aria-hidden="true" />
                </div>
              )}
            </div>
            <div className="cc-rv-code-col">
              <span className="cc-rv-strip-label">Mã kết nối 6 chữ số (dùng một lần)</span>
              <strong className="cc-rv-big-code" aria-label={`Mã kết nối ${remote.pairingCode}`}>
                {formatPairingCode(remote.pairingCode)}
              </strong>
              {remote.pairing?.expires_at && <CountdownBadge expiresAt={remote.pairing.expires_at} />}
              <p className="cc-rv-code-hint">
                Quét mã QR bằng camera điện thoại hoặc mở đường dẫn <code>/remote-camera/join</code> và nhập mã 6 chữ số trên.
              </p>
              <div className="cc-rv-code-actions">
                <Button variant="secondary" size="sm" leftIcon={copied ? Check : Copy} onClick={handleCopyLink}>
                  {copied ? 'Đã sao chép' : 'Sao chép link'}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={RefreshCw}
                  loading={remote.busy}
                  onClick={() => handleGenerate(false)}
                >
                  Tạo mã mới
                </Button>
              </div>
            </div>
          </div>
        )}

        {hasActiveDevice && remote.pairing && (
          <div className="cc-rv-device-card">
            <div className="cc-rv-approval-head">
              <span className="cc-rv-icon-circle cc-rv-icon-circle--success">
                <DeviceIcon category={remote.pairing.device_category} />
              </span>
              <div>
                <strong>{remote.pairing.device_label || 'Camera từ xa'}</strong>
                <span>
                  {DEVICE_CATEGORY_LABELS[remote.pairing.device_category] || 'Thiết bị'}
                  {remote.pairing.active_camera_facing
                    ? ` · ${remote.pairing.active_camera_facing === 'user' ? 'Camera trước' : 'Camera sau'}`
                    : ''}
                </span>
              </div>
            </div>

            {remote.stats && (
              <div className="cc-rv-stats-row" aria-label="Thông số WebRTC đo thực tế">
                {remote.stats.fps !== null && (
                  <span className="cc-rv-stat-chip">{remote.stats.fps} FPS</span>
                )}
                {remote.stats.bitrateKbps !== null && (
                  <span className="cc-rv-stat-chip">{remote.stats.bitrateKbps} kbps</span>
                )}
                {remote.stats.rttMs !== null && (
                  <span className="cc-rv-stat-chip">RTT {remote.stats.rttMs}ms</span>
                )}
                {remote.stats.candidateType && (
                  <span className="cc-rv-stat-chip">
                    {remote.stats.candidateType === 'relay' ? 'TURN Relay' : 'P2P Trực tiếp'}
                  </span>
                )}
              </div>
            )}

            <div className="cc-rv-approval-actions">
              {remote.status === 'connected' && (
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={RefreshCw}
                  loading={remote.switchingCamera}
                  onClick={remote.requestSwitchCamera}
                >
                  Đổi camera từ xa
                </Button>
              )}
              <Button
                variant="secondary"
                size="sm"
                leftIcon={QrCode}
                disabled={remote.busy}
                onClick={() => setConfirmReplace(true)}
              >
                Đổi thiết bị khác
              </Button>
              <Button
                variant="danger"
                size="sm"
                leftIcon={Unplug}
                loading={remote.busy}
                onClick={remote.disconnect}
              >
                Ngắt kết nối
              </Button>
            </div>

            {confirmReplace && (
              <div className="cc-rv-replace-confirm">
                <span className="cc-meta-inline">
                  <ShieldAlert size={15} aria-hidden="true" />
                  Tạo mã mới sẽ thu hồi và ngắt kết nối thiết bị hiện tại?
                </span>
                <div className="cc-rv-approval-actions">
                  <Button variant="danger" size="sm" loading={remote.busy} onClick={() => handleGenerate(true)}>
                    Thu hồi & Tạo mã mới
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => setConfirmReplace(false)}>
                    Hủy
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {!isPending && !isRequested && !hasActiveDevice && (
          <div className="cc-rv-empty-launch">
            <p>
              Mỗi phiên điểm danh hỗ trợ <strong>một camera từ xa</strong> tại một thời điểm. Mã QR và mã 6 số chỉ dùng một lần và tự hết hạn sau {Math.round((remote.config.pairingTtlSeconds || 300) / 60)} phút.
            </p>
            <Button leftIcon={Wifi} loading={remote.busy} onClick={() => handleGenerate(false)}>
              Tạo mã QR & Mã ghép nối
            </Button>
          </div>
        )}
      </div>
    </Dialog>
  )
})
