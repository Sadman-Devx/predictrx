from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.serializers import ValidationError
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.patients.models import Patient
from core.exceptions import error_payload
from core.permissions import IsDoctorOrPharmacist

from .auth import DeviceTokenAuthentication
from .models import VitalReading
from .serializers import VitalIngestSerializer, VitalReadingSerializer
from .tasks import check_thresholds


class VitalsIngestView(generics.CreateAPIView):
    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = []  # device auth, not user auth
    serializer_class = VitalIngestSerializer
    throttle_scope = "vitals"

    def create(self, request, *args, **kwargs):
        if request.auth is None:
            return Response(error_payload("device_auth_required", "A valid device token is required."), status=401)

        ser = self.get_serializer(data=request.data)
        try:
            ser.is_valid(raise_exception=True)
        except ValidationError as exc:
            return Response(error_payload("validation_error", "Invalid request.", exc.detail), status=400)

        # patient_id is stored as a string for device compatibility; when it refers to a known patient record,
        # require active analysis consent before accepting device readings for that patient.
        patient_id = str(ser.validated_data["patient_id"]).strip()
        if patient_id.isdigit():
            patient = Patient.objects.filter(pk=int(patient_id)).only("id").first()
            if patient is None:
                return Response(error_payload("not_found", "Patient not found."), status=404)
            from apps.clinical.services import has_active_consent

            if not has_active_consent(patient.id, "analysis"):
                return Response(
                    error_payload(
                        "consent_required",
                        "The patient's consent for analysis is required before vitals can be recorded.",
                    ),
                    status=403,
                )

        reading = VitalReading.objects.create(device=request.auth, **{**ser.validated_data, "patient_id": patient_id})
        try:
            result = check_thresholds.delay(reading.id)
            reading.task_id = result.id
            reading.save(update_fields=["task_id"])
        except Exception:
            pass  # Celery/Redis unavailable: reading is stored, threshold task can be retried later
        return Response(
            {"id": reading.id, "severity": reading.severity, "recorded_at": reading.recorded_at},
            status=status.HTTP_201_CREATED,
        )


class PatientVitalsView(APIView):
    """GET /api/patients/{patient_id}/vitals/ - recent readings for the clinician who owns the patient."""

    permission_classes = [IsDoctorOrPharmacist]

    def get(self, request, patient_id):
        patient = Patient.objects.filter(pk=patient_id, owner=request.user).first()
        if patient is None:
            return Response(error_payload("not_found", "Not found."), status=404)

        try:
            limit = int(request.query_params.get("limit", 50))
        except (TypeError, ValueError):
            return Response(error_payload("invalid_limit", "limit must be an integer."), status=400)
        limit = min(max(limit, 1), 500)

        # Support both legacy string patient_id and numeric patient PK storage.
        ids = [str(patient.id), str(patient_id)]
        qs = VitalReading.objects.filter(patient_id__in=ids).order_by("-recorded_at")[:limit]
        data = VitalReadingSerializer(qs, many=True).data
        audit.record(request, getattr(audit, "VITALS_READ", audit.PATIENT_READ), patient=patient, obj=patient, channel="vitals_history", count=len(data))
        return Response(data)

