import { useEffect, useRef, useState } from 'react'
import { Camera, ImagePlus, RefreshCw, ScanFace, Trash2, X } from 'lucide-react'
import { api, uploadFormData } from '../api.js'
import { useAction, useQuery } from '../hooks/remote.js'
import {
  FACE_UPLOAD_ACCEPT,
  formatFileSize,
  prepareFaceUploadFile,
} from '../utils/face-upload.js'
import { DeleteConfirmation, FaceStatus, QueryState } from './management.jsx'
import {
  Alert,
  Badge,
  Button,
  Checkbox,
  ErrorState,
  IconButton,
  Loading,
  Modal,
  SkeletonText,
  buttonClass,
  useToast,
} from './ui/index.js'

function PendingPreview({ file }) {
  const [src, setSrc] = useState('')
  useEffect(() => {
    const url = URL.createObjectURL(file)
    setSrc(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  return src && <img src={src} alt={file.name} />
}

function StoredPreview({ path, index }) {
  const [state, setState] = useState({})
  useEffect(() => {
    const controller = new AbortController()
    let url
    api(path, { blob: true, signal: controller.signal })
      .then((blob) => {
        if (controller.signal.aborted) return
        url = URL.createObjectURL(blob)
        setState({ url })
      })
      .catch((error) => {
        if (!controller.signal.aborted) setState({ error })
      })
    return () => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [path])
  if (state.error) return <span className="photo-preview-error">{state.error.message}</span>
  if (!state.url) return <Loading>Đang tải ảnh…</Loading>
  return <img src={state.url} alt={`Ảnh đăng ký ${index}`} />
}

function PhotoEditor({ action, count, path, onClose, onSaved, policy }) {
  const replacing = !!action.image
  const min = 1
  const max = replacing ? 1 : 5 - count
  const [items, setItems] = useState([]) // [{ file, originalSize, optimizedSize, width, height, convertedFromHeic, resized }]
  const [consent, setConsent] = useState(false)
  const [fileError, setFileError] = useState('')
  const [preparing, setPreparing] = useState(false)
  const [uploadStage, setUploadStage] = useState('idle') // idle | uploading | validating
  const [uploadPercent, setUploadPercent] = useState(null)
  const [camera, setCamera] = useState(false)
  const video = useRef(null)
  const stream = useRef(null)
  const opening = useRef(false)
  const consented = useRef(false)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (video.current) video.current.srcObject = null
      stream.current?.getTracks().forEach((track) => track.stop())
      stream.current = null
    }
  }, [])

  async function openCamera() {
    if (opening.current || stream.current || !consented.current) return
    opening.current = true
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera unavailable')
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      })
      if (!mounted.current || !consented.current) {
        media.getTracks().forEach((track) => track.stop())
        return
      }
      stream.current = media
      setCamera(true)
    } catch {
      setFileError('Không mở được camera. Kiểm tra HTTPS và quyền camera, hoặc chọn ảnh có sẵn.')
    } finally {
      opening.current = false
    }
  }

  useEffect(() => {
    if (camera && video.current) video.current.srcObject = stream.current
  }, [camera])

  function stopCamera() {
    if (video.current) video.current.srcObject = null
    stream.current?.getTracks().forEach((track) => track.stop())
    stream.current = null
    setCamera(false)
  }

  function capture() {
    const current = video.current
    if (!current?.videoWidth || items.length >= max) return
    const canvas = document.createElement('canvas')
    canvas.width = current.videoWidth
    canvas.height = current.videoHeight
    canvas.getContext('2d').drawImage(current, 0, 0)
    canvas.toBlob(
      (blob) => {
        if (blob && mounted.current) {
          const captured = new File([blob], `camera-${Date.now()}.jpg`, { type: 'image/jpeg' })
          setItems((previous) =>
            [
              ...previous,
              {
                file: captured,
                originalSize: captured.size,
                optimizedSize: captured.size,
                width: current.videoWidth,
                height: current.videoHeight,
                convertedFromHeic: false,
                resized: false,
              },
            ].slice(0, max),
          )
        }
      },
      'image/jpeg',
      0.9,
    )
  }

  const { busy, error, run, clearError } = useAction()
  const locked = busy || preparing
  const inputProps = {
    className: 'sr-only',
    type: 'file',
    accept: FACE_UPLOAD_ACCEPT,
    'aria-describedby': 'photo-selection-count',
    onChange: selectFiles,
    disabled: locked,
  }

  async function selectFiles(event) {
    const selection = [...(event.target.files || [])]
    event.target.value = ''
    if (!selection.length) return
    clearError()
    const availableSlots = replacing ? 1 : max - items.length
    if (selection.length > availableSlots) {
      setFileError(`Có thể chọn thêm tối đa ${availableSlots} ảnh.`)
      return
    }
    setPreparing(true)
    setFileError('')
    try {
      const prepared = []
      for (const rawFile of selection) {
        const result = await prepareFaceUploadFile(rawFile)
        if (!mounted.current) return
        prepared.push(result)
      }
      setItems((previous) => (replacing ? prepared.slice(0, 1) : [...previous, ...prepared].slice(0, max)))
    } catch (failure) {
      if (mounted.current) {
        setFileError(failure?.message || 'Không thể xử lý ảnh đã chọn. Hãy chọn ảnh JPEG, PNG hoặc WEBP.')
      }
    } finally {
      if (mounted.current) setPreparing(false)
    }
  }

  function performUpload() {
    if (locked || !consent || !policy?.version || items.length < min || items.length > max) return
    const body = new FormData()
    body.append('consent', 'true')
    body.append('policy_version', policy.version)
    items.forEach((entry) => body.append('files', entry.file, entry.file.name))
    const target = replacing ? `${path}/${action.image.id}` : path
    setUploadStage('uploading')
    setUploadPercent(null)
    run(
      async () => {
        try {
          return await uploadFormData(target, {
            method: replacing ? 'PUT' : 'POST',
            body,
            timeoutMs: 65000,
            onProgress: ({ percent }) => {
              if (mounted.current) setUploadPercent(percent)
            },
            onUploadComplete: () => {
              if (mounted.current) {
                setUploadPercent(100)
                setUploadStage('validating')
              }
            },
          })
        } finally {
          if (mounted.current) {
            setUploadStage('idle')
            setUploadPercent(null)
          }
        }
      },
      onSaved,
    )
  }

  function submit(event) {
    event.preventDefault()
    performUpload()
  }

  const canSubmit = !locked && consent && Boolean(policy?.version) && items.length >= min && items.length <= max

  return (
    <Modal title={replacing ? 'Thay ảnh đăng ký' : 'Tải ảnh đăng ký'} onClose={onClose} busy={locked} size="lg">
      <form className="dialog-body edit-form" onSubmit={submit}>
        <Alert tone="info">
          Chọn {min === max ? min : `${min}–${max}`} ảnh JPEG, PNG, WEBP hoặc ảnh iPhone (tối đa 5 MiB/ảnh). Ảnh độ phân giải lớn được tự động tối ưu ngay trên thiết bị trước khi gửi; mỗi ảnh chỉ có một khuôn mặt rõ, đủ sáng.
        </Alert>

        <div className="photo-file-actions cc-mobile-upload-actions">
          <Button
            type="button"
            variant="secondary"
            leftIcon={Camera}
            disabled={locked || !consent || !policy?.version || camera}
            onClick={openCamera}
          >
            Mở camera
          </Button>
          <label className="file-picker">
            <input {...inputProps} multiple={!replacing} />
            <span className={buttonClass('secondary')}>
              <ImagePlus size={17} aria-hidden="true" /> Chọn ảnh để tải
            </span>
          </label>
          <label className="file-picker file-picker--capture">
            <input {...inputProps} capture="user" />
            <span className={buttonClass('secondary')}>
              <Camera size={17} aria-hidden="true" /> Chụp ảnh
            </span>
          </label>
        </div>

        {camera && (
          <div className="edit-form">
            <video
              ref={video}
              autoPlay
              playsInline
              muted
              className="cc-face-camera-video"
              aria-label="Camera đăng ký khuôn mặt"
            />
            <div className="photo-file-actions">
              <Button type="button" disabled={locked || items.length >= max} onClick={capture}>
                Chụp ảnh hiện tại
              </Button>
              <Button type="button" variant="secondary" onClick={stopCamera}>
                Tắt camera
              </Button>
            </div>
          </div>
        )}

        <p id="photo-selection-count" className="operation-copy" aria-live="polite">
          Đã chọn: <strong>{items.length} / {max}</strong> ảnh
        </p>

        {preparing && (
          <div className="cc-upload-stage" role="status" aria-live="polite">
            <Loading>Đang tối ưu ảnh và kiểm tra định dạng trên thiết bị…</Loading>
          </div>
        )}

        {busy && uploadStage !== 'idle' && (
          <div className="cc-upload-stage" role="status" aria-live="polite">
            <div className="cc-upload-stage-row">
              <strong>
                {uploadStage === 'validating'
                  ? 'AI đang kiểm tra khuôn mặt và chất lượng ảnh…'
                  : uploadPercent != null
                    ? `Đang tải ảnh lên máy chủ (${uploadPercent}%)…`
                    : 'Đang tải ảnh lên máy chủ…'}
              </strong>
              {uploadStage === 'uploading' && uploadPercent != null && (
                <span className="cc-stat-num">{uploadPercent}%</span>
              )}
            </div>
            {uploadPercent != null && (
              <div
                className="cc-upload-bar"
                role="progressbar"
                aria-valuenow={uploadPercent}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Tiến trình tải ảnh lên"
              >
                <div className="cc-upload-bar-fill" style={{ width: `${uploadPercent}%` }} />
              </div>
            )}
          </div>
        )}

        {items.length > 0 && (
          <ul className="photo-grid" aria-label="Ảnh xem trước">
            {items.map((entry, index) => (
              <li className="photo-tile" key={`${entry.file.name}-${entry.file.lastModified}-${index}`}>
                <div className="photo-preview">
                  <PendingPreview file={entry.file} />
                </div>
                <div className="photo-caption">
                  <div className="cc-photo-meta">
                    <span title={entry.file.name}>{entry.file.name}</span>
                    <small>
                      {formatFileSize(entry.optimizedSize)}
                      {entry.width && entry.height ? ` · ${entry.width}×${entry.height}` : ''}
                    </small>
                    {(entry.convertedFromHeic || entry.resized) && (
                      <Badge tone="primary" size="sm">
                        {entry.convertedFromHeic ? 'Đã chuyển HEIC → JPEG' : 'Đã tối ưu'}
                      </Badge>
                    )}
                  </div>
                  <IconButton
                    icon={X}
                    label={`Bỏ chọn ảnh ${index + 1}`}
                    size="sm"
                    disabled={locked}
                    onClick={() => {
                      setItems(items.filter((_, item) => item !== index))
                      setFileError('')
                      clearError()
                    }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}

        {fileError && <ErrorState>{fileError}</ErrorState>}
        {error && (
          <div className="cc-upload-error-box">
            <ErrorState>{error.message}</ErrorState>
            {canSubmit && error.status !== 401 && (
              <div className="cc-upload-retry-row">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  leftIcon={RefreshCw}
                  onClick={performUpload}
                >
                  Thử lại tải lên
                </Button>
              </div>
            )}
          </div>
        )}

        <Checkbox
          label={`Tôi đã đọc chính sách ${policy?.version ?? ''} và tự nguyện đồng ý xử lý dữ liệu khuôn mặt để điểm danh`}
          description="Có thể rút lại đồng ý bất kỳ lúc nào và chuyển sang điểm danh thủ công."
          checked={consent}
          disabled={locked}
          required
          onChange={(event) => {
            consented.current = event.target.checked
            setConsent(event.target.checked)
            if (!event.target.checked) {
              stopCamera()
              setItems([])
            }
          }}
        />

        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={locked}>Hủy</Button>
          <Button
            type="submit"
            loading={busy}
            disabled={!canSubmit}
          >
            {replacing ? 'Lưu ảnh thay thế' : 'Tải lên'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

const reviewStatusCopy = {
  draft: { tone: 'info', label: 'Chưa gửi duyệt' },
  pending_review: { tone: 'warning', label: 'Chờ Quản trị viên xác minh' },
  active: { tone: 'success', label: 'Đã được Quản trị viên phê duyệt' },
  rejected: { tone: 'danger', label: 'Đã từ chối' },
  deletion_requested: { tone: 'warning', label: 'Đã xóa và rút đồng ý; chờ Quản trị viên ghi nhận' },
  withdrawn: { tone: 'info', label: 'Đã rút đồng ý' },
}

export default function FaceImages({ student, onChange, admin = false }) {
  const toast = useToast()
  const path = `/students/${student.id}/face-images`
  const deletionPath = admin ? `/admin/students/${student.id}/face-images` : path
  const registrationPath = `/students/${student.id}/face-registration`
  const images = useQuery(path)
  const registration = useQuery(registrationPath)
  const policy = useQuery('/face-policy')
  const processing = useAction()
  const [action, setAction] = useState(null)
  const status = registration.data?.status ?? student.face_status
  const imageCount = registration.data?.image_count ?? student.image_count
  const processError = processing.error?.message ?? registration.data?.failure?.message
  const reviewMeta = registration.data?.review
    ? reviewStatusCopy[registration.data.review.status] ?? { tone: 'info', label: registration.data.review.status }
    : null

  function changed(message) {
    setAction(null)
    toast.success(message)
    processing.clearError()
    images.refresh()
    registration.refresh()
    onChange()
  }

  function process() {
    processing.run(
      async () => {
        try {
          return await api(registrationPath, { method: 'POST', body: { reprocess: status === 'registered' } })
        } finally {
          registration.refresh()
          onChange()
        }
      },
      () => toast.success('Đã xử lý ảnh. Hồ sơ cần Quản trị viên xác minh và phê duyệt trước khi dùng điểm danh.'),
    )
  }

  return (
    <section className="face-section" aria-labelledby="face-section-heading">
      <div className="section-title">
        <div>
          <h3 id="face-section-heading">
            <ScanFace size={18} aria-hidden="true" /> Hồ sơ khuôn mặt
          </h3>
          <p>
            {imageCount} / 5 ảnh hợp lệ về định dạng
            {status === 'registered' ? ' · Embedding đã được Quản trị viên phê duyệt' : ''}
          </p>
        </div>
        <FaceStatus status={status} />
      </div>

      <p className="operation-copy">
        Ảnh dùng để tạo dữ liệu khuôn mặt phục vụ điểm danh. Sinh viên luôn có quyền rút đồng ý và điểm danh thủ công.
      </p>

      {policy.data && (
        <details className="operation-copy">
          <summary>Chính sách dữ liệu khuôn mặt và quyền lựa chọn</summary>
          {['purpose', 'access', 'retention', 'withdrawal', 'verification', 'backup'].map((key) => (
            <p key={key}>{policy.data[key]}</p>
          ))}
        </details>
      )}

      {policy.error && <ErrorState>{policy.error.message}</ErrorState>}

      {registration.data?.review && reviewMeta && (
        <Alert tone={reviewMeta.tone} title={`Trạng thái duyệt: ${reviewMeta.label}`}>
          {registration.data.review.reason && <p className="cc-copy-tight">{registration.data.review.reason}</p>}
          {registration.data.review.active && (
            <p className="cc-copy-tight">
              Embedding đã duyệt có hiệu lực tới {new Date(`${registration.data.review.expires_at}Z`).toLocaleDateString('vi-VN')}. Ảnh mới chưa được duyệt không thay thế embedding này.
            </p>
          )}
        </Alert>
      )}

      {processError && <ErrorState>{processError}</ErrorState>}
      {registration.error && <ErrorState>{registration.error.message}</ErrorState>}

      <QueryState query={images} skeleton={<SkeletonText lines={3} />}>
        {({ items, total }) => (
          <>
            {total === 0 && (
              <p className="operation-copy">
                Chọn 1–5 ảnh sau khi người được chụp xác nhận đồng ý. AI kiểm tra chất lượng trước khi lưu; hồ sơ vẫn cần Quản trị viên xác minh và phê duyệt.
              </p>
            )}
            {total > 0 && (
              <ul className="photo-grid" aria-label="Ảnh đăng ký đã lưu">
                {items.map((image, index) => (
                  <li className="photo-tile" key={`${image.id}-${image.consent_at}`}>
                    <div className="photo-preview">
                      <StoredPreview path={`${path}/${image.id}`} index={index + 1} />
                    </div>
                    <div className="photo-caption photo-caption--stored">
                      <time className="photo-registered" dateTime={`${image.created_at}Z`}>
                        Đăng ký: {new Date(`${image.created_at}Z`).toLocaleString('vi-VN')}
                      </time>
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={processing.busy}
                        aria-label={`Thay ảnh ${index + 1}`}
                        onClick={() => setAction({ type: 'replace', image })}
                      >
                        Thay
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={processing.busy}
                        aria-label={`Xóa ảnh ${index + 1}`}
                        onClick={() => setAction({ type: 'delete', image, index })}
                      >
                        Xóa ảnh
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}

            <div className="photo-file-actions">
              {total >= 1 && (
                <Button leftIcon={ScanFace} loading={processing.busy} onClick={process}>
                  {status === 'registered' ? 'Đăng ký lại' : 'Xử lý đăng ký'}
                </Button>
              )}
              {total < 5 && (
                <Button
                  variant="secondary"
                  leftIcon={ImagePlus}
                  disabled={processing.busy}
                  onClick={() => setAction({ type: 'upload' })}
                >
                  Thêm ảnh đăng ký
                </Button>
              )}
              {(total > 0 ||
                ['registered', 'failed', 'pending_review', 'rejected'].includes(status) ||
                registration.data?.review?.consent_at) && (
                <Button
                  variant="outline"
                  leftIcon={Trash2}
                  disabled={processing.busy}
                  onClick={() => setAction({ type: 'clear' })}
                >
                  {admin ? 'Xóa toàn bộ hồ sơ khuôn mặt' : 'Rút đồng ý và xóa dữ liệu'}
                </Button>
              )}
            </div>

            {(action?.type === 'upload' || action?.type === 'replace') && (
              <PhotoEditor
                action={action}
                path={path}
                count={total}
                policy={policy.data}
                onClose={() => setAction(null)}
                onSaved={() => changed(action.image ? 'Đã thay ảnh đăng ký.' : 'Đã lưu ảnh đăng ký.')}
              />
            )}

            {action?.type === 'delete' && (
              <DeleteConfirmation
                title="Xóa ảnh đăng ký"
                onClose={() => setAction(null)}
                perform={() =>
                  api(`${deletionPath}/${action.image.id}`, { method: 'DELETE' }).finally(() => {
                    images.refresh()
                    registration.refresh()
                    onChange()
                  })
                }
                onSuccess={() => changed('Đã xóa ảnh đăng ký.')}
                label="Xóa ảnh"
              >
                Xóa ảnh số {action.index + 1} khỏi hồ sơ của {student.full_name}? Candidate và embedding đã duyệt cũng bị vô hiệu hóa. Cần xử lý các ảnh còn lại và Quản trị viên phê duyệt lại trước khi nhận diện.
              </DeleteConfirmation>
            )}

            {action?.type === 'clear' && (
              <DeleteConfirmation
                title={admin ? 'Xóa toàn bộ hồ sơ khuôn mặt' : 'Xóa dữ liệu đăng ký'}
                onClose={() => setAction(null)}
                perform={() =>
                  api(deletionPath, { method: 'DELETE' }).finally(() => {
                    images.refresh()
                    registration.refresh()
                    onChange()
                  })
                }
                onSuccess={() => changed('Đã xóa dữ liệu đăng ký khuôn mặt.')}
                label="Xóa dữ liệu"
              >
                Xóa toàn bộ ảnh, candidate và embedding đã duyệt của {student.full_name}? Nhận diện bị vô hiệu hóa ngay; tài khoản, lớp và lịch sử điểm danh được giữ nguyên. Backup được đối soát khi phục hồi theo chính sách lưu giữ.
              </DeleteConfirmation>
            )}
          </>
        )}
      </QueryState>
    </section>
  )
}
