# COMPASS ↔ United LMS: API guide

Use this guide when building the LMS side. COMPASS code: `backend/lms/`.

## Setup

COMPASS (Vercel environment variables) and the LMS server both hold the same two secrets.

| Name | Used for |
|---|---|
| `LMS_API_KEY` | The LMS server calling the COMPASS API |
| `LMS_SSO_SECRET` | Signing the links that open a person's COMPASS pages inside the LMS |

- Use two different long random values.
- Keep them on the LMS **server** only, never in the browser.
- Without them, COMPASS refuses every call.

**COMPASS address:** `https://<compass-domain>`, for example the Vercel address.

## Calling the API

Every call comes from the LMS server and sends:

```
Authorization: Bearer <LMS_API_KEY>
Content-Type: application/json
```

- People are found by `lms_user_id`, the LMS learner's own id.
- Errors come back as `{"error": "message"}` with status 400 (bad data), 403 (bad key),
  404 (not found) or 409 (conflict). Show the message to the admin and don't save the learner.

| Method + path | What it does |
|---|---|
| `GET /api/lms/options/` | Lists the departments and locations COMPASS accepts, plus the brands in use. Use them for the Add learner drop-downs. |
| `POST /api/lms/buddies/` | Makes a learner a buddy. Links the existing COMPASS buddy if there is one, otherwise adds a new buddy. |
| `PATCH /api/lms/buddies/<lms_user_id>/` | Changes a buddy's details, or removes them from the pool and adds them back. |
| `POST /api/lms/joiners/` | Makes a learner a joinee. Links the existing joinee with the same candidate id, otherwise adds a new one. |
| `PATCH /api/lms/joiners/<lms_user_id>/` | Changes a joinee's details, including the Day 1 switch to company email. |
| `GET /api/lms/people/<lms_user_id>/` | What COMPASS knows about the learner. Used to build their sidebar. |
| `DELETE /api/lms/people/<lms_user_id>/` | The learner was deleted in the LMS |
| `POST /api/lms/people/<lms_user_id>/sign-in-details/` | Email a new password ("Resend sign-in details") |

### POST /api/lms/buddies/

```json
{"lms_user_id": "L123", "employee_id": "E1042", "name": "Ravi Rao", "email": "ravi.r@united-group.in",
 "department": "Sales", "location": "Mumbai", "brand": "Unitile", "designation": "Manager"}
```

- **Required:** `lms_user_id`, `employee_id`, `name`, `email`, `department`, `location`.
- **Optional:** `brand`, `designation`, `function`, `manager_id`, `intro`.
- **`password`:** the random password the LMS gave the learner's account (at least 8 characters). COMPASS puts it in the email and never saves or logs it. See *Passwords* below.
- **`replace_link`:** see *A link left by a deleted learner* below.

COMPASS looks for the buddy in this order:
1. The same `lms_user_id` → `"result": "already_linked"` (sending it again is harmless).
2. The same `employee_id`, or the only buddy with that `email` → `"result": "linked"`. They keep their answers and history. A removed buddy comes back to the pool.
3. Otherwise a new buddy is added → `"result": "created"`, status 201.

A COMPASS buddy that is already linked to a different learner returns 409, with `"linked_lms_user_id"`: that learner's id.

An existing buddy who is linked (case 2) and sent a `password` gets **"Your COMPASS buddy profile is now in the United LMS"** with their sign-in details. Without a password, linking sends nothing.

### PATCH /api/lms/buddies/<lms_user_id>/

Send only the fields that change. `"in_pool": false` removes the buddy from the pool, and `true` adds them back.

Removing a buddy who has an active joinee returns **409**: "This buddy has an active joinee. Change the joinee's buddy first."

### POST /api/lms/joiners/

```json
{"lms_user_id": "L456", "candidate_id": "C2031", "name": "Priya Shah", "personal_email": "priya@gmail.com",
 "department": "Sales", "location": "Mumbai", "brand": "UniVicoustic", "designation": "Sales executive",
 "date_of_joining": "2027-01-15", "manager_name": "Rahul Kadam", "reporting_time": "09:30"}
```

- **Required:** `lms_user_id`, `candidate_id`, `name`, `personal_email`, `department`, `location`, `date_of_joining` (YYYY-MM-DD).
- **Optional:** `brand`, `designation`, `function`, `reporting_manager_id`, `manager_name`, `reporting_time`, `contact_person`, `directions`.
- **`password`** and **`replace_link`:** as for buddies.

