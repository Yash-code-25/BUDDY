import { useCallback, useEffect, useState } from 'react'
import { UserRound } from 'lucide-react'
import { Link, useOutletContext, useSearchParams } from 'react-router-dom'
import { createBuddy, exportUrl, getBuddies, getBuddyGroups, importBuddies } from './api'
import type { BuddyGroup, BuddyRow } from './api'
import { errorMessage } from '../api'
import { POOL_TONE, optionList, useActions, useFilterOptions, useLatest } from './helpers'
import { BuddyGroupsView } from './BuddyGroups'
import type { LayoutContext } from './HrLayout'
import { useOpenBuddy } from './useOpenBuddy'
import { EMBEDDED } from './embedded'
import { PersonDialog } from './PersonDialog'
import type { FieldSpec } from './PersonDialog'
import CompassLogo from './CompassLogo'
import { Badge, DataView, FilterBar, ImportDialog, Notice, PageTitle, Segmented } from './ui'
import { primary, secondary } from '../styles'

const POOL_STATUS = [
  ['ACTIVE', 'Active'], ['ASSIGNED', 'Assigned a joiner'], ['PAUSED', 'Paused'], ['ON_LEAVE', 'On leave'],
  ['REMOVED', 'Removed'],
]
const CMPBD = [
  ['not_started', 'Not started'], ['in_progress', 'In progress'],
  ['not_started,in_progress', 'Not completed'], ['completed', 'Completed'],
]

const MAIN: FieldSpec[] = [
  ['name', 'Name'], ['employee_id', 'Employee id'], ['email', 'Email'], ['department', 'Department'], ['location', 'Location'],
]
const MORE: FieldSpec[] = [['brand', 'Brand'], ['designation', 'Designation']]

