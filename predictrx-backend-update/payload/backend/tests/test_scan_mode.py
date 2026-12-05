"""Roadmap #4 (Backend side): the scan `mode` (prescription | strip) is accepted, stored and passed on.

Not covered here: the upload endpoint end to end (it writes a private image file), and what the extractor does with
`mode` (that is the Lead's prescription.py).
"""
import io
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.clinical import runner
from apps.clinical.models import PrescriptionScan
from apps.clinical.serializers import ScanUploadSerializer
from apps.patients.models import Patient


def _upload():
    return SimpleUploadedFile("scan.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, content_type="image/png")


class TestUploadSerializer:
    def test_mode_defaults_to_prescription(self):
        ser = ScanUploadSerializer(data={"patient_id": 1, "image": _upload()})
        assert ser.is_valid(), ser.errors
        assert ser.validated_data["mode"] == "prescription"

    @pytest.mark.parametrize("mode", ["prescription", "strip"])
    def test_known_modes_are_accepted(self, mode):
        ser = ScanUploadSerializer(data={"patient_id": 1, "image": _upload(), "mode": mode})
        assert ser.is_valid(), ser.errors
        assert ser.validated_data["mode"] == mode

    @pytest.mark.parametrize("mode", ["label", "STRIP", ""])
    def test_unknown_mode_is_rejected(self, mode):
        ser = ScanUploadSerializer(data={"patient_id": 1, "image": _upload(), "mode": mode})
        assert not ser.is_valid()
        assert "mode" in ser.errors


@pytest.mark.django_db
class TestModel:
    def test_a_scan_is_a_prescription_unless_said_otherwise(self, doctor):
        patient = Patient.objects.create(owner=doctor, patient_code="PX-MODE01")
        scan = PrescriptionScan.objects.create(patient=patient, retain_until=timezone.now() + timedelta(days=1))
        scan.refresh_from_db()
        assert scan.mode == "prescription"


class _FakeImage:
    def __bool__(self):
        return True

    def open(self, mode):
        return io.BytesIO(b"image-bytes")


class _FakeScan:
    patient_id = 1
    image = _FakeImage()
    content_type = "image/png"

    def __init__(self, mode):
        self.mode = mode


class TestRunnerPassesMode:
    @pytest.fixture
    def calls(self, monkeypatch):
        recorded = []

        def _extract(image, media_type, **kwargs):
            recorded.append(kwargs)
            return object()

        monkeypatch.setattr(runner.prescription, "extract_from_image", _extract)
        monkeypatch.setattr(runner.services, "has_active_consent", lambda patient_id, scope: True)
        monkeypatch.setattr(runner.services, "store_extraction", lambda scan, result: True)
        return recorded

    def test_prescription_scan_calls_the_extractor_exactly_as_before(self, monkeypatch, calls):
        monkeypatch.setattr(runner, "claim", lambda scan_id: _FakeScan("prescription"))
        assert runner.execute_scan(1) == "extracted"
        assert calls == [{}]

    def test_strip_scan_passes_mode(self, monkeypatch, calls):
        monkeypatch.setattr(runner, "claim", lambda scan_id: _FakeScan("strip"))
        assert runner.execute_scan(1) == "extracted"
        assert calls == [{"mode": "strip"}]
