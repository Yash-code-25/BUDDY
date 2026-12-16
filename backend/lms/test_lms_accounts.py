"""The LMS makes each joiner's and buddy's account with a password (COMPASS emails it, never keeps it),
tells COMPASS when a learner is deleted, and can move a link left behind by a deleted learner."""
from datetime import date, timedelta

from django.core import mail

from compass_app.models import AuditLog, Buddy, Joiner, Pairing, Response
from notifications.models import Notification

from .test_lms import LmsBase, buddy_row, joiner_row

PASSWORD = "Kq7mP2xRtz"


def body(message):
    return message.body


def pair(joiner, buddy, **extra):
    start, end = Pairing.dates_for(joiner)
    return Pairing.objects.create(joiner=joiner, buddy=buddy, source=Pairing.Source.SYSTEM,
                                  start_date=start, end_date=end, **extra)


class PasswordTests(LmsBase):
    def test_new_joiner_is_emailed_the_password_and_no_sign_up(self):
        r = self.post("/api/lms/joiners/", joiner_row(password=PASSWORD))
        self.assertEqual(r.status_code, 201, r.data)
        first_steps = next(m for m in mail.outbox if m.subject == "Your first steps before joining")
        self.assertIn(PASSWORD, body(first_steps))
        self.assertIn("priya@gmail.com", body(first_steps))
        self.assertNotIn("Sign up", body(first_steps))
        self.assertIn("choose your own password", body(first_steps))

    def test_password_is_never_saved_or_logged(self):
        self.post("/api/lms/joiners/", joiner_row(password=PASSWORD))
        j = Joiner.objects.get(lms_user_id="L-J1")
        self.assertEqual(j.password, "")
        for entry in AuditLog.objects.all():
            self.assertNotIn(PASSWORD, str(entry.before) + str(entry.after))
        for n in Notification.objects.all():
            self.assertNotIn(PASSWORD, str(n.__dict__))

    def test_new_buddy_is_emailed_the_password(self):
        self.post("/api/lms/buddies/", buddy_row(password=PASSWORD))
        [m] = mail.outbox
        self.assertEqual(m.subject, "Welcome to Buddy Champions")
        self.assertIn(PASSWORD, body(m))

    def test_without_a_password_the_first_email_still_says_sign_up(self):
        self.post("/api/lms/joiners/", joiner_row())
        first_steps = next(m for m in mail.outbox if m.subject == "Your first steps before joining")
        self.assertIn("Sign up", body(first_steps))
        self.assertIn("C900", body(first_steps))

    def test_short_password_is_refused_and_nothing_is_added(self):
        r = self.post("/api/lms/joiners/", joiner_row(password="short"))
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Joiner.all_objects.filter(lms_user_id="L-J1").exists())

    def test_existing_buddy_linked_with_a_password_is_told_the_programme_moved(self):
        old = Buddy.objects.create(name="Ravi Rao", employee_id="E900", email="ravi@united-group.in",
                                   department="Sales", location="Mumbai", pool_status=Buddy.PoolStatus.ACTIVE)
        Response.submitted(old, self.qs, [3, 3, 3, 3, 3]).save()
        r = self.post("/api/lms/buddies/", buddy_row(password=PASSWORD))
        self.assertEqual(r.data["result"], "linked")
        [m] = mail.outbox
        self.assertEqual(m.subject, "Your COMPASS buddy profile is now in the United LMS")
        self.assertIn(PASSWORD, body(m))

    def test_existing_buddy_linked_without_a_password_gets_no_email(self):
        Buddy.objects.create(name="Ravi Rao", employee_id="E900", email="ravi@united-group.in",
                             department="Sales", location="Mumbai")
        self.post("/api/lms/buddies/", buddy_row())
        self.assertEqual(mail.outbox, [])


