"""Home tiles, filter options, settings and the audit log."""
from datetime import date

from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response as ApiResponse

from compass_app.models import AuditLog, Buddy, Joiner, Pairing, Settings
from feedback.questions import COUNT as REVIEW_COUNT
from feedback.questions import INDUCTION_COUNT, induction_comment_question, induction_questions
from feedback.questions import questions as review_questions

from . import audit
from .access import AdminView
from .people import values_in_use
from .pool import count_without_profile


class HomeView(AdminView):
    def get(self, request):
        today = timezone.localdate()
        joiners = Joiner.objects.all()
        buddies = Buddy.objects.all()
        J, P = Joiner.Status, Buddy.PoolStatus

        def n(status):
            return joiners.filter(compass_status=status).count()

        waiting = list(joiners.filter(compass_status=J.AWAITING_PAIRING))
        urgent = sum(1 for j in waiting if (j.date_of_joining - today).days <= 3)
        not_done = count_without_profile()
        active_pairings = Pairing.objects.filter(status=Pairing.Status.ACTIVE).count()

        tiles = [
            {"key": "awaiting_assessment", "label": "Joiners awaiting assessment",
             "count": n(J.AWAITING_ASSESSMENT), "link": "/hr/joiners?status=AWAITING_ASSESSMENT"},
            {"key": "awaiting_pairing", "label": "Joiners awaiting pairing",
             "count": len(waiting), "urgent": urgent, "link": "/hr/joiners?status=AWAITING_PAIRING"},
            {"key": "manual", "label": "Joiners routed to manual pairing",
             "count": n(J.MANUAL), "link": "/hr/joiners?status=MANUAL"},
            {"key": "active_pairings", "label": "Joiners in their induction",
             "count": active_pairings, "link": "/hr/joiners?status=PAIRED"},
            {"key": "pool", "label": "Buddies in pool (Active)",
             "count": buddies.filter(pool_status=P.ACTIVE).count(),
             "detail": f"{buddies.filter(pool_status=P.PAUSED).count()} paused",
             "link": "/hr/buddies?status=ACTIVE"},
            {"key": "buddies_pending", "label": "Buddies yet to complete their profile",
             "count": not_done, "link": "/hr/buddies?cmpbd=not_started,in_progress"},
        ]
        return ApiResponse({"tiles": tiles})


class FilterOptionsView(AdminView):
    """Values for the drop-downs: departments and locations from the lists in Settings, brands from
    the people already in COMPASS."""

    def get(self, request):
        s = Settings.load()
        return ApiResponse({
            "department": s.departments,
            "location": s.locations,
            "brand": sorted(b for b in values_in_use("brand") if b),
        })


# ---------- settings ----------

INT_FIELDS = {
    "close_gap": (0, 3), "strong_threshold": (1, 5), "good_threshold": (1, 5),
    "weaker_threshold": (1, 5), "amber_gap": (1, 4), "red_gap": (1, 4),
    "candidates_per_tier": (1, 10), "manual_cutoff_day": (0, 30), "old_answers_months": (1, 60),
}
TEXT_FIELDS = ["joiner_intro", "buddy_intro"]
# What the pre-joining emails show. These may be blank: the email then leaves that line out.
EMAIL_FIELDS = ["dress_code", "contact_phone"]
# Lists of named links for the "Get to know United Group" email: {field: what the admin calls it}.
LINK_FIELDS = {"story_video_links": "Story video", "handbook_links": "Handbook", "linkedin_links": "LinkedIn",
               "instagram_links": "Instagram"}
MAX_LINKS = 10
LINK_LIMITS = {"label": 100, "url": 500}
LIST_FIELDS = {"departments": ("department", "Departments"), "locations": ("location", "Locations")}
# For testing: buddy reviews and induction feedback open before the 4 weeks are over.
BOOL_FIELDS = ["reviews_open_now", "induction_feedback_open_now"]
ALL_FIELDS = [*INT_FIELDS, *TEXT_FIELDS, *EMAIL_FIELDS, *LINK_FIELDS, *LIST_FIELDS, "office_details", *BOOL_FIELDS,
              "review_questions", "induction_questions", "induction_comment_question"]
REVIEW_QUESTION_LIMIT = 200


def clean_question(value, label) -> str:
    """One question's wording: spaces tidied, not empty, not too long."""
    text = " ".join(str(value or "").split())
    if not text:
        raise ValidationError(f"{label} cannot be empty.")
    if len(text) > REVIEW_QUESTION_LIMIT:
        raise ValidationError(f"{label} can be at most {REVIEW_QUESTION_LIMIT} characters.")
    return text


def clean_questions(value, count, label) -> list:
    """A form's rated questions: always `count` of them, none empty."""
    if not isinstance(value, list) or len(value) != count:
        raise ValidationError(f"The {label.lower()} needs exactly {count} questions.")
    return [clean_question(q, f"{label} question {n}") for n, q in enumerate(value, start=1)]


def clean_review_questions(value) -> list:
    """The buddy review's questions: always three, none empty."""
    return clean_questions(value, REVIEW_COUNT, "Buddy review")
OFFICE_LIMITS = {"address": 300, "map_link": 500}


def clean_links(value, label) -> list:
    """[{label, url}] in the admin's order. Empty rows are dropped; a name needs its web address."""
    if not isinstance(value, list):
        raise ValidationError(f"{label} links must be a list.")
    links = []
    for number, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise ValidationError(f"{label} link {number} is not valid.")
        link = {}
        for field, limit in LINK_LIMITS.items():
            text = str(item.get(field, "") or "").strip()
            if len(text) > limit:
                raise ValidationError(f"{label} link {number}: the {'name' if field == 'label' else 'web address'} "
                                      f"can be at most {limit} characters.")
            link[field] = text
        if not link["url"]:
            if link["label"]:
                raise ValidationError(f"{label} link {number} ({link['label']}) needs a web address.")
            continue
        links.append(link)
    if len(links) > MAX_LINKS:
        raise ValidationError(f"{label}: at most {MAX_LINKS} links.")
    return links


