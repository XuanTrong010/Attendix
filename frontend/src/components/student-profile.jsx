import { ArrowRightLeft, Pencil, ScanFace, Trash2 } from 'lucide-react'
import { useQuery } from '../hooks/remote.js'
import FaceImages from './face-images.jsx'
import { QueryState } from './management.jsx'
import { StudentAvatar } from './attendance/index.jsx'
import { Badge, Button, IconButton, Modal, SkeletonText, StatusBadge } from './ui/index.js'

export default function StudentProfile({
  studentId,
  onClose,
  onEdit,
  onDelete,
  onDeleteFace,
  onChange,
  onTransfer,
  isAdmin,
}) {
  const student = useQuery(`/students/${studentId}`)

  return (
    <Modal title="Hồ sơ sinh viên" onClose={onClose} size="lg">
      <div className="dialog-body profile-body">
        <QueryState query={student} skeleton={<SkeletonText lines={5} />}>
          {(record) => (
            <>
              <div className="section-title">
                <StudentAvatar name={record.full_name} code={record.student_code} size="lg" />
                <div className="profile-actions">
                  <Button variant="secondary" size="sm" leftIcon={ArrowRightLeft} onClick={() => onTransfer(record)}>
                    Chuyển lớp
                  </Button>
                  {isAdmin && (
                    <Button variant="secondary" size="sm" leftIcon={Pencil} onClick={() => onEdit(record)}>
                      Sửa
                    </Button>
                  )}
                  {!isAdmin && onDeleteFace && (
                    <Button variant="outline" size="sm" leftIcon={ScanFace} onClick={() => onDeleteFace(record)}>
                      Xóa khuôn mặt
                    </Button>
                  )}
                  <IconButton
                    icon={Trash2}
                    label="Xóa sinh viên"
                    variant="danger"
                    size="sm"
                    onClick={() => onDelete(record)}
                  />
                </div>
              </div>

              <dl className="details">
                <div>
                  <dt>Email</dt>
                  <dd>{record.email || 'Chưa có email'}</dd>
                </div>
                <div>
                  <dt>Lớp chính</dt>
                  <dd className="badge-list">
                    {record.classroom ? (
                      <Badge tone="primary">
                        {record.classroom.class_code} · {record.classroom.name}
                      </Badge>
                    ) : (
                      <StatusBadge tone="warning" size="sm">Cần chọn lớp chính</StatusBadge>
                    )}
                  </dd>
                </div>
                {record.legacy_classes.length > 0 && (
                  <div>
                    <dt>Lớp từng ghi danh</dt>
                    <dd className="badge-list">
                      {record.legacy_classes.map((classroom) => (
                        <Badge key={classroom.id}>
                          {classroom.class_code} · {classroom.name}
                        </Badge>
                      ))}
                    </dd>
                  </div>
                )}
              </dl>

              {isAdmin && (
                <FaceImages
                  admin
                  student={record}
                  onChange={() => {
                    student.refresh()
                    onChange()
                  }}
                />
              )}
            </>
          )}
        </QueryState>
      </div>
    </Modal>
  )
}
