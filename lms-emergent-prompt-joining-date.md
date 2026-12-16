CHANGE: Joining date changes for joinees (LMS Learners)

Change only what is below. Don't change any other page, field, menu, design or permission.

HR can now change a joinee's joining date in Learners, later or earlier, until the joinee joins. COMPASS moves the buddy dates and emails the joinee itself; the LMS only needs to do this:

1. When HR edits a joinee's joining date in Learners, the LMS server sends it to COMPASS as today:
     PATCH {COMPASS_URL}/api/lms/joiners/<lms_user_id>/   body {"date_of_joining": "YYYY-MM-DD"}
   (with the usual Authorization: Bearer COMPASS_API_KEY).

2. Save the new date in the LMS ONLY if COMPASS answers 200.
   If COMPASS answers 400, do NOT save it: keep the old date and show HR COMPASS's message in a red notice, e.g.
     "The new joining date must be after today."
     "The joining date cannot change: this joiner has already joined."
   The LMS and COMPASS must always have the same joining date.

3. The joinee's course access (learner portal) opens on the joining date saved in the LMS. Make sure it uses the latest saved date, so a postponed date opens it later and an earlier date opens it earlier.

4. In the date picker for a joinee's joining date, don't allow today or a past date.

TEST (preview):
1. A test joinee joining in 30 days: change the date to 50 days ahead → saved, no error. In COMPASS → Joiners → that joinee shows the new date; Audit log shows "joining date changed".
2. Change it to 10 days ahead → saved.
3. Try a date in the past → not saved, the red message shows, the old date stays.
4. The joinee's course access is still locked until the new date.
