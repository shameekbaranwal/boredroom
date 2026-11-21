const ext = globalThis.browser ?? globalThis.chrome
const $ = id => document.getElementById(id)
const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago` }

async function draw() {
  const { conn, paused, log = [] } = await ext.storage.local.get(['conn', 'paused', 'log'])
  const c = $('conn')
  c.textContent = ''
  if (conn) {
    c.append(`connected as `, Object.assign(document.createElement('b'), { textContent: conn.username }), ` on `)
    c.append(Object.assign(document.createElement('a'), { href: conn.server, target: '_blank', textContent: new URL(conn.server).host }))
  } else {
    c.append('not connected. open ')
    c.append(Object.assign(document.createElement('a'), { href: 'https://boredroom.shmk.dev', target: '_blank', textContent: 'boredroom' }))
    c.append(' once, signed in, and this connects to that account.')
  }
  $('state').textContent = paused ? 'paused: nothing is filed' : 'on: results file as you share or copy them'
  $('pause').textContent = paused ? 'resume' : 'pause'
  const ul = $('log')
  ul.textContent = ''
  if (!log.length) ul.append(Object.assign(document.createElement('li'), { className: 'muted', textContent: 'nothing yet. play a game and hit its share button.' }))
  for (const e of log.slice(0, 8)) {
    const li = document.createElement('li')
    li.append(e.what, Object.assign(document.createElement('small'), { textContent: `${ago(e.at)}${e.page ? ' · ' + new URL(e.page).host : ''}` }))
    ul.append(li)
  }
}

$('pause').onclick = async () => { const { paused } = await ext.storage.local.get('paused'); await ext.storage.local.set({ paused: !paused }); draw() }
draw()
