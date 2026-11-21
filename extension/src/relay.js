// The extension's side of a game page: takes what hook.js heard and hands it to the
// background, which asks boredroom whether it's a result before filing anything.
const ext = globalThis.browser ?? globalThis.chrome
window.addEventListener('message', e => {
  if (e.source !== window || !e.data || e.data.__boredroom !== 'result') return
  ext.runtime.sendMessage({ kind: 'result', text: String(e.data.text).slice(0, 4000), how: e.data.how, page: location.href })
})
