import { useState } from 'react'
import { ArrowRight, BookOpen, FolderOpen, GraduationCap, Pencil, Plus, Trash2, Users } from 'lucide-react'
import { api, apiPath } from '../api.js'
import AcademicCatalog from '../components/academic-catalog.jsx'
import ClassRoster from '../components/class-roster.jsx'
import ClassSubjects from '../components/class-subjects.jsx'
import { DeleteConfirmation, EntityEditor, PageHeader, QueryState } from '../components/management.jsx'
import {
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  ErrorState,
  FilterBar,
  IconButton,
  Select,
  SkeletonCard,
  useToast,
} from '../components/ui/index.js'
import { useQuery } from '../hooks/remote.js'

const classFields = [
  { name: 'class_code', label: 'Mã lớp', maxLength: 30, required: true },
  { name: 'name', label: 'Tên lớp', maxLength: 150, required: true },
]

function catalogOptions(query) {
  return (query.data?.items ?? []).map((item) => ({ value: item.id, text: `${item.code} · ${item.name}` }))
}

export default function Classes({ role, canManageUnassigned }) {
  const isAdmin = role === 'admin'
  const toast = useToast()
  const [major, setMajor] = useState('')
  const [cohort, setCohort] = useState('')
  const majors = useQuery('/majors')
  const cohorts = useQuery('/cohorts')
  const subjects = useQuery(isAdmin ? '/subjects' : null)
  const list = useQuery(apiPath('/classes', { major_id: major, cohort_id: cohort }))
  const catalogs = [
    { path: '/majors', label: 'Ngành học', query: majors },
    { path: '/cohorts', label: 'Khóa tuyển sinh', query: cohorts },
    { path: '/subjects', label: 'Môn học', query: subjects },
  ]
  const majorOptions = catalogOptions(majors)
  const cohortOptions = catalogOptions(cohorts)
  const fields = [
    ...classFields,
    { name: 'major_id', label: 'Ngành học', required: true, options: majorOptions, serialize: Number },
    { name: 'cohort_id', label: 'Khóa tuyển sinh', required: true, options: cohortOptions, serialize: Number },
  ]
  const [dialog, setDialog] = useState(null)

  function finished(message) {
    setDialog(null)
    toast.success(message)
    list.refresh()
  }

  return (
    <div className="cc-page">
      <PageHeader
        title="Lớp sinh hoạt"
        description="Quản lý danh sách lớp theo ngành đào tạo, khóa tuyển sinh, sinh viên và môn học."
        actions={
          isAdmin && (
            <>
              <Button variant="secondary" leftIcon={FolderOpen} onClick={() => setDialog({ type: 'catalog' })}>
                Danh mục đào tạo
              </Button>
              <Button
                leftIcon={Plus}
                disabled={!majorOptions.length || !cohortOptions.length}
                onClick={() => setDialog({ type: 'create' })}
              >
                Thêm lớp
              </Button>
            </>
          )
        }
      />

      {(majors.error || cohorts.error) && (
        <ErrorState
          onRetry={() => {
            majors.refresh()
            cohorts.refresh()
          }}
        >
          Không tải được danh mục ngành hoặc khóa tuyển sinh.
        </ErrorState>
      )}

      <Card>
        <CardBody>
          <FilterBar
            hasActiveFilters={Boolean(major || cohort)}
            onReset={() => {
              setMajor('')
              setCohort('')
            }}
          >
            <Select
              label="Ngành học"
              value={major}
              onChange={(event) => {
                setMajor(event.target.value)
                setCohort('')
              }}
            >
              <option value="">Tất cả ngành</option>
              {majorOptions.map(({ value, text }) => (
                <option key={value} value={value}>{text}</option>
              ))}
            </Select>
            <Select
              label="Khóa tuyển sinh"
              value={cohort}
              onChange={(event) => setCohort(event.target.value)}
            >
              <option value="">Tất cả khóa</option>
              {cohortOptions.map(({ value, text }) => (
                <option key={value} value={value}>{text}</option>
              ))}
            </Select>
          </FilterBar>
        </CardBody>
      </Card>

      <QueryState
        query={list}
        skeleton={
          <div className="cc-class-grid">
            {Array.from({ length: 6 }).map((_, idx) => (
              <SkeletonCard key={idx} lines={3} />
            ))}
          </div>
        }
      >
        {({ items }) =>
          items.length ? (
            <div className="cc-class-grid">
              {items.map((classroom) => (
                <Card interactive className="cc-class-card" key={classroom.id}>
                  <div className="cc-class-card-top">
                    <span className="ds-icon-tile ds-icon-tile--primary" aria-hidden="true">
                      <BookOpen size={19} />
                    </span>
                    <div className="cc-row-actions">
                      <Badge tone="primary">{classroom.class_code}</Badge>
                      {isAdmin && (
                        <>
                          <IconButton
                            icon={Pencil}
                            label={`Sửa lớp ${classroom.class_code}`}
                            size="sm"
                            onClick={() => setDialog({ type: 'edit', classroom })}
                          />
                          <IconButton
                            icon={Trash2}
                            label={`Xóa lớp ${classroom.class_code}`}
                            size="sm"
                            variant="ghost"
                            onClick={() => setDialog({ type: 'delete', classroom })}
                          />
                        </>
                      )}
                    </div>
                  </div>

                  <div>
                    <h2 className="cc-class-card-title">{classroom.name}</h2>
                    <p className="cc-class-card-meta">
                      {classroom.major.name} · {classroom.cohort.name}
                    </p>
                  </div>

                  <div className="cc-class-card-stats">
                    <span className="cc-class-stat-item">
                      <Users size={15} aria-hidden="true" /> {classroom.student_count} sinh viên
                    </span>
                    <span className="cc-class-stat-item">
                      <GraduationCap size={15} aria-hidden="true" /> {classroom.subject_count} môn học
                    </span>
                  </div>

                  <div className={`cc-class-card-actions ${!isAdmin ? 'cc-class-card-actions--single' : ''}`.trim()}>
                    <Button
                      variant="secondary"
                      size="sm"
                      rightIcon={ArrowRight}
                      onClick={() => setDialog({ type: 'roster', classroom })}
                    >
                      Sinh viên
                    </Button>
                    {isAdmin && (
                      <Button
                        variant="secondary"
                        size="sm"
                        rightIcon={ArrowRight}
                        onClick={() => setDialog({ type: 'subjects', classroom })}
                      >
                        Môn học ({classroom.subject_count})
                      </Button>
                    )}
                  </div>
                </Card>
              ))}
            </div>
          ) : (
            <Card>
              <EmptyState
                icon={BookOpen}
                title={major || cohort ? 'Không có lớp theo bộ lọc' : 'Chưa có lớp sinh hoạt'}
                description={
                  isAdmin && (!majorOptions.length || !cohortOptions.length)
                    ? 'Tạo ngành học và khóa tuyển sinh trong Danh mục đào tạo trước khi thêm lớp.'
                    : 'Điều chỉnh bộ lọc hoặc thêm lớp sinh hoạt mới.'
                }
                action={
                  (major || cohort) && (
                    <Button variant="secondary" size="sm" onClick={() => { setMajor(''); setCohort('') }}>
                      Xóa bộ lọc
                    </Button>
                  )
                }
              />
            </Card>
          )
        }
      </QueryState>

      {dialog?.type === 'roster' && (
        <ClassRoster
          classroom={dialog.classroom}
          canManageUnassigned={canManageUnassigned}
          onClose={() => setDialog(null)}
          onChange={list.refresh}
        />
      )}

      {dialog?.type === 'catalog' && (
        <AcademicCatalog
          catalogs={catalogs}
          onClose={() => setDialog(null)}
          onChange={list.refresh}
        />
      )}

      {dialog?.type === 'subjects' && (
        <ClassSubjects
          classroom={dialog.classroom}
          catalog={subjects}
          onClose={() => setDialog(null)}
          onChange={list.refresh}
        />
      )}

      {(dialog?.type === 'create' || dialog?.type === 'edit') && (
        <EntityEditor
          fields={fields}
          defaults={{ major_id: major, cohort_id: cohort }}
          values={
            dialog.classroom
              ? { ...dialog.classroom, major_id: dialog.classroom.major.id, cohort_id: dialog.classroom.cohort.id }
              : undefined
          }
          title={dialog.classroom ? 'Sửa lớp sinh hoạt' : 'Thêm lớp sinh hoạt'}
          path={dialog.classroom ? `/classes/${dialog.classroom.id}` : '/classes'}
          onClose={() => setDialog(null)}
          onSave={() => finished(dialog.classroom ? 'Đã cập nhật lớp sinh hoạt.' : 'Đã thêm lớp sinh hoạt mới.')}
        />
      )}

      {dialog?.type === 'delete' && (
        <DeleteConfirmation
          title="Xóa lớp sinh hoạt"
          label="Xóa lớp"
          onClose={() => setDialog(null)}
          perform={() => api(`/classes/${dialog.classroom.id}`, { method: 'DELETE' })}
          onSuccess={() => finished('Đã xóa lớp sinh hoạt.')}
        >
          Xóa lớp {dialog.classroom.name} ({dialog.classroom.class_code})?
        </DeleteConfirmation>
      )}
    </div>
  )
}
