import { memo, useMemo, useState } from 'react'
import { CheckCircle2, Clock, Users } from 'lucide-react'
import { filterRosterEntries } from '../../utils/command-center.js'
import { Badge, Button, Card, EmptyState, SearchInput, StatusBadge } from '../ui/index.js'
import { AttendanceStatusBadge } from './index.jsx'

const FILTER_TABS = [
  { id: 'all', label: 'Tất cả' },
  { id: 'attended', label: 'Đã điểm danh' },
  { id: 'pending', label: 'Chưa điểm danh' },
]

export const LiveRosterSidebar = memo(function LiveRosterSidebar({
  partition,
  sessionState,
  offset,
  localLabel,
  timeLabel,
  className = '',
  compact = false,
}) {
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const saved = sessionState === 'saved'

  const filtered = useMemo(
    () => filterRosterEntries(partition, filter, query),
    [partition, filter, query],
  )

  const counts = {
    all: partition.total,
    attended: partition.attendedCount,
    pending: partition.pendingCount,
  }

  const showAttendedGroup = filter === 'all' || filter === 'attended'
  const showPendingGroup = filter === 'all' || filter === 'pending'
  const emptyFiltered = partition.total > 0 && filtered.visibleCount === 0

  return (
    <Card
      className={`cc-roster-panel ${compact ? 'cc-roster-panel--drawer' : ''} ${className}`.trim()}
      as="section"
      aria-label="Danh sách sinh viên điểm danh trực tiếp"
    >
      <div className="cc-roster-head">
        <div className="cc-roster-title-row">
          <div className="cc-roster-title-inline">
            <h2>Danh sách sinh viên</h2>
            <Badge tone="neutral" size="sm">{partition.total}</Badge>
          </div>
          <Badge tone={saved ? 'success' : 'primary'} size="sm">
            {saved ? 'Đã xác nhận' : 'Trực tiếp'}
          </Badge>
        </div>

        <SearchInput
          label="Tìm sinh viên theo họ tên hoặc mã sinh viên"
          placeholder="Tìm theo họ tên hoặc MSSV…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onClear={() => setQuery('')}
        />

        <div className="cc-roster-tabs" role="tablist" aria-label="Lọc danh sách sinh viên">
          {FILTER_TABS.map((tab) => {
            const selected = filter === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                className={`cc-roster-tab ${selected ? 'cc-roster-tab--active' : ''}`.trim()}
                onClick={() => setFilter(tab.id)}
              >
                <span>{tab.label}</span>
                <span className="cc-roster-tab-count">{counts[tab.id]}</span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="cc-roster-scroll" aria-live="polite">
        {partition.total === 0 ? (
          <EmptyState
            icon={Users}
            title="Chưa có sinh viên trong buổi"
            description="Lớp sinh hoạt hiện chưa có sinh viên để theo dõi điểm danh."
          />
        ) : emptyFiltered ? (
          <EmptyState
            icon={Users}
            title="Không tìm thấy sinh viên"
            description={
              filtered.hasQuery
                ? 'Không có sinh viên nào khớp với từ khóa đã nhập.'
                : 'Không có sinh viên trong mục lọc hiện tại.'
            }
            action={
              (filtered.hasQuery || filter !== 'all') && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setQuery('')
                    setFilter('all')
                  }}
                >
                  Xem tất cả
                </Button>
              )
            }
          />
        ) : (
          <>
            {showAttendedGroup && (
              <section className="cc-roster-group" aria-label="Nhóm đã điểm danh">
                <div className="cc-roster-group-head cc-roster-group-head--success">
                  <span>Đã điểm danh</span>
                  <Badge tone="success" size="sm">
                    {filtered.hasQuery
                      ? `${filtered.attended.length}/${partition.attendedCount}`
                      : filtered.attended.length}
                  </Badge>
                </div>
                {filtered.attended.length > 0 ? (
                  <ul className="cc-roster-list">
                    {filtered.attended.map((person) => {
                      const effectiveStatus = person.official || person.proposal
                      const awaitingConfirm = !person.official
                      return (
                        <li key={person.student_id} className="cc-roster-row cc-roster-row--attended">
                          <span className="cc-roster-icon cc-roster-icon--success" aria-hidden="true">
                            <CheckCircle2 size={15} />
                          </span>
                          <div className="cc-roster-person">
                            <strong>{person.full_name}</strong>
                            <span>{person.student_code}</span>
                          </div>
                          <div className="cc-roster-status">
                            <AttendanceStatusBadge status={effectiveStatus} size="sm" />
                            <span
                              className="cc-roster-time"
                              title={person.stable_at ? localLabel(person.stable_at, offset) : undefined}
                            >
                              {person.stable_at ? timeLabel(person.stable_at, offset) : 'Thủ công'}
                              {awaitingConfirm ? ' · Chờ XN' : ''}
                            </span>
                          </div>
                        </li>
                      )
                    })}
                  </ul>
                ) : (
                  <p className="cc-roster-group-empty">
                    {filtered.hasQuery
                      ? 'Không có sinh viên khớp trong nhóm đã điểm danh.'
                      : 'Chưa có sinh viên nào được ghi nhận.'}
                  </p>
                )}
              </section>
            )}

            {showPendingGroup && (
              <section className="cc-roster-group" aria-label="Nhóm chưa điểm danh">
                <div className="cc-roster-group-head cc-roster-group-head--pending">
                  <span>Chưa điểm danh</span>
                  <Badge tone={saved ? 'neutral' : 'warning'} size="sm">
                    {filtered.hasQuery
                      ? `${filtered.pending.length}/${partition.pendingCount}`
                      : filtered.pending.length}
                  </Badge>
                </div>
                {filtered.pending.length > 0 ? (
                  <ul className="cc-roster-list">
                    {filtered.pending.map((person) => {
                      const displayStatus = person.official || 'pending'
                      return (
                        <li key={person.student_id} className="cc-roster-row">
                          <span
                            className={`cc-roster-icon ${person.official ? 'cc-roster-icon--neutral' : 'cc-roster-icon--pending'}`}
                            aria-hidden="true"
                          >
                            <Clock size={14} />
                          </span>
                          <div className="cc-roster-person">
                            <strong>{person.full_name}</strong>
                            <span>{person.student_code}</span>
                          </div>
                          <div className="cc-roster-status">
                            {person.official ? (
                              <AttendanceStatusBadge status={displayStatus} size="sm" />
                            ) : (
                              <StatusBadge tone="warning" size="sm">Đang chờ</StatusBadge>
                            )}
                          </div>
                        </li>
                      )
                    })}
                  </ul>
                ) : (
                  <p className="cc-roster-group-empty">
                    {filtered.hasQuery
                      ? 'Không có sinh viên khớp trong nhóm chưa điểm danh.'
                      : 'Tất cả sinh viên trong buổi đã được ghi nhận.'}
                  </p>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </Card>
  )
})
