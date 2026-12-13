# Hướng dẫn Component — CampusCheck Design System

Tài liệu mô tả API, ví dụ sử dụng và hướng dẫn chuyển đổi (migration) cho các phase tiếp theo.

- **Barrel export UI:** `frontend/src/components/ui/index.js` (được re-export toàn bộ tại `frontend/src/components/ui.jsx` để giữ tương thích ngược 100%).
- **Attendance components:** `frontend/src/components/attendance/index.jsx`.

---

## 1. Thành phần cơ bản (Basic Components)

### `Button` & `buttonClass`
- **File:** `frontend/src/components/ui/button.jsx`
- **Props:**
  - `variant`: `'primary' | 'secondary' | 'outline' | 'ghost' | 'danger' | 'icon'` (mặc định `'primary'`)
  - `size`: `'sm' | 'md' | 'lg'` (mặc định `'md'`)
  - `loading`: `boolean` — tự động vô hiệu hóa, hiển thị spinner và `aria-busy="true"`
  - `leftIcon` / `icon`, `rightIcon`: component icon từ `lucide-react`
  - `disabled`, `type = 'button'`, `className`

```jsx
<Button variant="primary" leftIcon={Plus} loading={busy} onClick={handleSave}>
  Lưu thay đổi
</Button>
```

### `IconButton`
- **Props:** `icon` (Lucide icon), `label` (bắt buộc cho `aria-label` và `title`), `variant` (`'ghost' | 'outline' | 'primary' | 'danger'`), `size` (`'sm' | 'md' | 'lg'`), `loading`, `disabled`.

### `Input`, `SearchInput`, `Select`, `Textarea`
- **File:** `frontend/src/components/ui/form.jsx`
- **Props chung:** `label`, `showLabel = true`, `helperText`, `error`, `required`, `disabled`, `id` (tự sinh bằng `useId`).
- **`SearchInput`:** Tự động gắn icon `Search`, hỗ trợ thêm `onClear` để hiển thị nút xóa nhanh từ khóa.
- **`Select`:** Hỗ trợ cả prop `options={[{ value, label, disabled }]}` + `placeholder` lẫn `<option>` truyền qua `children` (tương thích ngược).

### `Checkbox`, `Radio`, `RadioGroup`, `Switch`
- **`Checkbox`:** `label`, `description`, `error`, `indeterminate`, `checked`, `onChange`.
- **`RadioGroup` & `Radio`:** Dùng `<fieldset>`/`<legend>` và `role="radiogroup"`, hỗ trợ `inline`.
- **`Switch`:** Dùng `role="switch"` và `aria-checked`, nhận `checked` và `onChange(nextBoolean)`.

### `Avatar`, `Badge`, `StatusBadge`
- **File:** `frontend/src/components/ui/display.jsx`
- **`Avatar`:** `name`, `src`, `size` (`'sm' | 'md' | 'lg'`), `tone`. Tự tạo 2 chữ cái đầu phù hợp họ tên tiếng Việt (`Nguyễn Minh Anh` → `MA`).
- **`Badge` & `StatusBadge`:** `tone` (`'neutral' | 'primary' | 'info' | 'success' | 'warning' | 'danger'`, giữ tương thích ngược `'blue'`, `'teal'`, `'amber'`), `size` (`'sm' | 'md'`), `dot` (`StatusBadge` mặc định `dot={true}`).

---

## 2. Thành phần bố cục & dữ liệu (Layout & Data Components)

### `Card`, `CardHeader`, `CardBody`, `CardFooter`
- `Card` nhận `padding` (`'none' | 'sm' | 'md' | 'lg'`), `interactive`, `as = 'section'`.
- `CardHeader` nhận `title`, `description`, `action` (hoặc `children`). Tự động thêm viền ngăn cách khi có nội dung phía dưới.

### `StatCard`
- **Props:** `label`, `value`, `hint`, `icon`, `tone`, `trend` (`{ label, tone }`), `loading` (tự hiển thị skeleton).

### `DataTable` & `Table`
- **File:** `frontend/src/components/ui/data.jsx`
- **`Table`:** Giữ nguyên API cũ `{ label, columns, children, className }`, đồng thời hỗ trợ định nghĩa cột dạng object `{ key, header, align, width }`.
- **`DataTable`:** Thành phần cấp cao tích hợp đầy đủ: `toolbar`, `loading` (`SkeletonTable`), `error` (`ErrorState` + `onRetry`), `emptyTitle` / `emptyDescription` / `emptyAction` (`EmptyState`), và `pagination` (`Pagination`).

```jsx
<DataTable
  label="Danh sách sinh viên"
  columns={[
    { key: 'name', header: 'Sinh viên', render: (row) => <StudentAvatar name={row.full_name} code={row.student_code} /> },
    { key: 'status', header: 'Trạng thái', render: (row) => <AttendanceStatusBadge status={row.status} /> },
  ]}
  data={rows}
  loading={query.loading}
  error={query.error}
  onRetry={query.refresh}
  pagination={{ result: query.data, noun: 'sinh viên', onChange: setPage }}
/>
```

