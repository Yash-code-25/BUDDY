COMPASS BUDDY PROGRAM INSIDE THE LMS — LEARNERS, SIGN-UP, SIDEBAR

STRICT RULES
- Do NOT change the login/sign-up page design, the Dealer section, courses, the admin COMPASS menu
  (it already shows COMPASS in an iframe and works) or any other module. Only what is listed below.
- COMPASS is a separate app. The LMS talks to it ONLY from the LMS backend (FastAPI), never from the
  browser. Its API is described below; do not invent other endpoints.
- Run a small test only and delete the test data afterwards.

────────────────────────────────────────
0. SETTINGS (backend environment variables, never sent to the browser)
────────────────────────────────────────
COMPASS_URL      = https://https://buddy-five-murex.vercel.app
COMPASS_API_KEY  = 5xUA9oZO0zNsDgiVfXk23hTWbSGaqcwMYnEKP41rQIFdtJHu
COMPASS_SSO_SECRET = dlFox48XZ5sASV3RkTKLEjWtMr2nYIyqNebcP6h0QaOf1HmJ
Every COMPASS API call sends:  Authorization: Bearer <COMPASS_API_KEY>, JSON body.
COMPASS errors come back as {"error": "..."} with status 400/403/404/409.

────────────────────────────────────────
1. LEARNER RECORD — new fields
────────────────────────────────────────
compass_role: "none" | "buddy" | "joinee"   (a joinee can later also be made a buddy: store
                                             is_buddy and is_joinee as two booleans)
candidate_id, employee_id, date_of_joining (date), location, designation, manager_name, reporting_time
has_password (false for an account the admin pre-added and the person has not claimed yet)

────────────────────────────────────────
2. ADD LEARNER FORM (Learners → Add Learner) — keep the existing fields and design, add:
────────────────────────────────────────
- Department: becomes a drop-down filled from  GET {COMPASS_URL}/api/lms/options/  → "departments".
- New segmented control "COMPASS role": None | Buddy | Joinee (default None).
- Buddy shows: Employee ID*, Location* (drop-down from options → "locations"), Designation.
- Joinee shows: Candidate ID*, Date of joining*, Location*, Designation, Reporting manager, Reporting time.
  For a joinee the Email label becomes "Personal email" (any domain allowed here).
- Brand access stays as it is.

On Add:
1. Validate the form.
2. Call COMPASS (below). If COMPASS returns an error, show its "error" text in the form and DO NOT
   save the learner.
3. If COMPASS succeeds, save the learner with has_password = false (no password is set by the admin).

  Buddy  → POST {COMPASS_URL}/api/lms/buddies/
           {"lms_user_id", "employee_id", "name", "email", "department", "location", "brand", "designation"}
  Joinee → POST {COMPASS_URL}/api/lms/joiners/
           {"lms_user_id", "candidate_id", "name", "personal_email", "department", "location", "brand",
            "designation", "date_of_joining" (YYYY-MM-DD), "manager_name", "reporting_time"}
  brand = "UniVicoustic", "Unitile" or "Both" (the selected brand access).
  lms_user_id = the learner's own id in the LMS (create the id first, save only after COMPASS succeeds).
  COMPASS answers {"result": "created" | "linked" | "already_linked", ...}. "linked" means the person
  was already in COMPASS (an existing buddy) — show "Linked to the existing COMPASS buddy".

CSV/Excel import: add the optional columns compass_role, employee_id, candidate_id, date_of_joining,
location, designation, manager_name, reporting_time. Each row with a role calls COMPASS the same way;
a row COMPASS refuses is listed in the import result with its error and is not saved.
A row whose email already belongs to a learner UPDATES that learner (turns on the role) instead of
creating a second learner. (This is how the existing COMPASS buddies are brought in: COMPASS gives
a ready file with compass_role = buddy.)

