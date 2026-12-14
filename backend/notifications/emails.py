"""Every COMPASS email lives here. Each is sent at most once per key.

Joiners and buddies never get a link to act on: every email tells them what to do and gives them
the portal's sign-in link with their username and password, where everything is waiting for them.
Bodies are written in the light markup of render.py and sent formatted, with a plain-text copy.
A joiner gets five emails before joining (welcome, login details, our story, Day 1, see you
tomorrow; see prejoining.py) and the buddy review after their induction."""
import logging
from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import get_connection, send_mail
from django.db import IntegrityError
from django.utils import timezone

from .models import Notification
from .render import render

logger = logging.getLogger(__name__)

# The mail-server connection the emails sent together share (see one_connection), or None.
_shared = ContextVar("compass_mail_connection", default=None)


@contextmanager
def one_connection():
    """Send the emails inside on one sign-in to the mail server. Five sign-ins within a few
    seconds (a joiner added the day before joining gets five emails at once) can make the server
    refuse some. If this sign-in fails, each email tries its own as usual."""
    connection = get_connection()
    try:
        connection.open()
    except Exception:
        logger.exception("Could not sign in to the mail server; each email will try on its own")
        connection = None
    token = _shared.set(connection)
    try:
        yield
    finally:
        _shared.reset(token)
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass

SIGN_OFF = "Team United\nUnited Group"


def stamp() -> str:
    """A key part for an email the admin asks for, so asking again sends it again."""
    return timezone.now().strftime("%Y%m%d%H%M%S%f")


def frontend_url() -> str:
    return getattr(settings, "FRONTEND_URL", "http://localhost:8000")


def lms_url() -> str:
    """The United LMS, where people added from it sign in (see lms/)."""
    return getattr(settings, "LMS_URL", "").rstrip("/")


def lms_email(person) -> str:
    """The email an LMS-linked person signs in to the LMS with: a joiner's company email once they
    have one, else their personal email; a buddy's email."""
    return person.email_to if hasattr(person, "candidate_id") else person.email


def lms_sign_in(person, button="Sign in to the United LMS", password=None, first_time=False) -> str:
    """The sign-in button for someone added from the LMS: no COMPASS username or password, as they
    sign in to the LMS. With `password` (made by the LMS when it created their account, never saved
    here) the email gives it; the LMS asks them to choose their own at the first sign-in. Without one,
    the first email (`first_time`) tells them to sign up, as before the LMS made accounts itself;
    later emails just say to sign in."""
    if password:
        return (
            f"[[{button}|{lms_url()}/login]]\n\n"
            f"Sign in as a **Learner** with:\nEmail: **{lms_email(person)}**\nPassword: **{password}**\n\n"
            "You'll be asked to choose your own password the first time you sign in.\n\n"
        )
    if first_time:
        candidate = getattr(person, "candidate_id", None)
        how = ("First time? Choose **Learner**, then **Sign up** with this email address"
               + (f" and your Candidate ID **{candidate}**" if candidate else "") + ".")
    else:
        how = "Forgot your password? Ask HR to send your sign-in details again."
    return (
        f"[[{button}|{lms_url()}/login]]\n\n"
        f"Sign in as a **Learner** with **{lms_email(person)}** and your password. {how}\n\n"
    )


def admin_recipients() -> list:
    """Every Program admin with an email address, or the shared alert address."""
    found = list(
        get_user_model().objects.filter(is_active=True, is_staff=True).exclude(email="")
        .values_list("email", flat=True)
    )
    return found or [getattr(settings, "ALERT_EMAIL", "compass-admin@united-group.local")]


