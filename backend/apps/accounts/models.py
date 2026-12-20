from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models

from .email_canonical import canonical_email


class UserManager(BaseUserManager):
    use_in_migrations = True

    def find_by_email(self, email: str):
        """Return the account for this mailbox, using the canonical email identity."""
        value = (email or "").strip().lower()
        if not value:
            return None
        return self.filter(email_canonical=canonical_email(value)).first()

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        # Lower-case the whole address: otherwise A@x.com and a@x.com become two accounts.
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", "admin")
        return self._create(email, password, **extra)


class User(AbstractUser):
    ROLES = [("doctor", "Doctor"), ("pharmacist", "Pharmacist"), ("family", "Family"), ("admin", "Admin")]

    username = None
    email = models.EmailField(unique=True)
    # Canonical form of `email` (see email_canonical.py). Unique, so the same mailbox can never be two accounts,
    # whatever the case, Gmail dots, "+tag" or googlemail.com spelling. Always derived in save(): never set by hand.
    email_canonical = models.CharField(max_length=254, unique=True, editable=False)
    role = models.CharField(max_length=12, choices=ROLES, default="doctor")
    display_name = models.CharField(max_length=150, blank=True)
    preferred_language = models.CharField(max_length=5, default="bn")
    # IANA name such as "Asia/Dhaka" (validated in the serializer, see timezones.py). Blank = use settings.TIME_ZONE.
    timezone = models.CharField(max_length=64, blank=True, default="")
    # True once the owner opened the emailed link (or the mailbox was proven another way: reset link, Google/LinkedIn).
    email_verified = models.BooleanField(default=False)
    email_otp_hash = models.CharField(max_length=64, blank=True, default="")
    email_otp_expires_at = models.DateTimeField(blank=True, null=True)
    email_otp_attempts = models.PositiveSmallIntegerField(default=0)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []
    objects = UserManager()

    def save(self, *args, **kwargs):
        self.email_canonical = canonical_email(self.email)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "email" in update_fields:
            kwargs["update_fields"] = {*update_fields, "email_canonical"}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email