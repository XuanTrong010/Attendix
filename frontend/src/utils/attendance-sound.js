export const SOUND_STORAGE_KEY = 'campuscheck:attendance-sound'
export const DEFAULT_SOUND_SETTINGS = Object.freeze({ enabled: true, volume: 0.9 })
export const MODERN_CHIME_NOTES = Object.freeze([
  Object.freeze({ frequency: 880, delay: 0, duration: 0.1 }),
  Object.freeze({ frequency: 1318, delay: 0.105, duration: 0.19 }),
])

const MIN_CHIME_INTERVAL_MS = 340

export function clampVolume(value) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return DEFAULT_SOUND_SETTINGS.volume
  return Math.min(1, Math.max(0, Math.round(numeric * 100) / 100))
}

export function loadSoundSettings(storage = typeof window !== 'undefined' ? window.localStorage : null) {
  if (!storage) return { ...DEFAULT_SOUND_SETTINGS }
  try {
    const raw = storage.getItem(SOUND_STORAGE_KEY)
    if (!raw) return { ...DEFAULT_SOUND_SETTINGS }
    const parsed = JSON.parse(raw)
    return {
      enabled: typeof parsed?.enabled === 'boolean' ? parsed.enabled : DEFAULT_SOUND_SETTINGS.enabled,
      volume: parsed?.volume === undefined ? DEFAULT_SOUND_SETTINGS.volume : clampVolume(parsed.volume),
    }
  } catch {
    return { ...DEFAULT_SOUND_SETTINGS }
  }
}

export function saveSoundSettings(settings, storage = typeof window !== 'undefined' ? window.localStorage : null) {
  const safe = {
    enabled: Boolean(settings?.enabled),
    volume: clampVolume(settings?.volume),
  }
  if (!storage) return safe
  try {
    storage.setItem(SOUND_STORAGE_KEY, JSON.stringify(safe))
  } catch {
    // Ignore storage quota or private browsing errors
  }
  return safe
}

export function playModernSuccessChime(audioContext, volume = DEFAULT_SOUND_SETTINGS.volume) {
  if (!audioContext || audioContext.state !== 'running') return false

  const normalizedVolume = Math.min(1, Math.max(0, Number(volume)))
  if (!Number.isFinite(normalizedVolume) || normalizedVolume === 0) return false

  try {
    const now = audioContext.currentTime
    for (const { frequency, delay, duration } of MODERN_CHIME_NOTES) {
      const oscillator = audioContext.createOscillator()
      const gain = audioContext.createGain()
      const start = now + delay

      oscillator.type = 'sine'
      oscillator.frequency.setValueAtTime(frequency, start)

      gain.gain.setValueAtTime(0.0001, start)
      gain.gain.exponentialRampToValueAtTime(
        Math.max(0.0001, normalizedVolume * 0.26),
        start + 0.006,
      )
      gain.gain.exponentialRampToValueAtTime(0.0001, start + duration)

      oscillator.connect(gain)
      gain.connect(audioContext.destination)

      oscillator.start(start)
      oscillator.stop(start + duration + 0.02)

      oscillator.onended = () => {
        try {
          oscillator.disconnect()
        } catch {
          // Ignore already disconnected node
        }
        try {
          gain.disconnect()
        } catch {
          // Ignore already disconnected node
        }
      }
    }
    return true
  } catch {
    return false
  }
}

function isAttendedStatus(status) {
  return status === 'present' || status === 'late'
}

