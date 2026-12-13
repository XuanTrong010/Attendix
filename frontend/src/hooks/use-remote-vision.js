import { useCallback, useEffect, useRef, useState } from 'react'
import {
  buildRemoteWsUrl,
  computeReconnectDelayMs,
  createRequestId,
  remoteApi,
} from '../utils/remote-vision.js'

const TERMINAL_STATES = new Set(['disconnected', 'rejected', 'expired', 'revoked', 'failed'])

export function useRemoteVisionReceiver({ sessionId, sessionState, onRevoked }) {
  const [config, setConfig] = useState({
    loading: true,
    enabled: false,
    turnConfigured: false,
    turnProvider: 'none',
    pairingTtlSeconds: 300,
    reconnectGraceSeconds: 60,
  })
  const [pairing, setPairing] = useState(null)
  const [qrToken, setQrToken] = useState('')
  const [pairingCode, setPairingCode] = useState('')
  const [wsState, setWsState] = useState('idle') // idle | connecting | open | reconnecting | closed
  const [rtcState, setRtcState] = useState('idle') // idle | connecting | connected | reconnecting | disconnected | failed
  const [remoteStream, setRemoteStream] = useState(null)
  const [remoteVideoReady, setRemoteVideoReady] = useState(false)
  const [stats, setStats] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [switchingCamera, setSwitchingCamera] = useState(false)

  // Keep sensitive short-lived credentials strictly in memory (never localStorage)
  const receiverCredRef = useRef('')
  const pairingIdRef = useRef('')
  const wsRef = useRef(null)
  const pcRef = useRef(null)
  const pendingIceRef = useRef([])
  const generationRef = useRef(0)
  const reconnectAttemptRef = useRef(0)
  const reconnectTimerRef = useRef(null)
  const graceDeadlineRef = useRef(0)
  const heartbeatTimerRef = useRef(null)
  const statsTimerRef = useRef(null)
  const lastBytesRef = useRef(null)
  const intentionalCloseRef = useRef(false)
  const onRevokedRef = useRef(onRevoked)
  onRevokedRef.current = onRevoked
  const configRef = useRef(config)
  configRef.current = config

  const clearTimers = useCallback(() => {
    if (reconnectTimerRef.current) {
      window.clearTimeout(reconnectTimerRef.current)
      reconnectTimerRef.current = null
    }
    if (heartbeatTimerRef.current) {
      window.clearInterval(heartbeatTimerRef.current)
      heartbeatTimerRef.current = null
    }
    if (statsTimerRef.current) {
      window.clearInterval(statsTimerRef.current)
      statsTimerRef.current = null
    }
  }, [])

  const closePeerConnection = useCallback(() => {
    if (statsTimerRef.current) {
      window.clearInterval(statsTimerRef.current)
      statsTimerRef.current = null
    }
    lastBytesRef.current = null
    pendingIceRef.current = []
    if (pcRef.current) {
      try {
        pcRef.current.ontrack = null
        pcRef.current.onicecandidate = null
        pcRef.current.onconnectionstatechange = null
        pcRef.current.oniceconnectionstatechange = null
        pcRef.current.close()
      } catch {
        // Ignore already-closed peer connection
      }
      pcRef.current = null
    }
    setRemoteStream((prev) => {
      prev?.getTracks().forEach((t) => {
        try {
          t.stop()
        } catch {
          // Ignore track stop errors
        }
      })
      return null
    })
    setRemoteVideoReady(false)
    setStats(null)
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
        wsRef.current.close(1000, 'Closing receiver')
      } catch {
        // Ignore socket close errors
      }
      wsRef.current = null
    }
  }, [])

  const cleanupAll = useCallback(
    (resetPairing = false) => {
      intentionalCloseRef.current = true
      clearTimers()
      closePeerConnection()
      closeWebSocket()
      setWsState('idle')
      setRtcState('idle')
      setSwitchingCamera(false)
      if (resetPairing) {
        receiverCredRef.current = ''
        pairingIdRef.current = ''
        setPairing(null)
        setQrToken('')
        setPairingCode('')
      }
    },
    [clearTimers, closePeerConnection, closeWebSocket],
  )

  // Fetch feature config on mount / session change
  useEffect(() => {
    const controller = new AbortController()
    remoteApi('/config', { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) return
        setConfig({
          loading: false,
          enabled: Boolean(data.enabled),
          turnConfigured: Boolean(data.turn_configured),
          turnProvider: data.turn_provider || 'none',
          pairingTtlSeconds: data.pairing_ttl_seconds ?? 300,
          reconnectGraceSeconds: data.reconnect_grace_seconds ?? 60,
        })
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setConfig((prev) => ({ ...prev, loading: false, enabled: false }))
        }
      })
    return () => controller.abort()
  }, [sessionId])

  // Terminate remote connection immediately if attendance session closes or unmounts
  useEffect(() => {
    if (sessionState === 'review' || sessionState === 'saved') {
      if (pairingIdRef.current) {
        cleanupAll(true)
      }
    }
  }, [sessionState, cleanupAll])

  useEffect(() => () => cleanupAll(true), [cleanupAll])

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

  const startStatsPolling = useCallback((pc) => {
    if (statsTimerRef.current) window.clearInterval(statsTimerRef.current)
    lastBytesRef.current = null
    statsTimerRef.current = window.setInterval(async () => {
      if (!pc || pc.connectionState === 'closed') return
      try {
        const report = await pc.getStats()
        let rttMs = null
        let candidateType = null
        let fps = null
        let bitrateKbps = null
        let packetsLost = null
        let width = null
        let height = null
        const candidateById = new Map()
        let selectedLocalId = null
        let selectedRemoteId = null

        report.forEach((entry) => {
          if (entry.type === 'local-candidate' || entry.type === 'remote-candidate') {
            candidateById.set(entry.id, entry)
          } else if (entry.type === 'candidate-pair' && (entry.nominated || entry.state === 'succeeded')) {
            if (typeof entry.currentRoundTripTime === 'number') {
              rttMs = Math.round(entry.currentRoundTripTime * 1000)
            }
            selectedLocalId = entry.localCandidateId
            selectedRemoteId = entry.remoteCandidateId
          } else if (entry.type === 'inbound-rtp' && entry.kind === 'video') {
            if (typeof entry.framesPerSecond === 'number') fps = Math.round(entry.framesPerSecond)
            if (typeof entry.packetsLost === 'number') packetsLost = entry.packetsLost
            if (typeof entry.frameWidth === 'number') width = entry.frameWidth
            if (typeof entry.frameHeight === 'number') height = entry.frameHeight
            if (typeof entry.bytesReceived === 'number' && typeof entry.timestamp === 'number') {
              const prev = lastBytesRef.current
              if (prev && entry.timestamp > prev.timestamp) {
                const deltaBits = (entry.bytesReceived - prev.bytesReceived) * 8
                const deltaSec = (entry.timestamp - prev.timestamp) / 1000
                if (deltaSec > 0 && deltaBits >= 0) {
                  bitrateKbps = Math.round(deltaBits / deltaSec / 1000)
                }
              }
              lastBytesRef.current = { bytesReceived: entry.bytesReceived, timestamp: entry.timestamp }
            }
          }
        })

        const localCand = selectedLocalId ? candidateById.get(selectedLocalId) : null
        const remoteCand = selectedRemoteId ? candidateById.get(selectedRemoteId) : null
        if (localCand?.candidateType === 'relay' || remoteCand?.candidateType === 'relay') {
          candidateType = 'relay'
        } else if (localCand?.candidateType || remoteCand?.candidateType) {
          candidateType = 'direct'
        }

        setStats({ rttMs, fps, bitrateKbps, packetsLost, candidateType, width, height })
      } catch {
        // Ignore transient getStats errors
      }
    }, 3000)
  }, [])

  const ensurePeerConnection = useCallback(
    async (pairingId, generation) => {
      if (pcRef.current && pcRef.current.connectionState !== 'closed' && pcRef.current.connectionState !== 'failed') {
        return pcRef.current
      }
      closePeerConnection()
      const iceData = await remoteApi(`/ice-config?pairing_id=${encodeURIComponent(pairingId)}`)
      const pc = new RTCPeerConnection({
        iceServers: iceData.ice_servers?.length ? iceData.ice_servers : [],
      })
      pcRef.current = pc
      setRtcState('connecting')

      pc.onicecandidate = (event) => {
        if (!event.candidate) return
        sendWs({
          type: 'webrtc.ice-candidate',
          pairing_id: pairingId,
          generation: generationRef.current || generation,
          request_id: createRequestId('ice'),
          payload: { candidate: event.candidate.toJSON() },
        })
      }

      pc.ontrack = (event) => {
        const stream = event.streams?.[0] || new MediaStream([event.track])
        setRemoteStream(stream)
        setRtcState('connected')
        setError('')
        startStatsPolling(pc)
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
          setError('Kết nối video WebRTC tạm gián đoạn. Đang yêu cầu thiết lập lại ICE…')
          sendWs({
            type: 'webrtc.ice-restart',
            pairing_id: pairingId,
            generation: generationRef.current + 1,
            request_id: createRequestId('restart'),
            payload: { reason: 'receiver_ice_failed' },
          })
        }
      }

      pc.oniceconnectionstatechange = () => {
        if (pcRef.current !== pc) return
        if (pc.iceConnectionState === 'failed') {
          setRtcState('reconnecting')
        }
      }

      return pc
    },
    [closePeerConnection, sendWs, startStatsPolling],
  )

  const connectSignaling = useCallback(
    (pairingId, credential) => {
      closeWebSocket()
      intentionalCloseRef.current = false
      setWsState('connecting')

      const ws = new WebSocket(buildRemoteWsUrl())
      wsRef.current = ws

      ws.onopen = () => {
        if (wsRef.current !== ws) return
        reconnectAttemptRef.current = 0
        graceDeadlineRef.current = 0
        ws.send(
          JSON.stringify({
            type: 'connection.auth',
            pairing_id: pairingId,
            role: 'receiver',
            payload: { credential },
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
                  device_label: msg.payload.device_label || prev.device_label,
                  device_category: msg.payload.device_category || prev.device_category,
                }
              : prev,
          )
          if (heartbeatTimerRef.current) window.clearInterval(heartbeatTimerRef.current)
          heartbeatTimerRef.current = window.setInterval(() => {
            sendWs({ type: 'connection.heartbeat', pairing_id: pairingId, payload: {} })
          }, 15000)
          return
        }

        if (msg.type === 'pairing.request') {
          setPairing(msg.payload)
          setError('')
          return
        }

        if (msg.type === 'peer.ready') {
          setPairing((prev) =>
            prev
              ? {
                  ...prev,
                  status: msg.payload?.status || prev.status,
                  device_label: msg.payload?.device_label || prev.device_label,
                  device_category: msg.payload?.device_category || prev.device_category,
                }
              : prev,
          )
          return
        }

        if (msg.type === 'webrtc.offer') {
          const gen = typeof msg.generation === 'number' ? msg.generation : generationRef.current + 1
          if (gen < generationRef.current) return
          generationRef.current = gen
          try {
            const pc = await ensurePeerConnection(pairingId, gen)
            await pc.setRemoteDescription(new RTCSessionDescription(msg.payload))
            // Flush queued ICE candidates that arrived early
            const queued = pendingIceRef.current.splice(0)
            for (const cand of queued) {
              try {
                await pc.addIceCandidate(new RTCIceCandidate(cand))
              } catch {
                // Ignore stale ICE candidate
              }
            }
            const answer = await pc.createAnswer()
            await pc.setLocalDescription(answer)
            sendWs({
              type: 'webrtc.answer',
              pairing_id: pairingId,
              generation: gen,
              request_id: createRequestId('ans'),
              payload: { type: answer.type, sdp: answer.sdp },
            })
            setPairing((prev) => (prev ? { ...prev, status: 'connecting' } : prev))
          } catch (failure) {
            setRtcState('failed')
            setError(failure?.message || 'Không thể thương lượng kết nối WebRTC.')
          }
          return
        }

        if (msg.type === 'webrtc.ice-candidate') {
          const gen = typeof msg.generation === 'number' ? msg.generation : generationRef.current
          if (gen < generationRef.current) return
          const cand = msg.payload?.candidate
          if (!cand) return
          const pc = pcRef.current
          if (pc && pc.remoteDescription) {
            try {
              await pc.addIceCandidate(new RTCIceCandidate(cand))
            } catch {
              // Ignore benign ICE errors
            }
          } else {
            pendingIceRef.current.push(cand)
          }
          return
        }

        if (msg.type === 'stream.started') {
          const facing = msg.payload?.facing
          setPairing((prev) =>
            prev ? { ...prev, active_camera_facing: facing || prev.active_camera_facing } : prev,
          )
          return
        }

        if (msg.type === 'stream.stopped') {
          closePeerConnection()
          setRtcState('disconnected')
          setPairing((prev) => (prev ? { ...prev, status: 'reconnecting' } : prev))
          return
        }

        if (msg.type === 'camera.switch.result') {
          setSwitchingCamera(false)
          if (msg.payload?.ok && msg.payload?.facing) {
            setPairing((prev) => (prev ? { ...prev, active_camera_facing: msg.payload.facing } : prev))
          } else if (msg.payload?.message) {
            setError(msg.payload.message)
          }
          return
        }

        if (msg.type === 'connection.state') {
          const st = msg.payload?.state
          if (st === 'reconnecting') {
            setRtcState('reconnecting')
            setPairing((prev) => (prev ? { ...prev, status: 'reconnecting' } : prev))
          }
          return
        }

        if (msg.type === 'connection.revoked' || msg.type === 'connection.disconnect') {
          const reason = msg.payload?.reason || 'disconnected'
          cleanupAll(false)
          setPairing((prev) =>
            prev ? { ...prev, status: msg.type === 'connection.revoked' ? 'revoked' : 'disconnected' } : null,
          )
          receiverCredRef.current = ''
          onRevokedRef.current?.(reason)
          return
        }

        if (msg.type === 'error') {
          setError(msg.payload?.message || 'Lỗi tín hiệu camera từ xa.')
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
        // Reconnect signaling without restarting active camera if within grace period
        const graceMs = (configRef.current.reconnectGraceSeconds || 60) * 1000
        if (!graceDeadlineRef.current) graceDeadlineRef.current = Date.now() + graceMs
        if (Date.now() >= graceDeadlineRef.current) {
          setWsState('closed')
          setRtcState('disconnected')
          setError('Mất kết nối tín hiệu quá thời gian chờ. Hãy thử kết nối lại hoặc tạo mã mới.')
          return
        }
        setWsState('reconnecting')
        const delay = computeReconnectDelayMs(reconnectAttemptRef.current++)
        reconnectTimerRef.current = window.setTimeout(() => {
          if (pairingIdRef.current === pairingId && receiverCredRef.current === credential) {
            connectSignaling(pairingId, credential)
          }
        }, delay)
      }
    },
    [cleanupAll, closePeerConnection, closeWebSocket, ensurePeerConnection, sendWs],
  )

  const markRemoteMediaActive = useCallback(() => {
    setRemoteVideoReady(true)
    const pid = pairingIdRef.current
    if (!pid) return
    setPairing((prev) => (prev && !TERMINAL_STATES.has(prev.status) ? { ...prev, status: 'connected' } : prev))
    sendWs({
      type: 'connection.state',
      pairing_id: pid,
      payload: { state: 'connected' },
    })
  }, [sendWs])

  const createPairing = useCallback(
    async ({ replaceExisting = false } = {}) => {
      setBusy(true)
      setError('')
      try {
        cleanupAll(true)
        const created = await remoteApi('/pairings', {
          method: 'POST',
          body: { attendance_session_id: sessionId, replace_existing: replaceExisting },
        })
        pairingIdRef.current = created.pairing_id
        receiverCredRef.current = created.receiver_credential
        generationRef.current = 0
        setPairing(created)
        setQrToken(created.qr_token)
        setPairingCode(created.pairing_code)
        connectSignaling(created.pairing_id, created.receiver_credential)
        return created
      } catch (failure) {
        setError(failure.message)
        throw failure
      } finally {
        setBusy(false)
      }
    },
    [cleanupAll, connectSignaling, sessionId],
  )

  const approve = useCallback(async () => {
    const pid = pairingIdRef.current
    if (!pid) return
    setBusy(true)
    setError('')
    try {
      const updated = await remoteApi(`/pairings/${pid}/approve`, { method: 'POST' })
      setPairing(updated)
      setQrToken('')
      setPairingCode('')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }, [])

  const reject = useCallback(async () => {
    const pid = pairingIdRef.current
    if (!pid) return
    setBusy(true)
    setError('')
    try {
      const updated = await remoteApi(`/pairings/${pid}/reject`, { method: 'POST' })
      cleanupAll(false)
      setPairing(updated)
      receiverCredRef.current = ''
      setQrToken('')
      setPairingCode('')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }, [cleanupAll])

  const disconnect = useCallback(async () => {
    const pid = pairingIdRef.current
    setBusy(true)
    setError('')
    try {
      if (pid) {
        await remoteApi(`/pairings/${pid}/disconnect`, {
          method: 'POST',
          body: { reason: 'disconnected_by_lecturer' },
        }).catch(() => {})
      }
      cleanupAll(true)
    } finally {
      setBusy(false)
    }
  }, [cleanupAll])

  const requestSwitchCamera = useCallback(() => {
    const pid = pairingIdRef.current
    if (!pid) return
    const nextFacing = pairing?.active_camera_facing === 'user' ? 'environment' : 'user'
    setSwitchingCamera(true)
    setError('')
    const sent = sendWs({
      type: 'camera.switch.request',
      pairing_id: pid,
      request_id: createRequestId('switch'),
      payload: { facing: nextFacing },
    })
    if (!sent) {
      setSwitchingCamera(false)
      setError('Chưa kết nối tín hiệu với thiết bị camera.')
    }
  }, [pairing?.active_camera_facing, sendWs])

  const effectiveStatus = (() => {
    if (!pairing) return 'idle'
    if (TERMINAL_STATES.has(pairing.status)) return pairing.status
    if (remoteVideoReady && rtcState === 'connected') return 'connected'
    if (rtcState === 'reconnecting' || wsState === 'reconnecting') return 'reconnecting'
    if (rtcState === 'connecting' || pairing.status === 'connecting') return 'connecting'
    return pairing.status
  })()

  return {
    config,
    pairing,
    qrToken,
    pairingCode,
    status: effectiveStatus,
    wsState,
    rtcState,
    remoteStream,
    remoteVideoReady,
    stats,
    busy,
    error,
    switchingCamera,
    clearError: () => setError(''),
    createPairing,
    approve,
    reject,
    disconnect,
    requestSwitchCamera,
    markRemoteMediaActive,
  }
}
