"""
Create (or update) a platform super admin that can do everything.

This account is:
  * a Django superuser + staff member  -> full access to /admin/ where it can
    create, edit and delete ANY record in ANY app directly; and
  * an active `institution_admin` member of EVERY institution -> so it can also
    use the React app's screens for each ministry/agency (including the Justice
    / MOJ project) to create and edit forms like a normal admin.

Idempotent: safe to run repeatedly. Re-running resets the password and
re-asserts the memberships.

The password is NEVER stored in this file. Supply it at runtime, either
with --password or via the SUPER_ADMIN_PASSWORD environment variable.

Usage (runs against whatever DATABASE_URL / DATABASES points at):

    # password from an environment variable (does not show in shell history)
    SUPER_ADMIN_PASSWORD='StrongPass!2026' python manage.py create_super_admin

    # or pass it explicitly, optionally with a custom username/email
    python manage.py create_super_admin --username justice_admin \
        --email justice.admin@ndo.gov.lr --password 'StrongPass!2026'
"""

import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import (
    Institution,
    CustomUser,
    UserProfile,
    InstitutionMembership,
)

DEFAULT_USERNAME = "superadmin"
DEFAULT_EMAIL = "superadmin@ndo.gov.lr"


class Command(BaseCommand):
    help = "Create or update a platform super admin (superuser + admin of all institutions)."

    def add_arguments(self, parser):
        parser.add_argument("--username", default=DEFAULT_USERNAME)
        parser.add_argument("--email", default=DEFAULT_EMAIL)
        parser.add_argument(
            "--password",
            default=None,
            help="Password; falls back to the SUPER_ADMIN_PASSWORD env var.",
        )
        parser.add_argument(
            "--first-name", default="Super", dest="first_name",
        )
        parser.add_argument(
            "--last-name", default="Admin", dest="last_name",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        username = options["username"]
        email = options["email"]
        password = options["password"] or os.environ.get("SUPER_ADMIN_PASSWORD")
        if not password:
            raise CommandError(
                "No password provided. Pass --password or set the "
                "SUPER_ADMIN_PASSWORD environment variable."
            )

        user, created = CustomUser.objects.get_or_create(
            username=username,
            defaults={"email": email},
        )
        user.email = email
        user.first_name = options["first_name"]
        user.last_name = options["last_name"]
        user.is_active = True
        user.is_staff = True        # can reach /admin/
        user.is_superuser = True    # can do everything in /admin/
        user.set_password(password)
        user.save()

        UserProfile.objects.get_or_create(user=user)

        # Make the account an institution_admin of EVERY institution so the
        # React app's per-ministry screens (MOJ included) are fully usable.
        institutions = list(Institution.objects.all())
        for inst in institutions:
            InstitutionMembership.objects.update_or_create(
                user=user,
                institution=inst,
                defaults={
                    "role": "institution_admin",
                    "counties": [],   # empty = all counties in that institution
                    "is_active": True,
                },
            )

        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(
            f"{action} super admin '{username}'."
        ))
        self.stdout.write(self.style.SUCCESS(
            f"  superuser=True staff=True  admin of {len(institutions)} institutions: "
            f"{', '.join(i.code for i in institutions)}"
        ))
        self.stdout.write(self.style.WARNING(
            f"  Login username: {username}  (password set from your input)"
        ))
        self.stdout.write(
            "  App:   https://nationaldrugsobservatory-i26rw.sevalla.page\n"
            "  Admin: https://nationaldrugsobservatory-3syji.sevalla.app/admin/"
        )
