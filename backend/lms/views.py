"""The API the United LMS calls, server to server. Every call carries the shared key:

    Authorization: Bearer <LMS_API_KEY>

A person is found by their LMS learner id (`lms_user_id`). Adding a buddy who is already in COMPASS
(same employee id, or the only buddy with that email) links them instead of adding them again, so
they keep their answers and history. Errors come back as {"error": "..."} with a 4xx status.
"""
import hmac
import logging

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseRedirect
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from compass_app.induction import current_pairing
from compass_app.models import AuditLog, Buddy, Joiner, Pairing, Response as Answers, Settings
from employee_portal.auth import can_sign_in, sign_in, sign_out
from hr_portal.people import (
    COMMON, DAY_ONE, RowError, _email, check_joining_date, clean_buddy, clean_joiner, delete_joiner,
    joining_date_changed, values_in_use, welcome,
)
from notifications import emails

from .sso import BadToken, read_token

logger = logging.getLogger(__name__)

# What the LMS may set on each kind of person (the ids that find a person are not among them).
JOINER_FIELDS = COMMON + DAY_ONE + ["personal_email", "reporting_manager_id", "date_of_joining",
                                    "company_email", "employee_id"]
BUDDY_FIELDS = COMMON + ["email", "manager_id", "intro"]
# The portal's tabs (frontend/src/portal/PortalPage.tsx), which a sign-in link may open.
PORTAL_TABS = {"joiner": ("home", "buddy", "induction", "club"), "buddy": ("home", "joiners", "club")}
# The admin pages an LMS admin's sign-in link may open (?page=), and where each lives.
ADMIN_PAGES = {
    "home": "/hr", "joiners": "/hr/joiners", "buddies": "/hr/buddies", "clubs": "/hr/clubs",
    "reports": "/hr/reports", "settings": "/hr/settings", "audit": "/hr/audit",
    "induction": "/hr/induction", "induction-reports": "/hr/induction-reports",
}
# The one COMPASS admin account every LMS admin is signed in as. COMPASS makes it the first time.
LMS_ADMIN_USERNAME = "lms-admin"


class HasLmsKey(BasePermission):
    """The caller sent the LMS key. With no key set, COMPASS refuses every call."""

    def has_permission(self, request, view):
        key = settings.LMS_API_KEY
        sent = request.headers.get("Authorization", "")
        return bool(key) and hmac.compare_digest(sent.encode(), f"Bearer {key}".encode())


class LmsView(APIView):
    authentication_classes = []  # server to server: the key, no session and so no CSRF
    permission_classes = [HasLmsKey]


def fail(message, status=400):
    return Response({"error": message}, status=status)


def _text(data, key) -> str:
    value = data.get(key)
    return "" if value is None else str(value).strip()


def _lms_id(data) -> str:
    return _text(data, "lms_user_id")


class BadPassword(Exception):
    pass


def _password(data):
    """The password the LMS made for the learner's account, to email them. Never saved or logged."""
    password = _text(data, "password")
    if password and len(password) < 8:
        raise BadPassword("password must be at least 8 characters.")
    return password or None


def _replace_link(data) -> bool:
    return data.get("replace_link") in (True, "true", 1, "1")


def _linked_elsewhere(kind, person):
    """409: the person is linked to another LMS learner. The LMS checks whether that learner still
    exists; if not (deleted before COMPASS was told), it sends the same call with replace_link."""
    return Response({"error": f"This {kind} is already linked to another LMS learner.",
                     "linked_lms_user_id": person.lms_user_id}, status=409)


def _send_sign_in(person, kind, password, linked=False):
    try:
        emails.send_lms_sign_in_details(person, kind, password, linked=linked)
    except Exception:
        logger.exception("Could not email LMS sign-in details to %s %s", kind, person.pk)


# ---------- what COMPASS tells the LMS about a person ----------

def profile_done(buddy) -> bool:
    return Answers.objects.filter(buddy=buddy, assessment_code=Answers.Code.BUDDY,
                                  submitted_at__isnull=False).exists()


