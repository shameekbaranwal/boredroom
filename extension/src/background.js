// The extension's background: keeps the connection (which boredroom, whose token), and
// for each text a game shared or copied, asks boredroom whether it's a result (a preview
// keeps nothing). Only a result is filed; anything else is dropped where it was heard.
const ext = globalThis.browser ?? globalThis.chrome
const RECENT = 10 * 60 * 1000  // the same text twice in ten minutes is one result
const seen = new Map()

const get = async k => (await ext.storage.local.get(k))[k]
const set = (k, v) => ext.storage.local.set({ [k]: v })

async function call(conn, method, path, body) {
  const r = await fetch(`${conn.server}/api/v1${path}`, {
    method, headers: { Authorization: `Bearer ${conn.token}`, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw Object.assign(new Error(data.error || `boredroom said ${r.status}`), { status: r.status })
  return data
}

async function connect({ server, token }) {
  const old = await get('conn')
  if (old && old.server === server && old.token === token) return
  const me = await call({ server, token }, 'GET', '/me').catch(() => null)
  if (!me) return
  await set('conn', { server, token, username: me.username, at: Date.now() })
}

function say(title, message) {
  try { ext.notifications.create({ type: 'basic', iconUrl: 'icon.png', title, message }) } catch (_) { /* no notifications here */ }
}

async function remember(entry) {
  const log = (await get('log')) || []
  log.unshift(entry)
  await set('log', log.slice(0, 20))
}

const words = ev => ev.puzzle ? `${ev.game} ${ev.puzzle}` : ev.game

async function heard({ text, how, page }) {
  if ((await get('paused')) === true) return
  const conn = await get('conn')
  if (!conn) return
  const key = text.trim()
  const now = Date.now()
  for (const [k, t] of seen) if (now - t > RECENT) seen.delete(k)
  if (seen.has(key)) return
  seen.set(key, now)
  try {
    const p = await call(conn, 'POST', '/pastes/preview', { text })
    const news = (p.events || []).filter(e => e.kind === 'filed' || e.kind === 'merged')
    if (!news.length) {
      const dup = (p.events || []).filter(e => e.kind === 'duplicate')
      if (dup.length) await remember({ at: now, what: `already on file: ${dup.map(words).join(', ')}`, page })
      return  // not a result, or already in: nothing is filed
    }
    const f = await call(conn, 'POST', '/pastes', { text, source: 'extension' })
    const filed = (f.events || []).filter(e => e.kind === 'filed' || e.kind === 'merged')
    const what = filed.map(words).join(', ')
    await remember({ at: now, what: `filed ${what}`, page, how })
    say('filed on boredroom', `${what}, from your ${how === 'share' ? 'share' : 'copy'}.`)
    ext.action.setBadgeText({ text: '✓' }); setTimeout(() => ext.action.setBadgeText({ text: '' }), 8000)
  } catch (e) {
    seen.delete(key)  // try again next time it's shared
    if (e.status === 401) { await ext.storage.local.remove('conn'); say('boredroom', 'signed out: open boredroom once to connect again.') }
    await remember({ at: now, what: `couldn't file: ${e.message}`, page })
  }
}

ext.runtime.onMessage.addListener(msg => {
  if (msg && msg.kind === 'connect') connect(msg)
  if (msg && msg.kind === 'result') heard(msg)
})
