"""The existing COMPASS buddies, ready to bring into the United LMS. Changes nothing.

    python manage.py lms_buddy_report --learners lms_learners.csv --out buddies_for_lms.csv

--learners (optional) is the LMS's export of its learners; it needs an "email" column. The report
says for each buddy whether the LMS already has a learner with their email. --out is a CSV in the
LMS's import format (compass_role = buddy): importing it in LMS Learners makes each one a buddy there,
and COMPASS links the buddy it already has (same employee id), so their answers and history stay.
Removed buddies and buddies already linked are left out.
"""
import csv
from collections import Counter

from django.core.management.base import BaseCommand

from compass_app.models import Buddy

COLUMNS = ["compass_role", "employee_id", "name", "email", "department", "location", "brand", "designation",
           "in_lms"]


class Command(BaseCommand):
    help = "List existing COMPASS buddies as an LMS import file, and which ones are already LMS learners."

    def add_arguments(self, parser):
        parser.add_argument("--learners", help="the LMS learners export (CSV with an email column)")
        parser.add_argument("--out", default="buddies_for_lms.csv", help="where to write the import file")

    def handle(self, *args, learners=None, out="buddies_for_lms.csv", **options):
        lms_emails = Counter()
        if learners:
            with open(learners, newline="", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    email = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}.get("email", "")
                    if email:
                        lms_emails[email.lower()] += 1

        buddies = (Buddy.objects.exclude(pool_status=Buddy.PoolStatus.REMOVED)
                   .filter(lms_user_id__isnull=True).order_by("name"))
        counts = Counter()
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(COLUMNS)
            for b in buddies:
                found = lms_emails[b.email.lower()]
                in_lms = "not checked" if not learners else ("yes" if found == 1 else "several" if found else "no")
                counts[in_lms] += 1
                writer.writerow(["buddy", b.employee_id, b.name, b.email, b.department, b.location, b.brand,
                                 b.designation, in_lms])

        self.stdout.write(f"{sum(counts.values())} buddies written to {out}.")
        if learners:
            self.stdout.write(f"  already LMS learners (same email): {counts['yes']}")
            self.stdout.write(f"  not LMS learners yet: {counts['no']}")
            if counts["several"]:
                self.stdout.write(self.style.WARNING(
                    f"  {counts['several']} emails belong to several LMS learners: fix those by hand first."))
        self.stdout.write("Nothing in COMPASS was changed.")