export default function BuddyPoolPage() {
  const [params, setParams] = useSearchParams()
  const [rows, setRows] = useState<BuddyRow[] | null>(null)
  const { error, setError, message } = useActions()
  const [adding, setAdding] = useState(false)
  const [importing, setImporting] = useState(false)
  const [groups, setGroups] = useState<BuddyGroup[] | null>(null)
  const options = useFilterOptions()
  const query = (() => {
    const p = new URLSearchParams(params)
    p.delete('buddy')
    return p.toString()
  })()
  const view = params.get('view') === 'groups' ? 'groups' : 'list'
  const openBuddy = useOpenBuddy()
  const { buddyChanged } = useOutletContext<LayoutContext>()

  const latest = useLatest()
  const load = useCallback(() => {
    const current = latest()
    const failed = (e: unknown) => current() && setError(errorMessage(e, 'Could not load the buddy pool.'))
    const loaded = <T,>(set: (value: T) => void) => (value: T) => {
      if (current()) {
        set(value)
        setError(null)
      }
    }
    if (view === 'list') getBuddies(query).then(loaded(setRows)).catch(failed)
    else getBuddyGroups(query).then(loaded(setGroups)).catch(failed)
  }, [query, view, latest, setError])

  function setView(next: 'groups' | 'list') {
    const p = new URLSearchParams(params)
    if (next === 'list') p.delete('view')
    else {
      p.set('view', 'groups')
      // Groups has no Pool status or Profile filter, so a choice made in List must not stay hidden in effect.
      p.delete('status')
      p.delete('cmpbd')
    }
    setParams(p)
  }

  useEffect(() => {
    load()
  }, [load, buddyChanged]) // buddyChanged: the buddy panel paused or resumed someone, so reload

  const quick = (r: BuddyRow) => (
    <Link
      to={`/hr/buddies/${r.id}`}
      className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-semibold text-brand hover:text-brand-dark"
    >
      <UserRound size={16} aria-hidden /> View profile
    </Link>
  )

  const status = (r: BuddyRow) => (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <Badge tone={POOL_TONE[r.pool_status] ?? 'slate'}>{r.pool_status_label}</Badge>
      {r.cmpbd_status !== 'completed' && <Badge tone="amber">Profile pending</Badge>}
    </span>
  )

  return (
    <div>
      <PageTitle logo={<CompassLogo />} title="Buddies">
        <a className={secondary} href={exportUrl('buddies', query, 'xlsx')} title="The buddies these filters show">Export Excel</a>
        {/* inside the LMS, buddies are added from its Learners page */}
        {!EMBEDDED && <button className={primary} onClick={() => setAdding(true)}>Add buddy</button>}
      </PageTitle>

      <div className="mb-4">
        <Segmented
          label="Buddies view"
          value={view}
          options={[{ value: 'list', label: 'List' }, { value: 'groups', label: 'Groups' }]}
          onChange={setView}
        />
      </div>

      <FilterBar
        params={params}
        onChange={(next) => setParams(next, { replace: true })}
        fields={[
          { key: 'q', label: 'Search by name', type: 'text' },
          // Pool status and Profile are List-only: the Groups view leaves them out.
          ...(view === 'list' ? [
            { key: 'status', label: 'Pool status', type: 'select' as const, options: POOL_STATUS.map(([value, label]) => ({ value, label })) },
            { key: 'cmpbd', label: 'Profile', type: 'select' as const, options: CMPBD.map(([value, label]) => ({ value, label })) },
          ] : []),
          { key: 'department', label: 'Department', type: 'select', options: optionList(options.department) },
          { key: 'location', label: 'Location', type: 'select', options: optionList(options.location) },
        ]}
      />

      {error && <Notice>{error}</Notice>}
      {message && <Notice kind="ok">{message}</Notice>}
      {!error && ((view === 'list' && !rows) || (view === 'groups' && !groups)) && (
        <p className="text-slate-500">Loading…</p>
      )}

      {view === 'groups' && groups && <BuddyGroupsView groups={groups} onOpen={openBuddy} />}

      {view === 'list' && rows && (
        <DataView
          rows={rows}
          rowKey={(r) => r.id}
          empty="No buddies match these filters."
          columns={[
            { header: 'Employee ID', cell: (r) => <span className="whitespace-nowrap text-slate-600">{r.employee_id}</span> },
            {
              header: 'Buddy',
              cell: (r) => (
                <div>
                  <button type="button" className="font-medium text-left text-brand hover:underline" onClick={() => openBuddy(r.id)}>{r.name}</button>
                  <div className="text-xs text-slate-500">{r.department}</div>
                </div>
              ),
            },
            { header: 'Location', cell: (r) => <span className="text-slate-600">{r.location}</span> },
            { header: 'Designation', cell: (r) => <span className="text-slate-600">{r.designation || '-'}</span> },
            { header: 'Status', cell: status },
            {
              header: 'Profile',
              cell: (r) => (
                <Link
                  to={`/hr/buddies/${r.id}`}
                  aria-label={`View ${r.name}'s profile`}
                  title="View profile"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full text-brand hover:bg-brand-soft"
                >
                  <UserRound size={18} aria-hidden />
                </Link>
              ),
            },
          ]}
          card={(r) => (
            <div>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <button type="button" className="font-semibold text-left text-brand hover:underline" onClick={() => openBuddy(r.id)}>{r.name}</button>
                  <div className="text-xs text-slate-500">{r.department} · {r.location}</div>
                  <div className="text-xs text-slate-500">{[r.employee_id, r.designation].filter(Boolean).join(' · ')}</div>
                </div>
                {status(r)}
              </div>
              <div className="mt-2 flex justify-end">{quick(r)}</div>
            </div>
          )}
        />
      )}

      {adding && (
        <PersonDialog
          title="Add a buddy"
          subtitle="They are emailed a link to complete their buddy profile."
          submitLabel="Add buddy"
          main={MAIN}
          more={MORE}
          intro="Short introduction (shown to the joiner)"
          onUpload={() => setImporting(true)}
          onSubmit={createBuddy}
          onClose={() => setAdding(false)}
          onDone={load}
        />
      )}
      {importing && (
        <ImportDialog
          title="Upload buddies"
          template={'employee_id,name,email,department,location,brand,designation,total_joiners_buddied,intro\n'}
          onImport={importBuddies}
          onClose={() => setImporting(false)}
          onDone={load}
        />
      )}
    </div>
  )
}
