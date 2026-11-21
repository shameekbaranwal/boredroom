# boredroom browser extension

Files your results as you play, with no pasting. When a game's own share button copies
or shares a result, the extension sends the text to boredroom too. The game's share
still happens as usual.

It works in Chrome, Edge, Brave and other Chromium browsers, and in Firefox 128 or later
(desktop and Android).

## What it does

- **On the game sites boredroom knows** (built from the parser registry): it listens for
  the result text when a game shares or copies it. That covers `navigator.share`,
  `navigator.clipboard.write`/`writeText`, and the older `execCommand('copy')` and
  copy-event routes.
- **It asks boredroom first** (`POST /api/v1/pastes/preview`, which keeps nothing). If
  the text is a new result, it files it (`POST /api/v1/pastes`, `source: "extension"`).
  Anything else is dropped where it was heard: other copied text, a result already on
  file, or the same copy twice in ten minutes.
- **On boredroom itself**: opening the app while signed in connects the extension to that
  account. It keeps the account's token in the extension's own storage. The app can tell
  the extension is installed from `data-boredroom-extension` on `<html>`.
- **The popup** shows the account it's connected to, a pause switch, and what it filed
  lately. Each result filed also shows a notification and a ✓ on the icon.

It never reads pages beyond those game sites and boredroom, and it reads nothing on them
except the text a game shares or copies.

## Build

```sh
cd server && uv run python ../extension/build.py            # dist/chrome, dist/firefox, and a zip of each
cd server && uv run python ../extension/build.py --version 0.2.0
```

`build.py` writes the manifest's game sites from `REGISTRY`, so a new game needs only a
rebuild. Build output in `dist/` is gitignored.

## Install

**Chrome and other Chromium browsers**

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and pick `extension/dist/chrome`.
3. Open boredroom once while signed in.

**Firefox, to try it out**

1. Open `about:debugging#/runtime/this-firefox`.
2. Click **Load Temporary Add-on…** and pick `extension/dist/firefox/manifest.json`.

It's gone when Firefox restarts. To keep it, the zip has to be signed by
addons.mozilla.org. Unlisted signing is free (`web-ext sign --channel unlisted`), and the
signed .xpi then installs in Firefox on any desktop. On Android, Firefox installs only
listed add-ons, or ones from a collection.

## Test

`e2e.py` drives a real Chromium with the extension loaded, against a local dev server.
It needs a Chromium that still honours `--load-extension`; Playwright's cached build does.
It runs these checks:

- the extension connects to the account signed in on the app;
- a copied result is filed;
- the same copy twice is filed once;
- copied text that isn't a result is dropped;
- `execCommand` and copy-event copies are filed too;
- nothing is filed while paused.

```sh
cd server && uv run flask --app 'boredroom.app:create_app()' run --port 5088 &
cd server && uv run --with playwright python ../extension/e2e.py
```

The game page is a stand-in served in place of the real site, so no game is contacted.
