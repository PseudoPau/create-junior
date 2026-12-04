"""Create the GitHub Pages entry and a source ZIP from an explicit allowlist."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import html
import json
import os
import shutil
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo" / "out"
FILES = ["README.md", ".env.example", ".gitignore", "pyproject.toml", "uv.lock", "package.json", "package-lock.json"]
FOLDERS = ["app", "web", "scripts", "tests", "examples", "deployment", "assets", ".github"]
DOCS = ["architecture.md", "deployment.md", "interaction-acceptance.md", "session-agent.md", "ps2026-reference.md"]


def source_paths():
    paths = [ROOT / name for name in FILES if (ROOT / name).is_file()]
    paths += [ROOT / "docs" / name for name in DOCS if (ROOT / "docs" / name).is_file()]
    paths += [path for folder in FOLDERS for path in (ROOT / folder).rglob("*") if path.is_file()
              and not path.is_symlink() and "__pycache__" not in path.parts
              and path.suffix not in {".pyc", ".DS_Store"} and not path.name.startswith(".env")]
    paths += [ROOT / "demo" / name for name in ("index.html", "page.css", "page.js", "chair.svg")]
    return sorted(set(paths))


def credential_values():
    values = []
    environment = ROOT / ".env"
    if environment.exists():
        for line in environment.read_text().splitlines():
            if "=" not in line or line.lstrip().startswith("#"):
                continue
            key, value = line.split("=", 1)
            value = value.strip().strip("\"'")
            if any(word in key.upper() for word in ("KEY", "SECRET", "TOKEN")) and len(value) >= 12:
                values.append(value.encode())
    saved = ROOT / ".data" / "ai-config.json"
    if saved.exists():
        value = json.loads(saved.read_text()).get("api_key", "")
        if len(value) >= 12:
            values.append(value.encode())
    return values


def main():
    live = os.getenv("JUNIOR_APP_URL", "https://junior-workbench.vercel.app").rstrip("/")
    parsed = urlsplit(live)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise SystemExit("JUNIOR_APP_URL must be a public HTTP(S) origin")
    OUT.mkdir(parents=True, exist_ok=True)
    template = (ROOT / "demo" / "index.html").read_text()
    (OUT / "index.html").write_text(template.replace("__APP_URL__", html.escape(live, quote=True)))
    for name in ("page.css", "page.js", "chair.svg"):
        shutil.copy2(ROOT / "demo" / name, OUT / name)
    (OUT / ".nojekyll").touch()
    paths, secrets = source_paths(), credential_values()
    for path in paths:
        if any(secret in path.read_bytes() for secret in secrets):
            raise SystemExit(f"Credential found; packaging stopped: {path.relative_to(ROOT)}")
    target = OUT / "junior-source.zip"
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, "create-junior/" + path.relative_to(ROOT).as_posix())
    print(f"Pages ready: {OUT}; source: {len(paths)} files, {target.stat().st_size // 1024} KiB")


if __name__ == "__main__":
    main()