class ResendTests(LmsBase):
    def test_resend_emails_the_new_password_every_time(self):
        self.post("/api/lms/joiners/", joiner_row(password=PASSWORD))
        mail.outbox.clear()
        for new in ("NewPass-111", "NewPass-222"):
            r = self.post("/api/lms/people/L-J1/sign-in-details/", {"password": new})
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(r.data["to"], "priya@gmail.com")
        self.assertEqual([m.subject for m in mail.outbox], ["Your United LMS sign-in details"] * 2)
        self.assertIn("NewPass-222", body(mail.outbox[1]))

    def test_resend_goes_to_the_company_email_after_the_switch(self):
        self.post("/api/lms/joiners/", joiner_row())
        self.patch("/api/lms/joiners/L-J1/", {"company_email": "priya.shah@united-group.in", "employee_id": "E1"})
        r = self.post("/api/lms/people/L-J1/sign-in-details/", {"password": "NewPass-111"})
        self.assertEqual(r.data["to"], "priya.shah@united-group.in")

    def test_resend_for_a_buddy(self):
        self.post("/api/lms/buddies/", buddy_row())
        mail.outbox.clear()
        self.post("/api/lms/people/L-B1/sign-in-details/", {"password": "NewPass-111"})
        self.assertEqual(mail.outbox[0].to, ["ravi@united-group.in"])

    def test_resend_needs_a_password_and_a_known_learner(self):
        self.assertEqual(self.post("/api/lms/people/NOPE/sign-in-details/", {"password": "NewPass-111"})
                         .status_code, 404)
        self.post("/api/lms/joiners/", joiner_row())
        self.assertEqual(self.post("/api/lms/people/L-J1/sign-in-details/", {}).status_code, 400)

    def test_resend_needs_the_key(self):
        r = self.client.post("/api/lms/people/L-J1/sign-in-details/", {"password": "NewPass-111"}, format="json")
        self.assertEqual(r.status_code, 403)


class DeleteTests(LmsBase):
    def delete(self, lms_id):
        from .test_lms import AUTH
        return self.client.delete(f"/api/lms/people/{lms_id}/", **AUTH)

    def test_deleting_a_joinee_learner_deletes_the_joiner_in_compass(self):
        self.post("/api/lms/joiners/", joiner_row())
        r = self.delete("L-J1")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["joiner_deleted"])
        j = Joiner.all_objects.get(candidate_id="C900")
        self.assertEqual(j.compass_status, Joiner.Status.DELETED)
        self.assertIsNone(j.lms_user_id)
        self.assertFalse(Joiner.objects.filter(candidate_id="C900").exists())  # gone from the list
        self.assertTrue(AuditLog.objects.filter(action="joiner_deleted_lms").exists())

    def test_deleting_a_paired_joinee_frees_and_tells_the_buddy(self):
        self.post("/api/lms/joiners/", joiner_row())
        j = Joiner.objects.get(lms_user_id="L-J1")
        b = Buddy.objects.create(name="Ravi", employee_id="E1", email="ravi@united-group.in", department="Sales",
                                 location="Mumbai", active_joiners=1, total_joiners_buddied=1)
        p = pair(j, b)
        mail.outbox.clear()
        self.delete("L-J1")
        p.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual(p.status, Pairing.Status.CANCELLED)
        self.assertEqual(b.active_joiners, 0)
        self.assertEqual([m.to for m in mail.outbox], [["ravi@united-group.in"]])

    def test_deleting_a_buddy_learner_unlinks_and_keeps_their_answers(self):
        self.post("/api/lms/buddies/", buddy_row())
        b = Buddy.objects.get(lms_user_id="L-B1")
        Response.submitted(b, self.qs, [3, 3, 3, 3, 3]).save()
        r = self.delete("L-B1")
        self.assertTrue(r.data["buddy_removed"])
        b.refresh_from_db()
        self.assertIsNone(b.lms_user_id)
        self.assertEqual(b.pool_status, Buddy.PoolStatus.REMOVED)
        self.assertTrue(Response.objects.filter(buddy=b).exists())

    def test_deleted_buddy_added_again_links_back_with_no_conflict(self):
        """The reported problem: delete the buddy learner, add them again, "already present"."""
        self.post("/api/lms/buddies/", buddy_row())
        b = Buddy.objects.get(lms_user_id="L-B1")
        Response.submitted(b, self.qs, [3, 3, 3, 3, 3]).save()
        self.delete("L-B1")
        r = self.post("/api/lms/buddies/", buddy_row(lms_user_id="L-B2"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["result"], "linked")
        b.refresh_from_db()
        self.assertEqual(b.lms_user_id, "L-B2")
        self.assertEqual(b.pool_status, Buddy.PoolStatus.ACTIVE)  # profile done: back in the pool

    def test_buddy_with_an_active_joinee_cannot_be_deleted(self):
        self.post("/api/lms/buddies/", buddy_row())
        b = Buddy.objects.get(lms_user_id="L-B1")
        j = Joiner.objects.create(name="J", candidate_id="C1", personal_email="j@x.com", department="Sales",
                                  location="Mumbai", date_of_joining=date.today())
        pair(j, b)
        r = self.delete("L-B1")
        self.assertEqual(r.status_code, 409)
        b.refresh_from_db()
        self.assertEqual(b.lms_user_id, "L-B1")

    def test_deleting_a_normal_learner_is_fine(self):
        r = self.delete("NOT-IN-COMPASS")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, {"joiner_deleted": False, "buddy_removed": False})


