import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { getSettings, saveSettings } from './api'
import type { EmailSettings, NamedLink, SettingsData } from './api'
import { useSubmit } from '../useSubmit'
import { Field, Notice, PageTitle } from './ui'
import { inputCls, linkButton, panel, primary, secondary } from '../styles'

type NumberKey = { [K in keyof SettingsData]: SettingsData[K] extends number ? K : never }[keyof SettingsData]
type LinkKey = 'story_video_links' | 'handbook_links' | 'linkedin_links' | 'instagram_links'
type EmailTextKey = Exclude<keyof EmailSettings, 'office_details' | LinkKey>

const MAX_LINKS = 10 // the server allows this many per list

/** A list of named links (the handbook, LinkedIn, Instagram): a name and a web address per row. */
function LinkList(props: {
  title: string
  hint: string
  namePlaceholder: string
  links: NamedLink[]
  onChange: (links: NamedLink[]) => void
}) {
  const { title, hint, namePlaceholder, links, onChange } = props
  const set = (i: number, patch: Partial<NamedLink>) => onChange(links.map((l, n) => (n === i ? { ...l, ...patch } : l)))
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-3 sm:p-4">
      <div className="text-sm font-medium text-slate-700">{title}</div>
      <p className="mb-3 text-xs text-slate-500">{hint}</p>
      {links.length === 0 && <p className="mb-3 text-sm text-slate-400">No links yet.</p>}
      <ul className="space-y-3">
        {links.map((link, i) => (
          <li key={i} className="grid gap-2 sm:grid-cols-[12rem_1fr_auto] sm:items-center">
            <input
              className={inputCls}
              aria-label={`${title} ${i + 1} name`}
              placeholder={namePlaceholder}
              value={link.label}
              onChange={(e) => set(i, { label: e.target.value })}
            />
            <input
              className={inputCls}
              aria-label={`${title} ${i + 1} web address`}
              placeholder="https://"
              inputMode="url"
              value={link.url}
              onChange={(e) => set(i, { url: e.target.value })}
            />
            <button type="button" className={`${linkButton} justify-self-start px-1`} onClick={() => onChange(links.filter((_, n) => n !== i))}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {links.length < MAX_LINKS && (
        <button type="button" className={`${secondary} mt-3`} onClick={() => onChange([...links, { label: '', url: '' }])}>
          Add link
        </button>
      )}
    </div>
  )
}

type NumberSetting = { key: NumberKey; label: string; hint: string }

// The few settings the Program admin is likely to change.
const BASIC: NumberSetting[] = [
  { key: 'candidates_per_tier', label: 'Buddies shown per tier', hint: 'The rest sit under "Show more".' },
  { key: 'manual_cutoff_day', label: 'Questions due (days before joining)', hint: 'Asked in the login email. Not answered by then means manual pairing. Joiners added 10 days or less before joining get 2 days.' },
]

// When emails 3 and 4 go out (notifications/prejoining.py).
const COMPANY_DAYS = 14
const DAY_ONE_DAYS = 3

/** One of the joiner's 5 emails, numbered in the order they arrive, with the settings it uses. */
function EmailCard({ number, title, when, children }: { number: number; title: string; when: string; children: ReactNode }) {
  return (
    <li className="rounded-lg border border-slate-200 p-4">
      <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-soft text-sm font-semibold text-brand">
          {number}
        </span>
        <span className="font-medium text-ink">{title}</span>
        <span className="ml-auto rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">{when}</span>
      </div>
      {children}
    </li>
  )
}

// The matching rules themselves. Change these only after a pilot has shown they need it.
const ADVANCED: NumberSetting[] = [
  { key: 'close_gap', label: 'Close answer gap', hint: 'A gap this size or less counts as close.' },
  { key: 'strong_threshold', label: 'Strong needs', hint: 'Close answers out of 5.' },
  { key: 'good_threshold', label: 'Good needs', hint: 'Close answers out of 5.' },
  { key: 'weaker_threshold', label: 'Weaker needs', hint: 'Shown only if nothing better exists.' },
  { key: 'amber_gap', label: 'Amber flag at a gap of', hint: 'A style difference worth noting.' },
  { key: 'red_gap', label: 'Red flag at a gap of', hint: 'Opposite styles.' },
  { key: 'old_answers_months', label: 'Old answers after (months)', hint: 'Adds an "Old answers" note.' },
]

export default function SettingsPage() {
  const [form, setForm] = useState<SettingsData | null>(null)
  const [saved, setSaved] = useState(false)
  const [officeAt, setOfficeAt] = useState('') // the location whose office is being edited
  const { busy, error, setError, run } = useSubmit()

  useEffect(() => {
    getSettings().then(setForm).catch(() => setError('Could not load the settings.'))
  }, [setError])

  if (!form) return error ? <Notice>{error}</Notice> : <p className="text-slate-500">Loading…</p>

  async function save() {
    if (!form) return
    setSaved(false)
    await run(async () => {
      setForm(await saveSettings(form))
      setSaved(true)
    })
  }

  const update = (patch: Partial<SettingsData>) => {
    setSaved(false)
    setForm({ ...form, ...patch })
  }
  const numberField = (n: NumberSetting) => (
    <Field key={n.key} label={n.label}>
      <input
        className={inputCls}
        type="number"
        inputMode="numeric"
        value={form[n.key]}
        onChange={(e) => update({ [n.key]: Number(e.target.value) })}
      />
      <span className="mt-1 block text-xs text-slate-400">{n.hint}</span>
    </Field>
  )

  const textField = (key: EmailTextKey, label: string, hint?: string) => (
    <Field key={key} label={label}>
      <input className={inputCls} value={form[key]} onChange={(e) => update({ [key]: e.target.value })} />
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </Field>
  )

  // Office address and map link, one per location: pick the location, then edit its office.
  const locations = form.locations.map((l) => l.trim()).filter(Boolean)
  const location = locations.includes(officeAt) ? officeAt : locations[0] ?? ''
  const office = form.office_details[location] ?? {}
  const setOffice = (patch: { address?: string; map_link?: string }) =>
    update({ office_details: { ...form.office_details, [location]: { ...office, ...patch } } })

  return (
    <div className="max-w-3xl pb-20">
      <PageTitle title="Settings" description="How matching works, when emails go out, and the words joiners and buddies see." />
      <p className="mb-4 text-sm text-slate-500">
        Changes are logged and apply to new matches only. Earlier matches keep the rules they were made with.
      </p>
      {error && <Notice>{error}</Notice>}
      {saved && <Notice kind="ok">Saved.</Notice>}

      <section className={`mb-4 ${panel}`}>
        <h2 className="mb-3 font-semibold text-slate-700">Pairing</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {BASIC.map(numberField)}
        </div>
      </section>

      <section className={`mb-4 ${panel} ${form.reviews_open_now ? 'border-amber-300 bg-amber-50/60' : ''}`}>
        <h2 className="mb-1 font-semibold text-slate-700">Buddy review</h2>
        <p className="mb-3 text-sm text-slate-500">
          Joiners review their buddy after the 4-week induction, answering each question from 1 (Not at all) to
          5 (Very much). The joiner's form and Reports use these questions; reviews already sent keep the wording
          they were answered with.
        </p>
        <div className="mb-4 space-y-3">
          {form.review_questions.map((q, i) => (
            <Field key={i} label={`Question ${i + 1}`}>
              <input
                className={inputCls}
                maxLength={200}
                value={q}
                onChange={(e) => update({ review_questions: form.review_questions.map((old, j) => (j === i ? e.target.value : old)) })}
              />
            </Field>
          ))}
        </div>
        <p className="mb-2 text-sm text-slate-500">
          For testing, let every joiner with a buddy review them now instead of after 4 weeks. Turn it off again
          when you are done.
        </p>
        <label className="flex min-h-10 items-center gap-3 text-sm font-medium text-slate-700">
          <input type="checkbox" className="h-5 w-5" checked={form.reviews_open_now}
            onChange={(e) => update({ reviews_open_now: e.target.checked })} />
          Open buddy reviews now (testing)
        </label>
        {form.reviews_open_now && (
          <p className="mt-2 text-xs font-medium text-amber-800">On: reviews are open before the 4 weeks are over. Save to apply.</p>
        )}
      </section>

      <section className={`mb-4 ${panel} ${form.induction_feedback_open_now ? 'border-amber-300 bg-amber-50/60' : ''}`}>
        <h2 className="mb-1 font-semibold text-slate-700">Induction feedback</h2>
        <p className="mb-3 text-sm text-slate-500">
          Asked with the buddy review, after the 4-week induction: five questions answered from 1 (Not at all) to
          5 (Very much), then one answered in words. The joiner's form and Reports use these questions; feedback
          already sent keeps the wording it was answered with.
        </p>
        <div className="mb-4 space-y-3">
          {form.induction_questions.map((q, i) => (
            <Field key={i} label={`Question ${i + 1} (rated 1 to 5)`}>
              <input
                className={inputCls}
                maxLength={200}
                value={q}
                onChange={(e) => update({ induction_questions: form.induction_questions.map((old, j) => (j === i ? e.target.value : old)) })}
              />
            </Field>
          ))}
          <Field label={`Question ${form.induction_questions.length + 1} (answered in words)`}>
            <input
              className={inputCls}
              maxLength={200}
              value={form.induction_comment_question}
              onChange={(e) => update({ induction_comment_question: e.target.value })}
            />
          </Field>
        </div>
        <p className="mb-2 text-sm text-slate-500">
          For testing, let every joiner with a buddy send their induction feedback now instead of after 4 weeks.
          Turn it off again when you are done.
        </p>
        <label className="flex min-h-10 items-center gap-3 text-sm font-medium text-slate-700">
          <input type="checkbox" className="h-5 w-5 shrink-0" checked={form.induction_feedback_open_now}
            onChange={(e) => update({ induction_feedback_open_now: e.target.checked })} />
          Open induction feedback now (testing)
        </label>
        {form.induction_feedback_open_now && (
          <p className="mt-2 text-xs font-medium text-amber-800">On: induction feedback is open before the 4 weeks are over. Save to apply.</p>
        )}
      </section>

      <section className={`mb-4 ${panel}`}>
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-semibold text-slate-700">Pre-joining emails</h2>
          <span className="text-xs text-slate-500">Blank fields are left out of the emails.</span>
        </div>

        <ol className="space-y-3">
          <EmailCard number={1} title="Welcome to United Group" when="When added">
            <p className="text-sm text-slate-500">Sent as it is. Nothing to set.</p>
          </EmailCard>

          <EmailCard number={2} title="Your COMPASS login details" when="When added">
            <p className="text-sm text-slate-500">
              Username, password, and the 5 questions to answer by {form.manual_cutoff_day} days before joining (set under Pairing).
            </p>
          </EmailCard>

          <EmailCard number={3} title="Get to know United Group" when={`${COMPANY_DAYS} days before`}>
            <div className="grid gap-4">
              <LinkList
                title="Our story videos"
                hint="One video shows as a Watch our story button; several show as a list, each by its name."
                namePlaceholder="e.g. Our journey"
                links={form.story_video_links}
                onChange={(story_video_links) => update({ story_video_links })}
              />
              <LinkList
                title="Pre-joining handbook"
                hint="One link shows as a button; several show as a list, each by its name. E.g. PDFs on SharePoint."
                namePlaceholder="e.g. Code of conduct"
                links={form.handbook_links}
                onChange={(handbook_links) => update({ handbook_links })}
              />
              <LinkList
                title="LinkedIn pages"
                hint='"You can also follow us on LinkedIn (…)". The name is optional.'
                namePlaceholder="e.g. United Group"
                links={form.linkedin_links}
                onChange={(linkedin_links) => update({ linkedin_links })}
              />
              <LinkList
                title="Instagram pages"
                hint="Shown next to LinkedIn. The name is optional."
                namePlaceholder="e.g. Life at United"
                links={form.instagram_links}
                onChange={(instagram_links) => update({ instagram_links })}
              />
            </div>
          </EmailCard>

          <EmailCard number={4} title="Everything you need for Day 1" when={`${DAY_ONE_DAYS} days before`}>
            <div className="mb-4 rounded-md border border-slate-200 bg-slate-50 p-3 sm:p-4">
              <div className="mb-3 text-sm font-medium text-slate-700">Office by location</div>
              <div className="grid gap-4 sm:grid-cols-[11rem_1fr]">
                <Field label="Location">
                  <select className={inputCls} value={location} onChange={(e) => setOfficeAt(e.target.value)}>
                    {locations.map((l) => (
                      <option key={l} value={l}>{l}{form.office_details[l]?.address ? '' : ' (not set)'}</option>
                    ))}
                  </select>
                </Field>
                <div className="grid gap-4">
                  <Field label={`Office address, ${location}`}>
                    <input className={inputCls} value={office.address ?? ''} onChange={(e) => setOffice({ address: e.target.value })} />
                  </Field>
                  <Field label={`Map link, ${location}`}>
                    <input className={inputCls} value={office.map_link ?? ''} onChange={(e) => setOffice({ map_link: e.target.value })} />
                  </Field>
                </div>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              {textField('contact_phone', 'Phone for Day 1 changes', '"If anything changes, call us on…"')}
              {textField('dress_code', 'What to wear')}
            </div>
            <p className="mt-3 text-xs text-slate-500">Each joiner's manager and reporting time are on their own page.</p>
          </EmailCard>

          <EmailCard number={5} title="See you tomorrow" when="1 day before">
            <p className="text-sm text-slate-500">Uses the office address above and each joiner's manager and reporting time.</p>
          </EmailCard>
        </ol>
      </section>

      <section className={`mb-4 ${panel}`}>
        <h2 className="mb-1 font-semibold text-slate-700">Departments and locations</h2>
        <p className="mb-3 text-sm text-slate-500">
          Joiners and buddies are given one of each from these lists, so the match always compares the same
          spelling. One per line. One that people still have cannot be removed.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Departments">
            <textarea className={inputCls} rows={8} value={form.departments.join('\n')} onChange={(e) => update({ departments: e.target.value.split('\n') })} />
          </Field>
          <Field label="Locations">
            <textarea className={inputCls} rows={8} value={form.locations.join('\n')} onChange={(e) => update({ locations: e.target.value.split('\n') })} />
          </Field>
        </div>
      </section>

      <section className={`mb-4 ${panel}`}>
        <h2 className="mb-3 font-semibold text-slate-700">Welcome texts</h2>
        <div className="grid gap-4">
          <Field label="Joiner">
            <textarea className={inputCls} rows={3} value={form.joiner_intro} onChange={(e) => update({ joiner_intro: e.target.value })} />
          </Field>
          <Field label="Buddy">
            <textarea className={inputCls} rows={3} value={form.buddy_intro} onChange={(e) => update({ buddy_intro: e.target.value })} />
          </Field>
        </div>
      </section>

      <details className={`mb-4 ${panel}`}>
        <summary className="cursor-pointer font-semibold text-slate-700">Advanced matching rules</summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">{ADVANCED.map(numberField)}</div>
      </details>

      {/* Always in reach: pinned to the bottom of the screen, on phones and laptops. */}
      <div className="fixed inset-x-0 bottom-0 z-10 border-t border-slate-200 bg-white/95 p-3 backdrop-blur sm:sticky sm:bottom-4 sm:flex sm:items-center sm:justify-between sm:gap-4 sm:rounded-lg sm:border sm:px-4 sm:shadow-[0_4px_12px_rgba(15,27,45,0.08)]">
        <span className="hidden text-sm text-slate-500 sm:block">{saved ? 'All changes saved.' : 'Changes apply once you save.'}</span>
        <button className={`${primary} w-full sm:w-auto`} disabled={busy} onClick={save}>
          {busy ? 'Saving…' : 'Save settings'}
        </button>
      </div>
      <p className="mt-6 text-xs text-slate-400">
        Question wording is versioned in the Django admin under Question sets. An answered set is locked.
      </p>
    </div>
  )
}
