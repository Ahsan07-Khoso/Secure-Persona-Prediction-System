from rest_framework import serializers

from .models import ModelVersion, PersonaLabel


class PersonaLabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = PersonaLabel
        fields = ["id", "cluster_id", "key", "label", "description", "color"]
        read_only_fields = ["id", "cluster_id", "key"]  # the key is stable: recommendations and filters use it


class ModelVersionSerializer(serializers.ModelSerializer):
    """artifact_dir and raw metadata are internal and never serialised."""

    labels = PersonaLabelSerializer(many=True, read_only=True)

    class Meta:
        model = ModelVersion
        fields = ["id", "version", "algorithm", "n_clusters", "feature_names", "silhouette_score", "davies_bouldin",
                  "inertia", "trained_rows", "is_active", "created_at", "labels"]
        read_only_fields = fields
