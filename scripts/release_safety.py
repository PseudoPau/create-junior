"""Read local secret values only to stop accidental inclusion in a release."""
import json
from pathlib import Path


def credential_values():
    root = Path(__file__).resolve().parents[1]
    values = []
    environment = root / ".env"
    if environment.exists():
        for line in environment.read_text().splitlines():
            if "=" not in line or line.lstrip().startswith("#"):
                continue
            key, value = line.split("=", 1)
            value = value.strip().strip("\"'")
            if any(word in key.upper() for word in ("KEY", "SECRET", "TOKEN")) and len(value) >= 12:
                values.append(value.encode())
    saved = root / ".data" / "ai-config.json"
    if saved.exists():
        value = json.loads(saved.read_text()).get("api_key", "")
        if len(value) >= 12:
            values.append(value.encode())
    return values
