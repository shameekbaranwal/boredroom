import { useEffect, useState } from 'react'
import { api, type Board, type Minutes as M, type Row } from '../api'
import { dayLabel, fieldText, headline, isGrid, resetWords, shiftDay, weekLabel } from '../format'
import { go } from '../router'
import { FxQuery, Ghost, Header, Nav, Trouble, Who, Whos, sendOn, useApp, useFresh, useNow, type Token } from '../ui'

export default function Minutes({ slug, game, day }: { slug: string; game: string; day?: string }) {
  const { me, games, toast } = useApp()
  const [m, setM] = useState<M | null>(null)
  const [err, setErr] = useState('')
  const [nudge, setNudge] = useState(false)
  const now = useNow()
  const [today, setToday] = useState<string | null>(null)

  useEffect(() => {
    setM(null)
    api.minutes(slug, game, day).then(x => { setM(x); if (x.current) setToday(x.day) }).catch(e => setErr(e.message))
  }, [slug, game, day])
  useEffect(() => { if (!today) api.minutes(slug, game).then(x => setToday(x.day)).catch(() => {}) }, [slug, game, today])
  useFresh(() => { api.minutes(slug, game, day).then(x => { setM(x); setErr('') }).catch(() => {}) })
  const [lib, setLib] = useState<Board['library']>([])
  useEffect(() => { api.board(slug).then(b => setLib(b.library)).catch(() => {}) }, [slug])
  const boardName = me.boards.find(b => b.slug === slug)?.name ?? slug
  const at = (g: string, d?: string | null) => `/b/${slug}/m/${g}${d && d !== today ? `/${d}` : ''}`

  const G = games[game]
  const title = G?.name ?? game
  // =minutes(board, game, puzzle): the game is any on the board, the puzzle any of the last 30 days
  const shown = m?.day ?? day ?? today ?? ''
  const step = G?.weekly ? 7 : 1  // a weekly game's puzzles are a week apart
  const when = (d: string) => (today ? (G?.weekly ? weekLabel : dayLabel)(d, today) : d)
  const days = today ? Array.from({ length: 30 }, (_, i) => shiftDay(today, -i * step)) : []
  if (shown && !days.includes(shown)) days.push(shown)
  const tokens: Token[] = [
    { key: 'board', value: slug, options: me.boards.map(b => [b.slug, b.name]), onPick: s => go(`/b/${s}`) },
    { key: 'game', value: game, options: lib.length ? lib.map(g => [g.game, games[g.game]?.name ?? g.name]) : [[game, title]], onPick: g => go(at(g, shown), true) },
    { key: 'puzzle', value: shown, options: days.length ? days.map(d => [d, when(d)]) : [[shown, shown || '…']], onPick: d => go(at(game, d), true) },
  ]
  const head = (meta: string) => <><Header title={`${boardName}.xlsx`} meta={meta} back={`/b/${slug}`} /><FxQuery fn="minutes" tokens={tokens} /></>
  if (err) return <div className="app">{head('minutes')}<Trouble err={err} retry={() => api.minutes(slug, game, day).then(x => { setM(x); setErr('') }).catch(e => setErr(e.message))} /></div>
  if (!m) return <div className="app">{head('minutes')}<Ghost what="the minutes" /><Nav slug={slug} on={null} temp={title} /></div>

  const label = when(m.day)
  const prev = shiftDay(m.day, -step), next = shiftDay(m.day, step)
  const mine = m.rows.find(r => r.me)
  const lock = m.open ? 'you filed · details are open'
    : nudge ? `file ${title} first. no peeking.`
    : 'scores are public · details unlock when you file'

  return (
    <div className="app">
      {head('minutes')}
      <div className="bd">
        <div className="seg">
          <button onClick={() => go(at(game, prev), true)}>‹ {when(prev)}</button>
          <button className="on">{label}</button>
          <button disabled={m.current} onClick={() => go(at(game, next), true)}>{m.current ? '·' : `${when(next)} ›`}</button>
        </div>
        <div className="sub wrap">
          {m.rows.length} of {m.rows.length + m.not_in.length} present
          {m.resets_at && <> · {resetWords(m.resets_at, now, me).resets}</>}
        </div>
        <div className={`lock${nudge ? ' err' : ''}`}>{lock}</div>
        {m.rows.map((r, i) => <MinuteRow key={i} r={r} open={m.open} onNudge={() => setNudge(true)} />)}
        {m.rows.length === 0 && <div className="sub wrap">no one has filed this puzzle.</div>}
        {m.partway && m.partway.length > 0 && <div className="absent">part-way, not ranked: {m.partway.map((w, k) => (
          <span key={w.nickname}>{k ? ', ' : ''}<Who slug={slug} name={w.nickname} /> {w.parts.length} of {m.parts?.length ?? 4} ({w.score.toLocaleString()})</span>))}</div>}
        {m.not_in.length > 0 && <div className="absent">not in yet: <Whos slug={slug} names={m.not_in} /></div>}
        {m.parts && <div className="hparts">{m.parts.map(p => (
          <button key={p.game} className="hpart lnk" onClick={() => go(at(p.game, m.day))}>{p.name.replace(`${title} `, '')} · {p.present} in{p.leader ? ` · #1 ${p.leader}` : ''} →</button>))}</div>}
        {m.parts && <div className="sub wrap">only full days rank here: all {m.parts.length} parts filed. each part has its own board.</div>}
        {mine && (
          <div className="row-a">
            {mine.forward && <button className="btn" onClick={() => sendOn(mine.forward!, toast)}>send on</button>}
            {!m.parts && <button className="lnk" onClick={async () => {
              if (!mine.id) return
              await api.withdraw(mine.id); toast(`withdrew your ${title}`); setM(null)
              api.minutes(slug, game, day).then(setM)
            }}>withdraw yours</button>}
          </div>
        )}
        {G?.ranked && <button className="more" onClick={() => go(`/b/${slug}/review?period=all&game=${game}`)}>{title}'s review: averages, records, tenure, head-to-heads →</button>}
      </div>
      <Nav slug={slug} on={null} temp={`${title} · ${label}`} />
    </div>
  )

  function MinuteRow({ r, open, onNudge }: { r: Row; open: boolean; onNudge: () => void }) {
    const details = r.fields.filter(f => f.name !== 'mode')
    return (
      <div className="mr">
        <div className="mrow">
          <span className={`who${r.me ? ' me' : ''}`}>
            <span className="rn">{r.place || '·'}</span><Who slug={slug} name={r.nickname} av />
            {r.highlights.map(h => <span key={h} className="chip badge">{h}</span>)}
            {(r.tenure ?? 0) >= 3 && <span className="chip ten" title={`${r.tenure} ${G?.weekly ? 'weeks' : 'days'} in a row`}>{r.tenure}{G?.weekly ? 'w' : 'd'}</span>}
            {r.late && <span className="stamp">late</span>}
            {r.amended && <span className="stamp">amended</span>}
          </span>
          <span className="mv">{headline(G, r.metrics, r.outcome)}</span>
        </div>
        {details.map(f => isGrid(f)
          ? <div key={f.name} className="grid keep">{fieldText(f)}</div>
          : <div key={f.name} className="det"><span className="keep">{f.name}: {fieldText(f)}</span></div>)}
        {!open && r.hidden > 0 && <button className="lnk det" style={{ textAlign: 'left' }} onClick={onNudge}>{r.hidden} detail{r.hidden > 1 ? 's' : ''} hidden</button>}
        {r.comment && <div className="det keep">“{r.comment}”</div>}
      </div>
    )
  }
}
