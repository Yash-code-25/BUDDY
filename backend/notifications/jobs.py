"""Day-based rules. run_all() is safe to run as often as you like: each email is sent once."""
from datetime import date, timedelta

from django.utils import timezone

from compass_app.models import AuditLog, Buddy, Joiner, QuestionSet, Response, Settings

from . import emails
from .models import Notification

BUDDY_FIRST_REMINDER_AFTER_DAYS = 5
BUDDY_REMINDER_EVERY_DAYS = 7
BUDDY_MAX_REMINDERS = 3


def _days_to_joining(joiner: Joiner, today: date) -> int:
    return (joiner.date_of_joining - today).days


def route_overdue_to_manual(today: date) -> int:
    """Joiners with no answers after their due day go to manual pairing, and the admins are told.
    Due: `manual_cutoff_day` days before joining, or 2 days after being added for short notice."""
    cutoff = Settings.load().manual_cutoff_day
    count = 0
    for joiner in Joiner.objects.filter(compass_status=Joiner.Status.AWAITING_ASSESSMENT):
        days = _days_to_joining(joiner, today)
        if today <= joiner.quiz_due(cutoff):
            continue
        joiner.compass_status = Joiner.Status.MANUAL
        joiner.save(update_fields=["compass_status"])
        AuditLog.record("routed_to_manual", joiner, after={"reason": "no assessment by cut-off", "days_to_joining": days})
        emails.alert_admins(
            f"manual_cutoff:{joiner.pk}",
            f"{joiner.name} has not taken the assessment",
            f"{joiner.name} joins on {joiner.date_of_joining:%d %b %Y} and has not submitted "
            "their COMPASS answers. They are routed to manual pairing.\n\n"
            f"Open: {emails.frontend_url()}/hr/joiners/{joiner.pk}",
            joiner=joiner,
        )
        count += 1
    return count


def send_buddy_reminders(today: date) -> int:
    """Remind buddies who have not completed their profile, weekly, at most 3 times."""
    done = set(
        Response.objects.filter(
            assessment_code=Response.Code.BUDDY, question_set=QuestionSet.active(), submitted_at__isnull=False
        ).values_list("buddy_id", flat=True)
    )
    count = 0
    for buddy in Buddy.objects.exclude(pool_status=Buddy.PoolStatus.REMOVED):
        if buddy.pk in done:
            continue
        # Send the next reminder that is due: one per run, up to BUDDY_MAX_REMINDERS in total.
        for number in range(1, BUDDY_MAX_REMINDERS + 1):
            if Notification.objects.filter(key=f"buddy_reminder:{buddy.pk}:{number}").exists():
                continue
            due_on = buddy.date_added_to_pool + timedelta(
                days=BUDDY_FIRST_REMINDER_AFTER_DAYS + BUDDY_REMINDER_EVERY_DAYS * (number - 1)
            )
            if today >= due_on and emails.send_buddy_reminder(buddy, number):
                count += 1
            break
    return count


def alert_switch_email(today: date) -> int:
    """On their joining day, remind the admins to move joiners added from the LMS to their company
    email there (Learners → the joiner → Switch to company email). One email a day listing them all."""
    joiners = list(Joiner.objects.filter(lms_user_id__isnull=False, date_of_joining=today, company_email="")
                   .order_by("name"))
    if not joiners:
        return 0
    lines = "\n".join(f"• {j.name} ({j.candidate_id}), signs in with {j.personal_email}" for j in joiners)
    sent = emails.alert_admins(
        f"switch_email:{today.isoformat()}",
        f"{len(joiners)} new joiner{'s' if len(joiners) > 1 else ''} start today: switch to company email",
        f"These joiners start today and still sign in to the United LMS with their personal email:\n\n{lines}\n\n"
        "Once they have their United Group email, open the United LMS → Learners → the joiner → "
        "Switch to company email, and enter it with their employee ID. Their password stays the same.",
    )
    return len(joiners) if sent else 0


def run_all(today: date | None = None) -> dict:
    from feedback.jobs import close_finished_pairings, send_review_requests

    from .prejoining import send_all_due

    today = today or timezone.localdate()
    return {
        "review_requests": send_review_requests(today),
        "closed_pairings": close_finished_pairings(today),
        "prejoining_emails": send_all_due(today),
        "routed_to_manual": route_overdue_to_manual(today),
        "buddy_reminders": send_buddy_reminders(today),
        "switch_email_alerts": alert_switch_email(today),
    }
