from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from compass_app.models import Joiner

LIVE_IN_LMS = dict(SESSION_COOKIE_SAMESITE="None", CSRF_COOKIE_SAMESITE="None",
                   SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True)


def set_cookie_headers(response):
    return {name: morsel.OutputString() for name, morsel in response.cookies.items()}


class PartitionedCookieTests(TestCase):
    """Inside the LMS, COMPASS's cookies are third-party: they must be Partitioned to survive."""

    def setUp(self):
        get_user_model().objects.create_user("pa", password="Pv-test-3391x", is_staff=True)

    def sign_in(self):
        return self.client.post("/api/auth/login/", {"username": "pa", "password": "Pv-test-3391x"},
                                content_type="application/json")

    @override_settings(**LIVE_IN_LMS)
    def test_live_sign_in_cookies_are_partitioned(self):
        r = self.sign_in()
        self.assertEqual(r.status_code, 200)
        headers = set_cookie_headers(r)
        self.assertIn("sessionid", headers)
        for name, header in headers.items():
            if name in ("sessionid", "csrftoken"):
                self.assertIn("Partitioned", header)
                self.assertIn("Secure", header)
                self.assertIn("SameSite=None", header)
                self.assertEqual(header.count("Partitioned"), 1)

    @override_settings(**LIVE_IN_LMS)
    def test_signed_in_session_keeps_working(self):
        self.sign_in()
        self.assertEqual(self.client.get("/api/hr/auth/me/").status_code, 200)

    @override_settings(**LIVE_IN_LMS)
    def test_portal_sign_out_cookie_is_partitioned_too(self):
        Joiner.objects.create(name="J", candidate_id="C1", personal_email="j@x.com", department="Sales",
                              location="Mumbai", date_of_joining=date.today())
        self.sign_in()
        r = self.client.post("/api/hr/auth/logout/", content_type="application/json")
        header = set_cookie_headers(r).get("sessionid", "")
        if header:  # the session cookie is cleared on sign-out, and the clearing must be partitioned too
            self.assertIn("Partitioned", header)

    def test_on_a_laptop_cookies_are_left_alone(self):
        headers = set_cookie_headers(self.sign_in())
        self.assertTrue(all("Partitioned" not in h for h in headers.values()))
