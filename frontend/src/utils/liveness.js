export const LIVENESS_STATUS_META = {
  LIVE_VERIFIED: { label: 'Đã xác minh Liveness', shortLabel: 'Đã xác minh', tone: 'success' },
  CHECKING: { label: 'Đang xác minh', shortLabel: 'Đang kiểm tra', tone: 'warning' },
  CHALLENGE_REQUIRED: { label: 'Cần thực hiện thử thách', shortLabel: 'Cần thử thách', tone: 'warning' },
  SUSPECTED_SPOOF: { label: 'Nghi ngờ giả mạo', shortLabel: 'Nghi ngờ giả mạo', tone: 'danger' },
  INCONCLUSIVE: { label: 'Chưa đủ bằng chứng', shortLabel: 'Chưa rõ', tone: 'warning' },
  EXPIRED: { label: 'Hết hạn xác minh', shortLabel: 'Hết hạn', tone: 'neutral' },
  UNVERIFIED: { label: 'Chưa xác định', shortLabel: 'Chưa xác định', tone: 'neutral' },
}

export const SPOOF_ALERT_MESSAGE = 'Nghi ngờ giả mạo khuôn mặt — cần xác minh trực tiếp.'

export const LIVENESS_MODE_OPTIONS = [
  { value: 'off', label: 'Liveness chưa bật', shortLabel: 'Tắt' },
  { value: 'advisory', label: 'Liveness hỗ trợ rà soát', shortLabel: 'Hỗ trợ rà soát' },
  { value: 'enforced', label: 'Liveness bắt buộc', shortLabel: 'Bắt buộc' },
]

export const CHALLENGE_ACTION_OPTIONS = [
  { value: '', label: 'Thử thách ngẫu nhiên' },
  { value: 'blink', label: 'Chớp mắt tự nhiên' },
  { value: 'turn_left', label: 'Quay đầu nhẹ sang trái' },
  { value: 'turn_right', label: 'Quay đầu nhẹ sang phải' },
  { value: 'nod', label: 'Gật đầu nhẹ' },
]

export const REASON_LABELS = {
  minifasnet_spoof: 'Mô hình MiniFASNet phát hiện dấu hiệu giả mạo (ảnh in / màn hình)',
  minifasnet_inconclusive: 'Điểm MiniFASNet chưa đủ ngưỡng an toàn — cần thử thách chủ động',
  minifasnet_hybrid_verified: 'Đạt xác minh MiniFASNet đa khung hình & chuyển động tự nhiên',
  pad_model_unavailable: 'Mô hình chống giả mạo chưa sẵn sàng (fail-closed)',
  duplicate_frame_replay: 'Phát hiện khung hình trùng lặp / phát lại',
  stale_replayed_frame: 'Khung hình cũ hoặc không hợp lệ',
  liveness_expired: 'Kết quả Liveness đã hết hạn',
  challenge_required: 'Cần thực hiện thử thách xác minh người thật',
  screen_moire_detected: 'Phát hiện vân màn hình / moiré',
  flat_print_chrominance: 'Độ biến thiên màu sắc phẳng (dấu hiệu ảnh in)',
  screen_specular_glare: 'Phản chiếu chói bề mặt màn hình',
  static_replay_frame: 'Khung hình tĩnh / lặp lại liên tiếp',
  quality_face_too_small: 'Khuôn mặt còn xa camera',
  quality_low_light: 'Ánh sáng yếu',
  quality_overexposed: 'Ngược sáng / chói',
  quality_blurry: 'Ảnh mờ chưa đủ nét',
  quality_occluded: 'Khuôn mặt bị che khuất một phần',
  quality_off_pose: 'Khuôn mặt chưa nhìn thẳng',
  hybrid_multi_frame_ok: 'Đạt kiểm tra đa khung hình',
  challenge_expired: 'Hết thời gian thực hiện thử thách',
  passive_disabled: 'Passive PAD đang tắt',
  insufficient_evidence: 'Chưa đủ bằng chứng sinh trắc',
}

export function formatReasonCode(code) {
  if (!code) return ''
  if (code.startsWith('challenge_passed:')) {
    return 'Hoàn thành thử thách chủ động'
  }
  if (code.startsWith('awaiting_')) {
    return 'Đang chờ thực hiện thử thách'
  }
  return REASON_LABELS[code] || code
}

export function getLivenessMeta(status) {
  return LIVENESS_STATUS_META[status] || LIVENESS_STATUS_META.UNVERIFIED
}

export function summarizeFrameLiveness(frameResult) {
  const faces = frameResult?.faces ?? []
  const withLiveness = faces.filter((f) => f.liveness)
  if (!withLiveness.length) {
    return {
      status: 'UNVERIFIED',
      guidance: '',
      needsReview: false,
      activeChallenge: null,
      verifiedCount: 0,
      reviewCount: 0,
    }
  }
  const suspected = withLiveness.find((f) => f.liveness.status === 'SUSPECTED_SPOOF')
  const challengeRequired = withLiveness.find(
    (f) => f.liveness.status === 'CHALLENGE_REQUIRED' || f.liveness.challenge?.status === 'pending',
  )
  const inconclusive = withLiveness.find(
    (f) => f.liveness.status === 'INCONCLUSIVE' || f.liveness.status === 'EXPIRED',
  )
  const checking = withLiveness.find((f) => f.liveness.status === 'CHECKING')
  const unverified = withLiveness.find((f) => f.liveness.status === 'UNVERIFIED')
  const verifiedCount = withLiveness.filter((f) => f.liveness.status === 'LIVE_VERIFIED').length
  const reviewCount = withLiveness.filter((f) => f.liveness.needs_review).length

  if (suspected) {
    return {
      status: 'SUSPECTED_SPOOF',
      guidance: suspected.liveness.guidance || SPOOF_ALERT_MESSAGE,
      needsReview: true,
      activeChallenge: null,
      verifiedCount,
      reviewCount,
    }
  }
  if (challengeRequired) {
    return {
      status: 'CHALLENGE_REQUIRED',
      guidance:
        challengeRequired.liveness.guidance
        || (challengeRequired.liveness.challenge?.prompt
          ? `Yêu cầu xác minh: ${challengeRequired.liveness.challenge.prompt}`
          : 'Cần thực hiện thử thách xác minh người thật.'),
      needsReview: reviewCount > 0,
      activeChallenge: challengeRequired.liveness.challenge || null,
      verifiedCount,
      reviewCount,
    }
  }
  if (inconclusive) {
    return {
      status: inconclusive.liveness.status,
      guidance: inconclusive.liveness.guidance || 'Chưa đủ bằng chứng Liveness — cần xác minh trực tiếp.',
      needsReview: true,
      activeChallenge: null,
      verifiedCount,
      reviewCount,
    }
  }
  if (checking) {
    return {
      status: 'CHECKING',
      guidance: checking.liveness.guidance || 'Đang xác minh Liveness...',
      needsReview: false,
      activeChallenge: null,
      verifiedCount,
      reviewCount,
    }
  }
  if (unverified) {
    return {
      status: 'UNVERIFIED',
      guidance: unverified.liveness.guidance || 'Chưa xác định Liveness.',
      needsReview: false,
      activeChallenge: null,
      verifiedCount,
      reviewCount,
    }
  }
  return {
    status: 'LIVE_VERIFIED',
    guidance: 'Đã xác minh Liveness.',
    needsReview: false,
    activeChallenge: null,
    verifiedCount,
    reviewCount,
  }
}
