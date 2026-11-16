import { useState } from 'react'
import { api, type Today, type TimeOffOffer } from './api'
import { useApp } from './ui'

// Time off: the agenda's card from HR when a tenure lapsed yesterday (or on a day boredroom
// was down). Taking the day off keeps every tenure it would have ended; the day itself
// doesn't count. See server/boredroom/timeoff.py.

const NOTED = 'boredroom.timeoff.noted'  // offers waved off on this device, by day
const readNoted = (): string[] => { try { return JSON.parse(localStorage.getItem(NOTED) ?? '[]') } catch { return [] } }
const writeNoted = (xs: string[]) => { try { localStorage.setItem(NOTED, JSON.stringify(xs.slice(-10))) } catch { /* private window */ } }

export const offDay = (iso: string) =>
  new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }).toLowerCase().replace(',', '')
const month = (iso: string) => new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { month: 'long' }).toLowerCase()
const and = (xs: string[]) => xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`

export function TimeOffMemo({ slug, today, onTaken }: { slug: string; today: Today; onTaken: (t: Today) => void }) {
  const { toast } = useApp()
  const [noted, setNoted] = useState(readNoted)
  const [busy, setBusy] = useState(false)
  const t = today.time_off
  if (!t) return null
  const offers = t.offers.filter(o => !noted.includes(o.day))
  if (!offers.length) return null
  const o: TimeOffOffer = offers[0]
  const comp = o.kind === 'comp_off'
  const can = comp || o.left > 0
  const games = o.saves.map(s => s.name.toLowerCase())
  const kept = o.saves.map(s => `${s.name.toLowerCase()} ${s.tenure}`)
  const note = () => { const xs = [...noted, o.day]; writeNoted(xs); setNoted(xs) }
  const take = async () => {
    setBusy(true)
    try {
      onTaken(await api.takeTimeOff(slug, o.day))
      toast(comp ? `${offDay(o.day)} is a comp off. ${o.saves.length === 1 ? 'tenure' : 'tenures'} kept.`
        : `you were on leave ${offDay(o.day)}. ${o.saves.length === 1 ? 'tenure' : 'tenures'} kept.`)
    } catch (e) { toast((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="memo timeoff">
      <div className="memo-h"><span>memo</span><span>from: hr</span><span>re: {comp ? 'comp off' : 'your leave'}</span></div>
      <b>{comp ? `the office was closed ${offDay(o.day)}.` : `you missed ${and(games)} ${offDay(o.day)}.`}</b>
      <small className="wrap">
        {comp
          ? <>{o.note || 'boredroom was down'}, so that day's on us. take it as a comp off and your {o.saves.length === 1 ? 'tenure carries' : 'tenures carry'} on: {and(kept)}. it doesn't touch your leave.</>
          : can
            ? <>take the day as leave and your {o.saves.length === 1 ? 'tenure carries' : 'tenures carry'} on: {and(kept)}. the day itself won't count. {o.left === 1 ? `your last day's leave for ${month(o.day)}.` : `${o.left} days' leave left for ${month(o.day)}.`}</>
            : <>you've taken both days' leave for {month(o.day)}, so {o.saves.length === 1 ? 'that tenure ends' : 'those tenures end'} here: {and(kept)}.</>}
      </small>
      <div className="row-a">
        {can && <button className="btn" disabled={busy} onClick={take}>{comp ? 'take the comp off' : 'take the day off'}</button>}
        <button className="lnk" onClick={note}>{can ? 'let it lapse' : 'noted'}</button>
      </div>
    </div>
  )
}