### `Pagination`, `FilterBar`, `Tabs`, `Breadcrumb`
- **`Pagination`:** Hỗ trợ cả API cũ `{ result, onChange, noun }` lẫn `{ total, page, pageSize, onPageChange, noun }`.
- **`FilterBar`:** Lưới lọc responsive, tự hiển thị nút "Xóa bộ lọc" khi `hasActiveFilters && onReset`.
- **`Tabs`:** Điều hướng đầy đủ bằng phím mũi tên trái/phải, `Home`, `End`.
- **`Breadcrumb`:** Nhận `items={[{ label, to }]}` với phần tử cuối tự gắn `aria-current="page"`.

---

## 3. Thành phần phản hồi (Feedback Components)

- **`Modal` / `Dialog`:** Dùng `<dialog>` gốc, gắn `aria-labelledby`, hỗ trợ `size` (`'sm' | 'md' | 'lg'`), `description`, `footer`, `drawer`, `busy`.
- **`ConfirmDialog`:** Hộp thoại xác nhận chuẩn cho thao tác lưu hoặc xóa nguy hiểm (`variant="danger"`).
- **`ToastProvider` & `useToast`:** Đã được bọc tại gốc `App.jsx`. Gọi `const toast = useToast()` rồi dùng `toast.success(...)`, `toast.warning(...)`, `toast.danger(...)`, `toast.info(...)`.
- **`Alert`:** Thông báo nội tuyến theo 4 mức `info | success | warning | danger`, hỗ trợ `title`, `action`, `onDismiss`.
- **`Spinner` / `Loading`:** Chỉ báo tải nhỏ gọn với `role="status"`.
- **`Skeleton`, `SkeletonText`, `SkeletonCard`, `SkeletonStatCard`, `SkeletonTable`:** Giữ khung bố cục khi tải API.
- **`EmptyState` & `ErrorState`:** Trạng thái trống và trạng thái lỗi có hỗ trợ nút `onRetry`.

---

## 4. Thành phần chuyên biệt điểm danh (Attendance Components)

**File:** `frontend/src/components/attendance/index.jsx` (100% thuần trình bày, không chứa logic nghiệp vụ hay nhận diện AI).

- **`AttendanceStatusBadge`:**
  - `kind="record"` (mặc định): `present` (Có mặt — xanh lá), `late` (Đi muộn — vàng cam), `absent` (Vắng mặt — đỏ), `excused` (Vắng có phép — xanh dương), `pending` (Chưa ghi nhận — xám).
  - `kind="session"`: `ready`, `running`, `paused`, `review`, `saved`.
- **`StudentAvatar`:** Kết hợp `Avatar`, họ tên và mã sinh viên/phụ đề.
- **`AttendanceSummaryCard`:** Hiển thị tỷ lệ chuyên cần (thanh tiến trình đổi màu theo ngưỡng ≥ 80% / ≥ 60% / < 60%) cùng lưới đếm thực tế (`total`, `recognized`, `present`, `late`, `absent`, `excused`, `pending`).
- **`CameraStatusIndicator`:** Hiển thị trạng thái camera/AI (`idle`, `connecting`, `active`, `reconnecting`, `offline`, `error`) với `role="status"`.

---

## 5. Hướng dẫn chuyển đổi (Migration Guide cho Phase 02 & Phase 03)

1. **Phase 02 (App Shell, Sidebar, Header, Login):**
   - Dùng token `--color-sidebar` (`#122039`) và `--color-sidebar-hover` / `--color-sidebar-text` đã khai báo sẵn trong `tokens.css`.
   - Thay cụm breadcrumb thủ công trong `App.jsx` bằng component `Breadcrumb`.
   - Dùng `Avatar`, `Button`, `Input`, `Alert`, `Card` cho trang Login / Auth Layout.
2. **Phase 03 (Dashboard & Các trang chức năng):**
   - Thay `SuccessNotice` inline bằng `useToast().success(...)` tại các thao tác tạo/sửa/xóa/lưu điểm danh.
   - Thay `Loading` spinner đơn giản trong `QueryState` bằng `SkeletonStatCard`, `SkeletonTable`, `SkeletonCard` phù hợp từng trang.
   - Thay bảng và bộ lọc rời rạc trên `FaceRegistration.jsx`, `Students.jsx`, `History.jsx`, `Accounts.jsx` bằng `DataTable`, `FilterBar`, `Select`, `StatusBadge`.
   - Thay bảng đếm `Counts` và badge trạng thái trong `live-attendance.jsx` bằng `AttendanceSummaryCard`, `AttendanceStatusBadge`, `CameraStatusIndicator` (giữ nguyên 100% hook `useLiveCamera`).

## 6. Giới hạn hiện tại (Known Limitations)
- Các trang ứng dụng hiện hữu vẫn giữ nguyên cấu trúc layout cũ cho đến Phase 02 và Phase 03 theo đúng phạm vi Phase 01.
- Dự án chưa cài đặt công cụ linter (ESLint) hay unit-test runner cho React component (như Vitest/Testing Library); kiểm thử Phase 01 dựa trên Vite build, `frontend/tests/local-config.mjs` và kiểm thử thực tế trên trình duyệt ở 4 kích thước màn hình.