def joiner_payload(j: Joiner) -> dict:
    pairing = current_pairing(j)
    return {
        "id": j.pk, "lms_user_id": j.lms_user_id, "candidate_id": j.candidate_id, "name": j.name,
        "personal_email": j.personal_email, "company_email": j.company_email, "employee_id": j.employee_id,
        "department": j.department, "location": j.location, "brand": j.brand, "designation": j.designation,
        "date_of_joining": j.date_of_joining.isoformat(), "status": j.compass_status,
        "questions_answered": j.submitted_response() is not None,
        "buddy": None if pairing is None else {
            "name": pairing.buddy.name, "email": pairing.buddy.email, "pairing_status": pairing.status,
            "start_date": pairing.start_date.isoformat(), "end_date": pairing.end_date.isoformat(),
        },
    }


def buddy_payload(b: Buddy) -> dict:
    active = (Pairing.objects.filter(buddy=b, status=Pairing.Status.ACTIVE)
              .select_related("joiner").order_by("start_date"))
    return {
        "id": b.pk, "lms_user_id": b.lms_user_id, "employee_id": b.employee_id, "name": b.name,
        "email": b.email, "department": b.department, "location": b.location, "brand": b.brand,
        "designation": b.designation, "pool_status": b.pool_status, "profile_completed": profile_done(b),
        "active_joinees": [
            {"name": p.joiner.name, "candidate_id": p.joiner.candidate_id,
             "date_of_joining": p.joiner.date_of_joining.isoformat(), "end_date": p.end_date.isoformat()}
            for p in active
        ],
    }


# ---------- lists for the Add learner form ----------

class OptionsView(LmsView):
    """The drop-downs: COMPASS only accepts departments and locations from its own lists."""

    def get(self, request):
        s = Settings.load()
        return Response({"departments": s.departments, "locations": s.locations,
                         "brands": sorted(b for b in values_in_use("brand") if b)})


class PersonView(LmsView):
    """Everything COMPASS knows about one LMS learner: their joiner and buddy records (or null).
    The LMS uses it for the learner's sidebar (My joining, Buddy profile, My Joinee)."""

    def get(self, request, lms_id):
        joiner = Joiner.objects.filter(lms_user_id=lms_id).first()
        buddy = Buddy.objects.filter(lms_user_id=lms_id).first()
        return Response({"joiner": joiner and joiner_payload(joiner), "buddy": buddy and buddy_payload(buddy)})

    def delete(self, request, lms_id):
        """The learner was deleted in the LMS. Their joiner is deleted, as with COMPASS's Delete (their
        buddy is freed and told). Their buddy is unlinked and taken out of the pool, keeping answers
        and history, so adding them again later links them back. Refused while the buddy has an active
        joinee. A learner COMPASS doesn't know is fine: nothing to do."""
        joiner = Joiner.objects.filter(lms_user_id=lms_id).first()
        buddy = Buddy.objects.filter(lms_user_id=lms_id).first()
        if buddy and Pairing.objects.filter(buddy=buddy, status=Pairing.Status.ACTIVE).exists():
            return fail("This learner is the buddy of an active joinee. Change that joinee's buddy in "
                        "COMPASS first, then delete the learner.", 409)
        if joiner:
            delete_joiner(joiner, action="joiner_deleted_lms")
        # Free the LMS learner id on the deleted joiner too, so it is never matched again.
        Joiner.all_objects.filter(lms_user_id=lms_id).update(lms_user_id=None)
        if buddy:
            before = {"pool_status": buddy.pool_status, "lms_user_id": lms_id}
            buddy.lms_user_id = None
            buddy.pool_status = Buddy.PoolStatus.REMOVED
            buddy.save(update_fields=["lms_user_id", "pool_status"])
            AuditLog.record("buddy_unlinked_lms", buddy, before=before,
                            after={"pool_status": buddy.pool_status, "lms_user_id": None})
        return Response({"joiner_deleted": joiner is not None, "buddy_removed": buddy is not None})


