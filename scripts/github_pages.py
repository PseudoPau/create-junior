"""Repository-scoped Pages setup using Git's existing credential helper.

Credentials stay in memory and are never logged or written to the project.
python scripts/github_pages.py status | enable
"""
import json
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPOSITORY = "PseudoPau/create-junior"


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "status"
    if mode not in {"status", "enable"}:
        raise SystemExit("Use status or enable")
    result = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                            text=True, capture_output=True, check=False)
    if result.returncode:
        raise SystemExit("GitHub credential helper did not provide credentials")
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    credential = fields.get("password")
    if not credential:
        raise SystemExit("GitHub credential helper did not provide a token")

    def api(path, method="GET", payload=None):
        headers = {"Authorization": "Bearer " + credential, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Junior-Pages-Release"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        request = Request("https://api.github.com/repos/" + REPOSITORY + path,
                          data=json.dumps(payload).encode() if payload is not None else None,
                          headers=headers, method=method)
        try:
            with urlopen(request, timeout=45) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            try:
                message = json.load(error).get("message", "GitHub request failed")
            except (ValueError, AttributeError):
                message = "GitHub request failed"
            return error.code, {"message": message}

    status, data = api("/pages")
    if mode == "enable":
        if status == 404:
            status, data = api("/pages", "POST", {"build_type": "workflow"})
        elif status == 200 and data.get("build_type") != "workflow":
            status, data = api("/pages", "PUT", {"build_type": "workflow"})
    print(json.dumps({"http_status": status, **{key: data[key] for key in
        ("html_url", "status", "build_type", "https_enforced", "message") if key in data}}, ensure_ascii=False))
    if status >= 400 and not (mode == "status" and status == 404):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
