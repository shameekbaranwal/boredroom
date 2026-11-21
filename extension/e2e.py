"""End-to-end check of the boredroom extension in real Chromium, against a local server.
Needs a dev server (SERVER, default localhost:5088) and a built extension; from server/:
    uv run --with playwright python ../extension/e2e.py
CHROME points at a Chromium that still loads unpacked extensions (Google Chrome ignores --load-extension)."""
import json, os, random, sys, tempfile, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from boredroom.parser import REGISTRY

SERVER = os.environ.get("SERVER", "http://localhost:5088")
EXT = Path(__file__).resolve().parent / "dist/chrome"
CHROME = Path(os.environ.get("CHROME") or next((Path.home() / ".cache/ms-playwright").glob("chromium-*/chrome-linux64/chrome"), "chrome"))
OUT = Path(tempfile.mkdtemp(prefix="boredroom-extension-"))
KRILLION = "Krillion #{n} 🦐\n{score}\n\n🐟🐟🏮🦑🐟🦑🫧"
GAME_PAGE = """<!doctype html><title>krillion</title><textarea id=t></textarea>
<button id=b>share</button><p id=out>game page</p>"""


def api(method, path, body=None, token=None):
    req = urllib.request.Request(SERVER + "/api/v1" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


name = "trent" + "".join(random.choice("abcdefgh") for _ in range(4))
token = api("POST", "/guests", {"username": name, "tz": "Asia/Kolkata"})["token"]
n = REGISTRY["krillion"].current(datetime.now(timezone.utc), "Asia/Kolkata")
ok = True


def check(label, cond):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + label)


with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(OUT / "profile"), executable_path=str(CHROME), headless=True,
                                               args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
    store = lambda: sw.evaluate("chrome.storage.local.get(null)")

    page = ctx.new_page()
    page.goto(SERVER + "/health")
    page.evaluate("t => localStorage.setItem('boredroom.token', t)", token)
    page.reload()
    for _ in range(50):
        if store().get("conn"):
            break
        time.sleep(0.1)
    conn = store().get("conn") or {}
    check(f"connects to the signed-in account ({conn.get('username')})", conn.get("username") == name)
    check("the app can see the extension", page.evaluate("document.documentElement.dataset.boredroomExtension") is not None)

    ctx.route("https://krillion.io/**", lambda r: r.fulfill(status=200, content_type="text/html", body=GAME_PAGE))
    game = ctx.new_page()
    game.goto("https://krillion.io/")

    def wait_log(k, secs=8):
        for _ in range(secs * 10):
            log = store().get("log") or []
            if len(log) >= k:
                return log
            time.sleep(0.1)
        return store().get("log") or []

    # 1. clipboard.writeText, the usual share button on desktop
    game.evaluate("t => navigator.clipboard.writeText(t).catch(() => {})", KRILLION.format(n=n, score=300))
    log = wait_log(1)
    check(f"clipboard copy files the result: {log[0]['what'] if log else None}", log and log[0]["what"].startswith("filed"))

    # 2. the same text again: ignored (within ten minutes)
    game.evaluate("t => navigator.clipboard.writeText(t).catch(() => {})", KRILLION.format(n=n, score=300))
    time.sleep(1.5)
    check("the same copy twice is filed once", len(store().get("log") or []) == 1)

    # 3. text that isn't a result: nothing filed, nothing logged
    game.evaluate("navigator.clipboard.writeText('just some words').catch(() => {})")
    time.sleep(1.5)
    check("a copy that isn't a result is dropped", len(store().get("log") or []) == 1)

    # 4. an old-style copy: select a textarea, execCommand('copy')
    game.evaluate("""t => { const a = document.getElementById('t'); a.value = t; a.focus(); a.select(); document.execCommand('copy') }""",
                  KRILLION.format(n=n - 1, score=250))
    log = wait_log(2)
    check(f"execCommand copy files yesterday's: {log[0]['what'] if len(log) > 1 else None}", len(log) > 1 and log[0]["what"].startswith("filed"))

    # 5. a copy handler that sets the text on the event
    game.evaluate("""t => { document.addEventListener('copy', e => { e.clipboardData.setData('text/plain', t); e.preventDefault() }, {once: true});
                          document.getElementById('t').select(); document.execCommand('copy') }""", KRILLION.format(n=n - 2, score=200))
    log = wait_log(3)
    check(f"setData copy files the day before: {log[0]['what'] if len(log) > 2 else None}", len(log) > 2 and log[0]["what"].startswith("filed"))

    # 6. pause: nothing filed
    sw.evaluate("chrome.storage.local.set({paused: true})")
    game.evaluate("t => navigator.clipboard.writeText(t).catch(() => {})", KRILLION.format(n=n - 3, score=150))
    time.sleep(1.5)
    check("paused files nothing", len(store().get("log") or []) == 3)
    sw.evaluate("chrome.storage.local.set({paused: false})")

    # the server's side: three results, each from a paste marked "extension"
    mine = api("GET", "/me", token=token)
    check(f"server has the seat ({mine['username']})", mine["username"] == name)

    popup = ctx.new_page()
    popup.set_viewport_size({"width": 300, "height": 380})
    popup.goto(f"chrome-extension://{sw.url.split('/')[2]}/popup.html")
    popup.wait_for_timeout(300)
    popup.screenshot(path=str(OUT / "popup.png"))
    ctx.close()

print(json.dumps({"user": name, "ok": ok}))
sys.exit(0 if ok else 1)