class SignInDetailsView(LmsView):
    """POST {"password"}: the LMS reset the learner's password ("Resend sign-in details"); COMPASS
    emails it to them. The joiner's email while they are a joiner, else the buddy's."""

    def post(self, request, lms_id):
        try:
            password = _password(request.data)
        except BadPassword as e:
            return fail(str(e))
        if not password:
            return fail("password is required.")
        joiner = Joiner.objects.filter(lms_user_id=lms_id).first()
        buddy = Buddy.objects.filter(lms_user_id=lms_id).first()
        person, kind = (joiner, "joiner") if joiner else (buddy, "buddy")
        if person is None:
            return fail("No joiner or buddy is linked to this LMS learner.", 404)
        sent = emails.send_lms_sign_in_details(person, kind, password)
        return Response({"sent": sent, "to": emails.lms_email(person)})


# ---------- buddies ----------

def _back_in_pool(buddy):
    """Back from Removed: Active if their profile is done, else Paused until they finish it."""
    if buddy.pool_status == Buddy.PoolStatus.REMOVED:
        buddy.pool_status = Buddy.PoolStatus.ACTIVE if profile_done(buddy) else Buddy.PoolStatus.PAUSED


class BuddiesView(LmsView):
    """Make an LMS learner a buddy: link the buddy COMPASS already has, or add a new one."""

    def post(self, request):
        data = request.data
        lms_id = _lms_id(data)
        if not lms_id:
            return fail("lms_user_id is required.")
        try:
            password = _password(data)
        except BadPassword as e:
            return fail(str(e))
        already = Buddy.objects.filter(lms_user_id=lms_id).first()
        if already:
            return Response({"result": "already_linked", "buddy": buddy_payload(already)})

        employee_id, email = _text(data, "employee_id"), _text(data, "email")
        match = Buddy.objects.filter(employee_id__iexact=employee_id).first() if employee_id else None
        if match is None and email:
            same_email = list(Buddy.objects.filter(email__iexact=email)[:2])
            match = same_email[0] if len(same_email) == 1 else None
        if match is not None:
            if match.lms_user_id and not _replace_link(data):
                return _linked_elsewhere("buddy", match)
            before = {"pool_status": match.pool_status, "lms_user_id": match.lms_user_id}
            match.lms_user_id = lms_id
            _back_in_pool(match)
            match.save(update_fields=["lms_user_id", "pool_status"])
            AuditLog.record("buddy_relinked_lms" if before["lms_user_id"] else "buddy_linked_lms", match,
                            before=before, after={"lms_user_id": lms_id, "pool_status": match.pool_status})
            if password:
                _send_sign_in(match, "buddy", password, linked=True)
            return Response({"result": "linked", "buddy": buddy_payload(match)})

        try:
            key, fields = clean_buddy({k: _text(data, k) for k in ["employee_id"] + BUDDY_FIELDS})
        except RowError as e:
            return fail(str(e))
        try:
            with transaction.atomic():
                buddy = Buddy.objects.create(employee_id=key, lms_user_id=lms_id, **fields)
        except IntegrityError:
            return fail("A buddy with that employee id or LMS learner already exists.", 409)
        AuditLog.record("buddy_added_lms", buddy, after={"name": buddy.name, "lms_user_id": lms_id})
        welcome(buddy, "buddy", login=False, password=password)
        return Response({"result": "created", "buddy": buddy_payload(buddy)}, status=201)


