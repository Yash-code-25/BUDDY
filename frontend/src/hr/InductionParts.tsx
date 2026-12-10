import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowDown, ArrowUp, Check, CheckCircle2, Circle, MoreHorizontal, Pencil, Trash2 } from 'lucide-react'
import { errorMessage } from '../api'
import { saveInductionItem } from './api'
import type { InductionDraft, InductionItem, InductionJoiner, InductionProgress } from './api'
import { COMMON_COLS, PLAN_COLS, formatTimeRange, joiningMonth, noTime, optionList, timeParts, useFilterOptions } from './helpers'
import type { TimeParts } from './helpers'
import { FilterBar } from './ui'
import { inputCls, primary, secondary } from '../styles'

const WEEKS = [1, 2, 3, 4]
const blankRow = (week: number): InductionDraft => ({ week, day: '', activity: '', owner: '', time: '', end_time: '' })

/** The form's boxes into "09:30" or "17:05": "" when both boxes are empty, null when they do not make a time. */
function timeValue({ hour, minute, half }: TimeParts): string | null {
  if (!hour.trim() && !minute.trim()) return ''
  const h = Number(hour)
  const m = Number(minute)
  if (!/^\d{1,2}$/.test(hour.trim()) || !/^\d{1,2}$/.test(minute.trim()) || h < 1 || h > 12 || m > 59) return null
  const h24 = (h % 12) + (half === 'PM' ? 12 : 0)
  return `${String(h24).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

const timeError = (which: string) =>
  `Enter the ${which} time as hh : mm, e.g. 09 : 30 AM (hours 1 to 12, minutes 0 to 59), or leave both its boxes empty.`

/** The From and To boxes as the server takes them, or the reason they cannot be saved. */
function readTimes(from: TimeParts, to: TimeParts): { time: string; end_time: string } | string {
  const time = timeValue(from)
  const end = timeValue(to)
  if (time === null) return timeError('From')
  if (end === null) return timeError('To')
  if (end && !time) return 'Add the From time too, or leave both times empty.'
  if (end && end <= time) return 'The To time must be after the From time.'
  return { time, end_time: end }
}
const compact = `${inputCls} px-1! text-center`

/** Two boxes for the hour and the minutes, then AM or PM (09 : 30 AM), small enough for the Time column. */
function TimeInput({ label, value, onChange }: { label: string; value: TimeParts; onChange: (t: TimeParts) => void }) {
  const digits = (s: string) => s.replace(/\D/g, '').slice(0, 2)
  return (
    <div role="group" aria-label={`${label} time`}>
      <span className="mb-0.5 block text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</span>
      <div className="flex items-center gap-1">
        <div className="w-9 shrink-0">
          <input className={compact} inputMode="numeric" placeholder="hh" aria-label={`${label} hour`} maxLength={2}
            value={value.hour} onChange={(e) => onChange({ ...value, hour: digits(e.target.value) })} />
        </div>
        <span className="font-semibold text-slate-500" aria-hidden>:</span>
        <div className="w-9 shrink-0">
          <input className={compact} inputMode="numeric" placeholder="mm" aria-label={`${label} minutes`} maxLength={2}
            value={value.minute} onChange={(e) => onChange({ ...value, minute: digits(e.target.value) })} />
        </div>
        <div className="w-16 shrink-0">
          <select className={`${inputCls} px-2!`} aria-label={`${label} AM or PM`} value={value.half}
            onChange={(e) => onChange({ ...value, half: e.target.value as TimeParts['half'] })}>
            <option>AM</option>
            <option>PM</option>
          </select>
        </div>
      </div>
    </div>
  )
}

/** From and To, one under the other. Both optional; a To needs a From. */
function TimeRangeInput({ from, to, onFrom, onTo }: {
  from: TimeParts; to: TimeParts; onFrom: (t: TimeParts) => void; onTo: (t: TimeParts) => void
}) {
  return (
    <div className="flex flex-col gap-2">
      <TimeInput label="From" value={from} onChange={onFrom} />
      <TimeInput label="To" value={to} onChange={onTo} />
    </div>
  )
}

/** The Time column of a row: "09:30 AM – 01:30 PM", with the up and down arrows that move the row
 * in the room after it. An arrow is greyed out at the top or bottom of the row's group. */
export function TimeCell({ start, end, canUp, canDown, onMove }: {
  start: string; end: string; canUp: boolean; canDown: boolean; onMove: (direction: 'up' | 'down') => void
}) {
  const arrow = 'flex h-8 w-8 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-ink ' +
    'disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:bg-transparent focus-visible:outline-2 focus-visible:outline-brand'
  const text = formatTimeRange(start, end)
  return (
    <span className="flex items-center justify-between gap-2 text-slate-600">
      {/* From, then "to", then To, one under the other, so the times never run into the arrows. */}
      <span className="inline-flex min-w-0 flex-col items-center leading-snug">
        {text.split(' – ').map((t, i) => (
          <span key={i} className="flex flex-col items-center">
            {i > 0 && <span className="text-xs text-slate-400">To</span>}
            <span className="whitespace-nowrap">{i === 0 && <span className="sm:hidden">At </span>}{t}</span>
          </span>
        ))}
      </span>
      <span className="flex shrink-0">
        <button type="button" className={arrow} disabled={!canUp} onClick={() => onMove('up')} aria-label="Move up" title="Move up">
          <ArrowUp size={16} />
        </button>
        <button type="button" className={arrow} disabled={!canDown} onClick={() => onMove('down')} aria-label="Move down" title="Move down">
          <ArrowDown size={16} />
        </button>
      </span>
    </span>
  )
}

/** Day, activity and "with whom" inputs, shared by the add row and the edit row. */
function RowFields({ draft, onChange, dayHint }: { draft: InductionDraft; onChange: (d: InductionDraft) => void; dayHint: string }) {
  return (
    <>
      <input className={inputCls} placeholder={dayHint} aria-label="Day" value={draft.day} maxLength={100}
        onChange={(e) => onChange({ ...draft, day: e.target.value })} />
      {/* Often a numbered list of topics: one per line, kept as typed. Same limit as the server. */}
      <textarea className={`${inputCls} min-h-10 resize-y`} placeholder="Activity (one topic per line)" aria-label="Activity"
        rows={Math.min(8, Math.max(1, draft.activity.split('\n').length))} maxLength={2000} value={draft.activity}
        onChange={(e) => onChange({ ...draft, activity: e.target.value })} />
      <input className={inputCls} placeholder="With (e.g. Buddy)" aria-label="With" value={draft.owner} maxLength={100}
        onChange={(e) => onChange({ ...draft, owner: e.target.value })} />
    </>
  )
}

/** Edit one row in place, every box under its column: Day, Activity, With, (Week on a joiner's plan), Time,
 * then Save and Cancel where Edit and Remove were. A joiner's own row can move to another week; a Day 1 row cannot. */
export function EditRow({ item, canMove, plan = false, joinerId, onSaved, onCancel }: {
  item: InductionItem
  canMove: boolean
  plan?: boolean // on a joiner's plan, which has the Ticked column
  joinerId?: number // on a joiner's page: a common Day 1 row is changed for them alone
  onSaved: () => void
  onCancel: () => void
}) {
  const [draft, setDraft] = useState<InductionDraft>(item)
  const [from, setFrom] = useState<TimeParts>(timeParts(item.time ?? ''))
  const [to, setTo] = useState<TimeParts>(timeParts(item.end_time ?? ''))
  const [error, setError] = useState<string | null>(null)

  async function save(e: FormEvent) {
    e.preventDefault()
    const times = readTimes(from, to)
    if (typeof times === 'string') {
      setError(times)
      return
    }
    try {
      await saveInductionItem(item.id, { ...draft, ...times }, joinerId)
      onSaved()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <form onSubmit={save} className={`grid gap-2 bg-slate-50 px-4 py-3 sm:items-start sm:gap-3 ${plan ? PLAN_COLS : COMMON_COLS}`}>
      <RowFields draft={draft} onChange={setDraft} dayHint="Day" />
      {plan && (canMove ? (
        <select className={`${inputCls} px-2!`} aria-label="Week" value={draft.week}
          onChange={(e) => setDraft({ ...draft, week: Number(e.target.value) })}>
          {WEEKS.map((w) => <option key={w} value={w}>Week {w}</option>)}
        </select>
      ) : <span className="hidden sm:block" />)}
      <TimeRangeInput from={from} to={to} onFrom={setFrom} onTo={setTo} />
      <span className="hidden sm:block" />
      {error && <p className="text-sm text-red-700 sm:col-span-full">{error}</p>}
      <div className="flex gap-2 sm:col-span-full sm:justify-end">
        <button type="submit" className={primary}>Save</button>
        <button type="button" className={secondary} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

/** The empty row under a table that adds a new row to it, every box under its column. */
export function AddRow({ week, dayHint, plan = false, onAdd }: {
  week: number
  dayHint: string
  plan?: boolean // on a joiner's plan, which has the Ticked column
  onAdd: (d: InductionDraft) => Promise<unknown>
}) {
  const [draft, setDraft] = useState<InductionDraft>(blankRow(week))
  const [from, setFrom] = useState<TimeParts>(noTime)
  const [to, setTo] = useState<TimeParts>(noTime)
  const [error, setError] = useState<string | null>(null)

  async function add(e: FormEvent) {
    e.preventDefault()
    const times = readTimes(from, to)
    if (typeof times === 'string') {
      setError(times)
      return
    }
    try {
      await onAdd({ ...draft, ...times })
      setDraft(blankRow(week))
      setFrom(noTime)
      setTo(noTime)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <form onSubmit={add} className={`grid gap-2 border-t border-slate-100 px-4 py-3 sm:items-start sm:gap-3 ${plan ? PLAN_COLS : COMMON_COLS}`}>
      <RowFields draft={draft} onChange={setDraft} dayHint={dayHint} />
      {plan && <span className="hidden sm:block" />}
      <TimeRangeInput from={from} to={to} onFrom={setFrom} onTo={setTo} />
      <span className="hidden sm:block" />
      {error && <p className="text-sm text-red-700 sm:col-span-full">{error}</p>}
      <div className="flex sm:col-span-full sm:justify-end">
        <button type="submit" className={secondary} disabled={!draft.day.trim() || !draft.activity.trim()}>
          Add row
        </button>
      </div>
    </form>
  )
}

/** The ⋯ button at the end of a row, opening Edit and Remove. The menu floats over the page (fixed), so a
 * table's rounded border does not cut it off, and it opens upwards near the bottom of the window. */
export function RowMenu({ label, onEdit, onRemove }: { label: string; onEdit: () => void; onRemove: () => void }) {
  const [at, setAt] = useState<{ top?: number; bottom?: number; right: number } | null>(null)
  const button = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!at) return
    const close = () => setAt(null)
    const outside = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && !button.current?.contains(e.target as Node)) close()
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        close()
        button.current?.focus()
      }
    }
    document.addEventListener('mousedown', outside)
    document.addEventListener('keydown', key)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    menu.current?.querySelector('button')?.focus()
    return () => {
      document.removeEventListener('mousedown', outside)
      document.removeEventListener('keydown', key)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [at])

  function toggle() {
    if (at) return setAt(null)
    const r = button.current!.getBoundingClientRect()
    const right = window.innerWidth - r.right
    setAt(window.innerHeight - r.bottom < 110 ? { bottom: window.innerHeight - r.top + 4, right } : { top: r.bottom + 4, right })
  }

  const choose = (action: () => void) => () => {
    setAt(null)
    action()
  }
  const item = 'flex min-h-10 w-full items-center gap-2 px-3 text-left text-sm hover:bg-slate-50 focus:bg-slate-50 focus:outline-none'

  return (
    <>
      <button ref={button} type="button" onClick={toggle} aria-label={`Actions for ${label}`} aria-haspopup="menu"
        aria-expanded={!!at}
        className="flex h-10 w-10 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand">
        <MoreHorizontal size={18} />
      </button>
      {at && (
        <div ref={menu} role="menu" style={{ position: 'fixed', ...at }}
          className="z-50 w-36 overflow-hidden rounded-md border border-slate-200 bg-white py-1 shadow-lg">
          <button type="button" role="menuitem" className={`${item} text-slate-700`} onClick={choose(onEdit)}>
            <Pencil size={15} /> Edit
          </button>
          <button type="button" role="menuitem" className={`${item} text-red-700`} onClick={choose(onRemove)}>
            <Trash2 size={15} /> Remove
          </button>
        </div>
      )}
    </>
  )
}

/** Search, department, location, joining month and buddy: the same filters on the Induction page
 *  and the Induction progress report. */
export function InductionFilters({ rows, params, onChange }: {
  rows: InductionJoiner[]
  params: URLSearchParams
  onChange: (next: URLSearchParams) => void
}) {
  const options = useFilterOptions()
  const months = [...new Set([...rows].sort((a, b) => a.date_of_joining.localeCompare(b.date_of_joining))
    .map((r) => joiningMonth(r.date_of_joining)))]
  return (
    <FilterBar
      params={params}
      onChange={onChange}
      fields={[
        { key: 'q', label: 'Search by name or ID', type: 'text' },
        { key: 'department', label: 'Department', type: 'select', options: optionList(options.department) },
        { key: 'location', label: 'Location', type: 'select', options: optionList(options.location) },
        { key: 'month', label: 'Joining month', type: 'select', options: optionList(months) },
        { key: 'buddy', label: 'Buddy', type: 'select', options: [{ value: 'yes', label: 'Has a buddy' }, { value: 'no', label: 'No buddy yet' }] },
      ]}
    />
  )
}

/** How much of the induction is ticked, as a bar and a number. */
export function PercentBar({ percent, done, total }: { percent: number; done: number; total: number }) {
  return (
    <div className="min-w-32">
      <div className="mb-1 flex items-baseline justify-between gap-2 text-xs">
        <span className="font-semibold text-ink">{percent}%</span>
        <span className="text-slate-500">{done} of {total}</span>
      </div>
      <div className="h-2 rounded-full bg-slate-200" role="img" aria-label={`${percent}% of the induction done`}>
        <div className="h-2 rounded-full bg-success" style={{ width: `${percent}%` }} />
      </div>
    </div>
  )
}

/** Ticked or not, as the joiner left it. */
export function DoneMark({ done }: { done: boolean }) {
  return done ? (
    <span className="inline-flex items-center gap-1 whitespace-nowrap text-xs font-semibold text-success">
      <Check size={14} aria-hidden /> Done
    </span>
  ) : (
    <span className="whitespace-nowrap text-xs text-slate-400">Not yet</span>
  )
}

/** A joiner's whole plan, read only, with what they have ticked: the Induction progress report. Each
 *  week is a card with its own progress; a ticked item has a green check. */
export function PlanView({ induction }: { induction: InductionProgress }) {
  return (
    <div className="space-y-4">
      {induction.weeks.map((w) => {
        const done = w.items.filter((i) => i.done).length
        const pct = w.items.length ? Math.round((done * 100) / w.items.length) : 0
        const current = w.week === induction.current_week
        return (
          <section key={w.week} className={`overflow-hidden rounded-xl border ${current ? 'border-brand/40' : 'border-slate-200'}`}>
            <header className="flex items-center gap-3 border-b border-slate-100 bg-slate-50 px-4 py-3">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-soft text-sm font-bold text-brand">
                {w.week}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold text-ink">Week {w.week}</h3>
                  {current && (
                    <span className="rounded-full bg-brand px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">This week</span>
                  )}
                </div>
                <div className="mt-1 h-1.5 max-w-40 rounded-full bg-slate-200">
                  <div className="h-1.5 rounded-full bg-success" style={{ width: `${pct}%` }} />
                </div>
              </div>
              <span className="shrink-0 text-sm text-slate-500">
                <span className="font-semibold text-ink">{done}</span> / {w.items.length} done
              </span>
            </header>
            {w.items.length === 0 ? (
              <p className="px-4 py-4 text-sm italic text-slate-400">Nothing planned this week.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {w.items.map((i) => (
                  <li key={i.id} className="flex gap-3 px-4 py-3">
                    {i.done
                      ? <CheckCircle2 size={20} className="mt-0.5 shrink-0 text-success" aria-label="Done" />
                      : <Circle size={20} className="mt-0.5 shrink-0 text-slate-300" aria-label="Not done yet" />}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="min-w-0 [overflow-wrap:anywhere] text-xs font-semibold uppercase tracking-wide text-slate-500">{i.day}</span>
                        {i.time && <span className="text-xs font-semibold text-brand">{formatTimeRange(i.time, i.end_time)}</span>}
                        {i.common && <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">Common Day 1</span>}
                      </div>
                      <p className={`mt-0.5 whitespace-pre-line min-w-0 [overflow-wrap:anywhere] text-sm ${i.done ? 'text-slate-500' : 'font-medium text-slate-800'}`}>{i.activity}</p>
                      {i.owner && <p className="mt-0.5 min-w-0 [overflow-wrap:anywhere] text-xs text-slate-500">With {i.owner}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )
      })}
    </div>
  )
}
