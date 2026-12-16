"""The joiner's emails before joining. Every joiner gets the same five, from Team United:

    1 Welcome to United Group                    when added
    2 Your COMPASS login details                 when added (emails.send_login_details): username,
                                                 password, and the 5 questions and hobbies to answer
    3 Get to know United Group                   14 days before joining: our story, values, handbook
    4 Everything you need for Day 1              3 days before joining
    5 See you tomorrow                           1 day before joining

and after the 4-week induction, 6 How was your COMPASS buddy? (feedback/jobs.py).

A joiner added later than an email's day gets it the day after they are added (or that same day
if they join the next day), so everyone gets all five. Every email is sent once (its key), so
send_due() is safe to run as often as you like. Joiners added before this series existed (no
added_on) get none of it. A blank setting or Day 1 detail leaves its line out instead of a gap.
"""
import logging
from datetime import date, timedelta

from compass_app.induction import current_pairing
from compass_app.models import Joiner, Settings

from .emails import _email, day_date, frontend_url, lms_url, long_date, send_once, username

logger = logging.getLogger(__name__)

COMPANY_DAYS_BEFORE = 14
DAY_ONE_DAYS_BEFORE = 3

VALUES = (
    "## What we stand for\n"
    "At United Group, five values guide how we work with each other and with our customers:\n"
    "1. **Staff Development.** We invest in your learning and help you grow into your full potential.\n"
    "2. **Building Trust.** We build strong bonds with everyone we work with, through respect, care and "
    "understanding.\n"
    "3. **Passion for Excellence.** Meeting expectations isn't enough. We keep looking for ways to do better.\n"
    "4. **Commitment.** We walk our talk, deliver what we've agreed, and own our actions and results.\n"
    "5. **One for All, All for Winning.** We value what each person brings and work as one team towards a "
    "shared goal.\n\n"
)


# ---------- the pieces the emails share ----------

def _where_and_when(joiner: Joiner, s: Settings) -> str:
    lines = [f"• Date: {day_date(joiner.date_of_joining)}"]
    if joiner.reporting_time:
        lines.append(f"• Time: please arrive by {joiner.reporting_time}")
    office = s.office_for(joiner.location)
    if office["address"]:
        where = office["address"] + (f" · [Map]({office['map_link']})" if office["map_link"] else "")
        lines.append(f"• Address: {where}")
    if joiner.contact_person:
        lines.append(f"• Ask for: {joiner.contact_person}, who'll be expecting you")
    if joiner.directions:
        lines.append(f"• Getting there: {joiner.directions}")
    return "## Where and when\n" + "\n".join(lines) + "\n\n"


def _card(icon, title, caption, url, action) -> str:
    """One card line for render.py. A "|" would split the card, so names lose it and addresses encode it."""
    clean = [str(x).replace("|", "/").replace("}}", "} }") for x in (icon, title, caption)]
    return f"{{{{card|{clean[0]}|{clean[1]}|{clean[2]}|{url.replace('|', '%7C')}|{action}}}}}"


def _video_cards(links: list) -> str:
    """Each story video as a card with a play icon: its name, "Video 2 of 4" under it, and Watch."""
    total = len(links)
    return "\n".join(
        _card("▶", link["label"] or ("Our story" if total == 1 else f"Video {n}"),
              f"Video {n} of {total}" if total > 1 else "A short film about United Group", link["url"], "Watch")
        for n, link in enumerate(links, start=1)
    )


def _handbook_links(links: list) -> str:
    """One handbook link is a button; several are numbered cards, each by its name."""
    if len(links) == 1:
        return f"[[{links[0]['label'] or 'Open the handbook'}|{links[0]['url']}]]"
    total = len(links)
    return "\n".join(
        _card(str(n), link["label"] or f"Handbook part {n}", f"Part {n} of {total}", link["url"], "Open")
        for n, link in enumerate(links, start=1)
    )


def _social(name: str, links: list) -> str:
    """"[LinkedIn](url)" for one unnamed page, else "LinkedIn ([United Group](url), [Careers](url))"."""
    if len(links) == 1 and not links[0]["label"]:
        return f"[{name}]({links[0]['url']})"
    pages = ", ".join(f"[{link['label'] or f'page {n}'}]({link['url']})" for n, link in enumerate(links, start=1))
    return f"{name} ({pages})"