class RelinkTests(LmsBase):
    """Learners deleted in the LMS before it told COMPASS left their link behind."""

    def setUp(self):
        super().setUp()
        self.old = Buddy.objects.create(name="Ravi Rao", employee_id="E900", email="ravi@united-group.in",
                                        department="Sales", location="Mumbai", lms_user_id="L-GONE")

    def test_conflict_says_which_learner_holds_the_link(self):
        r = self.post("/api/lms/buddies/", buddy_row(lms_user_id="L-NEW"))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["linked_lms_user_id"], "L-GONE")

    def test_replace_link_moves_it_to_the_new_learner(self):
        r = self.post("/api/lms/buddies/", buddy_row(lms_user_id="L-NEW", replace_link=True, password=PASSWORD))
        self.assertEqual(r.status_code, 200, r.data)
        self.old.refresh_from_db()
        self.assertEqual(self.old.lms_user_id, "L-NEW")
        self.assertTrue(AuditLog.objects.filter(action="buddy_relinked_lms").exists())
        self.assertIn(PASSWORD, body(mail.outbox[0]))

    def test_replace_link_for_a_joiner(self):
        Joiner.objects.create(name="Priya", candidate_id="C900", personal_email="priya@gmail.com",
                              department="Sales", location="Mumbai", date_of_joining=date.today(),
                              lms_user_id="L-GONE-J")
        self.assertEqual(self.post("/api/lms/joiners/", joiner_row(lms_user_id="L-NEW-J")).status_code, 409)
        r = self.post("/api/lms/joiners/", joiner_row(lms_user_id="L-NEW-J", replace_link=True))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Joiner.objects.get(candidate_id="C900").lms_user_id, "L-NEW-J")


class CompassDeleteTests(LmsBase):
    """COMPASS's own delete is not for LMS joiners: deleting the learner in the LMS does it."""

    def setUp(self):
        super().setUp()
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_user("pa", is_staff=True))

    def test_an_lms_joiner_cannot_be_deleted_in_compass(self):
        self.post("/api/lms/joiners/", joiner_row())
        j = Joiner.objects.get(lms_user_id="L-J1")
        r = self.client.delete(f"/api/hr/joiners/{j.pk}/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("LMS Learners", str(r.data))
        j.refresh_from_db()
        self.assertNotEqual(j.compass_status, Joiner.Status.DELETED)

    def test_a_joiner_added_in_compass_still_can(self):
        j = Joiner.objects.create(name="Old", candidate_id="C1", personal_email="o@x.com", department="Sales",
                                  location="Mumbai", date_of_joining=date.today())
        self.assertEqual(self.client.delete(f"/api/hr/joiners/{j.pk}/").status_code, 204)


class AdminSsoTests(LmsBase):
    """An LMS admin opens COMPASS's admin pages signed in, with no COMPASS password."""

    def open(self, email="super@united-group.in", page=None, secret=None):
        from .sso import make_token
        from .test_lms import SECRET
        query = {"token": make_token(email, "admin", secret or SECRET)}
        if page:
            query["page"] = page
        return self.client.get("/api/lms/sso/", query)

    def test_admin_is_signed_in_and_lands_on_home(self):
        r = self.open()
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/hr")
        self.assertIn("frame-ancestors", r["Content-Security-Policy"])
        self.assertEqual(self.client.get("/api/hr/auth/me/").status_code, 200)

    def test_the_shared_account_is_made_once_and_has_no_password(self):
        from django.contrib.auth.models import User
        self.open("a@united-group.in")
        self.client.logout()
        self.open("b@united-group.in")  # a new LMS admin: nothing to set up
        [user] = User.objects.filter(username="lms-admin")
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)  # no Django /admin
        self.assertFalse(user.has_usable_password())  # only through the LMS
        self.assertEqual(AuditLog.objects.filter(action="lms_admin_account_created").count(), 1)
        self.assertEqual([e.after["lms_admin"] for e in AuditLog.objects.filter(action="admin_signed_in_lms")
                          .order_by("id")], ["a@united-group.in", "b@united-group.in"])

    def test_the_page_opens_and_unknown_pages_go_home(self):
        self.assertEqual(self.open(page="induction-reports")["Location"], "/hr/induction-reports")
        self.assertEqual(self.open(page="joiners")["Location"], "/hr/joiners")
        self.assertEqual(self.open(page="https://evil.example")["Location"], "/hr")

    def test_a_bad_or_old_pass_signs_nobody_in(self):
        self.assertEqual(self.open(secret="wrong").status_code, 403)
        self.assertEqual(self.client.get("/api/hr/auth/me/").status_code, 403)
        from .sso import make_token
        from .test_lms import SECRET
        old = make_token("super@united-group.in", "admin", SECRET, ttl=-5)
        self.assertEqual(self.client.get("/api/lms/sso/", {"token": old}).status_code, 403)

    def test_it_can_be_switched_off(self):
        from django.contrib.auth.models import User
        self.open()
        self.client.logout()
        User.objects.filter(username="lms-admin").update(is_active=False)
        self.assertEqual(self.open().status_code, 403)
        self.assertEqual(self.client.get("/api/hr/auth/me/").status_code, 403)

    def test_a_learner_pass_never_opens_the_admin_pages(self):
        self.post("/api/lms/joiners/", joiner_row())
        from .sso import make_token
        from .test_lms import SECRET
        self.client.get("/api/lms/sso/", {"token": make_token("L-J1", "joiner", SECRET)})
        self.assertEqual(self.client.get("/api/hr/auth/me/").status_code, 403)

    def test_the_lms_admin_gets_no_admin_alert_emails(self):
        from notifications.emails import admin_recipients
        self.open()
        self.assertNotIn("", admin_recipients())


