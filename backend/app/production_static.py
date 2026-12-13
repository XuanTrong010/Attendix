"""Serve only built SPA assets, never database/biometrics or repository files."""
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles


class ProductionStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        # StaticFiles normalizes the SPA root '/' to '.', not an empty string.
        if path == ".":
            path = ""
        parts = path.replace("\\", "/").split("/")
        forbidden = {"api", "backend", "ai_engine", "scripts", "shared", "docs", "redoc", "data", "backups", "openapi.json"}
        allowed = {".html", ".js", ".css", ".svg", ".ico", ".woff", ".woff2", ".png", ".jpg", ".jpeg", ".webp"}
        if "\\" in path or any(part.startswith(".") or part.lower() in forbidden for part in parts):
            raise HTTPException(404)
        extension = Path(path).suffix.lower()
        if extension and extension not in allowed:
            raise HTTPException(404)
        try:
            return await super().get_response(path or "index.html", scope)
        except HTTPException as exc:
            if exc.status_code == 404 and not extension and scope["method"] in {"GET", "HEAD"}:
                return await super().get_response("index.html", scope)
            raise