def _buddy_name(joiner: Joiner):
    pairing = current_pairing(joiner)
    return pairing.buddy.name if pairing else None


def _send(joiner, kind, subject, body, closing=""):
    return send_once(f"{kind}:{joiner.pk}", joiner.email_to, subject, _email(joiner, body, closing),
                     kind=kind, joiner=joiner)


# ---------- the emails ----------

def welcome(joiner, s, today):
    """1. When added."""
    body = (
        "Welcome to United Group! We're really glad you said yes, and we're looking forward to having you "
        f"with us from {long_date(joiner.date_of_joining)}.\n\n"
        "We'd like to stay in touch until you join. Here's what you'll hear from us:\n"
        "• Your COMPASS login details, with a few quick questions so we can pair you with the right buddy\n"
        "• Our story, what we stand for, and your pre-joining handbook\n"
        "• Everything you need for Day 1\n"
        "• A short note the day before you join\n\n"
        "Our HR team will also write to you separately about your joining documents.\n\n"
        "If you have any questions before you join, just reply to this email. We're happy to help.\n\n"
    )
    return _send(joiner, "welcome", f"Welcome to United Group, {joiner.name.split()[0]}!", body, "Welcome aboard,")


def company(joiner, s, today):
    """3. Our story, values and handbook: 14 days before joining."""
    videos = s.story_video_links
    story = (
        "## Our story\n"
        + ("This short video shows" if len(videos) == 1 else "These short videos show")
        + " where we started, what we build today, and where we're headed.\n\n"
        f"{_video_cards(videos)}\n\n"
    ) if videos else ""
    handbook = (
        "## Your pre-joining handbook\n"
        "We've put together a short handbook with the essentials: who we are, what we do, how we work, and "
        "who's who. Read it whenever suits you; there's no test.\n\n"
        f"{_handbook_links(s.handbook_links)}\n\n"
    ) if s.handbook_links else ""
    links = [_social(name, found) for name, found in (("LinkedIn", s.linkedin_links), ("Instagram", s.instagram_links))
             if found]
    social = f"You can also follow us on {' and '.join(links)} to see what we're up to.\n\n" if links else ""
    body = (
        "Before you join us, we'd love you to get to know the company you're becoming part of.\n\n"
        f"{story}{VALUES}"
        "You'll see these in action from your first week.\n\n"
        f"{handbook}{social}"
        "We look forward to meeting you soon.\n\n"
    )
    return _send(joiner, "our_story", "Get to know United Group before you join", body, "Warm regards,")


def _confirm_button(joiner) -> str:
    """"Yes, I'll be there": in COMPASS with their username and password, or for someone added from
    the LMS, in the LMS under My joining."""
    if joiner.lms_user_id:
        return (
            f"[[Yes, I'll be there|{lms_url()}/login]]\n\n"
            "The button opens the United LMS: sign in as a **Learner**, open **My joining** and tap "
            "**Yes, I'll be there**.\n\n"
        )
    return (
        f"[[Yes, I'll be there|{frontend_url()}/login]]\n\n"
        f"The button opens COMPASS: sign in with username **{username(joiner)}** and password "
        f"**{joiner.fixed_password()}**, then tap **Yes, I'll be there**.\n\n"
    )


def day_one(joiner, s, today):
    """4. Where, when, what to bring and wear, who they'll meet: 3 days before joining."""
    manager = (f"{joiner.manager_name}, your manager, will meet you and walk you through your first few weeks"
               if joiner.manager_name else "You'll meet your manager")
    buddy = _buddy_name(joiner)
    buddy = f", and your buddy, {buddy}, will be around too" if buddy else ""
    wear = f"## What to wear\n{s.dress_code}\n\n" if s.dress_code else ""
    phone = (f"If anything changes, or you're running late on the day, call us on {s.contact_phone}.\n\n"
             if s.contact_phone else "")
    body = (
        "Almost there! Everyone here is looking forward to welcoming you. Here's everything you need for your "
        "first day.\n\n"
        + _where_and_when(joiner, s)
        + "## Please bring\n"
        "• The original documents listed in the email from our HR team, plus one set of photocopies\n\n"
        + wear
        + "## Who you'll meet\nYour day starts with a warm welcome and your joining kit. "
        f"{manager}{buddy}. We'll have lunch together.\n\n"
        + _confirm_button(joiner)
        + phone
    )
    return _send(joiner, "logistics", f"Everything you need for {day_date(joiner.date_of_joining)}", body,
                 f"See you on {joiner.date_of_joining:%A},")


