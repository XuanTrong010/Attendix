import { useState } from 'react'
import { useQuery } from '../hooks/remote.js'
import { Alert, Card, CardBody, CardHeader, Select, SkeletonText } from './ui/index.js'
import { QueryState } from './management.jsx'

export function useAttendanceSelection() {
  const [classId, setClassId] = useState('')
  const [subjectId, setSubjectId] = useState('')
  const catalog = useQuery('/attendance/catalog')
  const subjects = useQuery(classId ? `/attendance/classes/${classId}/subjects` : null)
  return { classId, setClassId, subjectId, setSubjectId, catalog, subjects }
}

export function AttendanceSelection({
  selection,
  disabled,
  onChange,
  title = 'Phạm vi điểm danh',
  description = 'Chọn ngành, khóa, lớp sinh hoạt và môn học.',
}) {
  const [major, setMajor] = useState('')
  const [cohort, setCohort] = useState('')
  const { catalog, subjects, classId, setClassId, subjectId, setSubjectId } = selection

  function changeClass(value) {
    setClassId(value)
    setSubjectId('')
    onChange()
  }

  function options(values) {
    return [...new Set(values)].sort().map((value) => (
      <option key={value} value={value}>{value}</option>
    ))
  }

  return (
    <Card>
      <CardHeader title={title} description={description} />
      <QueryState query={catalog} skeleton={<CardBody><SkeletonText lines={2} /></CardBody>}>
        {({ classes }) => {
          const majorRows = classes.filter((row) => !major || row.major === major)
          const filtered = majorRows.filter((row) => !cohort || row.cohort === cohort)
          return (
            <CardBody className="edit-form">
              {!classes.length && (
                <Alert tone="warning">Tài khoản chưa được cấp lớp điểm danh.</Alert>
              )}
              <div className="live-select-grid">
                <Select
                  label="Ngành học"
                  value={major}
                  disabled={disabled}
                  onChange={(event) => {
                    setMajor(event.target.value)
                    setCohort('')
                    changeClass('')
                  }}
                >
                  <option value="">Tất cả ngành</option>
                  {options(classes.map((row) => row.major))}
                </Select>
                <Select
                  label="Khóa tuyển sinh"
                  value={cohort}
                  disabled={disabled}
                  onChange={(event) => {
                    setCohort(event.target.value)
                    changeClass('')
                  }}
                >
                  <option value="">Tất cả khóa</option>
                  {options(majorRows.map((row) => row.cohort))}
                </Select>
                <Select
                  label="Lớp sinh hoạt"
                  value={classId}
                  disabled={disabled}
                  onChange={(event) => changeClass(event.target.value)}
                >
                  <option value="">Chọn lớp</option>
                  {filtered.map((row) => (
                    <option key={row.id} value={row.id}>{row.code} · {row.name}</option>
                  ))}
                </Select>
                <Select
                  label="Môn học"
                  value={subjectId}
                  disabled={disabled || !subjects.data}
                  onChange={(event) => {
                    setSubjectId(event.target.value)
                    onChange()
                  }}
                >
                  <option value="">Chọn môn</option>
                  {subjects.data?.map((row) => (
                    <option key={row.id} value={row.id}>{row.code} · {row.name}</option>
                  ))}
                </Select>
              </div>
              {subjects.error && <QueryState query={subjects}>{() => null}</QueryState>}
              {classId && subjects.data?.length === 0 && (
                <Alert tone="info">Lớp chưa có môn học được gán.</Alert>
              )}
            </CardBody>
          )
        }}
      </QueryState>
    </Card>
  )
}
