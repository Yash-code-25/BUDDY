CHANGE: Joinee and buddy accounts with a password, and deleting learners also updates COMPASS

STRICT RULES
- Change only what is written below. Don't change any other page, permission, design, course, or the login page's look.
- Normal learners (COMPASS role None) work exactly as today, including self sign-up.
- Keep COMPASS_API_KEY / COMPASS_SSO_SECRET on the server only; never send them or a password to the browser except where said below.
- Every COMPASS call uses the existing settings: COMPASS_URL, Authorization: Bearer <COMPASS_API_KEY>, JSON body. COMPASS errors come back as {"error": "..."}.

────────────────────────────────────────
1. ADD LEARNER WITH COMPASS ROLE JOINEE OR BUDDY: CREATE THE ACCOUNT WITH A PASSWORD
────────────────────────────────────────
When an admin adds a learner (form or CSV import) with COMPASS role Joinee or Buddy:
1. Generate a random password on the server: 12 characters, upper + lower + digits (no confusing characters like 0/O, 1/l/I).
2. Create the learner account with that password (hashed, as today), active at once. Set a flag must_change_password = true.
3. In the existing COMPASS call (POST /api/lms/joiners/ or POST /api/lms/buddies/), add "password": "<the generated password>". COMPASS emails it to the person; it doesn't save it.
4. If COMPASS returns an error, don't create the account (as today) and show the error.
5. After saving, show the admin a dialog ONCE: "Account created. Sign-in email: <email>. Password: <password>. COMPASS has emailed these to the person." with a Copy button. Never show it again, never store it in plain text.
   (This is how the admin gets the password for test people with @test.com emails, who get no email.)
6. CSV import: same, one password per row; don't show the passwords in a list, just "N accounts created, sign-in details emailed".

The joinee no longer signs up. Remove the "Candidate ID" step from Sign up (keep the rule that sign-up accepts only @united-group.in emails or emails already added by an admin; an admin-added email that already has an account must get "You already have an account. Sign in, or ask HR to resend your sign-in details.").

────────────────────────────────────────
2. FIRST SIGN-IN: CHOOSE YOUR OWN PASSWORD
────────────────────────────────────────
When a learner with must_change_password = true signs in, before anything else show "Choose your password" (new password + confirm, at least 8 characters, not the same as the current one). Save it, set must_change_password = false, then continue as normal (a joinee before their joining date goes to My joining).

────────────────────────────────────────
3. RESEND SIGN-IN DETAILS
────────────────────────────────────────
On the learner profile (admins only), for learners with COMPASS role Joinee or Buddy, add a button "Resend sign-in details":
1. Confirm: "This sets a new password and emails it to <email>. The old password stops working."
2. Generate a new random password, save it (hashed), set must_change_password = true.
3. Call POST {COMPASS_URL}/api/lms/people/<learner id>/sign-in-details/ with {"password": "<new password>"}.
4. Show the new password once (as in 1.5) and "Emailed to <the 'to' from COMPASS's reply>".
For normal learners keep the existing password reset as it is.

────────────────────────────────────────
4. DELETING A LEARNER ALSO UPDATES COMPASS
────────────────────────────────────────
When an admin deletes a learner (any learner):
1. FIRST call DELETE {COMPASS_URL}/api/lms/people/<learner id>/.
2. If COMPASS returns 409 (the learner is the buddy of an active joinee), DON'T delete the learner; show COMPASS's error message.
3. If COMPASS returns 200, delete the learner as today.
4. If COMPASS can't be reached, don't delete; show "COMPASS could not be updated. Try again."
COMPASS then removes a joinee from its Joiners list (and frees their buddy), or takes a buddy out of the pool while keeping their history, so adding them again later works.

────────────────────────────────────────
5. ADDING SOMEONE WHO WAS DELETED BEFORE THIS CHANGE
────────────────────────────────────────
If POST /api/lms/joiners/ or /api/lms/buddies/ returns 409 with "linked_lms_user_id":
- If NO learner with that id exists in the LMS any more: send the same POST again with "replace_link": true (and the same password). COMPASS moves the link to the new learner. Treat its reply as success.
- If that learner still exists: show the 409 error (it's a real duplicate) and don't create the account.

────────────────────────────────────────
TEST (use @test.com emails and TEST- ids only)
────────────────────────────────────────
1. Add learner, role Joinee, joinee1@test.com, candidate TEST-C10, joining date in 10 days: the password dialog shows once; sign in with it (no sign-up) → "Choose your password" → then only My joining shows.
2. Add learner, role Buddy, buddy10@test.com, TEST-E10: same, sign in → choose password → Buddy profile shows.
3. Resend sign-in details for joinee1@test.com: the old password no longer works, the new one does, then asks to choose a password.
4. Delete joinee1@test.com: COMPASS → Joiners no longer lists TEST-C10.
5. Delete buddy10@test.com, then add buddy10@test.com again as Buddy with TEST-E10: no "already present" error; COMPASS → Buddies shows TEST-E10 linked again.
6. Pair a test joinee with a test buddy in COMPASS, then try to delete the buddy learner: refused with COMPASS's message, learner not deleted.
7. A normal learner (role None): sign-up, sign-in and delete work as before.