A new joinee gets the COMPASS pre-joining emails, but **not** the COMPASS login details: they sign in to the LMS.

A candidate id that was deleted in COMPASS returns 409. A joiner linked to another learner returns 409 with `"linked_lms_user_id"`, as for buddies.

### PATCH /api/lms/joiners/<lms_user_id>/

Send only the fields that change. **Day 1 switch:**

```json
{"company_email": "priya.s@united-group.in", "employee_id": "E2210"}
```

From then on, COMPASS emails go to the company email.

**Changing the joining date** (later or earlier) works until the joinee joins:

- The new date must be **after today**, and the current date must not have come yet. Otherwise COMPASS answers **400** with a message to show HR ("…must be after today" / "…has already joined"); the LMS must then **not** save the new date.
- COMPASS moves the buddy pairing (Day 1 to Day 30) to the new date (same buddy), clears the attendance confirmation, emails the joinee "Your joining date is now …" once, and sends "See you tomorrow" the day before the latest date. The Audit log records the change.

### GET /api/lms/people/<lms_user_id>/

```json
{"joiner": {"candidate_id": "C2031", "status": "PAIRED", "date_of_joining": "2027-01-15",
            "questions_answered": true, "buddy": {"name": "Ravi Rao", "pairing_status": "ACTIVE", "...": "..."}},
 "buddy":  {"employee_id": "E1042", "pool_status": "ACTIVE", "profile_completed": true,
            "active_joinees": [{"name": "Priya Shah", "candidate_id": "C2031", "...": "..."}]}}
```

Either side can be `null`. Use it to build the learner's sidebar:

| Sidebar item | Show it when |
|---|---|
| **My joining** | `joiner` is not null (also after Day 30, as a read-only record) |
| **Buddy profile** | `buddy` is not null and `pool_status` is not `REMOVED` |
| **My Joinee** | `buddy.active_joinees` is not empty |

### Passwords

The LMS makes the account itself when the admin adds a joinee or buddy, with a random password, and sends that password in the POST. COMPASS emails it in **Your first steps before joining** / **Welcome to Buddy Champions**, so the person signs in straight away; the LMS asks them to choose their own password at the first sign-in. With no `password`, the first email still tells them to sign up (the old way).

### POST /api/lms/people/<lms_user_id>/sign-in-details/

```json
{"password": "Kq7#mP2xRtz"}
```

The LMS reset the learner's password; COMPASS emails **Your United LMS sign-in details** to them (the joiner's email, or the company email after the switch; else the buddy's). Returns `{"sent": true, "to": "<email>"}`. 404 if COMPASS doesn't know the learner. Every call sends a new email.

### DELETE /api/lms/people/<lms_user_id>/