────────────────────────────────────────
3. LEARNER PROFILE (admin view of one learner)
────────────────────────────────────────
- "Buddy" switch:
  ON  → POST /api/lms/buddies/ (as above; needs employee ID and location — ask for them if missing).
  OFF → PATCH /api/lms/buddies/{lms_user_id}/  {"in_pool": false}.
        If COMPASS returns 409, show: "This buddy has an active joinee. Change the joinee's buddy first."
- Editing name / department / location / designation of a buddy or joinee also sends
  PATCH /api/lms/buddies/{id}/ or /api/lms/joiners/{id}/ with only the changed fields.
- Joinee only: button "Switch to company email" → asks Company email (must end with @united-group.in)
  and Employee ID → PATCH /api/lms/joiners/{lms_user_id}/ {"company_email", "employee_id"} → on success
  change the learner's sign-in email to the company email. The password stays the same.
- Only Super Admin and the brand admin of the learner's brand can do these.

────────────────────────────────────────
4. COURSE ACCESS RULE
────────────────────────────────────────
A learner with is_joinee = true has NO course access before date_of_joining. From that date on, course
access is automatic (no admin action). Enforce it in the backend course APIs, not only by hiding menus.
Every other learner works exactly as today.

────────────────────────────────────────
5. SIGN-UP RULE (Learner → Sign up) — design unchanged
────────────────────────────────────────
Sign-up is allowed when the email ends with @united-group.in OR the email belongs to a learner the
admin pre-added (has_password = false).
- Pre-added JOINEE: sign-up also asks "Candidate ID". It must match the learner's candidate_id
  (case-insensitive), else show "The candidate ID does not match. Use the one from your COMPASS email."
  On success set their password and has_password = true.
- Pre-added buddy / normal learner: sign-up sets their password and has_password = true.
- Email already has a password: "An account already exists. Please sign in."
- Any other email: refused as today.

────────────────────────────────────────
6. LEARNER SIDEBAR — COMPASS items
────────────────────────────────────────
On sign-in (and when the sidebar loads), the backend calls GET /api/lms/people/{lms_user_id}/ and
returns to the browser only which items to show:
- "My joining"     when response.joiner is not null (stays after the induction ends, as a record)
- "Buddy profile"  when response.buddy is not null and buddy.pool_status != "REMOVED"
- "My Joinee"      when response.buddy.active_joinees is not empty
A joinee before date_of_joining sees ONLY "My joining" (no courses, see section 4).

Each item opens a page that shows COMPASS in a full-height iframe. The iframe src comes from a new
LMS backend endpoint GET /api/compass/link?role=joiner|buddy that checks the signed-in learner has
that role and returns a fresh link (make a new one every time the page opens):

  import base64, hashlib, hmac, json, time
  def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
  def compass_link(lms_user_id, role):
      part = b64(json.dumps({"sub": lms_user_id, "role": role, "exp": int(time.time()) + 60},
                            separators=(",", ":")).encode())
      sig = b64(hmac.new(COMPASS_SSO_SECRET.encode(), part.encode(), hashlib.sha256).digest())
      return f"{COMPASS_URL}/api/lms/sso/?token={part}.{sig}"

"My joining" uses role=joiner; "Buddy profile" uses role=buddy; "My Joinee" uses role=buddy and
adds "&tab=joiners" to the end of the link.
If the iframe shows "This link has expired", reload the page to get a new link.

────────────────────────────────────────
7. TEST (small, delete the data after)
────────────────────────────────────────
- Use only emails ending in @test.com for test people (COMPASS never emails that domain), and
  candidate/employee IDs starting with TEST-.
- Add a test joinee (personal email, joining date in 10 days) → COMPASS returns "created".
- Sign up as that joinee with the candidate ID → sidebar shows only "My joining", COMPASS opens inside.
- Wrong candidate ID → refused. Random gmail not pre-added → refused.
- Add a test buddy → "Buddy profile" opens COMPASS. Turn Buddy off → works (no joinee).
- Switch the joinee to a company email → sign in with the new email and the same password works.
- Course pages are blocked for the joinee before the joining date.
- Delete the test learners afterwards (in COMPASS they stay; tell me their candidate/employee IDs).
