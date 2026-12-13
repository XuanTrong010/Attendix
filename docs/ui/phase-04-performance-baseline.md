# Báo cáo Hiệu năng Cơ sở (Performance Baseline) — Trước Phase 04

- **Ngày đo:** 2026-12-03
- **Cấu hình build:** `vite v8.3.8` (`npm.cmd run build` trong `frontend/`), Node trên Windows, chưa áp dụng route-level code splitting.
- **Loại số liệu:** Số liệu đo trong môi trường phòng thí nghiệm cục bộ (Lab / Build metrics); không phải số liệu người dùng thực (RUM).

---

## 1. Production Bundle Baseline (Trước tối ưu Phase 04)

| Hạng mục | Giá trị Baseline | Ghi chú |
|---|---|---|
| **Thời gian build (`vite build`)** | `404 ms` (Phase 03 final: `194 ms`) | `1.782` modules transformed |
| **Entry HTML (`dist/index.html`)** | `0.58 kB` (`0.36 kB` gzip) | — |
| **Entry JS duy nhất (`dist/assets/index-*.js`)** | **`432.68 kB`** (**`127.90 kB`** gzip) | **Chưa code-splitting** — mọi vai trò và trang Login đều phải tải toàn bộ 13 trang |
| **Số lượng JS route chunks** | `1` (monolithic bundle) | Chỉ có `DevShowcase` lazy ở DEV (bị loại khỏi production) |
| **CSS tổng (`dist/assets/index-*.css`)** | **`75.62 kB`** (**`12.63 kB`** gzip) | Còn chứa nhiều selector legacy chưa dọn trong `styles.css` |
| **Font assets (`Be Vietnam Pro`)** | 8 file `.woff2` (`11.5–22.1 kB`/file) + 8 file `.woff` fallback | Chỉ gồm subset `vietnamese` + `latin` (weights 400–700), trình duyệt chỉ tải `.woff2` cần dùng |
| **DEV Showcase trong `dist/`** | `0` match | Đã loại trừ hoàn toàn |

---

## 2. Trạng thái Baseline các Chỉ số Runtime & Công cụ

| Chỉ số | Trạng thái Baseline | Ghi chú thực tế |
|---|---|---|
| **Console errors (Login, Dashboard, Live Attendance, Students, Classes, History, Face Review, Accounts)** | `0` lỗi JS/React | Đã xác minh ở Phase 03 trên backend cô lập |
| **Duplicate API calls trên mount** | `0` trùng lặp phát hiện | `useQuery` dùng `AbortController`; các endpoint tải dữ liệu riêng biệt |
| **Tests tự động (`node tests/local-config.mjs`)** | **PASS** | Loopback, `/api` proxy, chặn host lạ & tệp riêng tư |
| **AI Engine Tests (`pytest ai_engine/tests`)** | **PASS** (`94 passed, 1 skipped, 0 failed`) | Không thay đổi AI engine |
| **Lighthouse Performance / Accessibility (CLI)** | **NOT VERIFIED** | Chưa cài đặt `lighthouse` CLI trong môi trường; không cài thêm dependency ngoài phạm vi |
| **LCP / INP / CLS (Lab Web Vitals)** | **NOT VERIFIED** | Sẽ đo chỉ số thời gian tải & layout stability thực tế qua trình duyệt ở bước kiểm chứng Phase 04G (đối chiếu nhất quán) |
| **Camera FPS & Độ trễ nhận diện thực tế (Hardware Webcam)** | **NOT VERIFIED** | Môi trường kiểm thử không có webcam phần cứng thật; sẽ kiểm tra vòng đời tài nguyên, rò rỉ bộ nhớ khi lặp điều hướng và xác minh không đổi tần suất lấy mẫu (`550ms`, `0.76` JPEG, `800px`) |
| **Memory usage (JS Heap)** | **NOT VERIFIED** | Không có công cụ profiling heap CLI tự động trong môi trường sandbox |

---

## 3. Các Điểm nghẽn Baseline cần xử lý ở Phase 04

1. **Monolithic JS Bundle (`432.68 kB` / `127.90 kB` gzip):** Màn hình Login và tài khoản Sinh viên phải tải toàn bộ mã nguồn của Dashboard, Live Attendance, Excel Import, Account Management và Face Review Queue.
2. **Re-render không cần thiết trên trang Điểm danh:** `CameraPreview` và `RecentRecognitions` chưa được `React.memo`, nên mỗi lần cập nhật `draft` ở bảng kết quả hoặc bật/tắt `consent` làm re-render cả khu vực camera.
3. **CSS thừa & tương phản nhẹ dưới ngưỡng 4.5:1 trên nền `#F4F7FB`:** `--color-text-secondary` (`#64748B`) đạt `4.42:1` trên `#F4F7FB` (cần nâng sang `#475569` `7.08:1` ở các text đặt trên nền canvas), còn ~80 dòng CSS cũ trong `styles.css`, và lỗi hiển thị mũi tên `<select>` trên Chromium.
4. **Mốc màn hình siêu hẹp `320px`:** Chưa được kiểm thử riêng ở Phase 03 (mới kiểm thử từ `375px`).
