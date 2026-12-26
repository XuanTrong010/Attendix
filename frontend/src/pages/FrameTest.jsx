import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, Camera, CameraOff, ScanFace, ShieldCheck, Sparkles } from 'lucide-react'
import { api, apiPath } from '../api.js'
import { PageHeader, QueryState } from '../components/management.jsx'
import {
  Alert,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  Select,
  SkeletonText,
  StatusBadge,
  Table,
  buttonClass,
} from '../components/ui/index.js'
import { useAction, useQuery } from '../hooks/remote.js'
import {
  CHALLENGE_ACTION_OPTIONS,
  formatReasonCode,
  getLivenessMeta,
} from '../utils/liveness.js'

function FramePreview({ file, result }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const source = URL.createObjectURL(file)
    setUrl(source)
    return () => URL.revokeObjectURL(source)
  }, [file])

  return (
    <figure className="frame-visual">
      {url && <img src={url} alt="Frame đang kiểm thử" />}
      {result?.faces.map(({ bounding_box: box, status, liveness }, index) => {
        const boxClass =
          liveness?.status === 'SUSPECTED_SPOOF'
            ? 'frame-box--spoof'
            : `frame-box--${status}`
        return (
          <span
            key={index}
            aria-hidden="true"
            className={`frame-box ${boxClass}`}
            style={{
              left: `${(100 * box.x) / result.image_width}%`,
              top: `${(100 * box.y) / result.image_height}%`,
              width: `${(100 * box.width) / result.image_width}%`,
              height: `${(100 * box.height) / result.image_height}%`,
            }}
          >
            <span>{index + 1}</span>
          </span>
        )
      })}
    </figure>
  )
}

