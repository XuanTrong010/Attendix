# Attendix — Hồ sơ Phát hành Obsidian AI Command Center (`2.4.0`)

| Hạng mục | Giá trị |
| :--- | :--- |
| **Phiên bản** | `2.4.0` — Attendix Obsidian AI Command Center |
| **Production URL** | `https://campuscheck-production.up.railway.app/` |
| **GitHub Repository** | `https://github.com/XuanTrong010/CampusCheck.git` |
| **Nhánh Production Railway** | `codex/railway-production` |
| **Commit đã triển khai** | `ab093cf4282e82e14a78378e85f59e8d9c78dc3d` (`feat: upgrade Attendix live attendance to Obsidian AI Command Center`) |
| **Commit Rollback ổn định trước đó** | `39b69742bcbdb1cde49acd4a778c48097be8f3e8` (`feat: redesign Attendix with premium Obsidian dark theme`) |
| **Railway Service ID / Volume** | `64ac0db8-e1ad-430b-8714-34d3f4322e70` / `/data` (`38cdd632-1190-4584-b176-d53829e36eb8`) |
| **Gói phát hành sạch** | `python -m scripts.prepare_release` (`164` tệp sạch, `15` tệp thay đổi, `0` secrets/DB/ảnh thật) |

## Xác minh trực tiếp trên Production
- `GET /` -> `200`, `data-theme="obsidian"`, tải đúng `index-zy3QKyr0.js`, `remote-BxN6vnZr.js`, `index-C7djLfxI.css` (`86.119` bytes).
- `GET /assets/live-attendance-DxnLrBAJ.js` -> `200` (`45.619` bytes), xác nhận live toàn bộ marker Command Center (`Thoát tập trung`, `Toàn màn hình`, `cc-cmd-success-banner`, `cc-roster-tabs`, `Modern Success Chime`).
- `GET /api/health` -> `200` (`{"status":"ok","database":"ok"}`), `GET /api/auth/status` -> `200`, `/api/auth/session` -> `401`, `/docs`/`/openapi.json`/`/.env` -> `404`.
- Desktop (`1440×900`) & Mobile (`375×812`) trên production: `0` lỗi console/CSP, `0` `.cc-service-pill`, `0px` tràn ngang.

## Quy trình Rollback khẩn cấp (không ảnh hưởng CSDL)
```bash
git fetch origin codex/railway-production
git checkout -B rollback-command-center origin/codex/railway-production
git revert --no-edit ab093cf4282e82e14a78378e85f59e8d9c78dc3d
git push origin rollback-command-center:codex/railway-production
```
