# Handoff to Backend: strip scan mode (#4)

Lead side is done: `ai/extraction/prescription.py` has `extract_from_image(image, media_type, mode)`, `normalize_mode()` and `parse_model_output(text, mode)`. **No migration is needed.** Backend wires the `mode` through (3 small edits, all in Backend-owned files).

1. `apps/clinical/serializers.py`, `ScanUploadSerializer`: add
   `mode = serializers.ChoiceField(choices=["prescription", "strip"], required=False, default="prescription")`
   (an unknown value then gives the normal 400 on field `mode`).
2. `apps/clinical/services.py`, `create_scan(request, *, patient_id, image, mode="prescription")`:
   - build the scan with `extracted_json={"mode": mode}` (existing JSON field);
   - dedupe: the same photo sent in the other mode must not return the old scan, so add the mode to the hash:
     `digest = hashlib.sha256(data + (b"|strip" if mode == "strip" else b"")).hexdigest()`;
   - `store_extraction`: when it rebuilds `locked.extracted_json`, add `"mode": result.mode`.
   `ScanUploadView.post` passes `**ser.validated_data`, so `mode` reaches `create_scan` automatically.
3. `apps/clinical/runner.py`, `execute_scan`: replace the extraction call with
   `mode = (scan.extracted_json or {}).get("mode", "prescription")`
   `result = prescription.extract_from_image(data, scan.content_type or "image/jpeg", mode)`

Error codes are unchanged (`not_a_prescription`, `no_medications_found`, ...), so the frontend needs no new error text; only a mode toggle on `Scan.tsx` that sends `mode`.
Tests to add on the Backend side: upload with `mode=strip` stores `extracted_json["mode"] == "strip"`; `mode=barcode` returns 400; same image in two modes creates two scans.
