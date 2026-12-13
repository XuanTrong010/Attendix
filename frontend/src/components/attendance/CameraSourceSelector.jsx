import { memo, useEffect, useState } from 'react'
import QRCode from 'qrcode'
import {
  Check,
  ChevronDown,
  ChevronUp,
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
import { Alert, Badge, Button, ErrorState, StatusBadge, useToast } from '../ui/index.js'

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

export const CameraSourceSelector = memo(function CameraSourceSelector({
  active,
  busy,
  sourceType,
  onSelectSource,
  remote,
  onDisconnectRemote,
}) {
  const toast = useToast()
  const [qrDataUrl, setQrDataUrl] = useState('')
  const [copied, setCopied] = useState(false)
  const [confirmReplace, setConfirmReplace] = useState(false)
  const [manageExpanded, setManageExpanded] = useState(false)

  const joinUrl = remote.qrToken ? buildPairingJoinUrl(remote.qrToken) : ''

  useEffect(() => {
    let mounted = true
    if (!joinUrl) {
      setQrDataUrl('')
      return undefined
    }
    QRCode.toDataURL(joinUrl, {
      width: 216,
      margin: 2,
      errorCorrectionLevel: 'M',
      color: { dark: '#101114', light: '#FFFFFF' },
    })
      .then((url) => {
        if (mounted) setQrDataUrl(url)
      })
      .catch(() => {
        if (mounted) setQrDataUrl('')
      })
    return () => {
      mounted = false
    }
  }, [joinUrl])

  // Auto-collapse manage drawer once video starts streaming so 70%+ goes to live camera
  useEffect(() => {
    if (remote.status === 'connected' && remote.remoteStream) {
      setManageExpanded(false)
    }
  }, [remote.remoteStream, remote.status])

  if (!active) return null

  const statusMeta = REMOTE_STATUS_META[remote.status] || REMOTE_STATUS_META.idle
  const hasActiveDevice = ['approved', 'connecting', 'connected', 'reconnecting'].includes(remote.status)
  const isRequested = remote.status === 'requested'
  const isPending = remote.status === 'pending' && Boolean(remote.qrToken)
  const isStreaming = remote.status === 'connected' && Boolean(remote.remoteStream)
  const showInlineWorkspace =
    sourceType === 'remote' &&
    (!isStreaming || manageExpanded || isRequested || confirmReplace)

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
      // Surfaced via remote.error
    }
  }

  return (
    <section className="cc-rv-selector-shell" aria-label="Chọn nguồn camera điểm danh">
      <div className="cc-rv-selector-top">
        <div className="cc-rv-source-tabs" role="radiogroup" aria-label="Nguồn video điểm danh">
          <button
            type="button"
            role="radio"
            aria-checked={sourceType === 'local'}
            className={`cc-rv-source-tab ${sourceType === 'local' ? 'cc-rv-source-tab--active' : ''}`.trim()}
            disabled={busy}
            onClick={() => onSelectSource('local')}
          >
            <Laptop size={15} aria-hidden="true" />
            <span>Camera máy tính</span>
          </button>
          <button
            type="button"
            role="radio"
            aria-checked={sourceType === 'remote'}
            className={`cc-rv-source-tab ${sourceType === 'remote' ? 'cc-rv-source-tab--active' : ''}`.trim()}
            disabled={busy}
            onClick={() => onSelectSource('remote')}
          >
            <Smartphone size={15} aria-hidden="true" />
            <span>Camera từ xa</span>
            {isRequested && <span className="cc-rv-dot-alert" aria-label="Có thiết bị chờ phê duyệt" />}
          </button>
        </div>

        <div className="cc-rv-source-actions">
          {!remote.config.loading && !remote.config.enabled ? (
            <StatusBadge tone="neutral" size="sm">Remote Vision chưa kích hoạt</StatusBadge>
          ) : remote.status !== 'idle' ? (
            <StatusBadge tone={statusMeta.tone} size="sm">
              {remote.pairing?.device_label && isStreaming ? remote.pairing.device_label : statusMeta.label}
            </StatusBadge>
          ) : (
            <Badge tone={remote.config.turnConfigured ? 'success' : 'neutral'} size="sm">
              {remote.config.turnConfigured
                ? remote.config.turnProvider === 'cloudflare'
                  ? 'Cloudflare TURN'
                  : 'TURN sẵn sàng'
                : 'STUN · Cùng Wi-Fi'}
            </Badge>
          )}

          {sourceType === 'local' && isRequested && (
            <Button
              size="sm"
              leftIcon={QrCode}
              onClick={() => onSelectSource('remote')}
            >
              Phê duyệt thiết bị
            </Button>
          )}

          {sourceType === 'remote' && isStreaming && (
            <>
              <Button
                variant="secondary"
                size="sm"
                leftIcon={RefreshCw}
                loading={remote.switchingCamera}
                onClick={remote.requestSwitchCamera}
                title="Đổi camera trước/sau trên thiết bị từ xa"
              >
                Đổi camera
              </Button>
              <Button
                variant="ghost"
                size="sm"
                leftIcon={manageExpanded ? ChevronUp : ChevronDown}
                onClick={() => setManageExpanded((v) => !v)}
              >
                {manageExpanded ? 'Thu gọn' : 'Quản lý'}
              </Button>
              <Button
                variant="danger"
                size="sm"
                leftIcon={Unplug}
                disabled={busy || remote.busy}
                onClick={onDisconnectRemote}
              >
                Ngắt kết nối
              </Button>
            </>
          )}
        </div>
      </div>

      {showInlineWorkspace && (
        <div className="cc-rv-inline-body" role="region" aria-label="Bảng ghép nối Camera từ xa">
          {remote.config.loading ? (
            <p className="cc-rv-inline-note">Đang kiểm tra cấu hình Remote Vision trên máy chủ…</p>
          ) : !remote.config.enabled ? (
            <Alert tone="warning" title="Tính năng Camera từ xa hiện chưa được kích hoạt">
              Máy chủ đang đặt cờ <code>REMOTE_VISION_ENABLED=false</code>. Giảng viên vẫn có thể sử dụng <strong>Camera máy tính</strong> bình thường hoặc yêu cầu quản trị viên bật Remote Vision trong cấu hình Railway.
            </Alert>
          ) : (
            <>
              <div className="cc-rv-panel-status">
                <div className="cc-rv-inline-heading">
                  <strong>Attendix Remote Vision V2</strong>
                  <StatusBadge tone={statusMeta.tone} size="sm">{statusMeta.label}</StatusBadge>
                </div>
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
                  Chưa cấu hình TURN relay. Kết nối WebRTC hoạt động trực tiếp khi điện thoại và máy giảng viên dùng cùng mạng Wi-Fi; kết nối khác mạng/4G cần cấu hình Cloudflare TURN miễn phí trên Railway.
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
                      onClick={() => remote.approve()}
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
                      <img src={qrDataUrl} alt="Mã QR ghép nối camera từ xa Attendix" width="200" height="200" />
                    ) : (
                      <div className="cc-rv-qr-placeholder">
                        <QrCode size={48} aria-hidden="true" />
                      </div>
                    )}
                  </div>

                  <div className="cc-rv-code-col">
                    <span className="cc-rv-strip-label">Mã kết nối 6 chữ số (dùng một lần)</span>
                    <strong className="cc-rv-big-code" aria-label={`Mã ghép nối ${remote.pairingCode}`}>
                      {formatPairingCode(remote.pairingCode)}
                    </strong>
                    {remote.pairing?.expires_at && <CountdownBadge expiresAt={remote.pairing.expires_at} />}
                    <p className="cc-rv-code-hint">
                      Quét mã QR bằng camera điện thoại hoặc mở <code>/remote-camera/join</code> và nhập mã 6 chữ số trên.
                    </p>
                    <div className="cc-rv-code-actions">
                      <Button variant="secondary" size="sm" leftIcon={copied ? Check : Copy} onClick={handleCopyLink}>
                        {copied ? 'Đã sao chép link' : 'Sao chép link'}
                      </Button>
                      <Button variant="ghost" size="sm" leftIcon={RefreshCw} loading={remote.busy} onClick={() => handleGenerate(false)}>
                        Tạo mã mới
                      </Button>
                    </div>
                  </div>
                </div>
              )}

              {hasActiveDevice && remote.pairing && (
                <div className="cc-rv-device-card">
                  <div className="cc-rv-approval-head">
                    <span className="cc-rv-icon-circle cc-rv-icon-circle--active">
                      <DeviceIcon category={remote.pairing.device_category} />
                    </span>
                    <div>
                      <strong>{remote.pairing.device_label || 'Thiết bị từ xa'}</strong>
                      <span>
                        {remote.status === 'approved'
                          ? 'Đã phê duyệt — Hãy bấm Bật camera trên thiết bị gửi để bắt đầu truyền video'
                          : remote.status === 'connecting'
                            ? 'Đang thiết lập kết nối WebRTC…'
                            : remote.status === 'reconnecting'
                              ? 'Đang tự động kết nối lại…'
                              : `Đang truyền video (${remote.pairing.active_camera_facing === 'user' ? 'Camera trước' : 'Camera sau'})`}
                      </span>
                    </div>
                  </div>

                  {remote.stats && (
                    <div className="cc-rv-stats-row">
                      {remote.stats.width && remote.stats.height && (
                        <span>{remote.stats.width}×{remote.stats.height}</span>
                      )}
                      {remote.stats.fps != null && <span>{remote.stats.fps} FPS</span>}
                      {remote.stats.rttMs != null && <span>RTT {remote.stats.rttMs}ms</span>}
                      {remote.stats.bitrateKbps != null && <span>{remote.stats.bitrateKbps} kbps</span>}
                      {remote.stats.candidateType && (
                        <span>{remote.stats.candidateType === 'relay' ? 'TURN Relay' : 'Trực tiếp (P2P)'}</span>
                      )}
                    </div>
                  )}

                  {confirmReplace ? (
                    <Alert tone="warning" title="Thay thế thiết bị camera hiện tại?">
                      Thiết bị đang kết nối sẽ bị ngắt ngay lập tức để tạo mã QR mới.
                      <div className="cc-rv-approval-actions" style={{ marginTop: 8 }}>
                        <Button size="sm" variant="danger" loading={remote.busy} onClick={() => handleGenerate(true)}>
                          Xác nhận thay thế
                        </Button>
                        <Button size="sm" variant="secondary" onClick={() => setConfirmReplace(false)}>
                          Hủy
                        </Button>
                      </div>
                    </Alert>
                  ) : (
                    <div className="cc-rv-approval-actions">
                      {remote.status === 'connected' && (
                        <Button
                          variant="secondary"
                          size="sm"
                          leftIcon={RefreshCw}
                          loading={remote.switchingCamera}
                          onClick={remote.requestSwitchCamera}
                        >
                          Đổi camera trước/sau
                        </Button>
                      )}
                      <Button variant="secondary" size="sm" leftIcon={QrCode} onClick={() => setConfirmReplace(true)}>
                        Tạo mã mới
                      </Button>
                      <Button variant="danger" size="sm" leftIcon={Unplug} loading={remote.busy} onClick={onDisconnectRemote}>
                        Ngắt kết nối
                      </Button>
                    </div>
                  )}
                </div>
              )}

              {!isPending && !isRequested && !hasActiveDevice && (
                <div className="cc-rv-empty-card">
                  <p>
                    Dùng camera điện thoại, tablet hoặc laptop khác để truyền video trực tiếp qua WebRTC vào pipeline nhận diện khuôn mặt AI. Mã QR và mã 6 số chỉ dùng một lần, tự hết hạn sau 5 phút.
                  </p>
                  <Button leftIcon={Wifi} loading={remote.busy} onClick={() => handleGenerate(false)}>
                    Tạo mã kết nối
                  </Button>
                </div>
              )}
            </>
          )}

          {remote.config.enabled && (
            <div className="cc-rv-security-footer">
              <ShieldAlert size={14} aria-hidden="true" />
              <span>Chỉ truyền video (không thu âm, không lưu video). Thiết bị gửi không có quyền xem danh sách sinh viên và tự ngắt khi kết thúc buổi học.</span>
            </div>
          )}
        </div>
      )}
    </section>
  )
})
