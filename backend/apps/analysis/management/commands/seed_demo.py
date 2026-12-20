"""Seed the demo accounts and one synthetic demo patient (roadmap L3.5).

    python manage.py seed_demo
    python manage.py seed_demo --family-email someone@real-mailbox.example --notify --password '<your choice>'

Creates (all synthetic, nothing here is a real person):

  * one doctor, one pharmacist and one family user (e-mail marked verified, so the family account is usable),
  * the family user's time zone is Europe/London (`User.timezone`, validated against the IANA list),
  * one patient owned by the doctor, with the medicines "Napa" and "Ace" entered as manual medications,
  * one active `family_view` consent and one `FamilyLink` from that patient to the family user.

What it deliberately does NOT do (docs/rule.md):

  * It never invents a brand mapping. "Napa" and "Ace" are resolved with the same `resolve_brand` the app uses. If a
    name is not resolved (or only a spelling/fuzzy match), the command stops BEFORE writing anything and says so.
  * It never marks a mapping as verified and never touches the brand tables.
  * It writes no analysis run, no findings and no notification. Alerts come only from a real analysis.
  * It stores no password in the repo. Without --password (or the DEMO_PASSWORD environment variable) it generates a
    random one and prints it once, for the accounts it creates. Existing accounts keep their password.
  * The family alert e-mail stays OFF (the default) unless you pass --notify.

Re-running is safe: accounts, the patient, the medications, the consent and the link are found again, not duplicated.

Two things worth knowing before a demo:

  * Napa and Ace resolve to the same generic, so they form a duplicate group. They are only ONE distinct drug, and
    an analysis needs at least two distinct drugs (`not_enough_drugs`). The duplicate shows at medication entry and in
    the counter check; to also run an analysis, add a third, different medicine with --brand (e.g. --brand Napa
    --brand Ace --brand <another brand that resolves>).
  * The default addresses end in `.test` (a reserved name): they cannot receive mail. To see the alert e-mail,
    pass a real mailbox with --family-email and --notify.
"""
import os
import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts import timezones
from apps.accounts.models import User
from apps.clinical.models import Medication
from apps.drugs import services as drug_services
from apps.drugs.models import Drug
from apps.patients import services as patient_services
from apps.patients.models import FamilyLink, Patient

DEFAULT_BRANDS = ("Napa", "Ace")
DEFAULT_RELATIONSHIP = "child"  # free text (max 30); the serializer documents "child, spouse, father" as examples
FAMILY_TIMEZONE = "Europe/London"
DEMO_PATIENT_NAME = "Demo patient (synthetic)"
GRANTED_BY = "Patient"  # one of the three roles the consent form offers; this record is demo data
EMAIL_DOMAIN = "demo.predictrx.test"

ACCOUNTS = (
    # key, role, display name, default e-mail
    ("doctor", "doctor", "Demo Doctor", f"demo.doctor@{EMAIL_DOMAIN}"),
    ("pharmacist", "pharmacist", "Demo Pharmacist", f"demo.pharmacist@{EMAIL_DOMAIN}"),
    ("family", "family", "Demo Family", f"demo.family@{EMAIL_DOMAIN}"),
)


