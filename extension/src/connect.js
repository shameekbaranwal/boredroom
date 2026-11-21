// On boredroom itself: opening the app with the extension installed connects it to the
// account signed in there (its token, kept by the extension), and the app can see that
// the extension is in (data-boredroom-extension on <html>).
const ext = globalThis.browser ?? globalThis.chrome
const TOKEN = 'boredroom.token'
function connect() {
  let token = null
  try { token = localStorage.getItem(TOKEN) } catch (_) { /* blocked storage */ }
  document.documentElement.dataset.boredroomExtension = ext.runtime.getManifest().version
  if (token) ext.runtime.sendMessage({ kind: 'connect', server: location.origin, token })
}
connect()
window.addEventListener('storage', e => { if (e.key === TOKEN) connect() })
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') connect() })