Call it whenever a learner is deleted in the LMS (for any learner: one COMPASS doesn't know returns 200 and does nothing).

- **Joinee:** deleted in COMPASS, exactly like COMPASS's own Delete: gone from the Joiners list, and their buddy, if any, is freed and emailed.
- **Buddy:** unlinked and taken out of the pool. Their answers and history are kept, so adding them again later links them back.
- **A buddy with an active joinee:** 409, "This learner is the buddy of an active joinee…". Don't delete the learner; show the message.

Returns `{"joiner_deleted": true|false, "buddy_removed": true|false}`.

### A link left by a deleted learner

If a learner was deleted before the LMS called DELETE, their COMPASS person stays linked to the old learner id, and adding them again returns 409 with `"linked_lms_user_id"`. If **no learner with that id exists any more** in the LMS, send the same POST again with `"replace_link": true`: COMPASS moves the link to the new learner (recorded in the Audit log). If that learner still exists, show the 409 message: it is a real duplicate.

## Opening a person's COMPASS pages: sign-in links

The LMS server makes a token, and the LMS page shows
`https://<compass-domain>/api/lms/sso/?token=<token>` in an iframe. COMPASS signs the person in and
opens their portal.

**Token** = `base64url(payload) + "." + base64url(HMAC_SHA256(LMS_SSO_SECRET, base64url(payload)))`
(base64url without `=` padding).

- **Payload** = `{"sub": "<lms_user_id>", "role": "joiner" | "buddy", "exp": <unix seconds>}`.
- `exp` must be in the future and **at most 120 seconds ahead**. Make a fresh token every time the page opens.
- `role` picks the record when one learner is both a joinee and a buddy.

### Admins (Super Admin, brand admins)

The same link opens COMPASS's admin pages with no COMPASS password: payload `{"sub": "<the admin's email>", "role": "admin", "exp": ...}`, and `&page=` one of `home`, `joiners`, `buddies`, `clubs`, `reports`, `settings`, `audit`, `induction`, `induction-reports` (anything else opens Home).

- Make admin tokens **only** for Super Admin and brand admins, on the LMS server.
- Every LMS admin is signed in as one shared COMPASS account, **lms-admin**, which COMPASS creates the first time (a Program admin with no password and no Django /admin access). Nothing to set up when an LMS admin is added.
- Each sign-in is in the Audit log ("admin signed in lms") with the admin's email.
- To switch it off: in COMPASS's Django /admin, untick **Active** on the user `lms-admin`. The link then answers 403.
- Anyone with `LMS_SSO_SECRET` can make these links, so keep it on the two servers only.

Python (FastAPI) example for the LMS:

```python
import base64, hashlib, hmac, json, time

def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def compass_link(lms_user_id, role, secret, base):
    part = b64(json.dumps({"sub": lms_user_id, "role": role, "exp": int(time.time()) + 60},
                          separators=(",", ":")).encode())
    sig = b64(hmac.new(secret.encode(), part.encode(), hashlib.sha256).digest())
    return f"{base}/api/lms/sso/?token={part}.{sig}"
```

Answers:
- **302** → opens `/portal`, signed in
- **403** → the link expired or isn't valid
- **404** → no active joinee or buddy for this learner and role

**Opening a section:** add `&tab=` to the link (outside the token).

| LMS item | Role | Tab |
|---|---|---|
| My joining | joiner | none (Home) |
| Buddy profile | buddy | none (Home) |
| My Joinee | buddy | `joiners` |

The joiner tabs are `home`, `buddy`, `induction` and `club`; the buddy tabs are `home`, `joiners` and `club`. Any other value opens Home.

**Inside the LMS, the portal:**
- hides its Sign out button,
- shows "Open this page again from the United LMS" when the session ends, instead of the COMPASS login page,
- after Day 30, shows a joinee's induction as a read-only record: nothing can be ticked.

## Emails for people added from the LMS

These emails never contain a COMPASS username or password; the first one carries the LMS password if the LMS sent it. Every button goes to `<LMS_URL>/login`, where `LMS_URL` is a Vercel variable that defaults to the Emergent preview address.

| Email | What it says |
|---|---|
| **Your first steps before joining** (joinee, when added; replaces "Your COMPASS login details") | Sign in as a Learner with this email and the password the LMS made (or, with no password sent, sign up with the Candidate ID), then answer the 5 questions under My joining |
| **Welcome to Buddy Champions** (new buddy) | Sign in with the email and password, open Buddy profile, answer the questions |
| **Your COMPASS buddy profile is now in the United LMS** (existing buddy linked, with a password) | Everything is kept; sign in with this email and password |
| **Your United LMS sign-in details** (Resend) | The new password |
| **Day 1 details** | "Yes, I'll be there" opens the LMS, under My joining |
| **See you tomorrow** | Adds: keep signing in with this email until HR switches you; don't create a new account |
| **Meet your buddy**, **Your new joinee**, reminders, **Review your buddy** | LMS sign-in button |

- **After the Day 1 switch:** joinee emails go to the company email.
- **Joining-day alert:** the daily job emails the admins a list of LMS joinees starting today who haven't been switched to their company email yet.
- **Send login details:** hidden in COMPASS for LMS-linked people, and refused by the server.

## Bringing in the existing buddies

```
cd backend
python manage.py lms_buddy_report --learners lms_learners.csv --out buddies_for_lms.csv
```

- **Input:** `lms_learners.csv` is the LMS learners export; it needs an `email` column.
- **Output:** `buddies_for_lms.csv` lists every COMPASS buddy not yet linked (removed buddies are left out), in the LMS import format (`compass_role = buddy`), with an `in_lms` column: yes / no / several.
- **Next:** import it in LMS Learners. COMPASS links each buddy it already has by employee ID, so their answers stay.
- **Changes nothing** in COMPASS.

## Going live, in this order

1. Run the migration `compass_app 0020_lms_link` on the live Supabase database. The new code reads the new columns, so it must run first.
2. In Vercel, set `LMS_API_KEY`, `LMS_SSO_SECRET` and `LMS_URL`.
3. Push the code.
4. Give the LMS the address and the two secrets, and send the Emergent prompt.
