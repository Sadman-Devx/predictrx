from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.patients import family
from core.permissions import HasRole

from .models import Notification
from .serializers import NotificationListSerializer, NotificationSerializer


class IsClinicianOrFamily(HasRole):
    """Doctor / pharmacist (their own scan + analysis events) and family (only their alert events, see `_visible`)."""

    allowed_roles = ("doctor", "pharmacist", "family")


def _visible(user):
    """The notifications this user may see. A family user sees ONLY family alert events, and only for a patient they can
    still open right now (usable link: link on, consent active, e-mail verified). Revoked consent hides old alerts."""
    qs = Notification.objects.filter(recipient=user)
    if user.role == "family":
        qs = qs.filter(
            event__in=Notification.FAMILY_EVENTS,
            analysis_run__patient_id__in=family.usable_links(user).values("patient_id"),
        )
    return qs


class NotificationListView(APIView):
    """GET /api/notifications/ — the latest ten events and unread count for the signed-in user."""

    permission_classes = [IsClinicianOrFamily]

    @extend_schema(tags=["Notifications"], responses=NotificationListSerializer)
    def get(self, request):
        notifications = _visible(request.user)
        body = {
            "unread_count": notifications.filter(read_at__isnull=True).count(),
            "results": list(
                notifications.select_related("scan__patient", "analysis_run__patient")
                .order_by("-created_at", "-id")[:10]
            ),
        }
        response = Response(NotificationListSerializer(body).data)
        response["Cache-Control"] = "private, no-store"
        return response


class NotificationReadView(APIView):
    """POST /api/notifications/{id}/read/ — mark one of the user's own (visible) notifications as read."""

    permission_classes = [IsClinicianOrFamily]

    @extend_schema(tags=["Notifications"], request=None, responses=NotificationSerializer)
    def post(self, request, pk):
        notification = get_object_or_404(
            _visible(request.user).select_related("scan__patient", "analysis_run__patient"),
            pk=pk,
        )
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(NotificationSerializer(notification).data)
