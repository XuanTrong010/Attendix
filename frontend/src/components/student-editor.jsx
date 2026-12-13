import { EntityEditor } from './management.jsx'

const studentFields = [
  { name: 'student_code', label: 'Mã sinh viên', maxLength: 30, required: true },
  { name: 'full_name', label: 'Họ và tên', maxLength: 150, required: true },
  { name: 'email', label: 'Email (tùy chọn)', type: 'email', maxLength: 254 },
]

export function classOption(item) {
  return `${item.class_code} · ${item.name}`
}

export default function StudentEditor({ student, classes, classId, onClose, onSave }) {
  const fields = student ? studentFields : [...studentFields, {
    name: 'class_id', label: 'Lớp chính', required: true, serialize: Number,
    options: classes.map((item) => ({ value: item.id, text: classOption(item) })),
  }]
  return (
    <EntityEditor fields={fields} values={student} defaults={{ class_id: classId }}
      title={student ? 'Sửa sinh viên' : 'Thêm sinh viên'}
      path={student ? `/students/${student.id}` : '/students'}
      onClose={onClose} onSave={onSave} />
  )
}
