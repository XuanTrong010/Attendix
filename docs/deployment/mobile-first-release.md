# Attendix — Hồ sơ Phát hành Mobile-First & Tablet (`2.5.0`)

| Hạng mục | Giá trị |
| :--- | :--- |
| **Phiên bản** | `2.5.0` — Attendix Obsidian Mobile-First & Tablet Optimization |
| **Production URL** | `https://campuscheck-production.up.railway.app/` |
| **GitHub Repository** | `https://github.com/XuanTrong010/CampusCheck.git` |
| **Nhánh Production Railway** | `codex/railway-production` |
| **Commit đã triển khai** | `8c3ab55219ae0d30eee62bc73c0c302e1c3e2d93` (`feat: optimize Attendix Obsidian Command Center for mobile and tablet`) |
| **Commit Rollback ổn định trước đó** | `ab093cf4282e82e14a78378e85f59e8d9c78dc3d` (`feat: upgrade Attendix live attendance to Obsidian AI Command Center`) |
| **Railway Service ID / Volume** | `64ac0db8-e1ad-430b-8714-34d3f4322e70` / `/data` (`38cdd632-1190-4584-b176-d53829e36eb8`) |
| **Gói phát hành sạch** | `python -m scripts.prepare_release` (`168` tệp sạch, `17` tệp thay đổi, `0` secrets/DB/ảnh thật) |

## Xác minh trực tiếp trên Production
- `GET /` -> `200`, chứa `viewport-fit=cover`, `data-theme="obsidian"`, tải đúng `index-DWWjPqDb.js`, `remote-BxN6vnZr.js`, `index-BnwMtzM9.css` (`91.475` bytes).
- `GET /assets/live-attendance-BDWgjj7M.js` -> `200` (`50.266` bytes), xác nhận live toàn bộ marker Mobile-First (`Danh sách (`, `Rung nhẹ khi điểm danh`, `campuscheck:attendance-haptics`, `visibilitychange`, `NotReadableError`, `Modern Success Chime`).
- `GET /api/health` -> `200` (`{"status":"ok","database":"ok"}`), `GET /api/auth/status` -> `200`, `/api/auth/session` -> `401`, `/docs`/`/openapi.json`/`/.env` -> `404`.
- Live browser checks tại `390×844` (Portrait), `844×390` (Landscape), và `1440×900` (Desktop): `0` lỗi console/CSP, `0` `.cc-service-pill`, `0px` tràn ngang.

## Quy trình Rollback khẩn cấp (không ảnh hưởng CSDL)
```bash
git fetch origin codex/railway-production
git checkout -B rollback-mobile-first origin/codex/railway-production
git revert --no-edit 8c3ab55219ae0d30eee62bc73c0c302e1c3e2d93
git push origin rollback-mobile-first:codex/railway-production
```