class BuddyView(LmsView):
    """Change a buddy's details, or take them out of the pool and back (`in_pool`)."""

    def patch(self, request, lms_id):
        buddy = Buddy.objects.filter(lms_user_id=lms_id).first()
        if buddy is None:
            return fail("No buddy is linked to this LMS learner.", 404)
        data = request.data
        row = {k: getattr(buddy, k) for k in BUDDY_FIELDS}
        row.update({k: _text(data, k) for k in BUDDY_FIELDS if k in data})
        try:
            _, fields = clean_buddy({**row, "employee_id": buddy.employee_id})
        except RowError as e:
            return fail(str(e))

        before = {k: getattr(buddy, k) for k in list(fields) + ["pool_status"]}
        for k, v in fields.items():
            setattr(buddy, k, v)
        if "in_pool" in data:
            if data["in_pool"] in (False, "false", 0, "0"):
                if Pairing.objects.filter(buddy=buddy, status=Pairing.Status.ACTIVE).exists():
                    return fail("This buddy has an active joinee. Change the joinee's buddy first.", 409)
                buddy.pool_status = Buddy.PoolStatus.REMOVED
            else:
                _back_in_pool(buddy)
        buddy.save()
        after = {k: getattr(buddy, k) for k in before}
        changed = {k for k in before if before[k] != after[k]}
        if changed:
            AuditLog.record("buddy_updated_lms", buddy, before={k: before[k] for k in changed},
                            after={k: after[k] for k in changed})
        return Response({"buddy": buddy_payload(buddy)})


# ---------- joiners ----------

class JoinersView(LmsView):
    """Make an LMS learner a joiner: link the joiner COMPASS already has (same candidate id), or add
    a new one, who then gets the pre-joining emails."""

    def post(self, request):
        data = request.data
        lms_id = _lms_id(data)
        if not lms_id:
            return fail("lms_user_id is required.")
        try:
            password = _password(data)
        except BadPassword as e:
            return fail(str(e))
        already = Joiner.all_objects.filter(lms_user_id=lms_id).first()
        if already:
            if already.compass_status == Joiner.Status.DELETED:
                return fail("This LMS learner's joiner was deleted from COMPASS.", 409)
            return Response({"result": "already_linked", "joiner": joiner_payload(already)})

        try:
            key, fields = clean_joiner({k: _text(data, k) for k in ["candidate_id"] + JOINER_FIELDS})
        except RowError as e:
            return fail(str(e))
        match = Joiner.all_objects.filter(candidate_id__iexact=key).first()
        if match is not None:
            if match.compass_status == Joiner.Status.DELETED:
                return fail(f"Candidate {key} was deleted from COMPASS.", 409)
            if match.lms_user_id and not _replace_link(data):
                return _linked_elsewhere("joiner", match)
            before = match.lms_user_id
            match.lms_user_id = lms_id
            match.save(update_fields=["lms_user_id"])
            AuditLog.record("joiner_relinked_lms" if before else "joiner_linked_lms", match,
                            before={"lms_user_id": before}, after={"lms_user_id": lms_id})
            if password:
                _send_sign_in(match, "joiner", password, linked=True)
            return Response({"result": "linked", "joiner": joiner_payload(match)})

        try:
            with transaction.atomic():
                joiner = Joiner.objects.create(candidate_id=key, lms_user_id=lms_id, **fields)
        except IntegrityError:
            return fail("A joiner with that candidate id or LMS learner already exists.", 409)
        AuditLog.record("joiner_added_lms", joiner, after={"name": joiner.name, "lms_user_id": lms_id})
        welcome(joiner, "joiner", login=False, password=password)
        return Response({"result": "created", "joiner": joiner_payload(joiner)}, status=201)


