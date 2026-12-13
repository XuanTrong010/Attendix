import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Camera,
  CameraOff,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Square,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { formatElapsedSeconds } from '../utils/command-center.js'
import {
  REMOTE_STATUS_META,
  buildRemoteWsUrl,
  clearUrlHash,
  computeReconnectDelayMs,
  createRequestId,
  detectDeviceInfo,
  extractPairingTokenFromHash,
  normalizePairingCode,
  remoteApi,
} from '../utils/remote-vision.js'
import {
  Alert,
  AttendixMark,
  Badge,
  Button,
  Card,
  CardBody,
  Checkbox,
  ErrorState,
  Input,
  Loading,
  StatusBadge,
} from '../components/ui/index.js'

const TERMINAL_STATES = new Set(['disconnected', 'rejected', 'expired', 'revoked', 'failed'])

export default function RemoteCameraSender() {
  const defaultDevice = useRef(detectDeviceInfo())
  const [featureState, setFeatureState] = useState({ loading: true, enabled: false })
  const [qrToken, setQrToken] = useState(() => extractPairingTokenFromHash())
  const [codeInput, setCodeInput] = useState('')
  const [deviceLabel, setDeviceLabel] = useState(() => defaultDevice.current.label)
  const [consent, setConsent] = useState(false)
  const [pairing, setPairing] = useState(null)
  const [wsState, setWsState] = useState('idle')
  const [rtcState, setRtcState] = useState('idle')
  const [streaming, setStreaming] = useState(false)
  const [facing, setFacing] = useState('environment')
  const [cameraLabel, setCameraLabel] = useState('')
  const [canSwitch, setCanSwitch] = useState(false)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [wakeLocked, setWakeLocked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Sensitive short-lived sender credential stays strictly in memory (never localStorage)
  const senderCredRef = useRef('')
  const pairingIdRef = useRef('')
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const wsRef = useRef(null)
  const pcRef = useRef(null)
  const pendingIceRef = useRef([])
  const generationRef = useRef(0)
  const reconnectAttemptRef = useRef(0)
  const reconnectTimerRef = useRef(null)
  const heartbeatTimerRef = useRef(null)
  const wakeLockRef = useRef(null)
  const videoDevicesRef = useRef([])
  const activeDeviceIdRef = useRef('')
  const intentionalCloseRef = useRef(false)
  const streamStartAtRef = useRef(0)
  const facingRef = useRef(facing)
  facingRef.current = facing

  // Scrub #token=... from browser URL immediately on load so it doesn't linger in history
  useEffect(() => {
    clearUrlHash()
    document.title = 'Attendix Remote Vision'
  }, [])

  // Check if Remote Vision feature flag is enabled on backend
  useEffect(() => {
    const controller = new AbortController()
    remoteApi('/public-status', { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          setFeatureState({ loading: false, enabled: Boolean(data?.enabled) })
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setFeatureState({ loading: false, enabled: false })
        }
      })
    return () => controller.abort()
  }, [])

  // Streaming duration timer (1s interval only while streaming)
  useEffect(() => {
    if (!streaming) {
      setElapsedSeconds(0)
      return undefined
    }
    if (!streamStartAtRef.current) streamStartAtRef.current = Date.now()
    const id = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - streamStartAtRef.current) / 1000))
    }, 1000)
    return () => window.clearInterval(id)
  }, [streaming])

  const releaseWakeLock = useCallback(async () => {
    if (wakeLockRef.current) {
      try {
        await wakeLockRef.current.release()
      } catch {
        // Ignore release errors
      }
      wakeLockRef.current = null
    }
    setWakeLocked(false)
  }, [])

  const stopLocalMedia = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        try {
          track.stop()
        } catch {
          // Ignore already-stopped track
        }
      })
      streamRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
    streamStartAtRef.current = 0
    setStreaming(false)
    setCameraLabel('')
    releaseWakeLock()
  }, [releaseWakeLock])

  const closePeerConnection = useCallback(() => {
    pendingIceRef.current = []
    if (pcRef.current) {
      try {
        pcRef.current.onicecandidate = null
        pcRef.current.onconnectionstatechange = null
        pcRef.current.oniceconnectionstatechange = null
        pcRef.current.close()
      } catch {
        // Ignore close errors
      }
      pcRef.current = null
    }
    setRtcState('idle')
  }, [])

  const closeWebSocket = useCallback(() => {
    if (heartbeatTimerRef.current) {
      window.clearInterval(heartbeatTimerRef.current)
      heartbeatTimerRef.current = null
    }
    if (reconnectTimerRef.current) {
      window.clearTimeout(reconnectTimerRef.current)
      reconnectTimerRef.current = null
    }
    if (wsRef.current) {
      try {
        wsRef.current.onopen = null
        wsRef.current.onmessage = null
        wsRef.current.onerror = null
        wsRef.current.onclose = null
        wsRef.current.close(1000, 'Sender closing')
      } catch {
        // Ignore close errors
      }
      wsRef.current = null
    }
  }, [])

  const cleanupAll = useCallback(() => {
    intentionalCloseRef.current = true
    stopLocalMedia()
    closePeerConnection()
    closeWebSocket()
    setWsState('closed')
  }, [closePeerConnection, closeWebSocket, stopLocalMedia])

  useEffect(() => () => cleanupAll(), [cleanupAll])

  // Comply with mobile OS background lifecycle: warn cleanly if backgrounded while streaming
  useEffect(() => {
    const handleVisibility = () => {
      if (document.visibilityState === 'hidden' && streamRef.current) {
        setNotice('Trình duyệt đã chuyển sang nền; hệ điều hành có thể tạm dừng luồng camera.')
      }
    }
    document.addEventListener('visibilitychange', handleVisibility)
    return () => document.removeEventListener('visibilitychange', handleVisibility)
  }, [])

  const sendWs = useCallback((message) => {
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) return false
    try {
      ws.send(JSON.stringify(message))
      return true
    } catch {
      return false
    }
  }, [])

  const createOfferAndSend = useCallback(
    async (pairingId, senderCredential, stream, { iceRestart = false } = {}) => {
      const iceData = await remoteApi(`/ice-config?pairing_id=${encodeURIComponent(pairingId)}`, {
        credential: senderCredential,
      })

      let pc = pcRef.current
      if (!pc || pc.connectionState === 'closed' || pc.connectionState === 'failed' || !iceRestart) {
        closePeerConnection()
        pc = new RTCPeerConnection({
          iceServers: iceData.ice_servers?.length ? iceData.ice_servers : [],
        })
        pcRef.current = pc

        const videoTrack = stream.getVideoTracks()[0]
        if (videoTrack) {
          pc.addTrack(videoTrack, stream)
        }

        pc.onicecandidate = (event) => {
          if (!event.candidate) return
          sendWs({
            type: 'webrtc.ice-candidate',
            pairing_id: pairingId,
            generation: generationRef.current,
            request_id: createRequestId('ice'),
            payload: { candidate: event.candidate.toJSON() },
          })
        }

        pc.onconnectionstatechange = () => {
          if (pcRef.current !== pc) return
          const state = pc.connectionState
          if (state === 'connected') {
            setRtcState('connected')
            setError('')
          } else if (state === 'connecting') {
            setRtcState('connecting')
          } else if (state === 'disconnected') {
            setRtcState('reconnecting')
            sendWs({
              type: 'connection.state',
              pairing_id: pairingId,
              payload: { state: 'reconnecting' },
            })
          } else if (state === 'failed') {
            setRtcState('reconnecting')
            if (streamRef.current && senderCredRef.current && pairingIdRef.current) {
              createOfferAndSend(pairingIdRef.current, senderCredRef.current, streamRef.current, {
                iceRestart: true,
              }).catch(() => setRtcState('failed'))
            }
          }
        }
      }

      setRtcState('connecting')
      generationRef.current += 1
      const offer = await pc.createOffer({ iceRestart })
      await pc.setLocalDescription(offer)
      sendWs({
        type: 'webrtc.offer',
        pairing_id: pairingId,
        generation: generationRef.current,
        request_id: createRequestId('offer'),
        payload: { type: offer.type, sdp: offer.sdp },
      })
    },
    [closePeerConnection, sendWs],
  )

  const acquireCameraStream = useCallback(async (direction, deviceId = '') => {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw new Error('Camera cần truy cập qua HTTPS (hoặc localhost).')
    }
    const videoConstraint = deviceId
      ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 24, max: 30 } }
      : { facingMode: { ideal: direction }, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 24, max: 30 } }

    let active
    try {
      active = await navigator.mediaDevices.getUserMedia({ video: videoConstraint, audio: false })
    } catch (failure) {
      if (failure.name === 'OverconstrainedError') {
        active = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      } else {
        const message =
          failure.name === 'NotAllowedError' || failure.name === 'SecurityError'
            ? 'Quyền camera bị từ chối. Hãy cấp quyền camera trong cài đặt trình duyệt rồi thử lại.'
            : failure.name === 'NotFoundError' || failure.name === 'DevicesNotFoundError'
              ? 'Không tìm thấy camera trên thiết bị này.'
              : failure.name === 'NotReadableError' || failure.name === 'TrackStartError'
                ? 'Camera đang được ứng dụng khác sử dụng. Hãy đóng ứng dụng đó rồi thử lại.'
                : 'Không thể bật camera.'
        throw new Error(message)
      }
    }

    const track = active.getVideoTracks()[0]
    const trackSettings = track?.getSettings?.() ?? {}
    const resolvedFacing = trackSettings.facingMode || direction
    activeDeviceIdRef.current = trackSettings.deviceId || deviceId || ''
    setFacing(resolvedFacing)
    setCameraLabel(track?.label || (resolvedFacing === 'user' ? 'Camera trước' : 'Camera sau'))

    navigator.mediaDevices
      .enumerateDevices()
      .then((devices) => {
        const inputs = devices.filter((d) => d.kind === 'videoinput')
        videoDevicesRef.current = inputs
        setCanSwitch(inputs.length > 1)
      })
      .catch(() => {})

    return { stream: active, track, facing: resolvedFacing }
  }, [])

  const switchCamera = useCallback(
    async (requestedFacing) => {
      if (!streamRef.current) return { ok: false, message: 'Camera chưa được bật.' }
      const targetFacing = requestedFacing || (facingRef.current === 'user' ? 'environment' : 'user')
      let nextDeviceId = ''
      const inputs = videoDevicesRef.current
      if (!requestedFacing && inputs.length > 1 && activeDeviceIdRef.current) {
        const idx = inputs.findIndex((item) => item.deviceId === activeDeviceIdRef.current)
        if (idx >= 0) {
          nextDeviceId = inputs[(idx + 1) % inputs.length]?.deviceId || ''
        }
      }

      setBusy(true)
      setError('')
      const oldStream = streamRef.current
      const oldTrack = oldStream.getVideoTracks()[0]

      try {
        let acquired
        try {
          acquired = await acquireCameraStream(targetFacing, nextDeviceId)
        } catch {
          // Some mobile devices cannot hold two active camera tracks simultaneously: stop old first, then retry
          oldStream.getTracks().forEach((t) => t.stop())
          acquired = await acquireCameraStream(targetFacing, nextDeviceId)
        }

        streamRef.current = acquired.stream
        if (videoRef.current) {
          videoRef.current.srcObject = acquired.stream
          videoRef.current.play().catch(() => {})
        }

        // Prefer RTCRtpSender.replaceTrack() to avoid renegotiation or dropping pairing
        const pc = pcRef.current
        const videoSender = pc?.getSenders?.().find((s) => s.track?.kind === 'video')
        if (videoSender && acquired.track) {
          await videoSender.replaceTrack(acquired.track)
        } else if (pc && pairingIdRef.current && senderCredRef.current) {
          await createOfferAndSend(pairingIdRef.current, senderCredRef.current, acquired.stream, { iceRestart: false })
        }

        if (oldTrack && oldTrack !== acquired.track) {
          try {
            oldTrack.stop()
          } catch {
            // Already stopped
          }
        }

        acquired.track.addEventListener('ended', () => {
          if (streamRef.current === acquired.stream) {
            stopLocalMedia()
            closePeerConnection()
            setError('Camera trên thiết bị đã bị ngắt. Bạn có thể bật lại camera.')
          }
        })

        sendWs({
          type: 'camera.switch.result',
          pairing_id: pairingIdRef.current,
          payload: { ok: true, facing: acquired.facing },
        })
        return { ok: true, facing: acquired.facing }
      } catch (failure) {
        const msg = failure?.message || 'Không thể đổi camera trên thiết bị này.'
        setError(msg)
        sendWs({
          type: 'camera.switch.result',
          pairing_id: pairingIdRef.current,
          payload: { ok: false, message: msg },
        })
        return { ok: false, message: msg }
      } finally {
        setBusy(false)
      }
    },
    [acquireCameraStream, closePeerConnection, createOfferAndSend, sendWs, stopLocalMedia],
  )

  const connectSignaling = useCallback(
    (pairingId, senderCredential) => {
      closeWebSocket()
      intentionalCloseRef.current = false
      setWsState('connecting')

      const ws = new WebSocket(buildRemoteWsUrl())
      wsRef.current = ws

      ws.onopen = () => {
        if (wsRef.current !== ws) return
        reconnectAttemptRef.current = 0
        ws.send(
          JSON.stringify({
            type: 'connection.auth',
            pairing_id: pairingId,
            role: 'sender',
            payload: { credential: senderCredential },
          }),
        )
      }

      ws.onmessage = async (event) => {
        if (wsRef.current !== ws) return
        let msg
        try {
          msg = JSON.parse(event.data)
        } catch {
          return
        }

        if (msg.type === 'connection.auth' && msg.payload?.ok) {
          setWsState('open')
          setPairing((prev) =>
            prev
              ? {
                  ...prev,
                  status: msg.payload.status || prev.status,
                  session_label: msg.payload.session_label || prev.session_label,
                }
              : prev,
          )
          if (heartbeatTimerRef.current) window.clearInterval(heartbeatTimerRef.current)
          heartbeatTimerRef.current = window.setInterval(() => {
            sendWs({ type: 'connection.heartbeat', pairing_id: pairingId, payload: {} })
          }, 15000)
          return
        }

        if (msg.type === 'pairing.approved') {
          setPairing((prev) =>
            prev
              ? {
                  ...prev,
                  status: 'approved',
                  session_label: msg.payload?.session_label || prev.session_label,
                }
              : prev,
          )
          setNotice('Giảng viên đã phê duyệt thiết bị. Hãy xác nhận đồng ý và bấm Bật camera.')
          return
        }

        if (msg.type === 'pairing.rejected') {
          cleanupAll()
          senderCredRef.current = ''
          setPairing((prev) => (prev ? { ...prev, status: 'rejected' } : null))
          setError('Giảng viên đã từ chối yêu cầu kết nối từ thiết bị này.')
          return
        }

        if (msg.type === 'webrtc.answer') {
          const pc = pcRef.current
          if (!pc) return
          if (typeof msg.generation === 'number' && msg.generation < generationRef.current) return
          try {
            await pc.setRemoteDescription(new RTCSessionDescription(msg.payload))
            const queued = pendingIceRef.current.splice(0)
            for (const cand of queued) {
              try {
                await pc.addIceCandidate(new RTCIceCandidate(cand))
              } catch {
                // Ignore stale ICE
              }
            }
          } catch {
            setError('Không thể hoàn tất kết nối WebRTC với máy giảng viên.')
          }
          return
        }

        if (msg.type === 'webrtc.ice-candidate') {
          if (typeof msg.generation === 'number' && msg.generation < generationRef.current) return
          const cand = msg.payload?.candidate
          if (!cand) return
          const pc = pcRef.current
          if (pc && pc.remoteDescription) {
            try {
              await pc.addIceCandidate(new RTCIceCandidate(cand))
            } catch {
              // Ignore benign ICE error
            }
          } else {
            pendingIceRef.current.push(cand)
          }
          return
        }

        if (msg.type === 'webrtc.ice-restart') {
          if (streamRef.current && senderCredRef.current && pairingIdRef.current) {
            createOfferAndSend(pairingIdRef.current, senderCredRef.current, streamRef.current, {
              iceRestart: true,
            }).catch(() => {})
          }
          return
        }

        if (msg.type === 'camera.switch.request') {
          if (streamRef.current) {
            switchCamera(msg.payload?.facing)
          } else {
            sendWs({
              type: 'camera.switch.result',
              pairing_id: pairingId,
              payload: { ok: false, message: 'Thiết bị chưa bật camera.' },
            })
          }
          return
        }

        if (msg.type === 'connection.revoked' || msg.type === 'connection.disconnect') {
          const reason = msg.payload?.reason
          cleanupAll()
          senderCredRef.current = ''
          setPairing((prev) =>
            prev
              ? { ...prev, status: msg.type === 'connection.revoked' ? 'revoked' : 'disconnected' }
              : null,
          )
          setNotice(
            reason === 'session_ended'
              ? 'Buổi điểm danh đã kết thúc. Camera đã được ngắt an toàn.'
              : 'Kết nối camera đã được ngắt bởi giảng viên.',
          )
          return
        }

        if (msg.type === 'error') {
          setError(msg.payload?.message || 'Lỗi kết nối Remote Vision.')
        }
      }

      ws.onclose = (event) => {
        if (wsRef.current !== ws) return
        wsRef.current = null
        if (heartbeatTimerRef.current) {
          window.clearInterval(heartbeatTimerRef.current)
          heartbeatTimerRef.current = null
        }
        if (intentionalCloseRef.current || [4401, 4403, 4009].includes(event.code)) {
          setWsState('closed')
          return
        }
        setWsState('reconnecting')
        const delay = computeReconnectDelayMs(reconnectAttemptRef.current++)
        reconnectTimerRef.current = window.setTimeout(() => {
          if (pairingIdRef.current === pairingId && senderCredRef.current === senderCredential) {
            connectSignaling(pairingId, senderCredential)
          }
        }, delay)
      }
    },
    [cleanupAll, closeWebSocket, createOfferAndSend, sendWs, switchCamera],
  )

  // Fallback status polling while waiting for lecturer approval (in case WS reconnects)
  useEffect(() => {
    if (!pairing || pairing.status !== 'requested' || !senderCredRef.current) return undefined
    const id = window.setInterval(() => {
      remoteApi(`/pairings/${pairing.pairing_id}`, { credential: senderCredRef.current })
        .then((latest) => {
          setPairing((prev) => (prev ? { ...prev, ...latest } : latest))
        })
        .catch(() => {})
    }, 3000)
    return () => window.clearInterval(id)
  }, [pairing?.pairing_id, pairing?.status])

  async function handleJoin(event) {
    event.preventDefault()
    const cleanCode = normalizePairingCode(codeInput)
    if (!qrToken && cleanCode.length !== 6) {
      setError('Hãy nhập đủ 6 chữ số mã kết nối hoặc quét mã QR từ màn hình giảng viên.')
      return
    }
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const payload = {
        ...(qrToken ? { token: qrToken } : { code: cleanCode }),
        device_label: deviceLabel.trim() || defaultDevice.current.label,
        device_category: defaultDevice.current.category,
      }
      const joined = await remoteApi('/pairings/join', { method: 'POST', body: payload })
      pairingIdRef.current = joined.pairing_id
      senderCredRef.current = joined.sender_credential
      setQrToken('')
      setCodeInput('')
      setPairing(joined)
      connectSignaling(joined.pairing_id, joined.sender_credential)
    } catch (failure) {
      setError(failure.message)
      if (qrToken && [409, 410].includes(failure.status)) {
        setQrToken('')
      }
    } finally {
      setBusy(false)
    }
  }

  async function handleStartStreaming() {
    if (!consent || !pairing || !senderCredRef.current) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const acquired = await acquireCameraStream(facing)
      streamRef.current = acquired.stream
      streamStartAtRef.current = Date.now()
      setStreaming(true)
      if (videoRef.current) {
        videoRef.current.srcObject = acquired.stream
        videoRef.current.play().catch(() => {})
      }

      // Optional Screen Wake Lock (gracefully ignored when unsupported)
      if (navigator.wakeLock?.request) {
        navigator.wakeLock
          .request('screen')
          .then((lock) => {
            wakeLockRef.current = lock
            setWakeLocked(true)
          })
          .catch(() => setWakeLocked(false))
      }

      acquired.track.addEventListener('ended', () => {
        if (streamRef.current === acquired.stream) {
          stopLocalMedia()
          closePeerConnection()
          sendWs({ type: 'stream.stopped', pairing_id: pairing.pairing_id, payload: {} })
          setError('Camera đã ngắt. Bấm Bật camera để truyền lại.')
        }
      })

      sendWs({
        type: 'stream.started',
        pairing_id: pairing.pairing_id,
        payload: { facing: acquired.facing },
      })
      await createOfferAndSend(pairing.pairing_id, senderCredRef.current, acquired.stream)
    } catch (failure) {
      stopLocalMedia()
      closePeerConnection()
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  async function handleStopAndDisconnect() {
    setBusy(true)
    const pid = pairingIdRef.current
    const cred = senderCredRef.current
    try {
      if (pid && cred) {
        sendWs({
          type: 'connection.disconnect',
          pairing_id: pid,
          payload: { reason: 'stopped_by_sender' },
        })
        await remoteApi(`/pairings/${pid}/disconnect`, {
          method: 'POST',
          credential: cred,
          body: { reason: 'stopped_by_sender' },
        }).catch(() => {})
      }
    } finally {
      cleanupAll()
      senderCredRef.current = ''
      setPairing((prev) => (prev ? { ...prev, status: 'disconnected' } : null))
      setNotice('Đã dừng truyền hình ảnh và ngắt kết nối camera an toàn.')
      setBusy(false)
    }
  }

  function handleReset() {
    cleanupAll()
    senderCredRef.current = ''
    pairingIdRef.current = ''
    setPairing(null)
    setConsent(false)
    setError('')
    setNotice('')
  }

  const statusMeta = REMOTE_STATUS_META[pairing?.status || 'idle'] || REMOTE_STATUS_META.idle
  const isTerminal = pairing && TERMINAL_STATES.has(pairing.status)
  const canStream = pairing && ['approved', 'connecting', 'connected', 'reconnecting'].includes(pairing.status)

  return (
    <div className="cc-rv-sender-shell">
      <header className="cc-rv-sender-header">
        <div className="cc-rv-sender-brand">
          <AttendixMark size={34} />
          <div>
            <strong>Attendix Remote Vision</strong>
            <span>Thiết bị truyền camera từ xa</span>
          </div>
        </div>
        {pairing && (
          <StatusBadge tone={streaming && rtcState === 'connected' ? 'success' : statusMeta.tone} size="sm">
            {streaming && rtcState === 'connected' ? 'Đang truyền LIVE' : statusMeta.label}
          </StatusBadge>
        )}
      </header>

      <main className="cc-rv-sender-main">
        {featureState.loading ? (
          <Card padding="lg">
            <Loading>Đang kiểm tra dịch vụ Remote Vision…</Loading>
          </Card>
        ) : !featureState.enabled ? (
          <Card padding="lg">
            <Alert tone="warning" title="Tính năng Camera từ xa hiện đang tạm tắt">
              Quản trị viên chưa bật tính năng Remote Vision trên hệ thống này. Hãy liên hệ giảng viên hoặc sử dụng camera trực tiếp trên máy tính.
            </Alert>
          </Card>
        ) : !pairing ? (
          <Card className="cc-rv-sender-card">
            <CardBody className="cc-rv-sender-body">
              <div className="cc-rv-sender-intro">
                <span className="cc-rv-icon-circle" aria-hidden="true">
                  <Smartphone size={22} />
                </span>
                <div>
                  <h1>Kết nối camera từ xa</h1>
                  <p>
                    {qrToken
                      ? 'Đã nhận mã ghép nối từ QR Code. Xác nhận gửi yêu cầu tới màn hình điểm danh của giảng viên.'
                      : 'Nhập mã 6 chữ số hiển thị trên màn hình Obsidian AI Command Center của giảng viên.'}
                  </p>
                </div>
              </div>

              <form className="cc-rv-join-form" onSubmit={handleJoin}>
                {qrToken ? (
                  <Alert tone="info" title="Sẵn sàng ghép nối bằng QR Code">
                    Mã QR một lần đã được nạp an toàn vào bộ nhớ tạm và xóa khỏi thanh địa chỉ trình duyệt.
                  </Alert>
                ) : (
                  <Input
                    label="Mã kết nối 6 chữ số"
                    placeholder="Ví dụ: 482910"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={7}
                    value={codeInput}
                    onChange={(event) => setCodeInput(normalizePairingCode(event.target.value))}
                    required
                  />
                )}

                <Input
                  label="Tên nhận diện thiết bị (hiển thị cho giảng viên)"
                  placeholder="Ví dụ: iPhone của giảng viên"
                  maxLength={80}
                  value={deviceLabel}
                  onChange={(event) => setDeviceLabel(event.target.value)}
                />

                {error && <ErrorState>{error}</ErrorState>}

                <div className="cc-rv-sender-actions">
                  <Button type="submit" loading={busy} leftIcon={Wifi}>
                    {qrToken ? 'Xác nhận ghép nối QR' : 'Gửi yêu cầu ghép nối'}
                  </Button>
                  {qrToken && (
                    <Button variant="secondary" type="button" onClick={() => setQrToken('')}>
                      Nhập mã 6 số thay thế
                    </Button>
                  )}
                </div>
              </form>
            </CardBody>
          </Card>
        ) : (
          <Card className="cc-rv-sender-card">
            <CardBody className="cc-rv-sender-body">
              <div className="cc-rv-session-strip">
                <div>
                  <span className="cc-rv-strip-label">Phiên điểm danh</span>
                  <strong>{pairing.session_label || 'Phiên Attendix'}</strong>
                </div>
                <Badge tone="neutral" size="sm">Video only · Không thu âm</Badge>
              </div>

              {notice && <Alert tone="info">{notice}</Alert>}
              {error && <ErrorState>{error}</ErrorState>}

              {pairing.status === 'requested' && (
                <div className="cc-rv-waiting-box" role="status" aria-live="polite">
                  <Loading>Đang chờ giảng viên phê duyệt thiết bị này trên màn hình điểm danh…</Loading>
                  <p>Camera chỉ được bật sau khi giảng viên chấp nhận và bạn chủ động bấm Bật camera.</p>
                  <Button variant="secondary" size="sm" disabled={busy} onClick={handleStopAndDisconnect}>
                    Hủy yêu cầu
                  </Button>
                </div>
              )}

              {canStream && !streaming && (
                <div className="cc-rv-consent-box">
                  <div className="cc-rv-consent-head">
                    <ShieldCheck size={20} aria-hidden="true" />
                    <strong>Sẵn sàng truyền camera</strong>
                  </div>
                  <p>
                    Camera của thiết bị này sẽ truyền hình ảnh trực tiếp tới phiên điểm danh Attendix đã được phê duyệt. Bạn có thể dừng truyền bất cứ lúc nào.
                  </p>
                  <Checkbox
                    label="Tôi đồng ý bật camera và truyền video trực tiếp tới phiên điểm danh này"
                    description="Chỉ truyền video (không thu âm, không tự động lưu tệp video)."
                    checked={consent}
                    onChange={(event) => setConsent(event.target.checked)}
                  />
                  <div className="cc-rv-sender-actions">
                    <Button
                      leftIcon={Camera}
                      loading={busy}
                      disabled={!consent}
                      onClick={handleStartStreaming}
                    >
                      Bật camera & Bắt đầu truyền
                    </Button>
                    <Button variant="danger" leftIcon={Square} disabled={busy} onClick={handleStopAndDisconnect}>
                      Ngắt kết nối
                    </Button>
                  </div>
                </div>
              )}

              {streaming && (
                <div className="cc-rv-stream-wrap">
                  <div className="live-preview cc-rv-preview">
                    <video
                      ref={videoRef}
                      className={facing === 'user' ? 'live-mirror' : ''}
                      autoPlay
                      playsInline
                      muted
                      aria-label="Xem trước camera đang truyền"
                    />
                    <div className="cc-cmd-hud-top">
                      <div className="cc-cmd-hud-cluster">
                        <span className="cc-cmd-hud-pill cc-cmd-hud-pill--live">
                          <span className="cc-cmd-live-dot" aria-hidden="true" />
                          LIVE
                        </span>
                        <span className="cc-cmd-hud-pill">{cameraLabel}</span>
                        <span className="cc-cmd-hud-pill">
                          <Clock size={12} aria-hidden="true" />
                          {formatElapsedSeconds(elapsedSeconds)}
                        </span>
                      </div>
                      <span className="cc-cmd-hud-pill">
                        {rtcState === 'connected' ? (
                          <>
                            <CheckCircle2 size={12} aria-hidden="true" />
                            Đã kết nối
                          </>
                        ) : wsState === 'reconnecting' || rtcState === 'reconnecting' ? (
                          <>
                            <WifiOff size={12} aria-hidden="true" />
                            Đang kết nối lại
                          </>
                        ) : (
                          'Đang thiết lập WebRTC…'
                        )}
                      </span>
                    </div>
                  </div>

                  {!wakeLocked && (
                    <p className="cc-rv-hint">
                      Giữ màn hình điện thoại mở trong suốt quá trình điểm danh để tránh hệ điều hành tạm dừng camera.
                    </p>
                  )}

                  <div className="cc-rv-sender-actions">
                    {canSwitch && (
                      <Button
                        variant="secondary"
                        leftIcon={RefreshCw}
                        loading={busy}
                        onClick={() => switchCamera()}
                      >
                        Đổi camera ({facing === 'user' ? 'Sau' : 'Trước'})
                      </Button>
                    )}
                    <Button
                      variant="danger"
                      leftIcon={CameraOff}
                      disabled={busy}
                      onClick={handleStopAndDisconnect}
                    >
                      Dừng truyền
                    </Button>
                  </div>
                </div>
              )}

              {isTerminal && (
                <div className="cc-rv-sender-actions">
                  <Button variant="secondary" onClick={handleReset}>
                    Ghép nối phiên mới
                  </Button>
                </div>
              )}
            </CardBody>
          </Card>
        )}
      </main>
    </div>
  )
}
