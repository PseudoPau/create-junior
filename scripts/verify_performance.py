"""Measure viewport idle work and repeated loads on an isolated local service.

CREATE_JUNIOR_VERIFY_BASE=http://127.0.0.1:8031 .venv/bin/python scripts/verify_performance.py
Pass --baseline to record the old behavior without enforcing the idle budget.
"""
from __future__ import annotations

import json
import os
import sys
from time import perf_counter

import httpx
from playwright.sync_api import sync_playwright


def main():
    base = os.getenv("CREATE_JUNIOR_VERIFY_BASE", "http://127.0.0.1:8031")
    with httpx.Client(base_url=base, timeout=60) as api:
        result = api.post("/api/workbench/demos/cafe-chair").json()
        project = result["project"]
        response = api.post(f"/api/workbench/projects/{project['id']}/proposal/accept", json={
            "expected_revision": project["revision"], "proposal_id": result["proposal"]["id"],
            "accept_connections": False,
        })
        response.raise_for_status()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("CREATE_JUNIOR_BROWSER_CHANNEL") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        started = perf_counter()
        page.goto(f"{base}/editor?project={project['id']}")
        page.wait_for_function("!!window.__editorViewport?.meshes.length")
        load_ms = round((perf_counter() - started) * 1000)
        page.wait_for_timeout(1500)
        before = page.evaluate("window.__editorViewport.renderer.info.render.frame")
        page.wait_for_timeout(1200)
        idle_frames = page.evaluate("window.__editorViewport.renderer.info.render.frame") - before
        reload = page.evaluate("""() => {
            const v=window.__editorViewport, first=v.meshes[0], before=performance.now();
            for(let i=0;i<8;i++)v.load(v.parts,{hardware:v.hardwareData,joints:v.joints,materials:v.materials});
            return {ms:Math.round((performance.now()-before)*10)/10,reused:first===v.meshes[0]};
        }""")
        frame = page.evaluate("window.__editorViewport.renderer.info.render.frame")
        page.evaluate("window.__editorViewport.setSelection(window.__editorViewport.parts[0].id)")
        page.wait_for_timeout(150)
        selection_rendered = page.evaluate("window.__editorViewport.renderer.info.render.frame") > frame
        result = {"editor_load_ms": load_ms, "idle_frames_in_1200ms": idle_frames,
                  "eight_identical_loads": reload, "selection_rendered": selection_rendered,
                  "page_errors": errors}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        assert not errors, errors
        assert selection_rendered
        if "--baseline" not in sys.argv:
            assert idle_frames <= 2, "The stationary viewport is still continuously rendering"
            assert reload["reused"], "Identical model loads should reuse existing meshes"
        browser.close()


if __name__ == "__main__":
    main()