function LiveLivenessTester() {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const timerRef = useRef(null)
  const frameIdRef = useRef(0)
  const [running, setRunning] = useState(false)
  const [actionChoice, setActionChoice] = useState('')
  const [challenge, setChallenge] = useState(null)
  const [liveResult, setLiveResult] = useState(null)
  const [error, setError] = useState('')
  const [busyChallenge, setBusyChallenge] = useState(false)

  const stopCamera = useCallback(() => {
    if (timerRef.current) {
      window.clearTimeout(timerRef.current)
      timerRef.current = null
    }
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
    setRunning(false)
  }, [])

  useEffect(() => () => stopCamera(), [stopCamera])

  const pollFrame = useCallback(async (reset = false) => {
    const video = videoRef.current
    if (!streamRef.current || !video) return
    if (video.readyState < 2 || !video.videoWidth || !video.videoHeight) {
      timerRef.current = window.setTimeout(() => pollFrame(reset), 350)
      return
    }
    const canvas = document.createElement('canvas')
    const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight))
    canvas.width = Math.max(1, Math.round(video.videoWidth * scale))
    canvas.height = Math.max(1, Math.round(video.videoHeight * scale))
    const ctx = canvas.getContext('2d')
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.78))
    if (!blob || !streamRef.current) return

    const body = new FormData()
    body.set('frame', blob, 'live-test.jpg')
    frameIdRef.current += 1
    try {
      const data = await api(
        apiPath('/liveness/test-frame', { frame_id: frameIdRef.current, reset }),
        { method: 'POST', body },
      )
      if (streamRef.current) {
        setLiveResult(data)
        setError('')
        const ch = data.faces?.[0]?.liveness?.challenge
        if (ch) setChallenge(ch)
      }
    } catch (err) {
      if (streamRef.current) setError(err.message || 'Lỗi kiểm thử frame camera.')
    }
    if (streamRef.current) {
      timerRef.current = window.setTimeout(() => pollFrame(false), 650)
    }
  }, [])

  async function startCamera() {
    setError('')
    setLiveResult(null)
    setChallenge(null)
    frameIdRef.current = 0
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Trình duyệt không hỗ trợ mở camera trực tiếp.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 } },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play().catch(() => {})
      }
      setRunning(true)
      timerRef.current = window.setTimeout(() => pollFrame(true), 350)
    } catch {
      setError('Không thể mở camera (kiểm tra quyền camera của trình duyệt).')
    }
  }

  async function requestChallenge() {
    setBusyChallenge(true)
    setError('')
    try {
      const data = await api('/liveness/test-challenge', {
        method: 'POST',
        body: { action: actionChoice || null, reset: false },
      })
      setChallenge(data)
    } catch (err) {
      setError(err.message || 'Không tạo được thử thách Active Liveness.')
    } finally {
      setBusyChallenge(false)
    }
  }

  const face = liveResult?.faces?.[0]
  const lv = face?.liveness
  const lvMeta = getLivenessMeta(lv?.status)

  return (
    <Card>
      <CardHeader
        title="Kiểm thử Camera trực tiếp (Active Liveness · Chớp mắt · Chuyển động đầu)"
        description="Kiểm tra chuỗi frame trực tiếp theo thời gian thực. Hoàn toàn không ghi dữ liệu điểm danh hay lưu video."
      />
      <CardBody className="edit-form">
        <div className="cc-liveness-test-controls">
          {!running ? (
            <Button leftIcon={Camera} onClick={startCamera}>
              Mở camera kiểm thử
            </Button>
          ) : (
            <Button variant="secondary" leftIcon={CameraOff} onClick={stopCamera}>
              Dừng camera
            </Button>
          )}
          <Select
            label="Chọn thử thách"
            showLabel={false}
            value={actionChoice}
            disabled={!running || busyChallenge}
            onChange={(event) => setActionChoice(event.target.value)}
            options={CHALLENGE_ACTION_OPTIONS}
          />
          <Button
            variant="secondary"
            leftIcon={Sparkles}
            disabled={!running}
            loading={busyChallenge}
            onClick={requestChallenge}
          >
            Phát thử thách chủ động
          </Button>
        </div>

        {error && <ErrorState>{error}</ErrorState>}

        <div className="cc-liveness-live-grid">
          <div className="cc-liveness-live-stage">
            <video ref={videoRef} playsInline muted className="cc-liveness-live-video" />
            {!running && (
              <div className="cc-liveness-live-placeholder">
                <Camera size={24} aria-hidden="true" />
                <span>Nhấn “Mở camera kiểm thử” để đánh giá Active Liveness trực tiếp</span>
              </div>
            )}
          </div>

          <div className="cc-liveness-telemetry">
            <div className="cc-liveness-telemetry-row">
              <span>Trạng thái Liveness</span>
              <StatusBadge tone={lvMeta.tone} size="sm">{lvMeta.label}</StatusBadge>
            </div>
            <div className="cc-liveness-telemetry-row">
              <span>Hướng dẫn</span>
              <strong>{lv?.guidance || (running ? 'Đang chờ khuôn mặt trong khung hình…' : 'Chưa chạy')}</strong>
            </div>
            {challenge && (
              <div className="cc-liveness-telemetry-row">
                <span>Thử thách chủ động</span>
                <strong>
                  {challenge.prompt} ({challenge.status}
                  {challenge.remaining_seconds != null ? ` · ${challenge.remaining_seconds}s` : ''})
                </strong>
              </div>
            )}
            <div className="cc-liveness-telemetry-row">
              <span>Số lần chớp mắt</span>
              <strong>{lv?.blink_count ?? 0}</strong>
            </div>
            <div className="cc-liveness-telemetry-row">
              <span>Góc đầu (Yaw / Pitch / Roll)</span>
              <strong>
                {lv?.pose
                  ? `${lv.pose.yaw}° / ${lv.pose.pitch}° / ${lv.pose.roll}° (${lv.pose.direction})`
                  : '—'}
              </strong>
            </div>
            <div className="cc-liveness-telemetry-row">
              <span>Chất lượng ảnh</span>
              <strong>
                {lv?.quality
                  ? `${lv.quality.passed ? 'Đạt' : lv.quality.guidance} (${lv.quality.face_px}px · sáng ${lv.quality.brightness} · nét ${lv.quality.sharpness})`
                  : '—'}
              </strong>
            </div>
            <div className="cc-liveness-telemetry-row">
              <span>Passive PAD (MiniFASNet)</span>
              <strong>
                {lv?.passive_verdict
                  ? `${lv.passive_verdict}${lv.real_prob != null ? ` · Real ${(lv.real_prob * 100).toFixed(1)}%` : ''}`
                  : '—'}
              </strong>
            </div>
            <div className="cc-liveness-telemetry-row">
              <span>Model &amp; Độ trễ</span>
              <strong>
                {liveResult
                  ? `${liveResult.liveness_model_version || '—'} · ${liveResult.liveness_latency_ms ?? '—'} ms (tổng ${liveResult.total_latency_ms ?? '—'} ms)`
                  : '—'}
              </strong>
            </div>
          </div>
        </div>
      </CardBody>
    </Card>
  )
}