def send_once(key, to, subject, body, *, kind, joiner=None, buddy=None, pairing=None) -> bool:
    """Send one email unless this key was already sent. Returns True if it was sent now."""
    recipients = [to] if isinstance(to, str) else list(to)
    skip = tuple(f"@{d}" for d in getattr(settings, "EMAIL_SKIP_DOMAINS", []))
    recipients = [r for r in recipients if r and not r.lower().endswith(skip)]
    if not recipients or Notification.objects.filter(key=key).exists():
        return False
    text, html = render(body)
    shared = _shared.get()
    try:
        send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, recipients, fail_silently=False, html_message=html,
                  connection=shared)
    except Exception:
        if shared is None:
            raise
        # The shared connection dropped: this and the next emails each sign in on their own.
        _shared.set(None)
        send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, recipients, fail_silently=False, html_message=html)
    try:
        Notification.objects.create(
            key=key, kind=kind, to_email=", ".join(recipients), subject=subject,
            joiner=joiner, buddy=buddy, pairing=pairing,
        )
    except IntegrityError:
        pass
    return True


def first_name(name: str) -> str:
    parts = (name or "").split()
    return parts[0] if parts else ""


def username(person) -> str:
    return getattr(person, "candidate_id", None) or person.employee_id


def long_date(day) -> str:
    return f"{day.day} {day:%B %Y}"  # 1 December 2026


def day_date(day) -> str:
    return f"{day:%A}, {long_date(day)}"  # Tuesday, 1 December 2026


def sign_in_line(person, button="Sign in to COMPASS") -> str:
    """The portal's sign-in button with their username and their one password, or for someone added
    from the LMS the LMS's sign-in button."""
    if person.lms_user_id:
        return lms_sign_in(person)
    return (
        f"[[{button}|{frontend_url()}/login]]\n\n"
        f"Username: **{username(person)}**\nPassword: **{person.fixed_password()}**\n\n"
    )


def _email(person, body: str, closing: str = "") -> str:
    """Hi, the body, an optional closing line ("See you soon,"), then Team United."""
    end = f"{closing}\n{SIGN_OFF}" if closing else SIGN_OFF
    return f"Hi {first_name(person.name)},\n\n{body}{end}"


# ---------- login details ----------

def send_login_details(person, kind: str, code: str, stamp: str) -> bool:
    """The username and password for a new joiner or buddy. The email log records the subject,
    not the body."""
    to = person.email_to if kind == "joiner" else person.email
    login_id = person.candidate_id if kind == "joiner" else person.employee_id
    if kind == "joiner":
        from compass_app.models import Joiner

        # What to do after signing in: only while the joiner still has the questions to answer.
        first_steps = (
            "After you login, head over to the 5 point Quiz on the Home Page and fill it up with your responses "
            "(there is no RIGHT or WRONG answer). You should also click on the Club section and fill in your "
            "interests in different activities.\n\n"
        ) if person.compass_status == Joiner.Status.AWAITING_ASSESSMENT else ""
        body = (
            "Here are your login details for COMPASS, United Group's buddy programme portal.\n\n"
            f"[[Sign in to COMPASS|{frontend_url()}/login]]\n\n"
            f"Username: **{login_id}**\n"
            f"Password: **{code}**\n\n"
            + first_steps
            + "Keep this email: you use the same password every time you sign in.\n\n"
            + joiner_questions(person)
            + "In COMPASS you'll also meet your buddy and follow your 4-week induction.\n\n"
        )
    else:
        body = (
            "Thank you for becoming a part of the growing **Buddy Champions** under the COMPASS program.\n\n"
            "To get you started, please click on the login link below and fill in the Username and Password, "
            "and just answer simple questions about your work style (there is no RIGHT or WRONG answer). "
            "Along with this, do fill in your interest in activities, under the **Clubs** section. That's it!\n\n"
            f"[[Sign in to COMPASS|{frontend_url()}/login]]\n\n"
            f"Username: **{login_id}**\n"
            f"Password: **{code}**\n\n"
            "As you match with an incoming new joiner, we will let you know about the possible match and the "
            "date your journey with the new joiner starts.\n\n"
            "Once again, thank you for saying 'Yes'. We truly appreciate it.\n\n"
        )
    return send_once(
        f"login_details:{kind}:{person.pk}:{stamp}", to, "Your COMPASS login details",
        _email(person, body), kind="login_details", **{kind: person},
    )


