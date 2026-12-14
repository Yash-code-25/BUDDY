"""The induction plans. Day 1 is common: every joiner gets the same rows. From Day 2 to the end of
week 4 each joiner has their own plan, which the Program admin writes on that joiner's page."""
from collections import defaultdict
from datetime import datetime

from django.db.models import Max
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response as ApiResponse

from compass_app.induction import (
    current_pairing, make_own_day_one, percent, progress, time_text, use_common_day_one,
)
from compass_app.models import AuditLog, InductionItem, InductionTick, Joiner, Pairing

from .access import AdminView

# The longest each field of a row may be. The same limits are on the form (InductionParts.tsx).
DAY_MAX_LENGTH = 100
ACTIVITY_MAX_LENGTH = 2000  # room for a numbered list of topics
OWNER_MAX_LENGTH = 100


def item_payload(item):
    return {"id": item.pk, "week": item.week, "day": item.day, "activity": item.activity, "owner": item.owner,
            "time": time_text(item.time), "end_time": time_text(item.end_time)}


def clean_time(value):
    """"09:30" or "17:05" (24-hour; the form turns 09:30 AM / 05:05 PM into these), or blank for none."""
    value = str(value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise ValidationError("Time must look like 09:30 AM.")


def clean(data, current=None, common=False) -> dict:
    current = current or {}
    if common:  # the common rows are all Day 1
        week = 1
    else:
        week = data.get("week", current.get("week"))
        if isinstance(week, str) and week.strip().isdigit():
            week = int(week)
        if not isinstance(week, int) or isinstance(week, bool) or not 1 <= week <= 4:
            raise ValidationError("Week must be 1, 2, 3 or 4.")
    out = {"week": week}
    for field, label, size, required in (("day", "Day", DAY_MAX_LENGTH, True),
                                         ("activity", "Activity", ACTIVITY_MAX_LENGTH, True),
                                         ("owner", "With", OWNER_MAX_LENGTH, False)):
        value = str(data.get(field, current.get(field, ""))).strip()
        if required and not value:
            raise ValidationError(f"{label} cannot be empty.")
        # Never cut the text short without saying so: the admin would lose the end of it.
        if len(value) > size:
            raise ValidationError(f"{label} can be at most {size} characters (this one has {len(value)}).")
        out[field] = value
    # An optional From and To: 09:30 AM - 01:30 PM. A To needs a From, and comes after it.
    start = clean_time(data["time"] if "time" in data else current.get("time", ""))
    end = clean_time(data["end_time"] if "end_time" in data else current.get("end_time", ""))
    if end and not start:
        raise ValidationError("Add the From time too, or leave both times empty.")
    if end and end <= start:
        raise ValidationError("The To time must be after the From time.")
    out["time"], out["end_time"] = start, end
    return out


def add_item(request, joiner=None):
    data = clean(request.data, common=joiner is None)
    # "Day 1" in week 1 of a joiner's plan joins their Day 1, which becomes their own to change.
    day_one = joiner is not None and data["week"] == 1 and data["day"].lower() == "day 1"
    if day_one:
        make_own_day_one(joiner)
    last = InductionItem.objects.filter(joiner=joiner, week=data["week"], day_one=day_one).aggregate(
        n=Max("position"))["n"]
    item = InductionItem.objects.create(**data, joiner=joiner, position=(last or 0) + 1, day_one=day_one)
    AuditLog.record("induction_item_added", item, user=request.user,
                    after={**{k: item_payload(item)[k] for k in data}, **({"joiner": joiner.name} if joiner else {})})
    return ApiResponse(item_payload(item), status=201)


def joiner_info(joiner, buddy=None):
    return {
        "id": joiner.pk, "name": joiner.name, "candidate_id": joiner.candidate_id,
        "department": joiner.department, "location": joiner.location,
        "date_of_joining": joiner.date_of_joining, "status": joiner.compass_status,
        "buddy": buddy.name if buddy else None,
    }


class InductionListView(AdminView):
    """The common Day 1 rows, which every joiner gets."""

    def get(self, request):
        return ApiResponse([item_payload(i) for i in InductionItem.objects.filter(joiner__isnull=True)])

    def post(self, request):
        return add_item(request)


def target_item(request, pk):
    """The row to change. On a joiner's page (?joiner=<id>) a common Day 1 row is not changed for
    everyone: the joiner gets their own copy of Day 1 and the change goes to their copy."""
    item = get_object_or_404(InductionItem, pk=pk)
    joiner_id = request.query_params.get("joiner", "")
    if item.joiner_id is None and joiner_id.isdigit():
        joiner = get_object_or_404(Joiner, pk=int(joiner_id))
        item = make_own_day_one(joiner).get(item.pk)
        if item is None:  # a common row added after their Day 1 became their own: not in their plan
            raise NotFound("That row is not in this joiner's plan.")
    return item


class InductionItemView(AdminView):
    """Edit or remove one row, common or a joiner's own."""

    def patch(self, request, pk):
        item = target_item(request, pk)
        before = item_payload(item)
        # A Day 1 row (common, or a joiner's copy) stays in week 1.
        data = clean(request.data, before, common=item.joiner_id is None or item.day_one)
        if data["week"] != item.week:  # moved to another week: put it last there
            last = InductionItem.objects.filter(joiner=item.joiner_id, week=data["week"]).aggregate(n=Max("position"))["n"]
            item.position = (last or 0) + 1
        for field, value in data.items():
            setattr(item, field, value)
        item.save()
        AuditLog.record("induction_item_edited", item, user=request.user,
                        before={k: before[k] for k in data}, after={k: item_payload(item)[k] for k in data})
        return ApiResponse(item_payload(item))

    def delete(self, request, pk):
        item = target_item(request, pk)
        AuditLog.record("induction_item_removed", item, user=request.user, before=item_payload(item))
        item.delete()
        return ApiResponse(status=204)


class InductionItemMoveView(AdminView):
    """POST {direction: "up" | "down"}: swap the row with the one above or below it in its table.

    A row moves among the rows it is listed with: the common Day 1; or, on a joiner's plan, their
    Day 1 rows, or their own rows of that week (Day 1 always comes first in week 1). Moving a common
    Day 1 row on a joiner's page (?joiner=<id>) gives them their own copy of Day 1, as an edit does."""

    def post(self, request, pk):
        direction = request.data.get("direction")
        if direction not in ("up", "down"):
            raise ValidationError('Direction must be "up" or "down".')
        item = target_item(request, pk)
        if item.joiner_id is None:
            rows = InductionItem.objects.filter(joiner__isnull=True)
        else:
            rows = InductionItem.objects.filter(joiner=item.joiner_id, week=item.week, day_one=item.day_one)
        rows = sorted(rows, key=lambda i: (i.position, i.pk))
        at = next(n for n, row in enumerate(rows) if row.pk == item.pk)
        other = at - 1 if direction == "up" else at + 1
        if not 0 <= other < len(rows):
            raise ValidationError(f"This row is already the {'first' if direction == 'up' else 'last'} one.")
        rows[at], rows[other] = rows[other], rows[at]
        for n, row in enumerate(rows, start=1):  # number them afresh, so no two share a place
            if row.position != n:
                row.position = n
                row.save(update_fields=["position"])
        AuditLog.record("induction_item_moved", item, user=request.user, after={"direction": direction})
        return ApiResponse(item_payload(item))


class InductionJoinersView(AdminView):
    """Every joiner with how much of their induction they have ticked. The Induction page and the
    Joiner review report both list it."""

    def get(self, request):
        common = set(InductionItem.objects.filter(joiner__isnull=True).values_list("pk", flat=True))
        own = defaultdict(set)
        for item_id, joiner_id in InductionItem.objects.filter(joiner__isnull=False).values_list("pk", "joiner_id"):
            own[joiner_id].add(item_id)
        ticks = defaultdict(set)
        for joiner_id, item_id in InductionTick.objects.values_list("joiner_id", "item_id"):
            ticks[joiner_id].add(item_id)
        buddies = {}
        pairings = (Pairing.objects.exclude(status=Pairing.Status.CANCELLED)
                    .select_related("buddy").order_by("assigned_at"))
        for p in pairings:  # the latest one wins
            buddies[p.joiner_id] = p.buddy

        rows = []
        for joiner in Joiner.objects.order_by("-date_of_joining", "name"):
            plan = own[joiner.pk] if joiner.own_day_one else common | own[joiner.pk]
            done = len(ticks[joiner.pk] & plan)
            rows.append({
                **joiner_info(joiner, buddies.get(joiner.pk)),
                "own_items": len(own[joiner.pk]),
                "done": done, "total": len(plan), "percent": percent(done, len(plan)),
            })
        return ApiResponse(rows)


class InductionJoinerView(AdminView):
    """GET: one joiner's whole plan, common Day 1 included, with their ticks.
    POST {week, day, activity, owner}: add a row to their own plan."""

    def get(self, request, pk):
        joiner = get_object_or_404(Joiner, pk=pk)
        pairing = current_pairing(joiner)
        buddy = pairing.buddy if pairing else None
        plan = progress(joiner, pairing.start_date if pairing else joiner.date_of_joining)
        if request.query_params.get("export") == "xlsx":
            return plan_xlsx(joiner, buddy, plan)
        return ApiResponse({"joiner": joiner_info(joiner, buddy), "induction": plan})

    def post(self, request, pk):
        return add_item(request, get_object_or_404(Joiner, pk=pk))


def plan_xlsx(joiner, buddy, plan):
    """One joiner's plan as an Excel file to keep on record: their details, then every row week by
    week, with whether it was ticked."""
    import io
    import re

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Induction plan"
    bold = Font(bold=True)
    ws.append([f"{joiner.name}'s induction plan"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    for label, value in [
        ("Candidate ID", joiner.candidate_id), ("Department", joiner.department), ("Location", joiner.location),
        ("Date of joining", joiner.date_of_joining.strftime("%d %b %Y")),
        ("Buddy", buddy.name if buddy else "Not assigned yet"),
        ("Progress", f"{plan['done']} of {plan['total']} done ({plan['percent']}%)"),
    ]:
        ws.append([label, value])
        ws.cell(ws.max_row, 1).font = bold
    ws.append([])
    columns = ["Week", "Day", "Time", "Activity", "With", "Done"]
    ws.append(columns)
    header = ws.max_row
    fill = PatternFill("solid", fgColor="E8EEF8")
    for c in range(1, len(columns) + 1):
        ws.cell(header, c).font = bold
        ws.cell(header, c).fill = fill
    for week in plan["weeks"]:
        for item in week["items"]:
            time = " - ".join(t for t in (item["time"], item["end_time"]) if t)
            ws.append([f"Week {week['week']}", item["day"], time, item["activity"], item["owner"],
                       "Yes" if item["done"] else "No"])
            ws.cell(ws.max_row, 4).alignment = Alignment(wrap_text=True, vertical="top")
    for col, width in zip("ABCDEF", (10, 12, 16, 60, 24, 8)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = ws.cell(header + 1, 1)
    out = io.BytesIO()
    wb.save(out)
    def safe(text):  # letters and digits only, for the file name
        return re.sub(r"[^A-Za-z0-9]+", "-", str(text)).strip("-").lower()

    name = "-".join(p for p in (safe(joiner.name), safe(joiner.candidate_id)) if p) or "joiner"
    response = HttpResponse(out.getvalue(),
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="induction-plan-{name}.xlsx"'
    return response


class InductionJoinerDayOneView(AdminView):
    """DELETE: the joiner goes back to the common Day 1, dropping the changes made for them alone."""

    def delete(self, request, pk):
        joiner = get_object_or_404(Joiner, pk=pk)
        if joiner.own_day_one:
            use_common_day_one(joiner)
            AuditLog.record("induction_day_one_reset", joiner, user=request.user)
        return ApiResponse(status=204)
