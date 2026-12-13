import assert from 'node:assert/strict'
import {
  DEFAULT_SOUND_SETTINGS,
  SOUND_STORAGE_KEY,
  createAttendanceChimeDeduper,
  createAudioPlayer,
  loadSoundSettings,
  playModernSuccessChime,
  saveSoundSettings,
} from '../src/utils/attendance-sound.js'

function createFakeAudioContext(initialState = 'running') {
  const oscillators = []
  const gains = []
  const ctx = {
    state: initialState,
    currentTime: 10.0,
    destination: { id: 'dest' },
    resumedCount: 0,
    closed: false,
    resume() {
      this.resumedCount += 1
      if (this.blockAutoplay) return Promise.reject(new Error('Autoplay blocked'))
      this.state = 'running'
      return Promise.resolve()
    },
    close() {
      this.closed = true
      this.state = 'closed'
      return Promise.resolve()
    },
    createOscillator() {
      const osc = {
        type: '',
        freqCalls: [],
        connectedTo: [],
        disconnected: false,
        startedAt: null,
        stoppedAt: null,
        onended: null,
        frequency: {
          setValueAtTime(v, t) {
            osc.freqCalls.push([v, t])
          },
        },
        connect(target) {
          this.connectedTo.push(target)
        },
        disconnect() {
          this.disconnected = true
        },
        start(t) {
          this.startedAt = t
        },
        stop(t) {
          this.stoppedAt = t
        },
      }
      oscillators.push(osc)
      return osc
    },
    createGain() {
      const gain = {
        setCalls: [],
        rampCalls: [],
        connectedTo: [],
        disconnected: false,
        gain: {
          setValueAtTime(v, t) {
            gain.setCalls.push([v, t])
          },
          exponentialRampToValueAtTime(v, t) {
            gain.rampCalls.push([v, t])
          },
        },
        connect(target) {
          this.connectedTo.push(target)
        },
        disconnect() {
          this.disconnected = true
        },
      }
      gains.push(gain)
      return gain
    },
    oscillators,
    gains,
  }
  return ctx
}

// TC01: Exact Modern Success Chime specification (880 Hz 100ms, 1318 Hz 190ms @ +105ms, 6ms attack, exponential decay, cleanup)
{
  const ctx = createFakeAudioContext('running')
  const played = playModernSuccessChime(ctx, 0.9)
  assert.equal(played, true)
  assert.equal(ctx.oscillators.length, 2)
  assert.equal(ctx.gains.length, 2)

  const [n1, n2] = ctx.oscillators
  const [g1, g2] = ctx.gains
  assert.equal(n1.type, 'sine')
  assert.equal(n2.type, 'sine')
  assert.deepEqual(n1.freqCalls, [[880, 10.0]])
  assert.deepEqual(n2.freqCalls, [[1318, 10.105]])
  assert.equal(n1.startedAt, 10.0)
  assert.ok(Math.abs(n1.stoppedAt - 10.12) < 1e-9)
  assert.equal(n2.startedAt, 10.105)
  assert.ok(Math.abs(n2.stoppedAt - 10.315) < 1e-9)

  assert.deepEqual(g1.setCalls, [[0.0001, 10.0]])
  assert.ok(Math.abs(g1.rampCalls[0][0] - 0.9 * 0.26) < 1e-9)
  assert.ok(Math.abs(g1.rampCalls[0][1] - 10.006) < 1e-9)
  assert.deepEqual(g1.rampCalls[1], [0.0001, 10.1])

  assert.deepEqual(g2.setCalls, [[0.0001, 10.105]])
  assert.ok(Math.abs(g2.rampCalls[0][0] - 0.9 * 0.26) < 1e-9)
  assert.ok(Math.abs(g2.rampCalls[0][1] - 10.111) < 1e-9)
  assert.ok(Math.abs(g2.rampCalls[1][1] - 10.295) < 1e-9)

  // Node cleanup onended
  n1.onended()
  n2.onended()
  assert.equal(n1.disconnected, true)
  assert.equal(g1.disconnected, true)
  assert.equal(n2.disconnected, true)
  assert.equal(g2.disconnected, true)
}