def send_lms_welcome(person, kind: str, password=None) -> bool:
    """For someone added from the LMS, in place of the login details: how to get into the United LMS
    and what to do there. Joiners: "Your first steps before joining" (email 2). Buddies: "Welcome to
    Buddy Champions"."""
    if kind == "joiner":
        from compass_app.models import Joiner

        first_steps = (
            "After you sign in, open **My joining**, answer the 5 quick questions (there is no RIGHT or WRONG "
            "answer) and pick your interests under **Club**.\n\n"
        ) if person.compass_status == Joiner.Status.AWAITING_ASSESSMENT else ""
        body = (
            "Your COMPASS buddy programme is in the United LMS, our learning portal. Here's how to get in.\n\n"
            + lms_sign_in(person, password=password, first_time=True)
            + first_steps
            + joiner_questions(person)
            + "In **My joining** you'll also meet your buddy and follow your 4-week induction. Your learning "
              "courses open on your joining day.\n\n"
        )
        return send_once(f"lms_welcome:joiner:{person.pk}", person.email_to, "Your first steps before joining",
                         _email(person, body), kind="lms_welcome", joiner=person)
    body = (
        "Thank you for becoming a part of the growing **Buddy Champions** under the COMPASS program.\n\n"
        "To get you started, sign in to the United LMS, open **Buddy profile** and answer simple questions "
        "about your work style (there is no RIGHT or WRONG answer). Along with this, do fill in your interest "
        "in activities, under the **Clubs** section. That's it!\n\n"
        + lms_sign_in(person, password=password, first_time=True)
        + "As you match with an incoming new joiner, we will let you know about the possible match and the "
          "date your journey with the new joiner starts.\n\n"
          "Once again, thank you for saying 'Yes'. We truly appreciate it.\n\n"
    )
    return send_once(f"lms_welcome:buddy:{person.pk}", person.email, "Welcome to Buddy Champions",
                     _email(person, body), kind="lms_welcome", buddy=person)


def send_lms_sign_in_details(person, kind: str, password: str, linked=False) -> bool:
    """A new LMS password for someone COMPASS already knows: one the LMS made again ("Resend sign-in
    details"), or the first one for someone COMPASS linked rather than added (`linked`: an existing
    buddy or joiner whose answers and history carry on). Every call sends, so each key is new."""
    from django.utils import timezone

    if linked and kind == "buddy":
        subject = "Your COMPASS buddy profile is now in the United LMS"
        intro = ("The COMPASS buddy programme has moved to the United LMS, our learning portal. Your buddy "
                 "profile, answers and history are all kept, so there's nothing to fill in again.\n\n")
    elif linked:
        subject = "Your COMPASS joining is now in the United LMS"
        intro = ("Your COMPASS joining has moved to the United LMS, our learning portal. Everything so far "
                 "is kept: open **My joining** there.\n\n")
    else:
        subject = "Your United LMS sign-in details"
        intro = "Here are your new sign-in details for the United LMS, where your COMPASS programme lives.\n\n"
    body = intro + lms_sign_in(person, password=password)
    key = f"lms_sign_in:{kind}:{person.pk}:{timezone.now().timestamp()}"
    return send_once(key, lms_email(person), subject, _email(person, body), kind="lms_sign_in",
                     **({"joiner": person} if kind == "joiner" else {"buddy": person}))


# ---------- joiner: the questions ----------

BUDDY_IS = (
    "Every new joiner at United Group gets a buddy: a colleague who's been with us a while and will "
    "help you find your feet in your first 4 weeks. They're the person to ask the everyday questions, "
    "like where the good lunch spots are or how things really get done around here."
)


