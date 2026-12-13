# Kế hoạch Sao lưu & Rollback Production — CampusCheck 2.0

- **Ngày cập nhật:** 2026-12-03
- **Mục tiêu:** Đảm bảo khả năng quay lui nhanh, an toàn và không làm mất hoặc hỏng dữ liệu trên volume `/data` nếu xảy ra sự cố sau khi phát hành CampusCheck 2.0.

---

## 1. Mốc Production Đã biết Tốt (Known-Good Baseline)

| Thông tin | Giá trị đã xác minh (`DEPLOYMENT.md`) |
|---|---|
| **URL Production** | `https://campuscheck-production.up.railway.app/` |
| **Railway Service ID** | `64ac0db8-e1ad-430b-8714-34d3f4322e70` (`campuscheck`) |
| **Persistent Volume ID** | `38cdd632-1190-4584-b176-d53829e36eb8` (`campuscheck-data`, `500 MB`, `/data`) |
| **Deployment ID đã biết tốt** | `557e8d11-78f9-4814-9f8b-c7adffb11519` (`SUCCESS`, 20/11/2026) |
| **Commit nguồn tương ứng** | `a1b835c5364b330c8a166c0080256b840480e0c3` (nhánh `codex/railway-production`) |
| **Tương thích Schema DB** | **100% tương thích ngược** — Bản CampusCheck 2.0 (Phase 01–05) chỉ thay đổi giao diện frontend, **không** thay đổi schema SQLite, **không** chạy migration DB mới, **không** thay đổi định dạng mã hóa ảnh/embedding hay model AI. |

---

## 2. Cơ chế Sao lưu Tự động Trước Khởi động

- Mỗi lần container production khởi động, `backend/app/production.py` (`production_lifespan`) tự động giữ khóa độc quyền volume (`volume_lock`), kiểm tra tính toàn vẹn khóa giải mã `FACE_DATA_KEY`, và tạo snapshot mã hóa v2 vào `/data/backups/<UTC-id>/` kèm `manifest` SHA-256 **trước khi** mở lưu lượng phục vụ.
- **Cảnh báo quan trọng:**
  - Rollback mã ứng dụng (redeploy image/commit cũ trên Railway) **KHÔNG** hoàn tác dữ liệu trên volume `/data`.
  - Snapshot nằm trên cùng volume `/data` không bảo vệ được sự cố mất toàn bộ volume/tài khoản Railway (chưa cấu hình off-volume backup tự động).
  - Tuyệt đối không xóa `attendance.sqlite3`, không thay `FACE_DATA_KEY`, và không thực hiện phục hồi dữ liệu phá hủy khi chưa có phê duyệt rõ ràng.

---

## 3. Điều kiện Kích hoạt Rollback (Rollback Triggers)

Kích hoạt ngay quy trình rollback nếu xuất hiện bất kỳ dấu hiệu nào sau đây sau triển khai:
1. Container production không khởi động được hoặc crash loop.
2. Health check `GET /api/health` thất bại (HTTP khác `200` hoặc `ai_ready: false`).
3. Luồng đăng nhập / đăng xuất / quản lý phiên gặp lỗi diện rộng.
4. Lỗi phân quyền vai trò nghiêm trọng (Giảng viên/Sinh viên truy cập được dữ liệu ngoài phạm vi).
5. Quy trình camera, nhận diện khuôn mặt hoặc xác nhận điểm danh bị hỏng.
6. Phát hiện lỗi toàn vẹn dữ liệu hoặc rò rỉ thông tin nhạy cảm / đường dẫn riêng tư.
7. Suy giảm nghiêm trọng hiệu năng tải trang hoặc lỗi runtime JS chặn thao tác chính.

---

## 4. Quy trình Rollback Chính xác (Code-Only Rollback — Ưu tiên)

Do CampusCheck 2.0 **không thay đổi schema cơ sở dữ liệu**, rollback mã ứng dụng là an toàn và nhanh nhất:

### Cách A — Rollback trực tiếp trên Railway Dashboard (Nhanh nhất)
1. Mở Railway Dashboard → Project `CampusCheck` → Service `campuscheck` → tab **Deployments**.
2. Tìm deployment đã biết tốt **`557e8d11-78f9-4814-9f8b-c7adffb11519`** (commit `a1b835c5364b330c8a166c0080256b840480e0c3`).
3. Chọn **Rollback / Redeploy** bản đó; giữ nguyên toàn bộ **Variables** (đặc biệt `FACE_DATA_KEY`, `DATABASE_PATH`) và volume `/data`.
4. Chờ `GET /api/health` trả HTTP `200` và chạy lại smoke test không phá hủy (`/` load được, login/logout thành công, số liệu cũ nguyên vẹn).

### Cách B — Rollback qua nhánh Git `codex/railway-production`
1. Tạo commit revert trên nhánh `codex/railway-production` quay về cây mã nguồn của commit `a1b835c5364b330c8a166c0080256b840480e0c3` (tránh `git push --force` nếu không cần thiết).
2. Push lên `origin/codex/railway-production` để Railway tự build lại đúng bản cũ.
3. Xác minh `GET /api/health` trả `200` và kiểm tra ứng dụng.

---

## 5. Phục hồi Dữ liệu từ Snapshot (Chỉ khi có sự cố dữ liệu & có phê duyệt rõ ràng)

Chỉ thực hiện trong cửa sổ bảo trì khi service đã dừng lưu lượng, sử dụng chính `FACE_DATA_KEY` và volume `/data` gốc:

```bash
# Bước 1: Kiểm tra tính toàn vẹn SHA-256, đường dẫn và SQLite (chỉ đọc, không ghi đè)
python -m backend.app.restore_backup --snapshot /data/backups/<UTC-id>

# Bước 2: Tạo bản sao đã đối soát vào /data/restored/<id>/ (không ghi đè DB hiện hành)
python -m backend.app.restore_backup --snapshot /data/backups/<UTC-id> --restore
```

- Đối chiếu dữ liệu trong `/data/restored/<id>/`, chỉ trỏ `DATABASE_PATH` sang bản phục hồi sau khi có phê duyệt, giữ nguyên bản SQLite và snapshot cũ.
- Lưu ý: Thao tác restore hiện mới được kiểm thử tự động trên dữ liệu tạm Windows (`test_production.py`, `security_remediation_tests.py`), **chưa diễn tập trực tiếp trên volume Railway thật**.
