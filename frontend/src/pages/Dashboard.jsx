import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  BookOpen,
  CalendarCheck,
  Camera,
  GraduationCap,
  RefreshCw,
  Users,
} from 'lucide-react'
import { PageHeader } from '../components/management.jsx'
import { DashboardAnalyticsGrid } from '../components/dashboard/DashboardAnalyticsGrid.jsx'
import { DashboardLoadingSkeleton } from '../components/dashboard/DashboardLoadingSkeleton.jsx'
import {
  Alert,
  Button,
  ErrorState,
  StatCard,
  buttonClass,
} from '../components/ui/index.js'
import { useQuery } from '../hooks/remote.js'
import { formatCount, formatRatePercent } from '../utils/dashboard-analytics.js'

function ratioTone(attended, eligible) {
  if (!eligible) return 'neutral'
  const ratio = attended / eligible
  if (ratio >= 0.8) return 'success'
  if (ratio >= 0.6) return 'warning'
  return 'danger'
}

export default function Dashboard({ role }) {
  const [range, setRange] = useState('7d')
  const stats = useQuery(`/dashboard?range=${range}`)
  const [cachedData, setCachedData] = useState(null)

  useEffect(() => {
    if (stats.data) {
      setCachedData(stats.data)
    }
  }, [stats.data])

  const data = stats.data ?? cachedData
  const isSyncing = Boolean(stats.loading && data)

  return (
    <div className="cc-page cc-page--dashboard">
      <PageHeader
        title="Tổng quan"
        description={
          role === 'teacher'
            ? 'Theo dõi lớp sinh hoạt, buổi điểm danh và phân tích chuyên cần thuộc phạm vi phân công.'
            : 'Theo dõi tổng quan lớp sinh hoạt, buổi điểm danh và phân tích chuyên cần toàn trường.'
        }
        actions={
          <>
            <Button
              variant="secondary"
              size="md"
              onClick={stats.refresh}
              disabled={Boolean(stats.loading)}
              aria-label="Làm mới dữ liệu tổng quan"
            >
              <RefreshCw
                size={15}
                aria-hidden="true"
                className={stats.loading ? 'cc-spin-icon' : undefined}
              />
              Làm mới
            </Button>
            <Link to="/diem-danh" className={buttonClass('primary')}>
              <Camera size={17} aria-hidden="true" />
              Mở điểm danh
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
          </>
        }
      />

      {stats.error && !data ? (
        <div className="cc-query-state">
          <ErrorState onRetry={stats.refresh}>{stats.error.message}</ErrorState>
        </div>
      ) : !data ? (
        <div className="cc-query-skeleton" aria-busy="true">
          <DashboardLoadingSkeleton />
        </div>
      ) : (
        <div className="cc-dashboard-stack">
          {stats.error && (
            <Alert tone="danger">
              <span>Không thể cập nhật dữ liệu mới nhất: {stats.error.message}</span>
            </Alert>
          )}

          <section className="cc-kpi-grid" aria-label="Chỉ số tổng quan">
            {[
              {
                key: 'students',
                label: 'Sinh viên',
                value: formatCount(data.students),
                hint: role === 'teacher' ? 'Thuộc các lớp được gán' : 'Toàn trường',
                icon: Users,
                tone: 'primary',
              },
              {
                key: 'classes',
                label: 'Lớp sinh hoạt',
                value: formatCount(data.classes),
                hint: 'Đang quản lý',
                icon: BookOpen,
                tone: 'info',
              },
              {
                key: 'subjects',
                label: 'Môn học',
                value: formatCount(data.subjects),
                hint: 'Trong danh mục',
                icon: GraduationCap,
                tone: 'neutral',
              },
              {
                key: 'sessions',
                label: 'Buổi điểm danh',
                value: formatCount(data.sessions),
                hint: 'Tổng số buổi đã tạo',
                icon: CalendarCheck,
                tone: 'warning',
              },
              {
                key: 'attendance',
                label: 'Tỷ lệ chuyên cần',
                value: data.eligible
                  ? formatRatePercent((100 * data.attended) / data.eligible)
                  : '—',
                hint: data.eligible
                  ? `${formatCount(data.attended)} / ${formatCount(data.eligible)} lượt`
                  : 'Chưa có lượt đủ điều kiện',
                icon: Activity,
                tone: ratioTone(data.attended, data.eligible),
              },
            ].map(({ key, ...metric }) => (
              <StatCard key={key} {...metric} />
            ))}
          </section>

          <DashboardAnalyticsGrid
            data={data}
            range={range}
            onRangeChange={setRange}
            loadingRange={isSyncing}
          />
        </div>
      )}
    </div>
  )
}