class Command(BaseCommand):
    help = "Create the demo doctor, pharmacist, family user (London time zone) and a synthetic patient with Napa + Ace."

    def add_arguments(self, parser):
        parser.add_argument("--doctor-email", default=None)
        parser.add_argument("--pharmacist-email", default=None)
        parser.add_argument("--family-email", default=None)
        parser.add_argument("--password", default=None,
                            help="Password for the accounts this run creates (default: $DEMO_PASSWORD, else random).")
        parser.add_argument("--brand", action="append", default=None, metavar="NAME",
                            help="Medicine to enter for the patient; repeat for more. Default: Napa and Ace.")
        parser.add_argument("--relationship", default=DEFAULT_RELATIONSHIP,
                            help="Relationship text on the family link (default: child).")
        parser.add_argument("--notify", action="store_true",
                            help="Turn the family alert e-mail ON for the link (default: off).")
        parser.add_argument("--grant-analysis", action="store_true",
                            help="Also record an `analysis` consent for the patient (default: only `family_view`).")

    # ------------------------------------------------------------------------------------------ resolve first
    def _resolve_brands(self, brands: list[str]) -> list[tuple[str, Drug, dict]]:
        """Every brand must resolve by an exact or generic-name match BEFORE anything is written."""
        resolved = []
        for brand in brands:
            result = drug_services.resolve_brand(brand)
            if result.get("status") != "resolved":
                raise CommandError(
                    f"'{brand}' is not resolved in this database (reason: {result.get('reason', 'unknown')}). "
                    "seed_demo never invents a brand mapping. Add a sourced mapping first (Django admin, or "
                    "`manage.py load_brand_mappings --path <csv with source, source_ref, source_accessed>`), "
                    "then run seed_demo again. Nothing was written."
                )
            if result.get("match_type") == "fuzzy":
                raise CommandError(
                    f"'{brand}' only matched by spelling (fuzzy) to '{result.get('generic')}'. A spelling match is a "
                    "hint, never a link. Use the exact brand or generic name. Nothing was written."
                )
            drug = Drug.objects.filter(pk=result.get("drug_id")).first()
            if drug is None:
                raise CommandError(f"'{brand}' resolved to a drug id that is not in the Drug table. Nothing was written.")
            resolved.append((brand, drug, result))
        return resolved

    # ------------------------------------------------------------------------------------------ accounts
    def _account(self, role: str, display_name: str, email: str, password: str, timezone_name: str, created: dict):
        email = email.strip().lower()
        existing = User.objects.find_by_email(email)
        if existing is not None:
            if existing.role != role:
                raise CommandError(
                    f"{email} already exists with the role '{existing.role}', not '{role}'. "
                    "A role is never changed by seed_demo (one mailbox = one account = one role). Use another address."
                )
            if not existing.email_verified:
                self.stdout.write(self.style.WARNING(
                    f"  {role}: {email} exists but its e-mail is not verified; left as it is."))
            if timezone_name and existing.timezone != timezone_name:
                self.stdout.write(self.style.WARNING(
                    f"  {role}: {email} exists with time zone '{existing.timezone or '(project default)'}', "
                    f"not '{timezone_name}'; left as it is."))
            return existing
        extra = {"display_name": display_name, "email_verified": True}
        if timezone_name:
            extra["timezone"] = timezone_name
        user = User.objects.create_user(email=email, password=password, role=role, **extra)
        created[role] = email
        return user

    # ------------------------------------------------------------------------------------------ main
    def handle(self, *args, **opts):
        brands = [b.strip() for b in (opts["brand"] or list(DEFAULT_BRANDS)) if b and b.strip()]
        if not brands:
            raise CommandError("Give at least one --brand.")
        if not timezones.is_valid_timezone(FAMILY_TIMEZONE):
            raise CommandError(f"The time-zone database on this machine does not know '{FAMILY_TIMEZONE}'.")
        relationship = (opts["relationship"] or "").strip()
        if not relationship or len(relationship) > 30:
            raise CommandError("--relationship must be 1 to 30 characters.")

        resolved = self._resolve_brands(brands)

        password = opts["password"] or os.environ.get("DEMO_PASSWORD") or ""
        generated = not password
        if generated:
            password = secrets.token_urlsafe(16)

        emails = {
            "doctor": opts["doctor_email"] or ACCOUNTS[0][3],
            "pharmacist": opts["pharmacist_email"] or ACCOUNTS[1][3],
            "family": opts["family_email"] or ACCOUNTS[2][3],
        }
        if len({e.strip().lower() for e in emails.values()}) != 3:
            raise CommandError("The doctor, pharmacist and family e-mail addresses must all be different.")

        created_accounts: dict[str, str] = {}
        with transaction.atomic():
            users = {}
            for key, role, display_name, _default in ACCOUNTS:
                users[key] = self._account(
                    role, display_name, emails[key], password,
                    FAMILY_TIMEZONE if key == "family" else "", created_accounts,
                )

            patient = Patient.objects.filter(owner=users["doctor"], name=DEMO_PATIENT_NAME).first()
            if patient is None:
                patient = patient_services.create_patient(owner=users["doctor"], data={"name": DEMO_PATIENT_NAME})

            added = []
            for brand, drug, _result in resolved:
                if Medication.objects.filter(patient=patient, brand_name__iexact=brand).exists():
                    continue
                patient_services.add_medication(
                    patient, {"raw_text": brand, "brand_name": brand, "drug_id": drug.pk})
                added.append(brand)

            family_consent = patient.consents.filter(scope=patient_services.FAMILY_SCOPE, revoked_at__isnull=True).first()
            if family_consent is None:
                family_consent = patient_services.grant_consent(
                    patient, scope=patient_services.FAMILY_SCOPE, granted_by=GRANTED_BY)
            if opts["grant_analysis"] and not patient.consents.filter(
                    scope=patient_services.ANALYSIS_SCOPE, revoked_at__isnull=True).exists():
                patient_services.grant_consent(patient, scope=patient_services.ANALYSIS_SCOPE, granted_by=GRANTED_BY)

            link = FamilyLink.objects.filter(patient=patient, family_user=users["family"]).first()
            repaired = False
            if link is None:
                link = FamilyLink.objects.create(
                    patient=patient, family_user=users["family"], relationship=relationship,
                    consent=family_consent, notify_enabled=bool(opts["notify"]),
                )
            else:
                if not link.is_active or link.consent_id != family_consent.id:
                    link.is_active = True  # this is the synthetic demo patient: re-running restores the demo state
                    link.consent = family_consent
                    link.save(update_fields=["is_active", "consent"])
                    repaired = True
                if opts["notify"] and not link.notify_enabled:
                    patient_services.set_family_notify(patient, link.pk, True)

        self._report(patient, resolved, added, created_accounts, emails, password, generated, link, repaired, opts)

    # ------------------------------------------------------------------------------------------ output
    def _report(self, patient, resolved, added, created_accounts, emails, password, generated, link, repaired, opts):
        out = self.stdout.write
        out(self.style.SUCCESS("Demo data is ready. Everything here is synthetic."))
        out(f"  patient: {patient.patient_code} ({DEMO_PATIENT_NAME}), "
            f"medicines added this run: {', '.join(added) if added else 'none (already there)'}")
        for brand, drug, result in resolved:
            out(f"    {brand} -> {drug.generic_name} (match: {result.get('match_type')}, "
                f"mapping verified: {result.get('verified')}, source: {result.get('source')})")
        if len({drug.pk for _b, drug, _r in resolved}) < len(resolved):
            out("  note: some of these medicines are the same generic, so they form a duplicate group.")
        else:
            out(self.style.WARNING(
                "  warning: these medicines do not share a generic, so there is no duplicate in this list."))
        if len({drug.pk for _b, drug, _r in resolved}) < 2:
            out("  note: an analysis needs at least two distinct drugs; add one with --brand to run one.")
        out(f"  family link: relationship '{link.relationship}', alert e-mail {'ON' if link.notify_enabled else 'OFF'}, "
            f"family time zone {FAMILY_TIMEZONE}")
        if repaired:
            out("  the existing family link was switched back on and re-pointed to the active family_view consent.")
        if opts["grant_analysis"]:
            out("  analysis consent recorded.")

        out("Accounts:")
        for key, role, _name, _default in ACCOUNTS:
            state = "created" if role in created_accounts else "already existed (password unchanged)"
            out(f"  {role:<10} {emails[key]}  [{state}]")
        if created_accounts:
            if generated:
                out(self.style.WARNING(f"Password for the accounts created now: {password}  (shown once, not stored)"))
            else:
                out("Password for the accounts created now: the one you supplied.")
        if emails["family"].endswith(".test"):
            out(self.style.WARNING(
                "The family address ends in .test and cannot receive mail. Use --family-email with a real mailbox "
                "to see the alert e-mail."))
        out("This command wrote no analysis run and no alert: those come only from a real analysis.")
