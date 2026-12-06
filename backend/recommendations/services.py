from .models import Recommendation


def recommendations_for(persona_key: str | None) -> list[Recommendation]:
    """
    Exact key first; otherwise fall back to the spending tier, so "high_spender_older" uses the
    "high_spender" recommendations unless age-specific ones have been written.
    """
    if not persona_key:
        return []
    candidates = [persona_key]
    parts = persona_key.split("_")
    while len(parts) > 2:
        parts = parts[:-1]
        candidates.append("_".join(parts))
    for key in candidates:
        recs = list(Recommendation.objects.filter(persona_key=key, is_active=True).order_by("priority", "id"))
        if recs:
            return recs
    return []


def recommendation_text(prediction, recommendations=None) -> str:
    """The plain-text recommendations report for one prediction (downloaded or saved as a protected file)."""
    from django.utils import timezone

    label = prediction.persona_label
    recs = recommendations if recommendations is not None else recommendations_for(label.key)
    org = prediction.organization if getattr(prediction, "organization_id", None) else None
    line = "=" * 64
    out = [
        line,
        "PERSONA RECOMMENDATIONS",
        f"{org.name} - Secure Persona" if org else "Secure Persona",
        line,
        f"Prepared for : {prediction.user.get_full_name() or prediction.user.username} ({prediction.user.username})",
        f"Generated    : {timezone.localtime():%d %b %Y %H:%M}",
        f"Prediction   : #{prediction.pk} on {timezone.localtime(prediction.created_at):%d %b %Y %H:%M}",
        f"Model        : {prediction.model_version.version} (K-Means)",
        "",
        "INPUT",
        f"  Age                : {prediction.age}",
        f"  Gender             : {prediction.get_gender_display()}",
        f"  Annual income      : {float(prediction.income):,.0f}",
        f"  Spending score     : {float(prediction.spending_score):g} / 100",
        f"  Activity frequency : {prediction.activity_frequency}",
        "",
        "PERSONA",
        f"  Cluster            : {prediction.cluster_id}",
        f"  Persona            : {label.label}",
        f"  Certainty          : {prediction.confidence:.2f} (1 = clearly inside the cluster)",
    ]
    if label.description:
        out += [f"  About              : {label.description}"]
    out += ["", f"RECOMMENDATIONS ({len(recs)})"]
    if not recs:
        out.append("  No recommendations are configured for this persona yet.")
    for i, rec in enumerate(recs, 1):
        out += [f"  {i}. {rec.title}", *[f"     {part}" for part in rec.body.splitlines() if part.strip()], ""]
    out += [line, "CONFIDENTIALITY: internal company data. Sharing is controlled and audited by Secure Persona.", line, ""]
    return "\n".join(out)