def see_you_tomorrow(joiner, s, today):
    """5. The day before joining."""
    people = []
    if joiner.manager_name:
        people.append(f"{joiner.manager_name}, your manager, will meet you after your welcome session and "
                      "walk you through your first few weeks.")
    buddy = _buddy_name(joiner)
    if buddy:
        people.append(f"Your buddy, {buddy}, will be around too, so you'll have a friendly face to go to from "
                      "the start.")
    address = s.office_for(joiner.location)["address"]
    arrive = (f" by {joiner.reporting_time}" if joiner.reporting_time else "") + (f" at {address}" if address else "")
    reminder = f"please arrive{arrive}, and bring your documents" if arrive else "please bring your documents"
    body = (
        "Tomorrow's the day! Everyone here is looking forward to welcoming you.\n\n"
        + (" ".join(people) + "\n\n" if people else "")
        + f"A quick reminder: {reminder}.\n\n"
        + ("You'll get your United Group email on your first day. Until HR moves your account to it, keep "
           "signing in to the United LMS with this email address. Please don't create a new account.\n\n"
           if joiner.lms_user_id else "")
        + "Get a good night's sleep, and we'll see you tomorrow.\n\n"
    )
    return _send(joiner, "see_you_tomorrow", f"See you tomorrow, {joiner.name.split()[0]}!", body)


def date_changed(joiner, old):
    """When HR moves the joining date, later or earlier. Once for each new date."""
    body = (
        f"A quick update: your joining date has changed. You'll now join us on "
        f"**{day_date(joiner.date_of_joining)}**, instead of {long_date(old)}.\n\n"
        "Everything else stays the same. We'll send you a reminder the day before you join.\n\n"
    )
    return send_once(f"date_changed:{joiner.pk}:{joiner.date_of_joining.isoformat()}", joiner.email_to,
                     f"Your joining date is now {day_date(joiner.date_of_joining)}", _email(joiner, body, "See you soon,"),
                     kind="date_changed", joiner=joiner)


# ---------- which emails are due ----------

def _day(joiner: Joiner, days_before: int) -> date:
    """`days_before` joining, or the day after they were added if that is later (and still before
    joining), or the day they were added if they join the next day."""
    day = max(joiner.date_of_joining - timedelta(days=days_before), joiner.added_on + timedelta(days=1))
    return day if day < joiner.date_of_joining else joiner.added_on


def due(joiner: Joiner, today: date) -> list:
    """The emails due for this joiner today, in the order they are sent. Already-sent ones are
    skipped by their key. (The login details go out from people.welcome, when they are added.)"""
    days = (joiner.date_of_joining - today).days
    if joiner.added_on is None or days < 0 or joiner.compass_status == Joiner.Status.CLOSED:
        return []
    return [fn for fn, ok in (
        (welcome, True),
        (company, today >= _day(joiner, COMPANY_DAYS_BEFORE)),
        (day_one, days >= 1 and today >= _day(joiner, DAY_ONE_DAYS_BEFORE)),
        (see_you_tomorrow, days == 1),
    ) if ok]


def send_due(joiner: Joiner, today: date) -> int:
    """Each due email is sent on its own: one that fails (the mail server refusing a sign-in, say) is
    logged and left for the next daily run, and never stops the ones after it."""
    s = Settings.load()
    sent = 0
    for fn in due(joiner, today):
        try:
            sent += bool(fn(joiner, s, today))
        except Exception:
            logger.exception("Could not send the %s email to joiner %s", fn.__name__, joiner.pk)
    return sent


def send_all_due(today: date) -> int:
    count = 0
    for joiner in Joiner.objects.filter(added_on__isnull=False, date_of_joining__gte=today).exclude(
        compass_status=Joiner.Status.CLOSED
    ):
        count += send_due(joiner, today)
    return count
