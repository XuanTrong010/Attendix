# Attendix — Hồ sơ Phát hành & Triển khai Production Theme Obsidian

## 1. Thông tin bản phát hành (Release Metadata)

| Hạng mục | Giá trị |
| :--- | :--- |
| **Phiên bản** | `2.3.0` — Attendix Obsidian Premium Dark Theme |
| **Production URL** | `https://campuscheck-production.up.railway.app/` |
| **GitHub Repository** | `https://github.com/XuanTrong010/CampusCheck.git` |
| **Nhánh Production Railway** | `codex/railway-production` |
| **Commit mới đã triển khai** | `39b69742bcbdb1cde49acd4a778c48097be8f3e8` (`feat: redesign Attendix with premium Obsidian dark theme`) |
| **Commit ổn định trước đó (Rollback Target)** | `e71ef1911103c34c910264988fd5a0bf2617c9bd` (`feat: rebrand CampusCheck to Attendix`) |
| **Railway Service ID / Volume** | `64ac0db8-e1ad-430b-8714-34d3f4322e70` / `/data` (`38cdd632-1190-4584-b176-d53829e36eb8`) |
| **Phương thức đóng gói** | `python -m scripts.prepare_release` (`157` tệp sạch, `0` secrets/DB/ảnh chân dung) -> fast-forward push |

---

## 2. Danh sách tệp thay đổi trên nhánh `codex/railway-production`

8 tệp (`+180 / -141` dòng), chỉ thuộc tầng giao diện frontend + manifest phát hành:
1. `frontend/index.html`
2. `frontend/src/styles/tokens.css`
3. `frontend/src/styles/components.css`
4. `frontend/src/styles/layout.css`
5. `frontend/src/styles/pages.css`
6. `frontend/src/styles.css`
7. `frontend/src/components/live-attendance.jsx`
8. `release-manifest.json`

Không có thay đổi nào ở `backend/`, `ai_engine/`, `Dockerfile`, `railway.json`, biến môi trường hoặc schema CSDL.

---

## 3. Xác minh trực tiếp trên Production sau triển khai

| Kiểm tra | Kết quả | Bằng chứng thực tế |
| :--- | :---: | :--- |
| `GET /` (HTTPS) | **PASS** | `HTTP 200`, chứa `data-theme="obsidian"`, `theme-color="#101114"`, tiêu đề `Attendix` |
| Asset hashes khớp build mới | **PASS** | `/assets/index-m-rCAXs6.js` và `/assets/index-nChBdkKM.css` (`80.927` bytes) khớp 100% |
| Token Obsidian live trong CSS | **PASS** | Xác nhận `#101114`, `#151619`, `#1c1e23`, `#24262c`, `#818cf8`, `#090d14`, `color-scheme:dark` |
| Static Branding Assets | **PASS** | `/favicon.svg` (`200`), `/attendix-logo.svg` (`200`) |
| Backend Health & Auth Status | **PASS** | `/api/health` -> `200` (`{"status":"ok","database":"ok"}`), `/api/auth/status` -> `200` (`{"configured":true}`) |
| Security Endpoints & Headers | **PASS** | `/api/auth/session` -> `401`; `/docs`, `/openapi.json`, `/.env` -> `404`; giữ nguyên `HSTS`, `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` |
| Trực quan Production Desktop (`1440×900`) & Mobile (`375×812`) | **PASS** | Giao diện Đăng nhập Obsidian tải sạch không lóe trắng, `0` `.cc-service-pill`, `0` lỗi console/CSP, `0px` tràn ngang |
| Railway Deployment ID & Build/Runtime Logs | **NOT VERIFIED** | Không cài `railway` CLI / không có quyền truy cập Railway Dashboard trong phiên làm việc |
| Smoke test sau đăng nhập bằng tài khoản thật trên Production | **NOT VERIFIED** | Không sử dụng thông tin đăng nhập thật và không ghi dữ liệu thử lên CSDL production |

---

## 4. Quy trình Rollback khẩn cấp (nếu cần)

Khôi phục nhanh về bản Attendix Light Theme trước đó (`e71ef1911103c34c910264988fd5a0bf2617c9bd`) mà không ảnh hưởng dữ liệu CSDL trên volume `/data`:

```bash
# Cách 1 (an toàn nhất — không force push, tạo commit revert)
git fetch origin codex/railway-production
git checkout -B rollback-obsidian origin/codex/railway-production
git revert --no-edit 39b69742bcbdb1cde49acd4a778c48097be8f3e8
git push origin rollback-obsidian:codex/railway-production

# Cách 2: Chọn Redeploy commit e71ef191 trực tiếp trên Railway Dashboard (Service 64ac0db8-e1ad-430b-8714-34d3f4322e70)
```
