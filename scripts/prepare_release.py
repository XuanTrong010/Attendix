"""Create an audited source-only build/upload directory, never copying laptop data."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[1]
TEXT_TYPES = {".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".svg"}


def release_files(root: Path) -> list[Path]:
    files = [root / name for name in ("Dockerfile", ".dockerignore", ".railwayignore", "railway.json", "DEPLOYMENT.md",
             "README.md", "SECURITY_AUDIT.md", ".gitignore", ".env.example",
             "shared/ai_contract.md", "shared/ai_security_protocol.example.json",
             "docs/security-setup.md", "docs/ai-security-evaluation.md",
             "start-campuscheck-local.ps1", "stop-campuscheck-local.ps1",
             "backend/__init__.py", "backend/requirements.txt", "backend/requirements-test.txt",
             "ai_engine/requirements.txt", "ai_engine/README.md", "ai_engine/pytest.ini", "CHANGELOG.md", "frontend/package.json",
             "frontend/package-lock.json", "frontend/vite.config.js", "frontend/index.html")]
    files += list((root / "backend/app").rglob("*.py"))
    files += list((root / "ai_engine").glob("*.py"))
    files += list((root / 'docs').rglob('*.md'))
    files += list((root / 'backend/tests').glob('*.py'))
    files += list((root / 'ai_engine/tests').glob('*.py'))
    files += list((root / 'frontend/tests').glob('*.mjs'))
    files += [p for p in (root / 'scripts').rglob('*') if p.is_file() and p.suffix in {'.py', '.ps1'}]
    for directory in (root / "frontend/src", root / "frontend/public"):
        if directory.exists():
            files += [path for path in directory.rglob("*") if path.is_file() and path.suffix in TEXT_TYPES]
    return sorted(set(files))


def prepare(destination: Path, root: Path = ROOT):
    destination = destination.resolve()
    if destination.exists():
        raise ValueError("Use a new release directory; existing content is never deleted.")
    # Read known secret values only to reject leaks; never output or include them.
    values = dict(dotenv_values(root / ".env", encoding="utf-8-sig"))
    values.update(os.environ)
    secret_values = [value.encode() for name, value in values.items() if value and len(value) >= 16 and
                     any(word in name.upper() for word in ("KEY", "TOKEN", "PASSWORD", "SECRET"))]
    entries = []
    for source in release_files(root):
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(root.resolve()):
            raise ValueError("A release file is missing or linked outside the source tree.")
        content = source.read_bytes()
        content.decode("utf-8")
        if any(secret in content for secret in secret_values):
            raise ValueError("A configured secret was detected in source; release refused.")
        entries.append((source.relative_to(root), content))
    destination.mkdir(parents=True)
    manifest = {}
    for relative, content in entries:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        manifest[relative.as_posix()] = hashlib.sha256(content).hexdigest()
    (destination / "release-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"PASS: {len(entries)} source files packaged; no .env, database, portraits, embeddings, keys or laptop model files copied.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.output)
