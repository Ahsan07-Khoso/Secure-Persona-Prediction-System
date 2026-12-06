"""Persona-based recommendations, keyed by the stable persona key (survives retraining)."""
from django.db import models


class Recommendation(models.Model):
    persona_key = models.SlugField(max_length=50, db_index=True)
    title = models.CharField(max_length=120)
    body = models.TextField()
    priority = models.PositiveSmallIntegerField(default=100, help_text="Lower numbers are shown first.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["persona_key", "priority", "id"]

    def __str__(self) -> str:
        return f"{self.persona_key}: {self.title}"
