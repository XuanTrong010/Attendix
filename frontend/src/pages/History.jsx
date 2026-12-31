import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, Download, History } from 'lucide-react'
import { api, apiPath } from '../api.js'
import { AttendanceSelection, useAttendanceSelection } from '../components/attendance-selection.jsx'
import { downloadAttendance, localLabel } from '../components/live-attendance.jsx'
import { PageHeader, Pagination, QueryState } from '../components/management.jsx'
import {
  Badge,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  IconButton,
  SkeletonTable,
  Table,
  buttonClass,
  useToast,
} from '../components/ui/index.js'
import { useAction, useQuery } from '../hooks/remote.js'

export default function AttendanceHistory() {
  const toast = useToast()
  const selection = useAttendanceSelection()
  const { classId, subjectId, catalog } = selection
  const [page, setPage] = useState(1)
  const history = useQuery(
    apiPath('/attendance/sessions', {
      history: true,
      page,
      class_id: classId,
      subject_id: subjectId,
    }),
  )
  const { busy, error, run } = useAction()
  const offset = catalog.data?.utc_offset_minutes ?? 420

  function exportSession(session) {
    run(
      async () => {
        if (!session.initialized) {
          await api(`/attendance/sessions/${session.id}/initialize`, { method: 'POST' })
        }
        return downloadAttendance(session.id)
      },
      () => toast.success(`Đã xuất báo cáo Excel buổi ${session.class_code} · ${session.subject}.`),
    )
  }

  return (
    <div className="cc-page">
      <PageHeader
        title="Lịch sử điểm danh"
        description="Tra cứu kết quả điểm danh đã xác nhận và xuất báo cáo Excel theo lớp, môn học và buổi."
      />

      <AttendanceSelection
        selection={selection}
        disabled={busy}
        title="Lọc lịch sử điểm danh"
        description="Thu hẹp danh sách theo ngành, khóa, lớp sinh hoạt và môn học."
        onChange={() => setPage(1)}
      />

      {error && <ErrorState>{error.message}</ErrorState>}

      <Card>
        <CardHeader
          title="Các buổi đã xác nhận"
          description={
            history.data
              ? `Tìm thấy ${history.data.total} buổi điểm danh đã lưu chính thức.`
              : 'Danh sách các buổi đã hoàn tất xác nhận.'
          }
        />
        <QueryState
          query={history}
          skeleton={
            <CardBody>
              <SkeletonTable columns={6} rows={6} />
            </CardBody>
          }
        >
          {(result) =>
            result.items.length ? (
              <>
                <Table
                  label="Các buổi đã xác nhận"
                  className="academic-table"
                  columns={[
                    'Buổi điểm danh',
                    { key: 'present', header: 'Có mặt', align: 'center' },
                    { key: 'late', header: 'Đi muộn', align: 'center' },
                    { key: 'absent', header: 'Vắng mặt', align: 'center' },
                    { key: 'excused', header: 'Có phép', align: 'center' },
                    { key: 'actions', header: 'Thao tác', align: 'right' },
                  ]}
                >
                  {result.items.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <div className="cc-stack-xs">
                          <div className="cc-inline-cluster">
                            <Badge tone="primary" size="sm">{row.class_code}</Badge>
                            <strong>{row.subject}</strong>
                          </div>
                          <small>{localLabel(row.starts_at, offset)}</small>
                        </div>
                      </td>
                      <td className="ds-align-center">
                        <span className="cc-stat-num cc-stat-num--success">{row.counts.present}</span>
                      </td>
                      <td className="ds-align-center">
                        <span className="cc-stat-num cc-stat-num--warning">{row.counts.late}</span>
                      </td>
                      <td className="ds-align-center">
                        <span className="cc-stat-num cc-stat-num--danger">{row.counts.absent}</span>
                      </td>
                      <td className="ds-align-center">
                        <span className="cc-stat-num cc-stat-num--primary">{row.counts.excused}</span>
                      </td>
                      <td className="ds-align-right">
                        <div className="cc-row-actions">
                          <Link className={buttonClass('secondary', '', 'sm')} to={`/diem-danh?buoi=${row.id}`}>
                            Chi tiết <ChevronRight size={14} aria-hidden="true" />
                          </Link>
                          <IconButton
                            icon={Download}
                            label={`Xuất Excel buổi ${row.class_code} · ${row.subject}`}
                            variant="outline"
                            size="sm"
                            disabled={busy}
                            onClick={() => exportSession(row)}
                          />
                        </div>
                      </td>
                    </tr>
                  ))}
                </Table>
                <Pagination result={result} noun="buổi" onChange={setPage} />
              </>
            ) : (
              <EmptyState
                icon={History}
                title="Chưa có buổi điểm danh đã xác nhận"
                description="Các buổi điểm danh sau khi được giảng viên xác nhận và lưu sẽ hiển thị tại đây."
              />
            )
          }
        </QueryState>
      </Card>
    </div>
  )
}
