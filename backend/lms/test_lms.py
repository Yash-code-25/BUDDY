from datetime import date, timedelta

from django.core import mail
from django.test import override_settings
from rest_framework.test import APITestCase

from compass_app.models import AuditLog, Buddy, Joiner, Pairing, Response
from compass_app.testing import make_question_set

from .sso import MAX_AGE, BadToken, make_token, read_token

KEY = "test-lms-key"
SECRET = "test-sso-secret"
AUTH = {"HTTP_AUTHORIZATION": f"Bearer {KEY}"}


def buddy_row(**extra):
    return {"lms_user_id": "L-B1", "employee_id": "E900", "name": "Ravi Rao", "email": "ravi@united-group.in",
            "department": "sales", "location": "Mumbai", "brand": "Unitile", "designation": "Manager", **extra}


def joiner_row(**extra):
    return {"lms_user_id": "L-J1", "candidate_id": "C900", "name": "Priya Shah", "personal_email": "priya@gmail.com",
            "department": "Sales", "location": "Mumbai", "brand": "UniVicoustic",
            "date_of_joining": (date.today() + timedelta(days=30)).isoformat(), **extra}


@override_settings(LMS_API_KEY=KEY, LMS_SSO_SECRET=SECRET)
class LmsBase(APITestCase):
    def setUp(self):
        self.qs = make_question_set()

    def post(self, url, data):
        return self.client.post(url, data, format="json", **AUTH)

    def patch(self, url, data):
        return self.client.patch(url, data, format="json", **AUTH)

    def get(self, url):
        return self.client.get(url, **AUTH)


class KeyTests(LmsBase):
    def test_no_key_or_wrong_key_is_refused(self):
        self.assertEqual(self.client.get("/api/lms/options/").status_code, 403)
        self.assertEqual(self.client.get("/api/lms/options/", HTTP_AUTHORIZATION="Bearer nope").status_code, 403)

    @override_settings(LMS_API_KEY="")
    def test_with_no_key_set_everyone_is_refused(self):
        self.assertEqual(self.client.get("/api/lms/options/", HTTP_AUTHORIZATION="Bearer ").status_code, 403)

    def test_options_lists_departments_and_locations(self):
        r = self.get("/api/lms/options/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Sales", r.data["departments"])
        self.assertIn("Mumbai", r.data["locations"])