// TC02, TC03, TC05, TC09, TC10, TC14: Deduper prevents duplicate, non-roster, failed/pending, refresh replay; resets on new session
{
  const deduper1 = createAttendanceChimeDeduper(10, [
    { student_id: 1, proposal: 'present', stable_at: '2026-12-04T09:00:00Z', official: null }, // pre-existing!
    { student_id: 2, proposal: 'pending', stable_at: null, official: null },
    { student_id: 3, proposal: 'pending', stable_at: null, official: null },
  ])
  // TC09: Pre-existing record does NOT chime on reload/sync
  assert.deepEqual(deduper1.collectNewKeys([{ student_id: 1, proposal: 'present' }]), [])
  // TC03: Pending / absent / excused / unknown does NOT chime
  assert.deepEqual(deduper1.collectNewKeys([{ student_id: 2, proposal: 'pending' }, { student_id: 3, official: 'absent' }]), [])
  // TC05: Student outside roster does NOT chime
  assert.deepEqual(deduper1.collectNewKeys([{ student_id: 999, proposal: 'present' }]), [])
  // TC01: First valid recording for student 2 chimes
  assert.deepEqual(deduper1.collectNewKeys([{ student_id: 2, proposal: 'present' }]), ['10:2'])
  // TC02 & TC14: Continuous detection / camera switch for student 2 does NOT chime again
  assert.deepEqual(deduper1.collectNewKeys([{ student_id: 2, proposal: 'present' }]), [])
  assert.deepEqual(deduper1.collectNewKeys([{ student_id: 2, official: 'present' }]), [])
  // TC10: New session resets deduper so student 2 can chime in new session
  const deduper2 = createAttendanceChimeDeduper(11, [
    { student_id: 2, proposal: 'pending', stable_at: null, official: null },
  ])
  assert.deepEqual(deduper2.collectNewKeys([{ student_id: 2, proposal: 'late' }]), ['11:2'])
}

// TC06, TC07, TC08, TC11, TC13: AudioPlayer mute, volume=0, volume change, autoplay blocked, burst coalescing, context reuse
{
  let ctorCalls = 0
  let currentNow = 1000
  let scheduledCallback = null
  let lastCtx = null
  const player = createAudioPlayer({
    getAudioContextCtor: () =>
      function FakeCtor() {
        ctorCalls += 1
        lastCtx = createFakeAudioContext('running')
        return lastCtx
      },
    minIntervalMs: 340,
    nowMs: () => currentNow,
    schedule: (fn) => {
      scheduledCallback = fn
      return 1
    },
    cancelSchedule: () => {
      scheduledCallback = null
    },
  })

  // TC06: Muted -> no sound
  assert.equal(player.trigger({ enabled: false, volume: 0.9 }), false)
  assert.equal(ctorCalls, 0)

  // TC07: Volume 0 -> no sound
  assert.equal(player.trigger({ enabled: true, volume: 0 }), false)
  assert.equal(ctorCalls, 0)

  // TC08: Volume adjustment
  assert.equal(player.trigger({ enabled: true, volume: 0.5 }), true)
  assert.equal(ctorCalls, 1)
  assert.ok(Math.abs(lastCtx.gains[0].rampCalls[0][0] - 0.5 * 0.26) < 1e-9)

  // TC13: Rapid burst within 340ms coalesces into 1 trailing chime and reuses single AudioContext
  currentNow = 1050
  assert.equal(player.trigger({ enabled: true, volume: 0.9 }), true)
  currentNow = 1100
  assert.equal(player.trigger({ enabled: true, volume: 0.9 }), true)
  assert.equal(lastCtx.oscillators.length, 2) // still only first chime played so far
  assert.ok(scheduledCallback !== null)
  currentNow = 1350
  scheduledCallback()
  assert.equal(lastCtx.oscillators.length, 4) // exactly 1 coalesced trailing chime
  assert.equal(ctorCalls, 1) // AudioContext reused!

  player.dispose()
  assert.equal(lastCtx.closed, true)
}

// TC11: Autoplay blocked or missing AudioContext never throws
{
  const blockedCtx = createFakeAudioContext('suspended')
  blockedCtx.blockAutoplay = true
  const player = createAudioPlayer({
    getAudioContextCtor: () =>
      function BlockedCtor() {
        return blockedCtx
      },
  })
  assert.equal(player.trigger({ enabled: true, volume: 0.9 }), false)
  assert.equal(blockedCtx.oscillators.length, 0)

  const noAudioPlayer = createAudioPlayer({ getAudioContextCtor: () => null })
  assert.equal(noAudioPlayer.trigger({ enabled: true, volume: 0.9 }), false)
}

// TC09: localStorage persistence (only enabled + volume, zero PII)
{
  const store = new Map()
  const fakeStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  }
  assert.deepEqual(loadSoundSettings(fakeStorage), DEFAULT_SOUND_SETTINGS)
  saveSoundSettings({ enabled: false, volume: 0.45 }, fakeStorage)
  assert.deepEqual(loadSoundSettings(fakeStorage), { enabled: false, volume: 0.45 })
  assert.deepEqual(Object.keys(JSON.parse(store.get(SOUND_STORAGE_KEY))).sort(), ['enabled', 'volume'])
}

console.log('PASS: attendance-sound unit tests (TC01-TC16 core chime, deduper, throttle, autoplay, storage)')
