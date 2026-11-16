import { useState } from 'react'
import { api, type DayOffKind, type Today, type TimeOffOffer } from './api'
import { useApp } from './ui'

// Time off: HR's card on the agenda when a tenure lapsed yesterday (paid time off), or on a
// day the office was closed (a comp off). Taking the day keeps every tenure it would have
// ended; the day itself doesn't count. See server/boredroom/timeoff.py.

const NOTED = 'boredroom.timeoff.noted'  // offers waved off on this device, by day
const readNoted = (): string[] => { try { return JSON.parse(localStorage.getItem(NOTED) ?? '[]') } catch { return [] } }
const writeNoted = (xs: string[]) => { try { localStorage.setItem(NOTED, JSON.stringify(xs.slice(-10))) } catch { /* private window */ } }

/** "sun 15 nov" */
export const offDay = (iso: string) => {
  const d = new Date(iso + 'T00:00:00')
  return `${d.toLocaleDateString('en-GB', { weekday: 'short' })} ${d.getDate()} ${d.toLocaleDateString('en-GB', { month: 'short' })}`.toLowerCase()
}
export const offWord = (k: DayOffKind) => (k === 'pto' ? 'paid time off' : 'comp off')
const when = (iso: string, now: string) => {
  const y = new Date(now); y.setDate(y.getDate() - 1)
  const local = `${y.getFullYear()}-${String(y.getMonth() + 1).padStart(2, '0')}-${String(y.getDate()).padStart(2, '0')}`
  return iso === local ? 'yesterday' : offDay(iso)
}

/** The bank: three slots, the filled ones the days you have. */
export function Bank({ n, of }: { n: number; of: number }) {
  return (
    <span className="bank" aria-label={`${n} of ${of} days banked`}>
      {Array.from({ length: of }, (_, i) => <i key={i} className={i < n ? 'on' : ''} />)}
    </span>
  )
}

export function TimeOffMemo({ slug, today, onTaken }: { slug: string; today: Today; onTaken: (t: Today) => void }) {
  const { toast, refreshMe } = useApp()
  const [noted, setNoted] = useState(readNoted)
  const [busy, setBusy] = useState(false)
  const t = today.time_off
  if (!t) return null
  const o: TimeOffOffer | undefined = t.offers.find(x => !noted.includes(x.day))
  if (!o) return null
  const comp = o.kind === 'comp_off'
  const can = comp || t.banked > 0
  const one = o.saves.length === 1
  const day = when(o.day, today.now)
  const note = () => { const xs = [...noted, o.day]; writeNoted(xs); setNoted(xs) }
  const take = async () => {
    setBusy(true)
    try {
      onTaken(await api.takeTimeOff(slug, o.day))
      refreshMe()
      toast(`${day === 'yesterday' ? 'yesterday' : offDay(o.day)} is on file as ${offWord(o.kind)}. ${one ? 'tenure' : 'tenures'} kept.`)
    } catch (e) { toast((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="memo timeoff">
      <div className="memo-h"><span>memo</span><span>from: hr</span><span>re: {offWord(o.kind)}</span></div>
      <b>{comp ? `the office was closed ${day}.` : one ? `your ${o.saves[0].name.toLowerCase()} tenure lapsed ${day}.` : `${o.saves.length} tenures lapsed ${day}.`}</b>
      <ul className="to-saves">
        {o.saves.map(s => (
          <li key={s.game}><span className="to-g">{s.name.toLowerCase()}</span><span className="to-n"><b>{s.tenure}</b> {s.tenure === 1 ? 'day' : 'days'}</span></li>
        ))}
      </ul>
      <small className="wrap">
        {comp
          ? <>{o.note}, so the day is on the house: take it as a comp off and {one ? 'it carries' : 'they carry'} on. it doesn't touch your paid time off.</>
          : can
            ? <>take {day} as paid time off and {one ? 'it carries' : 'they carry'} on. the day won't count, but nothing ends.</>
            : <>no paid time off in the bank: a day comes on the 1st. {one ? 'this one ends' : 'these end'} here.</>}
      </small>
      <div className="row-a">
        {can && <button className="btn" disabled={busy} onClick={take}>{comp ? 'take the comp off' : 'use a day'}</button>}
        <button className="lnk" onClick={note}>{can ? 'let it lapse' : 'noted'}</button>
        {!comp && <span className="to-bank"><Bank n={t.banked} of={t.bank} /><small>{t.banked} of {t.bank} banked</small></span>}
      </div>
    </div>
  )
}
