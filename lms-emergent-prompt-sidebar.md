CHANGE: Admin sidebar (COMPASS + GroundUp) and automatic COMPASS sign-in for admins

Change only what is below. Don't change any other menu item, page, permission, design, learner page, or the existing learner sign-in links (My joining / Buddy profile / My Joinee). Normal learners never see COMPASS or GroundUp (as today).

────────────────────────────────────────
1. AUTOMATIC COMPASS SIGN-IN FOR ADMINS (no COMPASS username/password)
────────────────────────────────────────
Today an admin opening COMPASS inside the LMS must type a COMPASS username and password. Replace that:
- Every COMPASS and GroundUp menu page opens its iframe at
    {COMPASS_URL}/api/lms/sso/?token=<token>&page=<page>
  instead of a plain COMPASS address.
- <token> is made on the LMS SERVER, exactly like the existing learner sign-in token, with:
    payload {"sub": "<the signed-in admin's email>", "role": "admin", "exp": <now + 60 seconds>}
    signed with COMPASS_SSO_SECRET (same HMAC-SHA256 / base64url format as today).
- Make a token ONLY for Super Admin and brand admin accounts (Unitile, UniVicoustic). Never for learners, trainers, or anyone else. Check the role on the server.
- Make a fresh token each time a COMPASS/GroundUp page is opened (it lasts 60 seconds). Add a small server endpoint the page calls to get the iframe URL; never put COMPASS_SSO_SECRET in the browser.
- COMPASS signs the admin in and opens the page; no COMPASS login page appears.

────────────────────────────────────────
2. SIDEBAR: COMPASS and GroundUp
────────────────────────────────────────
COMPASS (expandable, as today), WITHOUT Induction:
   - Home       → page=home
   - Joiners    → page=joiners
   - Buddies    → page=buddies
   - Clubs      → page=clubs
   - Reports    → page=reports
   - Settings   → page=settings
   - Audit log  → page=audit

NEW: GroundUp (expandable, same style as COMPASS, right below it, with its own icon):
   - Induction setup   → page=induction          (route /admin/groundup/induction-setup)
   - Induction reports → page=induction-reports  (route /admin/groundup/induction-reports)

Remove "Induction" from the COMPASS menu. If /admin/compass/induction is opened (old link), redirect to /admin/groundup/induction-setup.
Who sees COMPASS and GroundUp: Super Admin and brand admins, as today.

────────────────────────────────────────
TEST (preview, then learning.united-group.in after deploying)
────────────────────────────────────────
1. Sign in as Super Admin, click COMPASS → Home: COMPASS opens directly, no COMPASS login page.
2. Every COMPASS item (Home, Joiners, Buddies, Clubs, Reports, Settings, Audit log) and GroundUp item (Induction setup, Induction reports) opens the right page inside, signed in.
3. Same as a brand admin (Unitile and UniVicoustic).
4. COMPASS → Audit log shows "admin signed in lms" entries with the admin's email.
5. COMPASS → Reports shows only the tabs Buddies and Buddy reviews; GroundUp → Induction reports shows Induction feedback and Induction progress.
6. A normal learner, a joinee and a buddy: no COMPASS/GroundUp in their menu; their My joining / Buddy profile / My Joinee still work.
7. In the browser's network tab, COMPASS_SSO_SECRET never appears.
