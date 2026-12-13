import { ChevronLeft, ChevronRight, RotateCcw } from 'lucide-react'
import { Button, IconButton } from './button.jsx'
import { EmptyState, ErrorState, SkeletonTable } from './feedback.jsx'

export function Table({ label, columns, children, className = '' }) {
  return (
    <div className="table-scroll ds-table-scroll" role="region" aria-label={label} tabIndex={0}>
      <table className={`ds-table ${className}`.trim()}>
        <caption className="sr-only">{label}</caption>
        <thead>
          <tr>
            {columns.map((column) => {
              const isObject = typeof column === 'object' && column !== null
              const key = isObject ? column.key : column
              const header = isObject ? column.header : column
              const align = isObject ? column.align : undefined
              const width = isObject ? column.width : undefined
              return (
                <th
                  key={key}
                  scope="col"
                  style={width ? { width } : undefined}
                  className={align ? `ds-align-${align}` : undefined}
                >
                  {header}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

export function Pagination({
  result,
  total: propTotal,
  page: propPage,
  pageSize: propPageSize,
  onChange,
  onPageChange,
  noun = 'mục',
  className = '',
}) {
  const total = result ? result.total : (propTotal ?? 0)
  const page = result ? result.page : (propPage ?? 1)
  const size = result ? result.page_size : (propPageSize ?? 20)
  const handleChange = onChange || onPageChange
  const pages = Math.max(1, Math.ceil(total / Math.max(1, size)))
  const first = total ? Math.min((page - 1) * size + 1, total) : 0
  const last = Math.min(page * size, total)
  const range = first === last ? first : `${first}–${last}`

  return (
    <footer className={`table-footer pagination ds-pagination ${className}`.trim()}>
      <span className="ds-pagination-summary" aria-live="polite">
        Hiển thị <strong>{range}</strong> / {total} {noun}
      </span>
      <div className="pagination-controls ds-pagination-controls">
        <IconButton
          icon={ChevronLeft}
          label="Trang trước"
          size="sm"
          variant="outline"
          disabled={page <= 1}
          onClick={() => handleChange?.(page - 1)}
        />
        <span className="ds-pagination-page">Trang {page} / {pages}</span>
        <IconButton
          icon={ChevronRight}
          label="Trang sau"
          size="sm"
          variant="outline"
          disabled={page >= pages}
          onClick={() => handleChange?.(page + 1)}
        />
      </div>
    </footer>
  )
}

export function FilterBar({ children, onReset, resetLabel = 'Xóa bộ lọc', hasActiveFilters = false, className = '' }) {
  return (
    <div className={`ds-filter-bar ${className}`.trim()} role="search">
      <div className="ds-filter-bar-fields">{children}</div>
      {onReset && hasActiveFilters && (
        <div className="ds-filter-bar-actions">
          <Button variant="ghost" size="sm" leftIcon={RotateCcw} onClick={onReset}>
            {resetLabel}
          </Button>
        </div>
      )}
    </div>
  )
}

export function DataTable({
  label,
  columns = [],
  data = [],
  rowKey = 'id',
  loading = false,
  skeletonRows = 5,
  error = null,
  onRetry,
  emptyTitle = 'Chưa có dữ liệu',
  emptyDescription,
  emptyIcon,
  emptyAction,
  toolbar,
  pagination,
  className = '',
  renderRow,
}) {
  const getKey = (row, index) => (typeof rowKey === 'function' ? rowKey(row, index) : row?.[rowKey] ?? index)

  return (
    <div className={`ds-datatable ${className}`.trim()}>
      {toolbar && <div className="ds-datatable-toolbar">{toolbar}</div>}
      {error ? (
        <div className="ds-datatable-state">
          <ErrorState onRetry={onRetry}>{typeof error === 'string' ? error : error.message}</ErrorState>
        </div>
      ) : loading ? (
        <div className="ds-datatable-state" aria-busy="true">
          <SkeletonTable columns={columns.length || 4} rows={skeletonRows} />
        </div>
      ) : !data.length ? (
        <EmptyState icon={emptyIcon} title={emptyTitle} description={emptyDescription}>
          {emptyAction}
        </EmptyState>
      ) : (
        <Table label={label} columns={columns}>
          {data.map((row, index) =>
            renderRow ? (
              renderRow(row, index)
            ) : (
              <tr key={getKey(row, index)}>
                {columns.map((col) => {
                  const isObject = typeof col === 'object' && col !== null
                  const key = isObject ? col.key : col
                  const align = isObject ? col.align : undefined
                  const content = isObject && col.render ? col.render(row, index) : row?.[key]
                  return (
                    <td key={key} className={align ? `ds-align-${align}` : undefined}>
                      {content}
                    </td>
                  )
                })}
              </tr>
            ),
          )}
        </Table>
      )}
      {pagination && !error && <Pagination {...pagination} />}
    </div>
  )
}
