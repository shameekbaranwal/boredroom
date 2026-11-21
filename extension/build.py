"""Builds the browser extension into extension/dist/{chrome,firefox} (and a .zip of each).

    cd server && uv run python ../extension/build.py [--version 0.1.0]

The game pages it listens on come from the parser registry: every game's links, by
domain, so a new game is covered by rebuilding. Chrome loads dist/chrome unpacked
(chrome://extensions, developer mode); Firefox takes dist/firefox.zip (about:debugging,
or a signed .xpi). See extension/README.md."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "server"))
from boredroom.parser import REGISTRY  # noqa: E402

APPS = ["https://boredroom.shmk.dev/*", "https://stage-boredroom.shmk.dev/*", "http://localhost/*"]
ICON = HERE.parent / "web/public/icons/icon-192.png"


def game_matches() -> list[str]:
    hosts = set()
    for game in REGISTRY.values():
        for link in game.links:
            host = link.split("/")[0].lower()
            if host.count(".") > 1 and host.startswith("www."):
                host = host[4:]
            hosts.add(host)
    return sorted(m for h in hosts for m in (f"https://{h}/*", f"https://*.{h}/*"))


def manifest(browser: str, version: str) -> dict:
    games = game_matches()
    m = {
        "manifest_version": 3,
        "name": "boredroom",
        "version": version,
        "description": "Files your daily puzzle results on boredroom when the game shares or copies them.",
        "icons": {"128": "icon.png"},
        "action": {"default_popup": "popup.html", "default_icon": {"128": "icon.png"}},
        "permissions": ["storage", "notifications"],
        "host_permissions": games + APPS,
        "content_scripts": [
            {"matches": games, "js": ["hook.js"], "run_at": "document_start", "world": "MAIN", "all_frames": True},
            {"matches": games, "js": ["relay.js"], "run_at": "document_start", "all_frames": True},
            {"matches": APPS, "js": ["connect.js"], "run_at": "document_idle"},
        ],
    }
    if browser == "chrome":
        m["background"] = {"service_worker": "background.js"}
    else:
        m["background"] = {"scripts": ["background.js"]}
        m["browser_specific_settings"] = {"gecko": {"id": "extension@boredroom.shmk.dev", "strict_min_version": "128.0"},
                                          "gecko_android": {"strict_min_version": "128.0"}}
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="0.1.0")
    a = ap.parse_args()
    for browser in ("chrome", "firefox"):
        out = HERE / "dist" / browser
        shutil.rmtree(out, ignore_errors=True)
        shutil.copytree(HERE / "src", out)
        shutil.copy(ICON, out / "icon.png")
        (out / "manifest.json").write_text(json.dumps(manifest(browser, a.version), indent=2) + "\n")
        shutil.make_archive(str(HERE / "dist" / f"boredroom-{browser}-{a.version}"), "zip", out)
        print(f"{browser}: {out.relative_to(HERE.parent)} ({len(game_matches()) // 2} game sites)")


if __name__ == "__main__":
    main()
