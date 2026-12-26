import { useEffect, useRef, useState } from 'react'
import { api, apiPath } from '../api.js'

export function boxPosition(box, sourceWidth, sourceHeight, viewWidth, viewHeight, mirrored) {
  const scale = Math.min(viewWidth / sourceWidth, viewHeight / sourceHeight)
  const offsetX = (viewWidth - sourceWidth * scale) / 2
  const offsetY = (viewHeight - sourceHeight * scale) / 2
  return {
    x: offsetX + (mirrored ? sourceWidth - box.x - box.width : box.x) * scale,
    y: offsetY + box.y * scale,
    w: box.width * scale, h: box.height * scale,
  }
}

export function useLiveCamera(
  session,
  onStable,
  onStale,
  { sourceType = 'local', externalStream = null } = {},
) {
  const video = useRef(null)
  const media = useRef(null)
  const lifecycle = useRef(0)
  const request = useRef(null)
  const sequence = useRef(session.last_frame)
  const lastFrameTimeRef = useRef(-1)
  const frozenTicksRef = useRef(0)
  const options = useRef({})
  const [stream, setStream] = useState(null)
  const [facing, setFacing] = useState('environment')
  const [cameraLabel, setCameraLabel] = useState('')
  const [canSwitch, setCanSwitch] = useState(false)
  const [connection, setConnection] = useState('')
  const [latencyMs, setLatencyMs] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const videoDevicesRef = useRef([])
  const activeDeviceIdRef = useRef('')
  options.current = { onStable, onStale, lastFrame: session.last_frame }

  const activeStream = sourceType === 'remote' ? externalStream : stream

  function disconnect() {
    lifecycle.current++
    request.current?.abort()
    const active = media.current
    media.current = null
    active?.getTracks().forEach((track) => track.stop())
  }

  function stop() {
    disconnect()
    setStream(null)
    setCameraLabel('')
    setLatencyMs(null)
    setResult(null)
    setConnection('')
  }

  async function start(direction = facing, deviceId = '') {
    stop()
    setError('')
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new Error('Camera cần HTTPS hoặc localhost. Bạn có thể chọn xác nhận thủ công.')
    }
    const ticket = lifecycle.current
    const videoConstraint = deviceId
      ? { deviceId: { exact: deviceId }, width: { ideal: 1280 } }
      : { facingMode: { ideal: direction }, width: { ideal: 1280 } }
    let active
    try {
      active = await navigator.mediaDevices.getUserMedia({ video: videoConstraint, audio: false })
    } catch (failure) {
      if (failure.name === 'OverconstrainedError') {
        try {
          active = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
        } catch (fallbackFailure) {
          throw new Error(
            fallbackFailure.name === 'NotAllowedError'
              ? 'Quyền camera bị từ chối.'
              : 'Không thể mở camera với cấu hình thiết bị hiện tại.',
          )
        }
      } else {
        const reason =
          failure.name === 'NotAllowedError' || failure.name === 'SecurityError'
            ? 'Quyền camera bị từ chối. Hãy cấp quyền camera trong cài đặt trình duyệt.'
            : failure.name === 'NotFoundError' || failure.name === 'DevicesNotFoundError'
              ? 'Không tìm thấy camera trên thiết bị.'
              : failure.name === 'NotReadableError' || failure.name === 'TrackStartError'
                ? 'Camera đang được ứng dụng khác sử dụng. Hãy đóng ứng dụng đó rồi thử lại.'
                : 'Không thể mở camera.'
        throw new Error(reason)
      }
    }
    if (ticket !== lifecycle.current) {
      active.getTracks().forEach((track) => track.stop())
      return false
    }
    media.current = active
    const track = active.getVideoTracks()[0]
    const trackSettings = track.getSettings?.() ?? {}
    setFacing(trackSettings.facingMode || direction)
    activeDeviceIdRef.current = trackSettings.deviceId || deviceId || ''
    setCameraLabel(track.label || '')
    setStream(active)
    track.addEventListener('ended', () => {
      if (media.current !== active) return
      stop()
      setError('Camera đã ngắt. Mở lại hoặc chuyển sang xác nhận thủ công.')
    })
    navigator.mediaDevices.enumerateDevices()
      .then((devices) => {
        if (media.current !== active) return
        const videoInputs = devices.filter((item) => item.kind === 'videoinput')
        videoDevicesRef.current = videoInputs
        setCanSwitch(videoInputs.length > 1)
      })
      .catch(() => {})
    return true
  }

  function nextCameraTarget() {
    const nextDirection = facing === 'user' ? 'environment' : 'user'
    const inputs = videoDevicesRef.current
    if (inputs.length > 1 && activeDeviceIdRef.current) {
      const idx = inputs.findIndex((item) => item.deviceId === activeDeviceIdRef.current)
      if (idx >= 0) {
        const nextDevice = inputs[(idx + 1) % inputs.length]
        if (nextDevice?.deviceId) {
          return { direction: nextDirection, deviceId: nextDevice.deviceId }
        }
      }
    }
    return { direction: nextDirection, deviceId: '' }
  }

  useEffect(() => {
    const handleVisibility = () => {
      if (document.visibilityState === 'hidden' && media.current) {
        stop()
        setError('Camera đã tạm tắt khi chuyển sang nền. Bấm Mở lại camera để tiếp tục.')
      }
    }
    window.addEventListener('pagehide', stop)
    document.addEventListener('visibilitychange', handleVisibility)
    return () => {
      window.removeEventListener('pagehide', stop)
      document.removeEventListener('visibilitychange', handleVisibility)
      disconnect()
    }
  }, [])

  // Switching camera source clears stale boxes and releases local hardware if moving to remote
  useEffect(() => {
    request.current?.abort()
    setResult(null)
    setLatencyMs(null)
    lastFrameTimeRef.current = -1
    frozenTicksRef.current = 0
    if (sourceType === 'remote' && media.current) {
      stop()
    }
  }, [sourceType])

  useEffect(() => {
    const node = video.current
    if (!node) return
    node.srcObject = activeStream
    if (activeStream) node.play().catch(() => {})
    return () => { node.srcObject = null }
  }, [activeStream])

  useEffect(() => {
    if (!activeStream || session.state !== 'running') {
      setResult(null)
      setLatencyMs(null)
      return
    }
    let disposed = false
    let timer
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d')
    sequence.current = Math.max(sequence.current, options.current.lastFrame)
    lastFrameTimeRef.current = -1
    frozenTicksRef.current = 0
    const generation = session.generation

    function schedule(delay) {
      if (!disposed) timer = setTimeout(sample, delay)
    }

    async function sample() {
      const source = video.current
      if (!source?.videoWidth || source.readyState < 2 || !context) {
        schedule(300)
        return
      }
      if (sourceType === 'remote') {
        const remoteTrack = activeStream.getVideoTracks()[0]
        if (!remoteTrack || remoteTrack.readyState !== 'live' || !remoteTrack.enabled || remoteTrack.muted) {
          setConnection('Đang chờ khung hình từ camera từ xa')
          setResult(null)
          schedule(500)
          return
        }
        // Guard against frozen/stalled remote video frames (TC25)
        if (lastFrameTimeRef.current >= 0 && Math.abs(source.currentTime - lastFrameTimeRef.current) < 0.001) {
          frozenTicksRef.current += 1
          if (frozenTicksRef.current >= 2) {
            setConnection('Khung hình từ xa đang tạm đứng · Tạm dừng nhận diện')
            setResult(null)
            schedule(600)
            return
          }
        } else {
          frozenTicksRef.current = 0
          lastFrameTimeRef.current = source.currentTime
        }
      }
      if (!navigator.onLine) {
        setConnection('Mất mạng · đang chờ kết nối')
        setResult(null)
        schedule(1200)
        return
      }
      const before = performance.now()
      const scale = Math.min(1, 800 / Math.max(source.videoWidth, source.videoHeight))
      canvas.width = Math.max(1, Math.round(source.videoWidth * scale))
      canvas.height = Math.max(1, Math.round(source.videoHeight * scale))
      context.drawImage(source, 0, 0, canvas.width, canvas.height)
      const frame = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', .76))
      if (disposed || (sourceType === 'local' && media.current !== activeStream)) return
      if (!frame) {
        setError('Không thể tạo frame JPEG từ camera.')
        schedule(1000)
        return
      }
      const controller = new AbortController()
      request.current = controller
      const deadline = setTimeout(() => controller.abort(), 9500)
      const body = new FormData()
      body.set('frame', frame, 'camera.jpg')
      let delay = 550
      try {
        const data = await api(apiPath(`/attendance/sessions/${session.id}/frames`, {
          generation, frame_id: ++sequence.current, camera_source: sourceType,
        }), { method: 'POST', body, signal: controller.signal })
        if (!disposed && (sourceType === 'remote' || media.current === activeStream) && data.generation === generation) {
          setLatencyMs(Math.max(1, Math.round(performance.now() - before)))
          setResult(data)
          setError('')
          setConnection(sourceType === 'remote' ? 'AI đang nhận frame (Camera từ xa)' : 'AI đang nhận frame')
          options.current.onStable(data.stable)
        }
      } catch (failure) {
        if (disposed || (sourceType === 'local' && media.current !== activeStream)) return
        setResult(null)
        setLatencyMs(null)
        delay = 1250
        if (failure.status === 409 || [401, 403, 404].includes(failure.status)) {
          if (sourceType === 'local') stop()
          setError(failure.message)
          options.current.onStale()
          return
        }
        if (failure.status !== 429) setError(controller.signal.aborted ? 'Frame quá thời gian chờ.' : failure.message)
        setConnection('Đang kết nối lại')
      } finally {
        clearTimeout(deadline)
        if (request.current === controller) request.current = null
      }
      // Leave enough time after a slow request so recovery cannot immediately hit the server's rate limit.
      schedule(Math.max(350, delay - (performance.now() - before)))
    }

    setConnection('Đang kết nối AI')
    schedule(0)
    return () => {
      disposed = true
      clearTimeout(timer)
      request.current?.abort()
      canvas.width = canvas.height = 0
    }
  }, [activeStream, session.id, session.state, session.generation, sourceType])

  return {
    video,
    stream: activeStream,
    localStream: stream,
    sourceType,
    facing,
    cameraLabel,
    canSwitch,
    connection,
    latencyMs,
    result,
    error,
    start,
    stop,
    nextCameraTarget,
  }
}
