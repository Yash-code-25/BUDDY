CHANGE: Admin sidebar: split the COMPASS menu into COMPASS and GroundUp

Change only the admin sidebar's COMPASS menu as below. Don't change any other menu item, page, permission, design or learner page. Every page still opens COMPASS in the same iframe, built from COMPASS_URL (no hard-coded addresses).

1. COMPASS (expandable, as today), WITHOUT Induction:
   - Home      → {COMPASS_URL}/hr
   - Joiners   → {COMPASS_URL}/hr/joiners
   - Buddies   → {COMPASS_URL}/hr/buddies
   - Clubs     → {COMPASS_URL}/hr/clubs
   - Reports   → {COMPASS_URL}/hr/reports
   - Settings  → {COMPASS_URL}/hr/settings
   - Audit log → {COMPASS_URL}/hr/audit

2. NEW: GroundUp (expandable, same style as COMPASS, placed right below it, with its own icon):
   - Induction setup   → {COMPASS_URL}/hr/induction
   - Induction reports → {COMPASS_URL}/hr/induction-reports
   Routes: /admin/groundup/induction-setup and /admin/groundup/induction-reports.

3. Remove "Induction" from the COMPASS menu. If /admin/compass/induction is opened (old link), redirect to /admin/groundup/induction-setup.

4. Who sees it: the same admins who see COMPASS today. The active item is highlighted as today.

Test on the preview, then on learning.united-group.in after deploying:
- COMPASS menu shows Home, Joiners, Buddies, Clubs, Reports, Settings, Audit log (no Induction); each opens inside the page.
- GroundUp menu shows Induction setup (the induction page with Day 1 and the joiners' plans) and Induction reports (tabs Induction feedback and Induction progress); both open inside the page.
- COMPASS → Reports shows only the tabs Buddies and Buddy reviews.
