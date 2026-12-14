"""API answers change from one minute to the next (a renewed quiz link, a new pairing), so the browser
must never reuse one. Without this it may keep showing a 410 "link expired" or a 404 from its cache."""
from http.cookies import Morsel

from django.conf import settings
from django.utils.cache import add_never_cache_headers


def never_cache_api(get_response):
    def middleware(request):
        response = get_response(request)
        if request.path.startswith("/api/"):
            add_never_cache_headers(response)
        return response

    return middleware


# Python 3.14 knows the Partitioned flag; on older ones (Vercel runs 3.12) it rides on SameSite's value,
# which Python writes out as it is: "SameSite=None; Partitioned".
_PARTITIONED_FLAG = "partitioned" in Morsel._reserved


def partitioned_cookies(get_response):
    """Inside the LMS, COMPASS is another site (vercel.app in learning.univicoustic.com), so browsers that
    block third-party cookies would drop its sign-in and CSRF cookies: signing in would lead straight back
    to the sign-in page. A Partitioned cookie (CHIPS) is kept just for "COMPASS inside this site", and
    browsers allow it. Only live (where the cookies are SameSite=None; Secure), and only for COMPASS's
    own two cookies."""
    names = {settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME}

    def middleware(request):
        response = get_response(request)
        if settings.SESSION_COOKIE_SAMESITE != "None":
            return response
        for name in names & set(response.cookies):
            morsel = response.cookies[name]
            if _PARTITIONED_FLAG:
                morsel["partitioned"] = True
            elif "Partitioned" not in str(morsel["samesite"]):
                morsel["samesite"] = f"{morsel['samesite'] or 'None'}; Partitioned"
        return response

    return middleware
