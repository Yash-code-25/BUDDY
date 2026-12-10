import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage } from '../api'
import { getFilterOptions } from './api'
import type { BuddyDetail, FilterOptions, InductionJoiner } from './api'

export const optionList = (values: string[]) => values.map((v) => ({ value: v, label: v }))

export const STATUS_TONE: Record<string, 'slate' | 'green' | 'blue' | 'amber' | 'red'> = {
  AWAITING_ASSESSMENT: 'slate',
  AWAITING_PAIRING: 'amber',
  PAIRED: 'green',
  MANUAL: 'red',
  ON_HOLD: 'slate',
  CLOSED: 'slate',
  DELETED: 'red',
}

export const POOL_TONE: Record<string, 'green' | 'amber' | 'red'> = {
  ACTIVE: 'green',
  PAUSED: 'amber',
  ON_LEAVE: 'amber',
  REMOVED: 'red',
}

export const BAND_TONE: Record<string, 'green' | 'blue' | 'amber' | 'slate'> = {
  Strong: 'green',
  Good: 'blue',
  Weaker: 'amber',
  'Not suggested': 'slate',
}

type Pairing = BuddyDetail['history'][number]

export const PAIRING_OUTCOME: Record<Pairing['status'], string> = {
  ACTIVE: 'In induction',
  CLOSED: 'Finished',
  CANCELLED: 'Changed to another buddy',
}

/** "30 Nov 2026" from "2026-11-30" (or a full timestamp). */
export const formatDate = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

export const pairingDates = (p: Pairing) => `${formatDate(p.start_date)} to ${formatDate(p.end_date)}`

export function daysLabel(days: number) {
  if (days === 0) return 'today'
  if (days === 1) return 'tomorrow'
  if (days > 0) return `in ${days} days`
  return `${-days} days ago`
}

export function useFilterOptions() {
  const [options, setOptions] = useState<FilterOptions>({ department: [], location: [], brand: [] })
  useEffect(() => {
    getFilterOptions().then(setOptions).catch(() => undefined)
  }, [])
  return options
}

/** Runs an action on a page and says how it went: `message` once it worked, `error` if not. */
export function useActions() {
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const act = useCallback(async (work: () => Promise<unknown>, done: string) => {
    setError(null)
    setMessage(null)
    try {
      await work()
      setMessage(done)
    } catch (e) {
      setError(errorMessage(e))
    }
  }, [])
  return { error, setError, message, act }
}

/** Loads a page's data and reloads it whenever `fetch` changes (wrap it in useCallback). A failed load
 * keeps what was shown before and says why; a slow, older reply never overwrites a newer one. */
export function useLoad<T>(fetch: () => Promise<T>, failText: string) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const latest = useLatest()
  const reload = useCallback(() => {
    const current = latest()
    fetch()
      .then((value) => {
        if (current()) {
          setData(value)
          setError(null)
        }
      })
      .catch((e) => current() && setError(errorMessage(e, failText)))
  }, [fetch, failText, latest])
  useEffect(reload, [reload])
  return { data, error, setError, reload }
}

/** Call at the start of each load; the returned check is false once a newer load has started,
 * so a slow, older reply cannot overwrite a newer one. */
export function useLatest() {
  const seq = useRef(0)
  return useCallback(() => {
    const n = ++seq.current
    return () => n === seq.current
  }, [])
}

let openLayers = 0 // dialogs and panels open now; they can overlap while one replaces another

/** While a dialog or side panel is open, the page behind it stays still: on a phone it would
 *  otherwise scroll or shift under your finger. It is freed when the last one closes. */
export function useLockPageScroll() {
  useEffect(() => {
    openLayers += 1
    document.body.style.overflow = 'hidden'
    return () => {
      openLayers -= 1
      if (openLayers === 0) document.body.style.overflow = ''
    }
  }, [])
}

/** "Nov 2026" for a joining date: the Joining month filter. */
export const joiningMonth = (iso: string) =>
  new Date(`${iso.slice(0, 7)}-01T00:00`).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })

/** The filters shared by the Induction page and the Induction progress report, read from the address. */
export function filterInductionJoiners(rows: InductionJoiner[], params: URLSearchParams) {
  const q = (params.get('q') ?? '').trim().toLowerCase()
  const department = params.get('department')
  const location = params.get('location')
  const month = params.get('month')
  const buddy = params.get('buddy')
  return rows.filter((r) =>
    (!q || r.name.toLowerCase().includes(q) || r.candidate_id.toLowerCase().includes(q)) &&
    (!department || r.department === department) &&
    (!location || r.location === location) &&
    (!month || joiningMonth(r.date_of_joining) === month) &&
    (!buddy || (buddy === 'yes') === !!r.buddy))
}

// ---------- induction row times ----------

/** A row's time as the form holds it: the hour box, the minutes box and AM or PM. */
export type TimeParts = { hour: string; minute: string; half: 'AM' | 'PM' }
export const noTime: TimeParts = { hour: '', minute: '', half: 'AM' }

/** "09:30" or "17:05" (24-hour, as the server keeps it) into the form's boxes: 09 : 30 AM, 05 : 05 PM. */
export function timeParts(time: string): TimeParts {
  const match = /^(\d{2}):(\d{2})$/.exec(time)
  if (!match) return noTime
  const h = Number(match[1])
  return { hour: String(h % 12 || 12).padStart(2, '0'), minute: match[2], half: h < 12 ? 'AM' : 'PM' }
}

/** A row's From and To as the screens show them: "09:30 AM – 01:30 PM", "09:30 AM", or "" for none. */
export function formatTimeRange(start: string, end?: string) {
  const from = formatTime(start)
  return from && end ? `${from} – ${formatTime(end)}` : from
}

/** "17:05" as the screens show it: "05:05 PM". Blank stays blank. */
export function formatTime(time: string) {
  const { hour, minute, half } = timeParts(time)
  return hour ? `${hour}:${minute} ${half}` : ''
}

// The columns of the induction tables and of their add and edit rows, so every box sits under its header.
// The common Day 1: Day, Activity, With, Time, then the ⋯ menu (Edit, Remove).
export const COMMON_COLS = 'sm:grid-cols-[7rem_minmax(0,1fr)_7.5rem_9.75rem_2.5rem]'
// A joiner's plan: the same with Ticked (or, while editing, the Week) before Time.
export const PLAN_COLS = 'sm:grid-cols-[7rem_minmax(0,1fr)_7.5rem_5rem_9.75rem_2.5rem]'
