"""Stage only application code and built public assets for Vercel upload."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
output = root / ".release"
output.mkdir(exist_ok=True)
# Preserve Vercel's link metadata while replacing only generated application files.
for folder in ("app", "examples", "public", "assets"):
    target = output / folder
    if target.exists():
        shutil.rmtree(target)
    for source in (root / folder).rglob("*"):
        if not source.is_file() or source.is_symlink() or "__pycache__" in source.parts:
            continue
        if folder == "app" and source.suffix != ".py":
            continue
        if folder == "examples" and source.suffix != ".json":
            continue
        destination = target / source.relative_to(root / folder)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
for name in ("index.py", "requirements.txt", "vercel.json", ".python-version"):
    shutil.copy2(root / "deployment" / name, output / name)
from release_safety import credential_values
secrets = credential_values()
for path in output.rglob('*'):
    if path.is_file() and '.vercel' not in path.relative_to(output).parts:
        if any(secret in path.read_bytes() for secret in secrets):
            raise SystemExit(f'Credential found; release stopped: {path.relative_to(output)}')
print("Prepared .release: code, examples and built assets only; no local data or configuration")