export function createAttendanceChimeDeduper(sessionId, initialParticipants = []) {
  const rosterIds = new Set()
  const playedKeys = new Set()

  for (const member of initialParticipants) {
    if (member?.student_id === undefined || member?.student_id === null) continue
    rosterIds.add(member.student_id)
    const alreadyRecorded =
      isAttendedStatus(member.official) ||
      isAttendedStatus(member.proposal) ||
      Boolean(member.stable_at)
    if (alreadyRecorded) {
      playedKeys.add(`${sessionId}:${member.student_id}`)
    }
  }

  return {
    sessionId,
    syncRoster(participants = []) {
      for (const member of participants) {
        if (member?.student_id !== undefined && member?.student_id !== null) {
          rosterIds.add(member.student_id)
        }
      }
    },
    collectNewKeys(records = []) {
      const fresh = []
      for (const record of records) {
        if (!record || record.student_id === undefined || record.student_id === null) continue
        if (!rosterIds.has(record.student_id)) continue
        const effectiveStatus = record.official ?? record.proposal ?? record.status
        if (!isAttendedStatus(effectiveStatus)) continue

        const studentKey = `${sessionId}:${record.student_id}`
        const eventKey = record.event_id ? `${sessionId}:event:${record.event_id}` : null
        if (playedKeys.has(studentKey) || (eventKey && playedKeys.has(eventKey))) continue

        playedKeys.add(studentKey)
        if (eventKey) playedKeys.add(eventKey)
        fresh.push(studentKey)
      }
      return fresh
    },
    hasPlayed(studentId) {
      return playedKeys.has(`${sessionId}:${studentId}`)
    },
  }
}

export function createAudioPlayer({
  getAudioContextCtor = () =>
    typeof window !== 'undefined' ? window.AudioContext || window.webkitAudioContext || null : null,
  minIntervalMs = MIN_CHIME_INTERVAL_MS,
  nowMs = () => Date.now(),
  schedule = (fn, ms) => setTimeout(fn, ms),
  cancelSchedule = (id) => clearTimeout(id),
} = {}) {
  let sharedContext = null
  let lastPlayedAt = 0
  let pendingTimer = null
  let pendingVolume = 0

  function ensureContext() {
    if (sharedContext && sharedContext.state !== 'closed') return sharedContext
    const Ctor = getAudioContextCtor()
    if (!Ctor) return null
    try {
      sharedContext = new Ctor()
      return sharedContext
    } catch {
      return null
    }
  }

  function unlock() {
    const ctx = ensureContext()
    if (!ctx) return Promise.resolve(false)
    if (ctx.state === 'running') return Promise.resolve(true)
    try {
      const resumed = ctx.resume?.()
      if (resumed && typeof resumed.then === 'function') {
        return resumed.then(() => ctx.state === 'running').catch(() => false)
      }
      return Promise.resolve(ctx.state === 'running')
    } catch {
      return Promise.resolve(false)
    }
  }

  function playNow(volume) {
    const ctx = ensureContext()
    if (!ctx) return false
    if (ctx.state === 'running') {
      const played = playModernSuccessChime(ctx, volume)
      if (played) lastPlayedAt = nowMs()
      return played
    }
    // Attempt non-blocking resume; never fail attendance if autoplay is blocked.
    unlock().then((ready) => {
      if (ready) {
        const played = playModernSuccessChime(ctx, volume)
        if (played) lastPlayedAt = nowMs()
      }
    })
    return false
  }

  function trigger({ enabled = true, volume = DEFAULT_SOUND_SETTINGS.volume, bypassThrottle = false } = {}) {
    const normalized = clampVolume(volume)
    if (!enabled || normalized === 0) return false

    if (bypassThrottle) {
      if (pendingTimer !== null) {
        cancelSchedule(pendingTimer)
        pendingTimer = null
      }
      return playNow(normalized)
    }

    const elapsed = nowMs() - lastPlayedAt
    if (lastPlayedAt === 0 || elapsed >= minIntervalMs) {
      return playNow(normalized)
    }

    // Coalesce rapid simultaneous recognitions into a single trailing chime without dropping events.
    pendingVolume = normalized
    if (pendingTimer === null) {
      pendingTimer = schedule(() => {
        pendingTimer = null
        playNow(pendingVolume)
      }, Math.max(0, minIntervalMs - elapsed))
    }
    return true
  }

  function clearPending() {
    if (pendingTimer !== null) {
      cancelSchedule(pendingTimer)
      pendingTimer = null
    }
  }

  function dispose() {
    clearPending()
    if (sharedContext && typeof sharedContext.close === 'function' && sharedContext.state !== 'closed') {
      try {
        sharedContext.close().catch?.(() => {})
      } catch {
        // Ignore close errors
      }
    }
    sharedContext = null
  }

  return { ensureContext, unlock, trigger, clearPending, dispose }
}

export const sharedAttendanceAudio = createAudioPlayer()
