from django.conf import settings
from django.db import models


class CounterCheck(models.Model):
    """One pharmacy-counter check, as NUMBERS ONLY (pilot statistics).

    It deliberately stores no medicine name, no typed text, no drug id and no patient: the privacy guarantee is that
    there is nothing in this table to leak. `user` is kept (SET_NULL if the account is deleted) so the pilot can count
    distinct users; it is never returned by the summary endpoint.
    """

    SEVERITY = [("minor", "Minor"), ("moderate", "Moderate"), ("major", "Major"), ("unknown", "Unknown")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")
    n_meds = models.PositiveSmallIntegerField()  # items sent in the request
    # Pairs for which an interaction RECORD was found (not pairs looked up). 0 means "no record found", never "safe".
    n_pairs = models.PositiveSmallIntegerField(default=0)
    # Highest severity among the found pairs; blank = no record was found for any pair.
    max_severity = models.CharField(max_length=10, choices=SEVERITY, blank=True, default="")
    duplicate = models.BooleanField(default=False)  # the same generic drug appeared 2+ times
    ms = models.PositiveIntegerField(default=0)  # server time to compute the answer
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "created_at"], name="counter_user_date_idx")]