def joiner_questions(joiner) -> str:
    """The "help us find your buddy" part of the login email, while the joiner still has to answer."""
    from compass_app.models import Joiner, Settings

    if joiner.compass_status != Joiner.Status.AWAITING_ASSESSMENT:
        return ""
    due = joiner.quiz_due(Settings.load().manual_cutoff_day)
    return (
        "## One thing to do now: help us find your buddy\n"
        f"{BUDDY_IS}\n\n"
        "To find someone you'll get along with, please sign in and answer two short sets of questions:\n"
        "• How you like to work: five quick questions, no right or wrong answers.\n"
        "• What you enjoy outside work: your hobbies and interests, so we can tell you about our clubs "
        "and teams, from sports to books to cooking.\n\n"
        f"Please complete it by **{day_date(due)}**. Your answers are only used to match you with a "
        "buddy and suggest clubs you might enjoy. They aren't used to assess you in any way.\n\n"
    )


def send_joiner_reminder(joiner, reminder_day) -> bool:
    """Sent only when the Program admin presses Send reminder on the joiner's page."""
    body = (
        "A quick reminder: we haven't received your COMPASS answers yet. They help us choose "
        "your buddy before you start.\n\n"
        f"{sign_in_line(joiner)}"
    )
    return send_once(
        f"nj_reminder:{joiner.pk}:{reminder_day}", joiner.email_to,
        "Reminder: your COMPASS buddy questions", _email(joiner, body),
        kind="joiner_reminder", joiner=joiner,
    )


# ---------- buddy: the profile ----------

def send_buddy_reminder(buddy, number) -> bool:
    body = (
        "A reminder to complete your COMPASS buddy profile so we can match you with new joiners.\n\n"
        f"{sign_in_line(buddy)}"
    )
    return send_once(
        f"buddy_reminder:{buddy.pk}:{number}", buddy.email,
        "Reminder: complete your COMPASS buddy profile", _email(buddy, body),
        kind="buddy_reminder", buddy=buddy,
    )


def send_buddy_retake(buddy, stamp: str) -> bool:
    body = (
        "Please retake your COMPASS buddy profile. It only takes about 2 minutes, and it keeps "
        "your matches accurate.\n\n"
        f"{sign_in_line(buddy)}"
    )
    return send_once(
        f"buddy_retake:{buddy.pk}:{stamp}", buddy.email,
        "Please retake your COMPASS buddy profile", _email(buddy, body),
        kind="buddy_retake", buddy=buddy,
    )


# ---------- assigning a buddy ----------

def send_assignment(pairing) -> None:
    """Tell the joiner who their buddy is, and the buddy who their joiner is. The pairing is already
    active: nobody has to accept. Each email is sent on its own, so a problem with one still sends
    the other."""
    try:
        send_buddy_to_joiner(pairing)
    except Exception:
        logger.exception("Could not email the joiner about pairing %s", pairing.pk)
    send_joiner_to_buddy(pairing)


def send_buddy_to_joiner(pairing) -> bool:
    """"Meet your COMPASS Buddy": who their buddy is, from Learning & Development. A changed buddy is
    a new pairing, so the joiner hears about the new one too."""
    joiner, buddy = pairing.joiner, pairing.buddy
    who = buddy.name + (f", {buddy.designation}" if buddy.designation else "") + f", {buddy.department} ({buddy.location})"
    body = (
        f"Hi {first_name(joiner.name)},\n\n"
        "We're so glad to have you onboard.\n\n"
        f"To help you settle in, your colleague {who}, has been assigned as your COMPASS Buddy.\n\n"
        f"{first_name(buddy.name)} will be your go-to person for everyday questions during your entire "
        "Induction program. That covers questions like where things are, who to ask for what, and how "
        "things work around here. No question is too small.\n\n"
        + ("Also, your induction agenda is available under **My joining** in the United LMS, so you'll "
           "know what's coming up each week.\n\n"
           f"[[See your buddy and induction|{lms_url()}/login]]\n\n"
           if joiner.lms_user_id else
           "Also, your induction agenda is available in COMPASS, so you'll know what's coming up each week.\n\n"
           f"[[See your buddy and induction in COMPASS|{frontend_url()}/login]]\n\n")
        + "We hope you have a great start, and we're looking forward to seeing you succeed.\n\n"
        "Warm regards,\nLearning & Development\nUnited Group"
    )
    return send_once(
        f"assigned_joiner:{pairing.pk}", joiner.email_to, f"Meet your COMPASS Buddy - {buddy.name}!",
        body, kind="assigned_joiner", joiner=joiner, buddy=buddy, pairing=pairing,
    )