class BuddyTests(LmsBase):
    def test_new_buddy_is_added_with_the_lms_welcome_not_a_compass_login(self):
        r = self.post("/api/lms/buddies/", buddy_row())
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["result"], "created")
        b = Buddy.objects.get(lms_user_id="L-B1")
        self.assertEqual(b.department, "Sales")  # the list's own spelling
        self.assertEqual(b.pool_status, Buddy.PoolStatus.PAUSED)  # until they finish their profile
        self.assertEqual([m.subject for m in mail.outbox], ["Welcome to Buddy Champions"])
        self.assertEqual(b.password, "")  # no COMPASS password was made
        self.assertTrue(AuditLog.objects.filter(action="buddy_added_lms").exists())

    def test_existing_buddy_is_linked_and_keeps_answers(self):
        old = Buddy.objects.create(name="Ravi Rao", employee_id="E900", email="old@united-group.in",
                                   department="Sales", location="Mumbai", pool_status=Buddy.PoolStatus.ACTIVE)
        Response.submitted(old, self.qs, [3, 3, 3, 3, 3]).save()
        r = self.post("/api/lms/buddies/", buddy_row(employee_id="e900", department="Finance"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["result"], "linked")
        old.refresh_from_db()
        self.assertEqual(old.lms_user_id, "L-B1")
        self.assertEqual(old.department, "Sales")  # linking changes nothing else
        self.assertEqual(old.pool_status, Buddy.PoolStatus.ACTIVE)
        self.assertTrue(r.data["buddy"]["profile_completed"])
        self.assertEqual(Buddy.objects.count(), 1)

    def test_buddy_is_linked_by_email_when_only_one_has_it(self):
        Buddy.objects.create(name="Ravi", employee_id="X1", email="Ravi@United-Group.in",
                             department="Sales", location="Mumbai")
        r = self.post("/api/lms/buddies/", buddy_row(employee_id=""))
        self.assertEqual(r.data["result"], "linked")

    def test_removed_buddy_comes_back_active_if_profile_done(self):
        old = Buddy.objects.create(name="Ravi", employee_id="E900", email="r@united-group.in",
                                   department="Sales", location="Mumbai", pool_status=Buddy.PoolStatus.REMOVED)
        Response.submitted(old, self.qs, [3, 3, 3, 3, 3]).save()
        self.post("/api/lms/buddies/", buddy_row())
        old.refresh_from_db()
        self.assertEqual(old.pool_status, Buddy.PoolStatus.ACTIVE)

    def test_a_buddy_linked_to_another_learner_is_refused(self):
        Buddy.objects.create(name="Ravi", employee_id="E900", email="r@united-group.in", department="Sales",
                             location="Mumbai", lms_user_id="L-OTHER")
        self.assertEqual(self.post("/api/lms/buddies/", buddy_row()).status_code, 409)

    def test_adding_again_is_harmless(self):
        self.post("/api/lms/buddies/", buddy_row())
        r = self.post("/api/lms/buddies/", buddy_row())
        self.assertEqual(r.data["result"], "already_linked")
        self.assertEqual(Buddy.objects.count(), 1)

    def test_bad_department_is_refused(self):
        r = self.post("/api/lms/buddies/", buddy_row(department="Space"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Department", r.data["error"])

    def test_update_and_remove_from_pool(self):
        self.post("/api/lms/buddies/", buddy_row())
        r = self.patch("/api/lms/buddies/L-B1/", {"designation": "Senior manager", "in_pool": False})
        self.assertEqual(r.status_code, 200, r.data)
        b = Buddy.objects.get(lms_user_id="L-B1")
        self.assertEqual(b.designation, "Senior manager")
        self.assertEqual(b.pool_status, Buddy.PoolStatus.REMOVED)

    def test_buddy_with_an_active_joinee_cannot_be_removed(self):
        self.post("/api/lms/buddies/", buddy_row())
        b = Buddy.objects.get(lms_user_id="L-B1")
        j = Joiner.objects.create(name="J", candidate_id="C1", personal_email="j@x.com", department="Sales",
                                  location="Mumbai", date_of_joining=date.today())
        start, end = Pairing.dates_for(j)
        Pairing.objects.create(joiner=j, buddy=b, source=Pairing.Source.SYSTEM, start_date=start, end_date=end)
        r = self.patch("/api/lms/buddies/L-B1/", {"in_pool": False})
        self.assertEqual(r.status_code, 409)
        b.refresh_from_db()
        self.assertNotEqual(b.pool_status, Buddy.PoolStatus.REMOVED)
        self.assertEqual(self.get("/api/lms/people/L-B1/").data["buddy"]["active_joinees"][0]["candidate_id"], "C1")


class JoinerTests(LmsBase):
    def test_new_joiner_gets_welcome_but_no_compass_login(self):
        r = self.post("/api/lms/joiners/", joiner_row())
        self.assertEqual(r.status_code, 201, r.data)
        j = Joiner.objects.get(lms_user_id="L-J1")
        self.assertEqual(j.added_on, date.today())
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(subjects)  # email 1, Welcome
        self.assertNotIn("Your COMPASS login details", subjects)
        self.assertEqual(j.password, "")  # no COMPASS password was made

    def test_existing_joiner_is_linked(self):
        Joiner.objects.create(name="Priya", candidate_id="C900", personal_email="p@gmail.com", department="Sales",
                              location="Mumbai", date_of_joining=date.today() + timedelta(days=9))
        r = self.post("/api/lms/joiners/", joiner_row())
        self.assertEqual(r.data["result"], "linked")
        self.assertEqual(Joiner.objects.count(), 1)

    def test_deleted_joiner_is_refused(self):
        Joiner.objects.create(name="Priya", candidate_id="C900", personal_email="p@gmail.com", department="Sales",
                              location="Mumbai", date_of_joining=date.today(), compass_status=Joiner.Status.DELETED)
        self.assertEqual(self.post("/api/lms/joiners/", joiner_row()).status_code, 409)

    def test_missing_joining_date_is_refused(self):
        r = self.post("/api/lms/joiners/", joiner_row(date_of_joining=""))
        self.assertEqual(r.status_code, 400)

    def test_day_one_switch_to_company_email(self):
        self.post("/api/lms/joiners/", joiner_row())
        r = self.patch("/api/lms/joiners/L-J1/", {"company_email": "priya.s@united-group.in", "employee_id": "E1234"})
        self.assertEqual(r.status_code, 200, r.data)
        j = Joiner.objects.get(lms_user_id="L-J1")
        self.assertEqual(j.email_to, "priya.s@united-group.in")
        self.assertEqual(j.employee_id, "E1234")
        self.assertEqual(j.personal_email, "priya@gmail.com")  # kept

    def test_bad_company_email_is_refused(self):
        self.post("/api/lms/joiners/", joiner_row())
        self.assertEqual(self.patch("/api/lms/joiners/L-J1/", {"company_email": "nope"}).status_code, 400)

    def test_person_lists_both_roles(self):
        self.post("/api/lms/joiners/", joiner_row(lms_user_id="L-X"))
        self.post("/api/lms/buddies/", buddy_row(lms_user_id="L-X"))
        data = self.get("/api/lms/people/L-X/").data
        self.assertEqual(data["joiner"]["candidate_id"], "C900")
        self.assertEqual(data["buddy"]["employee_id"], "E900")
        self.assertIsNone(self.get("/api/lms/people/nobody/").data["joiner"])


class TokenTests(LmsBase):
    def test_good_token_reads_back(self):
        token = make_token("L-1", "joiner", SECRET, now=1000)
        self.assertEqual(read_token(token, SECRET, now=1001)["sub"], "L-1")

    def test_bad_tokens(self):
        token = make_token("L-1", "joiner", SECRET, now=1000)
        for bad, now in [(token, 2000), (token + "x", 1001), (make_token("L-1", "joiner", "other", now=1000), 1001),
                         (make_token("L-1", "superuser", SECRET, now=1000), 1001),
                         (make_token("L-1", "joiner", SECRET, now=1000, ttl=MAX_AGE + 60), 1000), ("", 1000)]:
            with self.assertRaises(BadToken):
                read_token(bad, SECRET, now=now)

    def test_no_secret_refuses(self):
        with self.assertRaises(BadToken):
            read_token(make_token("L-1", "joiner", "", now=1000), "", now=1001)


class SsoTests(LmsBase):
    def test_signs_the_joiner_in_and_opens_their_portal(self):
        self.post("/api/lms/joiners/", joiner_row())
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-J1", "joiner", SECRET)})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/portal")
        self.assertIn("frame-ancestors", r["Content-Security-Policy"])
        me = self.client.get("/api/portal/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["name"], "Priya Shah")

    def test_bad_link_signs_nobody_in(self):
        self.post("/api/lms/joiners/", joiner_row())
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-J1", "joiner", "wrong")})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get("/api/portal/me/").status_code, 403)

    def test_role_picks_the_record(self):
        self.post("/api/lms/buddies/", buddy_row(lms_user_id="L-X"))
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-X", "joiner", SECRET)})
        self.assertEqual(r.status_code, 404)  # a buddy, not a joiner
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-X", "buddy", SECRET)})
        self.assertEqual(r.status_code, 302)

    def test_removed_buddy_cannot_sign_in(self):
        self.post("/api/lms/buddies/", buddy_row())
        Buddy.objects.filter(lms_user_id="L-B1").update(pool_status=Buddy.PoolStatus.REMOVED)
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-B1", "buddy", SECRET)})
        self.assertEqual(r.status_code, 404)


class EmailTests(LmsBase):
    """People added from the LMS never get a COMPASS username or password, and their buttons go to
    the LMS."""

    def bodies(self):
        return "\n".join(m.body for m in mail.outbox)

    def test_joiner_first_steps_email(self):
        self.post("/api/lms/joiners/", joiner_row())
        m = next(m for m in mail.outbox if m.subject == "Your first steps before joining")
        self.assertIn("United LMS", m.body)
        self.assertIn("C900", m.body)  # sign up with the candidate id
        self.assertNotIn("Password:", self.bodies())
        self.assertEqual(m.to, ["priya@gmail.com"])

    def test_buddy_welcome_email(self):
        self.post("/api/lms/buddies/", buddy_row())
        m = next(m for m in mail.outbox if m.subject == "Welcome to Buddy Champions")
        self.assertIn("Buddy profile", m.body)
        self.assertNotIn("Password:", m.body)

    def test_linking_an_existing_buddy_sends_nothing(self):
        Buddy.objects.create(name="Ravi", employee_id="E900", email="r@united-group.in", department="Sales",
                             location="Mumbai")
        self.post("/api/lms/buddies/", buddy_row())
        self.assertEqual(len(mail.outbox), 0)

    def test_day_one_and_eve_emails(self):
        from notifications import prejoining
        from compass_app.models import Settings

        self.post("/api/lms/joiners/", joiner_row())
        j = Joiner.objects.get(lms_user_id="L-J1")
        mail.outbox.clear()
        prejoining.day_one(j, Settings.load(), date.today())
        prejoining.see_you_tomorrow(j, Settings.load(), date.today())
        body = self.bodies()
        self.assertIn("My joining", body)
        self.assertIn("don't create a new account", body)
        self.assertNotIn("Password", body)
        j.refresh_from_db()
        self.assertEqual(j.password, "")

    def test_compass_joiner_emails_are_unchanged(self):
        from notifications import prejoining
        from compass_app.models import Settings

        j = Joiner.objects.create(name="Asha", candidate_id="C1", personal_email="a@x.com", department="Sales",
                                  location="Mumbai", date_of_joining=date.today() + timedelta(days=3))
        prejoining.day_one(j, Settings.load(), date.today())
        self.assertIn("password", mail.outbox[0].body)

    def test_buddy_assigned_emails_point_to_the_lms(self):
        from notifications import emails

        self.post("/api/lms/joiners/", joiner_row())
        self.post("/api/lms/buddies/", buddy_row())
        j, b = Joiner.objects.get(lms_user_id="L-J1"), Buddy.objects.get(lms_user_id="L-B1")
        start, end = Pairing.dates_for(j)
        p = Pairing.objects.create(joiner=j, buddy=b, source=Pairing.Source.SYSTEM, start_date=start, end_date=end)
        mail.outbox.clear()
        emails.send_assignment(p)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("My joining", mail.outbox[0].body + mail.outbox[1].body)
        self.assertNotIn("Password:", self.bodies())

    def test_emails_go_to_the_company_email_after_the_switch(self):
        from notifications import emails

        self.post("/api/lms/joiners/", joiner_row())
        self.patch("/api/lms/joiners/L-J1/", {"company_email": "priya.s@united-group.in"})
        mail.outbox.clear()
        emails.send_joiner_reminder(Joiner.objects.get(lms_user_id="L-J1"), "x")
        self.assertEqual(mail.outbox[0].to, ["priya.s@united-group.in"])


class AdminSideTests(LmsBase):
    def setUp(self):
        super().setUp()
        from django.contrib.auth import get_user_model

        self.admin_client = self.client_class()
        self.admin_client.force_login(get_user_model().objects.create_user("pa", email="pa@x.com", is_staff=True))

    def test_send_login_details_is_refused_for_lms_people(self):
        self.post("/api/lms/joiners/", joiner_row())
        self.post("/api/lms/buddies/", buddy_row())
        j, b = Joiner.objects.get(lms_user_id="L-J1"), Buddy.objects.get(lms_user_id="L-B1")
        mail.outbox.clear()
        r = self.admin_client.post(f"/api/hr/joiners/{j.pk}/action/", {"action": "send_login"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.admin_client.post(f"/api/hr/buddies/{b.pk}/action/", {"action": "send_login"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(self.admin_client.get(f"/api/hr/joiners/{j.pk}/").data["joiner"]["lms_linked"])

    def test_switch_email_alert_on_joining_day(self):
        from notifications import jobs

        self.post("/api/lms/joiners/", joiner_row(date_of_joining=date.today().isoformat()))
        mail.outbox.clear()
        self.assertEqual(jobs.alert_switch_email(date.today()), 1)
        self.assertIn("Priya Shah", mail.outbox[0].body)
        self.assertEqual(jobs.alert_switch_email(date.today()), 0)  # once a day
        self.patch("/api/lms/joiners/L-J1/", {"company_email": "priya.s@united-group.in"})
        self.assertEqual(jobs.alert_switch_email(date.today() + timedelta(days=0)), 0)


class PortalTests(LmsBase):
    def test_sign_in_link_opens_a_tab(self):
        self.post("/api/lms/buddies/", buddy_row())
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-B1", "buddy", SECRET), "tab": "joiners"})
        self.assertEqual(r["Location"], "/portal?tab=joiners")
        r = self.client.get("/api/lms/sso/", {"token": make_token("L-B1", "buddy", SECRET), "tab": "evil"})
        self.assertEqual(r["Location"], "/portal")

    def test_finished_induction_is_a_read_only_record(self):
        from compass_app.models import InductionItem

        self.post("/api/lms/joiners/", joiner_row(date_of_joining=(date.today() - timedelta(days=40)).isoformat()))
        self.post("/api/lms/buddies/", buddy_row())
        j, b = Joiner.objects.get(lms_user_id="L-J1"), Buddy.objects.get(lms_user_id="L-B1")
        start, end = Pairing.dates_for(j)
        Pairing.objects.create(joiner=j, buddy=b, source=Pairing.Source.SYSTEM, start_date=start, end_date=end,
                               status=Pairing.Status.CLOSED)
        item = InductionItem.objects.create(week=1, day="Day 1", activity="Welcome")
        self.client.get("/api/lms/sso/", {"token": make_token("L-J1", "joiner", SECRET)})
        me = self.client.get("/api/portal/me/").data
        self.assertTrue(me["induction_locked"])
        self.assertIsNotNone(me["induction"])  # still shown
        r = self.client.post(f"/api/portal/induction/{item.pk}/", {"done": True}, format="json")
        self.assertEqual(r.status_code, 400)


class ReportTests(LmsBase):
    def test_report_lists_buddies_and_changes_nothing(self):
        import csv
        import os
        import tempfile

        from django.core.management import call_command

        Buddy.objects.create(name="Ravi", employee_id="E1", email="ravi@united-group.in", department="Sales",
                             location="Mumbai")
        Buddy.objects.create(name="Gone", employee_id="E2", email="g@united-group.in", department="Sales",
                             location="Mumbai", pool_status=Buddy.PoolStatus.REMOVED)
        Buddy.objects.create(name="Linked", employee_id="E3", email="l@united-group.in", department="Sales",
                             location="Mumbai", lms_user_id="L9")
        with tempfile.TemporaryDirectory() as d:
            learners, out = os.path.join(d, "l.csv"), os.path.join(d, "o.csv")
            with open(learners, "w", newline="") as f:
                f.write("Name,Email\nRavi,Ravi@United-Group.in\n")
            call_command("lms_buddy_report", learners=learners, out=out, stdout=open(os.devnull, "w"))
            with open(out, newline="") as f:
                rows = list(csv.DictReader(f))
        self.assertEqual([(r["employee_id"], r["in_lms"], r["compass_role"]) for r in rows], [("E1", "yes", "buddy")])
        self.assertIsNone(Buddy.objects.get(employee_id="E1").lms_user_id)
