// Runs in the game page's own world, before the game's scripts: when the game shares or
// copies its result, the text goes to boredroom too. The game's own share still happens,
// so nothing changes for the player. Text only leaves this page through relay.js.
(() => {
  if (window.__boredroomHooked) return
  window.__boredroomHooked = true
  const tell = (text, how) => {
    if (typeof text === 'string' && text.trim()) window.postMessage({ __boredroom: 'result', text, how }, location.origin)
  }

  const share = navigator.share && navigator.share.bind(navigator)
  if (share) {
    navigator.share = function (data) {
      try { tell([data && data.text, data && data.url].filter(Boolean).join('\n'), 'share') } catch (_) { /* never break the game */ }
      return share(data)
    }
  }

  const clip = navigator.clipboard
  if (clip && clip.writeText) {
    const writeText = clip.writeText.bind(clip)
    clip.writeText = function (text) {
      try { tell(text, 'copy') } catch (_) { /* never break the game */ }
      return writeText(text)
    }
  }
  if (clip && clip.write) {
    const write = clip.write.bind(clip)
    clip.write = function (items) {
      try {
        for (const item of items || []) {
          if (item.types && item.types.includes('text/plain')) item.getType('text/plain').then(b => b.text()).then(t => tell(t, 'copy')).catch(() => {})
        }
      } catch (_) { /* never break the game */ }
      return write(items)
    }
  }

  // a game's own copy handler, setting the text on the event
  const setData = DataTransfer.prototype.setData
  let viaSetData = false
  DataTransfer.prototype.setData = function (type, data) {
    try { if (/^text(\/plain)?$/i.test(type)) { viaSetData = true; tell(data, 'copy') } } catch (_) { /* never break the game */ }
    return setData.call(this, type, data)
  }

  // older games copy through a hidden textarea and execCommand('copy'): what's selected
  document.addEventListener('copy', () => {
    try {
      viaSetData = false
      const el = document.activeElement
      const picked = el && (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') ? el.value.slice(el.selectionStart, el.selectionEnd) : String(window.getSelection() || '')
      setTimeout(() => { if (!viaSetData) tell(picked, 'copy') }, 0)
    } catch (_) { /* never break the game */ }
  }, true)
})()
