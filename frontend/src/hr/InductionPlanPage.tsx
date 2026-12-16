import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChevronLeft, FileSpreadsheet, FileText } from 'lucide-react'
import { errorMessage } from '../api'
import {
  addJoinerInductionItem, getInductionPlan, inductionPlanExcelUrl, moveInductionItem, removeInductionItem, restoreCommonDayOne,
} from './api'
import type { InductionProgress } from './api'
import { PLAN_COLS, formatDate, useLoad } from './helpers'
import { AddRow, DoneMark, EditRow, PercentBar, RowMenu, TimeCell } from './InductionParts'
import GroundUpLogo from './GroundUpLogo'
import { downloadPlanPdf } from './planPdf'
import { LoadState, PageTitle } from './ui'
import { linkButton, panel, secondary } from '../styles'

type PlanItem = InductionProgress['weeks'][number]['items'][number]

/** One joiner's 4-week induction plan: the common Day 1, then their own rows, which are edited here. */
export default function InductionPlanPage() {
  const id = Number(useParams().id)
  const [editing, setEditing] = useState<number | null>(null)
  const [making, setMaking] = useState(false) // the PDF is being made
  const { data, error, setError, reload } = useLoad(useCallback(() => getInductionPlan(id), [id]), 'Could not load this plan.')

  async function remove(item: PlanItem) {
    if (!window.confirm(`Remove "${item.activity}" from this joiner's plan?`)) return
    try {
      await removeInductionItem(item.id, id) // a common Day 1 row goes for this joiner only
      reload()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  async function move(item: PlanItem, direction: 'up' | 'down') {
    try {
      await moveInductionItem(item.id, direction, id) // a common Day 1 row moves for this joiner only
      reload()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  async function restore() {
    if (!window.confirm('Drop the Day 1 changes made for this joiner and give them the common Day 1 again?')) return
    try {
      await restoreCommonDayOne(id)
      reload()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  async function pdf() {
    if (!data) return
    setMaking(true)
    try {
      await downloadPlanPdf(data)
    } catch {
      setError('Could not make the PDF. Try again.')
    } finally {
      setMaking(false)
    }
  }

  const joiner = data?.joiner
  const induction = data?.induction

  return (
    <div>
      <Link to="/hr/induction" className={`${linkButton} mb-2 inline-flex items-center gap-1`}>
        <ChevronLeft size={16} aria-hidden /> All joiners
      </Link>
      <PageTitle logo={<GroundUpLogo />} title={joiner ? `${joiner.name}'s induction` : 'Induction plan'}>
        {data && (
          <>
            <a className={`${secondary} inline-flex items-center gap-2`} href={inductionPlanExcelUrl(id)}>
              <FileSpreadsheet size={16} aria-hidden /> Excel
            </a>
            <button type="button" className={`${secondary} inline-flex items-center gap-2`} onClick={pdf} disabled={making}>
              <FileText size={16} aria-hidden /> {making ? 'Making PDF…' : 'PDF'}
            </button>
          </>
        )}
      </PageTitle>
      <LoadState error={error} loading={!data} />

      {joiner && induction && (
        <>
          <div className={`${panel} mb-4 grid gap-4 sm:grid-cols-[1fr_14rem] sm:items-center`}>
            <dl className="grid min-w-0 grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3 lg:grid-cols-5">
              {[
                ['Candidate ID', joiner.candidate_id],
                ['Department', joiner.department],
                ['Location', joiner.location],
                ['Date of joining', formatDate(joiner.date_of_joining)],
                ['Buddy', joiner.buddy ?? 'Not assigned yet'],
              ].map(([label, value]) => (
                <div key={label} className="min-w-0">
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
                  <dd className={`mt-0.5 min-w-0 [overflow-wrap:anywhere] font-medium ${label === 'Buddy' && !joiner.buddy ? 'text-slate-400' : 'text-ink'}`}>{value}</dd>
                </div>
              ))}
            </dl>
            <PercentBar percent={induction.percent} done={induction.done} total={induction.total} />
          </div>

          <div className="space-y-4">
            {induction.weeks.map(({ week, items: rows }) => {
              return (
                <section key={week} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                  <h2 className="flex items-center justify-between bg-slate-50 px-4 py-3 font-semibold text-brand">
                    Week {week}
                    <span className="text-sm font-normal text-slate-500">{rows.length} {rows.length === 1 ? 'item' : 'items'}</span>
                  </h2>
                  {week === 1 && (
                    <p className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-2 text-xs text-slate-500">
                      {induction.own_day_one ? (
                        <>
                          <span>Day 1 has been changed for this joiner only.</span>
                          <button className="font-medium text-brand hover:underline" onClick={restore}>Use the common Day 1 again</button>
                        </>
                      ) : (
                        <span>Changing a Day 1 row here changes it for this joiner only; everyone else keeps the common Day 1.</span>
                      )}
                    </p>
                  )}
                  {rows.length > 0 && (
                    <div className="divide-y divide-slate-100">
                      <div className={`hidden px-4 py-2 text-xs font-medium text-slate-500 sm:grid sm:gap-3 ${PLAN_COLS}`}>
                        <span>Day</span><span>Activity</span><span>With</span><span>Ticked</span><span>Time</span><span />
                      </div>
                      {rows.map((item, n) =>
                        editing === item.id ? (
                          <EditRow key={item.id} item={{ ...item, week }} canMove={!item.day_one} plan joinerId={id} onCancel={() => setEditing(null)}
                            onSaved={() => { setEditing(null); reload() }} />
                        ) : (
                          <div key={item.id}
                            className={`grid gap-1 px-4 py-3 text-sm sm:items-center sm:gap-3 ${PLAN_COLS} ${item.day_one ? 'bg-slate-50/60' : ''}`}>
                            <span className="min-w-0 [overflow-wrap:anywhere] text-slate-500">{item.day}</span>
                            <span className="whitespace-pre-line min-w-0 [overflow-wrap:anywhere] font-medium text-slate-800">{item.activity}</span>
                            <span className="min-w-0 [overflow-wrap:anywhere] text-slate-600">{item.owner && <span className="sm:hidden">With </span>}{item.owner}</span>
                            <DoneMark done={item.done} />
                            <TimeCell start={item.time} end={item.end_time}
                              canUp={rows.slice(0, n).some((r) => !!r.day_one === !!item.day_one)}
                              canDown={rows.slice(n + 1).some((r) => !!r.day_one === !!item.day_one)}
                              onMove={(direction) => move(item, direction)} />
                            <span className="flex sm:justify-end">
                              <RowMenu label={item.day} onEdit={() => setEditing(item.id)} onRemove={() => remove(item)} />
                            </span>
                          </div>
                        ),
                      )}
                    </div>
                  )}
                  <AddRow week={week} plan dayHint={week === 1 ? 'Day (e.g. Day 1 or Day 2)' : `Day (e.g. Day ${week * 5 - 3})`}
                    onAdd={async (d) => { await addJoinerInductionItem(id, d); reload() }} />
                </section>
              )
            })}
          </div>
          <p className="mt-3 text-xs text-slate-400">
            To change Day 1 for every joiner, use the <Link className="text-brand hover:underline" to="/hr/induction">Induction setup</Link> page.
            {induction.own_day_one && ' This joiner has their own Day 1, so those changes will not reach them.'}
          </p>
        </>
      )}
    </div>
  )
}
