from django.db import transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsAdminRole, IsClinicalStaff

from . import services, summary
from .serializers import CounterCheckRequestSerializer, CounterCheckResponseSerializer, CounterSummaryQuerySerializer


class CounterCheckView(APIView):
    """POST /api/counter/check/ — {items: [{drug_id, typed, strength}]}. Pharmacist / doctor / admin only (never family).

    Groups by drug, reads pairs from the Interaction table, builds evidence with the same guardrailed functions as an
    analysis result, and reports duplicates and `not_checked` items. A pair without a record is `no_record`, never
    "safe". Nothing typed is stored: only a numbers-only `CounterCheck` row, and an audit entry with the count.
    Throttled (scope `counter_check`), `no-store`, at most COUNTER_CHECK_MAX_ITEMS medicines (400 `too_many_items`).
    """

    permission_classes = [IsClinicalStaff]
    throttle_scope = "counter_check"

    @extend_schema(tags=["Counter"], request=CounterCheckRequestSerializer, responses=CounterCheckResponseSerializer)
    def post(self, request):
        ser = CounterCheckRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            body = services.run_counter_check(request, ser.validated_data["items"])
        response = Response(CounterCheckResponseSerializer(body).data)
        response["Cache-Control"] = "no-store"
        return response


class CounterSummaryView(APIView):
    """GET /api/counter/summary/?days=30 — pilot numbers (admin only): checks, users, timings, severity mix, per day."""

    permission_classes = [IsAdminRole]

    @extend_schema(tags=["Counter"], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        query = CounterSummaryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        response = Response(summary.build_summary(query.validated_data["days"]))
        response["Cache-Control"] = "no-store"
        return response


class CounterMySummaryView(APIView):
    """GET /api/counter/my-summary/?days=30 — the signed-in pharmacist / doctor's own counter numbers (counts only)."""

    permission_classes = [IsClinicalStaff]

    @extend_schema(tags=["Counter"], parameters=[CounterSummaryQuerySerializer], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        query = CounterSummaryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        response = Response(summary.build_my_summary(request.user, query.validated_data["days"]))
        response["Cache-Control"] = "private, no-store"
        return response
