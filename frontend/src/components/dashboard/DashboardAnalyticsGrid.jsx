import { memo } from 'react'
import { AttendanceTrendCard } from './AttendanceTrendCard.jsx'
import { AttendanceDistributionCard } from './AttendanceDistributionCard.jsx'
import { TodaySessionsCard } from './TodaySessionsCard.jsx'
import { ClassAttendanceCard } from './ClassAttendanceCard.jsx'
import { RecentActivityCard } from './RecentActivityCard.jsx'

export const DashboardAnalyticsGrid = memo(function DashboardAnalyticsGrid({
  data,
  range,
  onRangeChange,
  loadingRange = false,
}) {
  return (
    <div className={`cc-analytics-sections ${loadingRange ? 'cc-analytics-sections--syncing' : ''}`.trim()}>
      <section className="cc-analytics-row-1" aria-label="Phân tích chuyên cần">
        <AttendanceTrendCard
          trend={data.trend}
          range={range}
          onRangeChange={onRangeChange}
          loading={loadingRange}
        />
        <AttendanceDistributionCard distribution={data.distribution} />
      </section>

      <section className="cc-analytics-row-2" aria-label="Theo dõi hôm nay và hoạt động hệ thống">
        <TodaySessionsCard
          sessions={data.today_sessions}
          offsetMinutes={data.utc_offset_minutes}
        />
        <ClassAttendanceCard
          classes={data.class_analytics}
          range={range}
          warningThreshold={data.class_warning_threshold ?? 75}
        />
        <RecentActivityCard activities={data.recent_activities} />
      </section>
    </div>
  )
})