class JoinerView(LmsView):
    """Change a joiner's details. On their first day the LMS sends company_email and employee_id."""

    def patch(self, request, lms_id):
        joiner = Joiner.objects.filter(lms_user_id=lms_id).first()
        if joiner is None:
            return fail("No joiner is linked to this LMS learner.", 404)
        data = request.data
        current = {k: getattr(joiner, k) for k in JOINER_FIELDS}
        current["date_of_joining"] = joiner.date_of_joining.isoformat()
        row = {**current, **{k: _text(data, k) for k in JOINER_FIELDS if k in data}}
        try:
            _, fields = clean_joiner({**row, "candidate_id": joiner.candidate_id})
            check_joining_date(joiner, fields)
            if row["company_email"]:
                _email(row["company_email"], "company_email")
        except RowError as e:
            return fail(str(e))
        fields["company_email"] = row["company_email"]
        fields["employee_id"] = row["employee_id"]

        before = {k: getattr(joiner, k) for k in fields}
        for k, v in fields.items():
            setattr(joiner, k, v)
        joiner.save()
        changed = {k for k in fields if before[k] != getattr(joiner, k)}
        if changed:
            AuditLog.record("joiner_updated_lms", joiner, before={k: str(before[k]) for k in changed},
                            after={k: str(getattr(joiner, k)) for k in changed})
        if "date_of_joining" in changed:
            joining_date_changed(joiner, before["date_of_joining"])
        return Response({"joiner": joiner_payload(joiner)})


# ---------- sign-in from the LMS ----------

def _framable(response):
    """The LMS shows this inside its page, like the rest of COMPASS (config/frontend.py)."""
    response["Content-Security-Policy"] = "frame-ancestors " + " ".join(["'self'", *settings.EMBED_ORIGINS])
    response.xframe_options_exempt = True
    return response


class SsoView(APIView):
    """Open a joiner's or buddy's COMPASS pages, signed in, from a link the LMS made (lms/sso.py)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            claim = read_token(request.query_params.get("token", ""), settings.LMS_SSO_SECRET)
        except BadToken:
            return _framable(HttpResponse(
                "This link has expired or is not valid. Open COMPASS again from the United LMS.",
                status=403, content_type="text/plain; charset=utf-8"))
        kind = claim["role"]
        if kind == "admin":
            return _admin_sign_in(request, claim["sub"])
        model = Joiner if kind == "joiner" else Buddy
        person = model.objects.filter(lms_user_id=claim["sub"]).first()
        if person is None or not can_sign_in(kind, person):
            return _framable(HttpResponse(
                f"There is no active COMPASS {kind} for this learner.",
                status=404, content_type="text/plain; charset=utf-8"))
        sign_in(request._request, kind, person)
        # The portal tab to open (the LMS's My joining, Buddy profile or My Joinee); the portal's own
        # tab names, anything else opens Home.
        tab = request.query_params.get("tab", "")
        query = f"?tab={tab}" if tab in PORTAL_TABS[kind] and tab != "home" else ""
        return _framable(HttpResponseRedirect(f"/portal{query}"))


def lms_admin_user():
    """The shared COMPASS admin account for LMS admins, made the first time: a Program admin (staff,
    not superuser, so no Django /admin) with no password, so it can only be used through the LMS."""
    User = get_user_model()
    user = User.objects.filter(username=LMS_ADMIN_USERNAME).first()
    if user is None:
        user = User(username=LMS_ADMIN_USERNAME, first_name="LMS admin", is_staff=True, is_superuser=False)
        user.set_unusable_password()
        user.save()
        AuditLog.record("lms_admin_account_created", user, after={"username": LMS_ADMIN_USERNAME})
    return user


def _admin_sign_in(request, lms_admin):
    """An LMS admin (the LMS only makes these links for Super Admin and brand admins) opens the admin
    pages, signed in as the shared LMS admin account. Each sign-in is logged with their LMS email.
    To switch this off, untick Active or Staff status on the lms-admin user in Django /admin."""
    user = lms_admin_user()
    if not (user.is_active and user.is_staff):
        return _framable(HttpResponse(
            "COMPASS sign-in from the LMS is switched off. Ask the COMPASS administrator.",
            status=403, content_type="text/plain; charset=utf-8"))
    login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
    sign_out(request._request)  # never an admin and an employee at once
    AuditLog.record("admin_signed_in_lms", user, user=user, after={"lms_admin": lms_admin[:200]})
    page = ADMIN_PAGES.get(request.query_params.get("page", ""), "/hr")
    return _framable(HttpResponseRedirect(page))

