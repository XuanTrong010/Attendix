import { memo } from 'react'
import { Shield, ShieldAlert, ShieldCheck, Sparkles } from 'lucide-react'
import {
  LIVENESS_MODE_OPTIONS,
  getLivenessMeta,
  summarizeFrameLiveness,
} from '../../utils/liveness.js'
import { Button, StatusBadge } from '../ui/index.js'

export const LivenessShieldBar = memo(function LivenessShieldBar({
  livenessConfig,
  frameResult,
  sessionState,
  busy = false,
  onChangeMode,
  onIssueChallenge,
  onJumpToConfirm,
}) {
  const mode = livenessConfig?.mode || 'enforced'
  const enabled = livenessConfig?.enabled !== false
  const isRunning = sessionState === 'running'
  const summary = summarizeFrameLiveness(frameResult)
  const statusMeta = getLivenessMeta(summary.status)

  const ShieldIcon =
    mode === 'off'
      ? Shield
      : summary.status === 'SUSPECTED_SPOOF'
        ? ShieldAlert
        : ShieldCheck

  return (
    <section className="cc-liveness-bar" aria-label="Attendix Security Shield — Strict Liveness V2">
      <div className="cc-liveness-bar-top">
        <div className="cc-liveness-brand">
          <span
            className={`cc-liveness-shield-icon cc-liveness-shield-icon--${
              mode === 'off' ? 'neutral' : statusMeta.tone
            }`}
            aria-hidden="true"
          >
            <ShieldIcon size={16} />
          </span>
          <div className="cc-liveness-heading">
            <strong>Security Shield · Strict Liveness V2</strong>
            <small>
              {mode === 'off'
                ? 'Đang tắt — chỉ chạy nhận diện khuôn mặt'
                : mode === 'enforced'
                  ? 'Chế độ bắt buộc (Fail-closed) — chỉ tự động đề xuất khi xác minh người thật'
                  : 'Chế độ hỗ trợ rà soát — vẫn chặn mẫu nghi ngờ giả mạo'}
            </small>
          </div>
        </div>

        <div className="cc-liveness-controls">
          <div className="cc-liveness-modes" role="group" aria-label="Chế độ Liveness">
            {LIVENESS_MODE_OPTIONS.map((opt) => {
              const active = mode === opt.value
              return (
                <button
                  key={opt.value}
                  type="button"
                  className={`cc-liveness-mode-btn ${active ? 'cc-liveness-mode-btn--active' : ''}`.trim()}
                  aria-pressed={active}
                  disabled={busy || (!enabled && opt.value !== 'off')}
                  onClick={() => onChangeMode?.(opt.value)}
                >
                  {opt.shortLabel}
                </button>
              )
            })}
          </div>

          {mode !== 'off' && isRunning && livenessConfig?.active_enabled && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={Sparkles}
              disabled={busy}
              onClick={() => onIssueChallenge?.()}
            >
              Thử thách chủ động
            </Button>
          )}
        </div>
      </div>

      {mode !== 'off' && (summary.guidance || summary.needsReview) && (
        <div
          className={`cc-liveness-status-strip cc-liveness-status-strip--${statusMeta.tone}`}
          role="status"
          aria-live="polite"
        >
          <StatusBadge tone={statusMeta.tone} size="sm">
            {statusMeta.label}
          </StatusBadge>
          <span className="cc-liveness-guidance">{summary.guidance}</span>
          {summary.activeChallenge?.status === 'pending' && (
            <span className="cc-liveness-timer">
              Còn {summary.activeChallenge.remaining_seconds}s
            </span>
          )}
          {summary.needsReview && onJumpToConfirm && (
            <button
              type="button"
              className="cc-liveness-review-link"
              onClick={onJumpToConfirm}
            >
              Rà soát thủ công
            </button>
          )}
        </div>
      )}
    </section>
  )
})