def clean_offices(value, locations) -> dict:
    """{location: {address, map_link}} for locations on the list, blanks dropped."""
    if not isinstance(value, dict):
        raise ValidationError("Office details must be one entry per location.")
    offices = {}
    for location, office in value.items():
        if location not in locations or not isinstance(office, dict):
            continue  # a location no longer on the list
        entry = {}
        for field, limit in OFFICE_LIMITS.items():
            text = str(office.get(field, "") or "").strip()
            if len(text) > limit:
                raise ValidationError(f"{location}: {field.replace('_', ' ')} can be at most {limit} characters.")
            if text:
                entry[field] = text
        if entry:
            offices[location] = entry
    return offices


def clean_list(value, field, label) -> list:
    """One entry each, as typed, in the admin's order. An entry still used by a joiner or buddy
    cannot go: they would be left with a value no form offers."""
    if not isinstance(value, list):
        raise ValidationError(f"{label} must be a list.")
    entries = []
    for item in value:
        item = str(item).strip()
        if item and item.lower() not in (e.lower() for e in entries):
            entries.append(item)
    if not entries:
        raise ValidationError(f"{label} needs at least one entry.")
    kept = {e.lower() for e in entries}
    still_used = sorted(v for v in values_in_use(field) if v.lower() not in kept)
    if still_used:
        raise ValidationError(
            f"{label}: {', '.join(still_used)} cannot be removed while joiners or buddies have it. "
            "Change them first.")
    return entries


def settings_payload(s: Settings) -> dict:
    return {**{f: getattr(s, f) for f in ALL_FIELDS}, "review_questions": review_questions(s),
            "induction_questions": induction_questions(s),
            "induction_comment_question": induction_comment_question(s)}


class SettingsView(AdminView):
    def get(self, request):
        return ApiResponse(settings_payload(Settings.load()))

    def put(self, request):
        s = Settings.load()
        before = settings_payload(s)
        new = {}
        for field, (low, high) in INT_FIELDS.items():
            value = request.data.get(field, before[field])
            if isinstance(value, str) and value.strip().isdigit():
                value = int(value)
            if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                raise ValidationError(f"{field.replace('_', ' ')} must be a whole number from {low} to {high}.")
            new[field] = value

        for field in TEXT_FIELDS:
            text = str(request.data.get(field, before[field])).strip()
            if not text:
                raise ValidationError(f"{field.replace('_', ' ')} cannot be empty.")
            new[field] = text

        for field in EMAIL_FIELDS:
            text = str(request.data.get(field, before[field]) or "").strip()
            limit = Settings._meta.get_field(field).max_length
            if limit and len(text) > limit:
                raise ValidationError(f"{field.replace('_', ' ').capitalize()} can be at most {limit} characters.")
            new[field] = text

        for field, label in LINK_FIELDS.items():
            new[field] = clean_links(request.data.get(field, before[field]), label)

        for field, (person_field, label) in LIST_FIELDS.items():
            new[field] = clean_list(request.data.get(field, before[field]), person_field, label)
        new["office_details"] = clean_offices(request.data.get("office_details", before["office_details"]),
                                              new["locations"])
        new["review_questions"] = clean_review_questions(request.data.get("review_questions", before["review_questions"]))
        new["induction_questions"] = clean_questions(
            request.data.get("induction_questions", before["induction_questions"]), INDUCTION_COUNT,
            "Induction feedback")
        new["induction_comment_question"] = clean_question(
            request.data.get("induction_comment_question", before["induction_comment_question"]),
            "The induction feedback's written question")
        for field in BOOL_FIELDS:
            value = request.data.get(field, before[field])
            if not isinstance(value, bool):
                raise ValidationError(f"{field.replace('_', ' ').capitalize()} must be true or false.")
            new[field] = value

        if not new["strong_threshold"] >= new["good_threshold"] >= new["weaker_threshold"]:
            raise ValidationError("Strong, Good and Weaker thresholds must be in that order, high to low.")
        if new["amber_gap"] >= new["red_gap"]:
            raise ValidationError("The Amber gap must be smaller than the Red gap.")

        for field, value in new.items():
            setattr(s, field, value)
        s.save()
        changed = {k: v for k, v in new.items() if before[k] != v}
        if changed:
            AuditLog.record("settings_changed", s, user=request.user,
                            before={k: before[k] for k in changed}, after=changed)
        return ApiResponse(settings_payload(s))


# ---------- audit log ----------

class AuditLogView(AdminView):
    def get(self, request):
        q = request.query_params
        logs = AuditLog.objects.select_related("user")
        if q.get("user"):
            logs = logs.filter(user__username__icontains=q["user"])
        if q.get("action"):
            logs = logs.filter(action__icontains=q["action"])
        for key, lookup in (("date_from", "created_at__date__gte"), ("date_to", "created_at__date__lte")):
            if q.get(key):
                try:
                    logs = logs.filter(**{lookup: date.fromisoformat(q[key])})
                except ValueError:
                    raise ValidationError("Dates must look like 2026-11-02.")
        # Each entry as a plain sentence with names, and what changed in words (hr_portal/audit.py).
        return ApiResponse(audit.describe(list(logs[:500])))