class JoiningDateTests(LmsBase):
    """HR moves a joinee's date in LMS Learners, later or earlier, until they join."""

    def setUp(self):
        super().setUp()
        self.post("/api/lms/buddies/", buddy_row())
        self.post("/api/lms/joiners/", joiner_row())
        self.joiner = Joiner.objects.get(lms_user_id="L-J1")
        start, end = Pairing.dates_for(self.joiner)
        self.pairing = Pairing.objects.create(joiner=self.joiner, buddy=Buddy.objects.get(lms_user_id="L-B1"),
                                              source=Pairing.Source.MANUAL, start_date=start, end_date=end)
        mail.outbox.clear()

    def move(self, days_from_today):
        day = date.today() + timedelta(days=days_from_today)
        return day, self.patch("/api/lms/joiners/L-J1/", {"date_of_joining": day.isoformat()})

    def test_postponed_moves_the_buddy_pairing_and_tells_the_joinee(self):
        from django.utils import timezone
        Joiner.objects.filter(pk=self.joiner.pk).update(attendance_confirmed_at=timezone.now())
        day, r = self.move(50)
        self.assertEqual(r.status_code, 200)
        self.pairing.refresh_from_db()
        self.joiner.refresh_from_db()
        self.assertEqual((self.pairing.start_date, self.pairing.end_date), Pairing.dates_for(self.joiner))
        self.assertEqual(self.pairing.start_date, day)
        self.assertEqual(self.pairing.buddy.lms_user_id, "L-B1")  # the same buddy
        self.assertIsNone(self.joiner.attendance_confirmed_at)  # they confirm the new date
        [email] = [m for m in mail.outbox if "joining date is now" in m.subject]
        self.assertEqual(email.to, ["priya@gmail.com"])
        self.assertIn(f"{day.day} {day:%B %Y}", email.body)
        log = AuditLog.objects.get(action="joining_date_changed")
        self.assertEqual(log.after["date_of_joining"], day.isoformat())

    def test_brought_forward_sends_what_is_now_due(self):
        day, r = self.move(1)  # joins tomorrow now
        self.assertEqual(r.status_code, 200)
        self.pairing.refresh_from_db()
        self.assertEqual(self.pairing.start_date, day)
        kinds = set(Notification.objects.filter(joiner=self.joiner).values_list("kind", flat=True))
        self.assertTrue({"date_changed", "see_you_tomorrow"} <= kinds)

    def test_the_date_changed_email_goes_once_per_new_date(self):
        self.move(40)
        self.move(40)  # sent again with the same date: nothing new
        self.move(45)
        self.assertEqual(Notification.objects.filter(kind="date_changed").count(), 2)

    def test_the_new_date_must_be_after_today(self):
        for days in (0, -3):
            _, r = self.move(days)
            self.assertEqual(r.status_code, 400)
            self.assertIn("after today", str(r.data))
        self.joiner.refresh_from_db()
        self.assertEqual(self.joiner.date_of_joining, date.today() + timedelta(days=30))

    def test_no_change_once_they_have_joined(self):
        Joiner.objects.filter(pk=self.joiner.pk).update(date_of_joining=date.today())
        _, r = self.move(20)
        self.assertEqual(r.status_code, 400)
        self.assertIn("already joined", str(r.data))

    def test_other_changes_send_no_date_email(self):
        self.patch("/api/lms/joiners/L-J1/", {"designation": "Analyst"})
        self.assertFalse(Notification.objects.filter(kind="date_changed").exists())
        self.assertFalse(AuditLog.objects.filter(action="joining_date_changed").exists())