export default function FrameTest({ role }) {
  const [tab, setTab] = useState('image') // 'image' | 'live'
  const [classId, setClassId] = useState('')
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const classes = useQuery(role === 'admin' ? '/classes' : null)
  const { busy, error, run, clearError } = useAction()

  if (role !== 'admin') {
    return (
      <Card>
        <EmptyState icon={ScanFace} title="Cần quyền quản trị để mở Trung tâm kiểm thử Nhận diện & Liveness" />
      </Card>
    )
  }

  function submit(event) {
    event.preventDefault()
    if (!file || !classId) return
    setResult(null)
    const body = new FormData()
    body.set('frame', file)
    run(() => api(`/classes/${classId}/face-recognition/test`, { method: 'POST', body }), setResult)
  }

  return (
    <div className="cc-page">
      <PageHeader
        title="Trung tâm kiểm thử Nhận diện & Liveness"
        description="Đánh giá nhận diện khuôn mặt, chất lượng ảnh, Passive Anti-Spoofing và Active Liveness mà không tạo bản ghi điểm danh thật."
        actions={
          <Link className={buttonClass('secondary', '', 'sm')} to="/diem-danh">
            <ArrowLeft size={15} aria-hidden="true" /> Về Điểm danh
          </Link>
        }
      />

      <div className="cc-students-tabs" role="tablist" aria-label="Chế độ kiểm thử">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'image'}
          className={`cc-students-tab ${tab === 'image' ? 'cc-students-tab--active' : ''}`.trim()}
          onClick={() => setTab('image')}
        >
          <ShieldCheck size={15} aria-hidden="true" />
          <span>Ảnh tĩnh (Nhận diện &amp; Passive PAD)</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'live'}
          className={`cc-students-tab ${tab === 'live' ? 'cc-students-tab--active' : ''}`.trim()}
          onClick={() => setTab('live')}
        >
          <Camera size={15} aria-hidden="true" />
          <span>Camera trực tiếp (Active Liveness)</span>
        </button>
      </div>

      {tab === 'live' ? (
        <LiveLivenessTester />
      ) : (
        <>
          <Card>
            <CardHeader
              title="Kiểm thử ảnh JPEG (Nhận diện + Chất lượng + Passive PAD)"
              description="Ảnh tĩnh chỉ đánh giá Chất lượng ảnh & Passive PAD — không bao giờ kết luận Active Liveness thành công từ một ảnh đơn."
            />
            <QueryState query={classes} skeleton={<CardBody><SkeletonText lines={3} /></CardBody>}>
              {({ items }) => (
                <CardBody>
                  <form className="edit-form" onSubmit={submit}>
                    <Select
                      label="Lớp sinh hoạt"
                      required
                      value={classId}
                      disabled={busy}
                      placeholder="Chọn lớp sinh hoạt"
                      options={items.map((item) => ({ value: item.id, label: `${item.class_code} · ${item.name}` }))}
                      onChange={(event) => {
                        setClassId(event.target.value)
                        setResult(null)
                        clearError()
                      }}
                    />
                    {!items.length && <Alert tone="warning">Tạo lớp sinh hoạt trước khi kiểm thử nhận diện.</Alert>}
                    <Input
                      label="Tệp ảnh JPEG"
                      type="file"
                      accept="image/jpeg,.jpg,.jpeg"
                      helperText="Hỗ trợ ảnh JPEG, dung lượng tối đa 10 MiB và độ phân giải tối đa 25 megapixel."
                      disabled={busy}
                      onChange={(event) => {
                        setFile(event.target.files?.[0] ?? null)
                        setResult(null)
                        clearError()
                      }}
                    />
                    {error && <ErrorState>{error.message}</ErrorState>}
                    <div className="dialog-actions">
                      <Button type="submit" leftIcon={ScanFace} loading={busy} disabled={!classId || !file}>
                        Kiểm thử nhận diện &amp; Liveness
                      </Button>
                    </div>
                  </form>
                </CardBody>
              )}
            </QueryState>
          </Card>

          {file && (
            <Card>
              <CardHeader
                title="Kết quả khung hình kiểm thử"
                description={
                  result?.model_version
                    ? `Nhận diện: ${result.model_version} · Liveness: ${result.liveness_model_version || 'attendix-hybrid-liveness-v1'} · Độ trễ Liveness: ${result.liveness_latency_ms ?? '—'} ms (tổng ${result.total_latency_ms ?? '—'} ms)`
                    : 'Chưa chạy kiểm thử'
                }
              />
              <CardBody>
                <FramePreview file={file} result={result} />
              </CardBody>
              {result?.faces.length > 0 && (
                <Table
                  label="Kết quả nhận diện và Liveness"
                  className="academic-table"
                  columns={['Vị trí', 'Nhận diện danh tính', 'Chất lượng & Góc đầu', 'Liveness Detection (Passive PAD)']}
                >
                  {result.faces.map((face, index) => {
                    const lv = face.liveness
                    const lvMeta = getLivenessMeta(lv?.status)
                    const reasons = (lv?.reason_codes ?? []).map(formatReasonCode).filter(Boolean)
                    return (
                      <tr key={index}>
                        <td>#{index + 1}</td>
                        <td>
                          <div className="cc-stack-xs">
                            <StatusBadge tone={face.status === 'matched' ? 'info' : 'neutral'} size="sm">
                              {face.status === 'matched' ? 'Khớp danh tính' : 'Chưa khớp'}
                            </StatusBadge>
                            <strong>{face.full_name ?? 'Chưa xác định'}</strong>
                            <small className="operation-copy cc-stat-num">
                              {face.student_code ? `${face.student_code} · ` : ''}
                              Độ tương đồng: {face.similarity?.toFixed(3) ?? '—'}
                            </small>
                          </div>
                        </td>
                        <td>
                          {lv?.quality ? (
                            <div className="cc-stack-xs">
                              <span>{lv.quality.passed ? 'Đạt chất lượng' : lv.quality.guidance}</span>
                              <small className="operation-copy">
                                {lv.quality.face_px}px · sáng {lv.quality.brightness} · nét {lv.quality.sharpness}
                                {lv.pose ? ` · Yaw ${lv.pose.yaw}°` : ''}
                              </small>
                            </div>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td>
                          <div className="cc-stack-xs">
                            <StatusBadge tone={lvMeta.tone} size="sm">{lvMeta.label}</StatusBadge>
                            {lv?.real_prob != null && (
                              <small className="operation-copy cc-stat-num">
                                MiniFASNet Real: {(lv.real_prob * 100).toFixed(1)}% · Spoof: {(lv.spoof_prob * 100).toFixed(1)}%
                              </small>
                            )}
                            {lv?.guidance && <small className="operation-copy">{lv.guidance}</small>}
                            <small className="operation-copy">
                              Active Liveness: Chưa xác minh (ảnh tĩnh không tạo điểm danh)
                            </small>
                            {reasons.length > 0 && (
                              <small className="operation-copy">Lý do: {reasons.join('; ')}</small>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </Table>
              )}
              {result && !result.faces.length && <EmptyState title="Không phát hiện khuôn mặt" icon={ScanFace} />}
            </Card>
          )}
        </>
      )}
    </div>
  )
}
