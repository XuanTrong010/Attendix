import { memo } from 'react'

export const LiveProgressBar = memo(function LiveProgressBar({
  total,
  attendedCount,
  pendingCount,
  percent,
  sessionState,
}) {
  const saved = sessionState === 'saved'
  const summaryText = saved
    ? `${attendedCount}/${total} sinh viên đã điểm danh — ${percent}%`
    : `${attendedCount}/${total} sinh viên đã ghi nhận — ${percent}%`

  return (
    <section className="cc-cmd-progress" aria-label="Tiến độ điểm danh trực tiếp">
      <div className="cc-cmd-progress-top">
        <div className="cc-cmd-progress-headline">
          <strong>{summaryText}</strong>
          {!saved && (
            <span className="cc-cmd-progress-note">Cần giảng viên xác nhận chính thức</span>
          )}
        </div>

        <div className="cc-cmd-progress-counts" aria-label="Thống kê sĩ số">
          <span className="cc-cmd-count">
            Tổng <strong>{total}</strong>
          </span>
          <span className="cc-cmd-count cc-cmd-count--success">
            Đã điểm danh <strong>{attendedCount}</strong>
          </span>
          <span className="cc-cmd-count cc-cmd-count--pending">
            Chưa điểm danh <strong>{pendingCount}</strong>
          </span>
        </div>
      </div>

      <div
        className="ds-progress-track cc-cmd-progress-track"
        role="progressbar"
        aria-label="Tỷ lệ hoàn thành điểm danh"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="ds-progress-fill ds-progress-fill--success"
          style={{ width: `${percent}%` }}
        />
      </div>
    </section>
  )
})
