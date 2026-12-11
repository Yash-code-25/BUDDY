# COMPASS: full analysis and plan for merging it with the LMS

Written 11 Dec 2026, from the code in `D:\Compass` (latest commit e12165a).

## 1. What COMPASS is

COMPASS is United Group's buddy program for new joiners:

1. HR adds joiners and buddies.
2. Both answer the same five-question assessment.
3. The app ranks buddies for each joiner, and a Program admin assigns one.
4. The joiner then follows a 4-week induction plan, ticking off items as they finish them.
5. At the end, the joiner reviews their buddy and the induction.

It also sends all pre-joining emails (welcome, login details, company story, Day 1 details, see you
tomorrow) and groups people into hobby clubs by location.

## 2. Technology

| Part | COMPASS | LMS (Emergent) |
|---|---|---|
| Backend | Python, Django 6.1 + Django REST Framework | Python, FastAPI (Emergent's standard stack) |
| Frontend | React 19, TypeScript, Vite, Tailwind | React |
| Database | PostgreSQL on Supabase (SQLite on a laptop) | Emergent's own database (usually MongoDB) |
| Hosting | Vercel (`vercel.json`), Mumbai region, daily cron at 07:00 IST | Emergent preview / deploy |
| Size | About 13,800 lines (backend + frontend + tests) | — |
| Tests | Backend test suite, about 2,500 lines | — |

The two apps use **different backends and different databases**. That is the most important fact
for any merge.

## 3. Modules (backend apps)

| App | What it does | Key files |
|---|---|---|
| `compass_app` | The core: people, assessment, matching, pairings, induction, clubs, audit | `models.py`, `engine.py` (matching rules, no Django), `matching.py`, `induction.py`, `clubs.py` |
| `hr_portal` | Every admin API: joiners, buddy pool, induction, reports, settings, audit, sign-in | `views.py`, `pool.py`, `induction.py`, `reports.py`, `admin_views.py`, `access.py` |
| `employee_portal` | The joiner and buddy portal API: profile, induction ticks, reviews, interests, attendance | `views.py`, `auth.py`, `credentials.py` |
| `notifications` | All emails, sent once each, plus the daily job | `emails.py`, `prejoining.py`, `jobs.py`, `run_daily` command |
| `feedback` | Buddy review (3 questions) and induction feedback (5 questions) | `models.py`, `questions.py`, `jobs.py` |

## 4. Data (database tables)

| Table | Holds |
|---|---|
| `Employee` (shared base) | name, department, location, **brand**, function, designation, login code, interests |
| `Buddy` | employee ID, email, manager, pool status, active / total joiners, intro |
| `Joiner` | candidate ID, personal email, joining date, COMPASS status, manager name, reporting time, attendance confirmed |
| `QuestionSet`, `Question` | the five assessment questions, versioned and locked once used |
| `Response` | each person's answers |
| `MatchRun` | a snapshot of every match: candidates, scores, tiers, flags |
| `Pairing` | joiner ↔ buddy, who assigned it, override reason, 30-day start and end, status |
| `InductionItem`, `InductionTick` | the common Day 1 and each joiner's own 4-week plan; what they ticked |
| `Feedback`, `InductionFeedback` | the end-of-induction reviews |
| `Notification` | every email sent (also stops duplicates) |
| `AuditLog` | every admin change, with before and after |
| `Settings` | one row: match thresholds, departments, locations, email content, review questions |

**Brand already exists** on every joiner and buddy (`Employee.brand`), but it is free text. To match
the LMS brand scoping, it should be limited to `UniVicoustic` / `Unitile` (and possibly `United Group`).

## 5. Screens

**Admin (`/hr`)**: Home, Joiners, Joiner detail (match review + assign), Buddies, Buddy detail,
Induction, Induction plan per joiner, Clubs, Reports, Settings, Audit log.

**Joiner and buddy portal (`/portal`)**: profile, the five questions (`/assess/...`), interests,
the 4-week plan (the joiner ticks; the buddy sees it read-only), "Yes, I'll be there", reviews.

**One login page (`/login`)** for everyone.

## 6. Who signs in, and how

| Who | Signs in with | Stored as |
|---|---|---|
| Superuser / Program admin | username + password | a Django user with **Staff status** |
| Joiner | candidate ID (e.g. `C005`) + 8-character code from email | a `Joiner` row (not a Django user) |
| Buddy | employee ID (e.g. `E005`) + 8-character code from email | a `Buddy` row (not a Django user) |

- Every Program admin can do everything; COMPASS has **no roles and no brand scoping** for admins.
- Sign-in is limited to 10 attempts a minute.
- Login state is a Django session cookie.

## 7. How it is connected to the LMS today

The LMS sidebar's **COMPASS** item shows the COMPASS site **inside an iframe**:

- COMPASS allows only the LMS address to frame it (`EMBED_ORIGINS` in `backend/config/settings.py:55`,
  plus the `Content-Security-Policy` header in `vercel.json`).
- Inside a frame, COMPASS hides its own sidebar, so the LMS menu takes its place (`frontend/src/hr/HrLayout.tsx`).
- Sign-in cookies use `SameSite=None` so the browser sends them inside the frame.

**What is not connected:**
- **There is no shared login.** A user signs in to the LMS and then, separately, to COMPASS inside the frame.
  LMS roles (Super Admin, brand admin) mean nothing to COMPASS.
- **There is no shared data.** A joiner in COMPASS and a learner in the LMS are separate records.
- **Browser risk:** browsers increasingly block cookies inside iframes from another site
  (third-party cookies). Safari already does. Then COMPASS cannot keep the user signed in inside the
  LMS, and the login page shows again and again.

## 8. Merge options

### Option A: Keep two apps, connect them properly (recommended)

COMPASS stays a Django app, and you add:

1. **Single sign-on.** When an LMS admin opens COMPASS, the LMS sends a short-lived signed token
   (for example a JWT with email, role and brand, signed with a shared secret). COMPASS checks it and
   signs the user in as a Program admin. Nobody types a second password.
2. **Role mapping.** LMS Super Admin → full COMPASS admin. LMS brand admin → per your decision, either
   no access or COMPASS filtered to their brand (COMPASS would need an admin brand field and filtering
   in `hr_portal`).
3. **Same domain.** Put both apps under one company domain (for example `lms.united-group.in` and
   `compass.united-group.in`), or put COMPASS under `/compass` on the LMS domain. Then the iframe
   cookie problem in section 7 goes away.
4. **Data links (optional):**
   - When COMPASS adds a joiner, create their LMS learner with the right brand (or the reverse).
   - Add the LMS induction courses to the joiner's 4-week plan, ticked automatically when they finish
     the course in the LMS.
   - Joiners and buddies sign in to their portal through the LMS learner login.

- **Effort:** medium. Small changes on the COMPASS side (a token sign-in endpoint and role mapping);
  one prompt on the Emergent side.
- **Risk:** low. Nothing that works today is rewritten.

### Option B: Rebuild COMPASS inside the Emergent LMS

Port every model, the matching engine, the emails, the daily job and all screens to FastAPI + React
inside the LMS.

- **Effort:** high. About 13,800 lines to rebuild, and the data has to move from PostgreSQL to the
  LMS database.
- **Risk:** high.
  - The matching engine and email schedule have subtle rules that are already tested here; Emergent
    would have to re-create them from a description.
  - The tests do not carry over.
- **Upside:** one app, one login, one database. Brand scoping works the same way as the rest of the LMS.

### Option C: Move the LMS into this codebase

Not realistic: the LMS is built and hosted in Emergent, so it cannot move into this Django codebase.

## 9. Recommendation

Go with **Option A**, in this order:

1. Move both apps onto company domains (fixes the cookie risk).
2. Add LMS → COMPASS single sign-on for admins, with role mapping.
3. Standardise the `brand` values; decide whether brand admins get COMPASS.
4. Connect the data later (joiner ↔ learner, induction courses), when the sign-in works.

## 10. Things to fix before going live (found during this review)

- `DEBUG` defaults to **True** when `DJANGO_DEBUG` is not set (`settings.py`). If the live server misses
  the variable, demo sign-in (one-click login as anyone) turns on. Make the default `False` for live, or
  check that Vercel has `DJANGO_DEBUG=False`.
- `SECRET_KEY` falls back to a key that is written in the code. Set `DJANGO_SECRET_KEY` on Vercel.
- `vercel.json` hard-codes the Emergent **preview** address as the only allowed frame parent. Update it
  (and `COMPASS_EMBED_ORIGINS`) when the LMS gets its real address.
- Supabase: Row Level Security is enabled on the live tables (since 9 Dec 2026). Enable it on every
  new table that a merge adds.
- `travel-desk-handoff.md` in this repo belongs to a different app (Travel Desk). Consider moving it out.

## 11. Questions to decide

1. Which merge do you want: **A (connect)** or **B (rebuild inside the LMS)**?
2. Should LMS brand admins get COMPASS (filtered to their brand), or only the Super Admin?
3. Should joiners and buddies keep the COMPASS login, or sign in through the LMS learner login?
4. What are the final addresses (domains) for the LMS and COMPASS?
