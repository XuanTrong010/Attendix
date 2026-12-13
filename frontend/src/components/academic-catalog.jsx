import { useState } from 'react'
import { FolderOpen, Pencil, Plus, Trash2 } from 'lucide-react'
import { api } from '../api.js'
import { useQuery } from '../hooks/remote.js'
import { DeleteConfirmation, EntityEditor, PageHeader, QueryState } from './management.jsx'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  IconButton,
  Modal,
  SkeletonTable,
  Table,
  Tabs,
  useToast,
} from './ui/index.js'

const catalogFields = [
  { name: 'code', label: 'Mã', maxLength: 30, required: true },
  { name: 'name', label: 'Tên', maxLength: 150, required: true },
]

export function Subjects() {
  const query = useQuery('/subjects')
  return (
    <div className="cc-page">
      <PageHeader
        title="Môn học"
        description="Quản lý danh mục môn học dùng để phân bổ cho các lớp sinh hoạt."
      />
      <AcademicCatalog catalogs={[{ path: '/subjects', label: 'Môn học', query }]} inline />
    </div>
  )
}

export default function AcademicCatalog({ catalogs, onClose, onChange, inline = false }) {
  const toast = useToast()
  const [active, setActive] = useState(0)
  const [action, setAction] = useState(null)
  const selected = catalogs[active]
  const label = selected.label.toLowerCase()
  const item = action?.item
  const path = item ? `${selected.path}/${item.id}` : selected.path

  function finished(message) {
    setAction(null)
    toast.success(message)
    selected.query.refresh()
    onChange?.()
  }

  const tableBlock = (
    <QueryState
      query={selected.query}
      skeleton={<CardBody><SkeletonTable columns={3} rows={4} /></CardBody>}
    >
      {({ items }) =>
        items.length ? (
          <Table
            label={selected.label}
            columns={['Mã', 'Tên', { key: 'actions', header: 'Thao tác', align: 'right' }]}
            className="academic-table"
          >
            {items.map((row) => (
              <tr key={row.id}>
                <td><Badge tone="neutral">{row.code}</Badge></td>
                <td><strong>{row.name}</strong></td>
                <td className="ds-align-right">
                  <div className="cc-row-actions">
                    <IconButton
                      icon={Pencil}
                      label={`Sửa ${row.name}`}
                      size="sm"
                      onClick={() => setAction({ type: 'edit', item: row })}
                    />
                    <IconButton
                      icon={Trash2}
                      label={`Xóa ${row.name}`}
                      size="sm"
                      onClick={() => setAction({ type: 'delete', item: row })}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState
            icon={FolderOpen}
            title={`Chưa có ${label}`}
            description={`Thêm ${label} mới để sử dụng trong quản lý lớp học và điểm danh.`}
            action={
              <Button size="sm" leftIcon={Plus} onClick={() => setAction({ type: 'create' })}>
                Thêm {label}
              </Button>
            }
          />
        )
      }
    </QueryState>
  )

  const modals = (
    <>
      {(action?.type === 'create' || action?.type === 'edit') && (
        <EntityEditor
          fields={catalogFields}
          values={item}
          path={path}
          title={item ? `Sửa ${label}` : `Thêm ${label}`}
          onClose={() => setAction(null)}
          onSave={() => finished(`Đã lưu ${label}.`)}
        />
      )}
      {action?.type === 'delete' && (
        <DeleteConfirmation
          title={`Xóa ${label}`}
          onClose={() => setAction(null)}
          perform={() => api(path, { method: 'DELETE' })}
          onSuccess={() => finished(`Đã xóa ${label}.`)}
        >
          Xóa {item.name} khỏi danh mục?
        </DeleteConfirmation>
      )}
    </>
  )

  if (inline) {
    return (
      <>
        <Card>
          <CardHeader
            title={selected.label}
            description={`Tổng số: ${selected.query.data?.items?.length ?? 0} ${label}`}
            action={
              <Button leftIcon={Plus} onClick={() => setAction({ type: 'create' })}>
                Thêm {label}
              </Button>
            }
          />
          {tableBlock}
        </Card>
        {modals}
      </>
    )
  }

  return (
    <Modal title="Danh mục đào tạo" description="Quản lý ngành học, khóa tuyển sinh và môn học." onClose={onClose} size="lg">
      <div className="dialog-body profile-body">
        {catalogs.length > 1 && (
          <Tabs
            value={String(active)}
            onChange={(val) => setActive(Number(val))}
            label="Loại danh mục"
            tabs={catalogs.map((cat, idx) => ({
              value: String(idx),
              label: cat.label,
              count: cat.query.data?.items?.length,
            }))}
          />
        )}
        <div className="section-title">
          <h3>{selected.label}</h3>
          <Button size="sm" leftIcon={Plus} onClick={() => setAction({ type: 'create' })}>
            Thêm {label}
          </Button>
        </div>
        <div className="card">{tableBlock}</div>
      </div>
      {modals}
    </Modal>
  )
}
