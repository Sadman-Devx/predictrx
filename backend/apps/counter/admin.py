from django.contrib import admin

from core.admin_base import BaseModelAdmin

from .models import CounterCheck


@admin.register(CounterCheck)
class CounterCheckAdmin(BaseModelAdmin):
    """Read-only: numbers only, no patient data (so no patient-read audit mixin is needed)."""

    list_display = ("created_at", "user", "n_meds", "n_pairs", "max_severity", "duplicate", "ms")
    list_filter = ("max_severity", "duplicate")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