def send_joiner_to_buddy(pairing) -> bool:
    """You are this joiner's buddy: who they are, and the 4 weeks to help them through."""
    joiner, buddy = pairing.joiner, pairing.buddy
    dates = f"from {pairing.start_date:%d %b %Y} to {pairing.end_date:%d %b %Y}"
    to_buddy = (
        f"You have been assigned as the COMPASS buddy for {joiner.name}"
        f"{', ' + joiner.designation if joiner.designation else ''} ({joiner.department}, {joiner.location}), "
        f"who joins on {joiner.date_of_joining:%d %b %Y}.\n\n"
        f"Please help them through their 4-week induction, {dates}. You can follow their "
        "induction progress in COMPASS.\n\n"
        f"{sign_in_line(buddy)}"
    )
    return send_once(
        f"assigned_buddy:{pairing.pk}", buddy.email, f"You are {joiner.name}'s COMPASS buddy",
        _email(buddy, to_buddy), kind="assigned_buddy", joiner=joiner, buddy=buddy, pairing=pairing,
    )


def send_assignment_removed(pairing, joiner_deleted=False) -> bool:
    """The admin changed the buddy, or deleted the joiner: tell the buddy who is no longer assigned."""
    joiner, buddy = pairing.joiner, pairing.buddy
    why = (f"{joiner.name} has been taken out of COMPASS" if joiner_deleted
           else f"COMPASS has changed the buddy for {joiner.name}")
    body = (
        f"{why}, so you no longer need to look after them. "
        "Thank you, and nothing else is needed from you.\n\n"
    )
    return send_once(
        f"unassigned_buddy:{pairing.pk}", buddy.email, f"You are no longer {joiner.name}'s buddy",
        _email(buddy, body), kind="unassigned_buddy", joiner=joiner, buddy=buddy, pairing=pairing,
    )


# ---------- the buddy review and induction feedback after the 4 weeks ----------

def send_review_request(pairing) -> bool:
    joiner, buddy = pairing.joiner, pairing.buddy
    body = (
        f"You have finished your 4-week induction. Please tell us how {buddy.name} helped you, and how "
        "your induction went: two short forms on your COMPASS home page, a few minutes in all.\n\n"
        f"{sign_in_line(joiner)}"
    )
    return send_once(
        f"review:{pairing.pk}", joiner.email_to, "How was your COMPASS buddy?",
        _email(joiner, body), kind="review_request", joiner=joiner, buddy=buddy, pairing=pairing,
    )


# ---------- alerts to the Program admins ----------

def alert_admins(key, subject, body, joiner=None) -> bool:
    return send_once(key, admin_recipients(), subject, body, kind="admin_alert", joiner=joiner)


def alert_no_good_match(joiner, tier_reached: str) -> bool:
    """Once per joiner and result, however often their match is refreshed."""
    if tier_reached == "MANUAL":
        detail = "No buddy reached 3 of 5. Please pair this joiner manually."
    else:
        detail = "Only Weaker matches (3 of 5) were found. Please review them."
    return alert_admins(
        f"no_good_match:{joiner.pk}:{tier_reached}",
        f"No Strong or Good match for {joiner.name}",
        f"{joiner.name} joins on {joiner.date_of_joining:%d %b %Y}.\n"
        f"Search reached: {tier_reached}.\n{detail}\n\n"
        f"Open the match review: {frontend_url()}/hr/joiners/{joiner.pk}",
        joiner=joiner,
    )
