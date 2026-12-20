from rest_framework import serializers

from apps.analysis.serializers import DisclaimerSerializer, EvidenceItemSerializer

from . import services


class CounterItemSerializer(serializers.Serializer):
    """One medicine typed at the counter. `drug_id` is the generic the person picked (null = nothing picked)."""

    drug_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    typed = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    strength = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs.get("drug_id") is None and not (attrs.get("typed") or "").strip():
            raise serializers.ValidationError("Send a drug_id or the typed name.", code="empty_item")
        return attrs


class CounterCheckRequestSerializer(serializers.Serializer):
    items = CounterItemSerializer(many=True, allow_empty=False)

    def validate_items(self, items):
        limit = services.max_items()
        if len(items) > limit:
            raise services.CounterRequestError(
                "too_many_items", f"At most {limit} medicines can be checked at once.", max_items=limit
            )
        return items


class CounterDrugSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    generic_name = serializers.CharField()


class CounterPairSerializer(serializers.Serializer):
    drug_a = CounterDrugSerializer()
    drug_b = CounterDrugSerializer()
    entered_names_a = serializers.ListField(child=serializers.CharField())
    entered_names_b = serializers.ListField(child=serializers.CharField())
    severity = serializers.CharField()
    severity_conflict = serializers.BooleanField()
    evidence = EvidenceItemSerializer(many=True)


class CounterNoRecordSerializer(serializers.Serializer):
    """A pair that was looked up and has no record. This is NOT a statement that the combination is safe."""

    drug_a = CounterDrugSerializer()
    drug_b = CounterDrugSerializer()
    status = serializers.CharField()
    note = serializers.CharField()


class CounterDuplicateSerializer(serializers.Serializer):
    drug_id = serializers.IntegerField()
    generic_name = serializers.CharField(allow_null=True)
    count = serializers.IntegerField(min_value=2)
    entered_names = serializers.ListField(child=serializers.CharField())
    kinds = serializers.ListField(
        child=serializers.ChoiceField(choices=["same_entry", "different_brand", "different_strength"]))
    certainty = serializers.ChoiceField(choices=["confirmed", "possible"])


class CounterNotCheckedSerializer(serializers.Serializer):
    index = serializers.IntegerField(min_value=0)
    typed = serializers.CharField(allow_blank=True)
    strength = serializers.CharField(allow_blank=True)
    reason = serializers.ChoiceField(choices=["no_drug_selected", "unknown_drug"])


class CounterCheckResponseSerializer(serializers.Serializer):
    n_meds = serializers.IntegerField()
    n_pairs = serializers.IntegerField()  # pairs with a record found
    n_pairs_checked = serializers.IntegerField()  # pairs looked up
    max_severity = serializers.CharField(allow_null=True)  # null = no record found; never "safe"
    pairs = CounterPairSerializer(many=True)
    no_record = CounterNoRecordSerializer(many=True)
    duplicates = CounterDuplicateSerializer(many=True)
    not_checked = CounterNotCheckedSerializer(many=True)
    no_record_note = serializers.CharField()
    disclaimer_version = serializers.CharField()
    disclaimer = DisclaimerSerializer()


class CounterSummaryQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=365, required=False, default=30)
