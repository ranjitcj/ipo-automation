"""Additional financial evidence warnings for incomplete extraction results."""


def evidence_gap_warnings(field_key, value, status):
    if value is not None:
        return ()
    warnings = []
    if field_key in {"gmp_per_share", "subscription_multiple"}:
        warnings.append(("STALE_DATA", "Approved timestamped market snapshot is missing",
                         {"reason": "MISSING_SNAPSHOT", "requires_timestamp": True}))
    if status == "manual_review" and field_key in {"issuer_rating", "issuer_rating_outlook"}:
        warnings.append(("LOW_CONFIDENCE", "Issuer rating scope requires manual review",
                         {"reason": "ISSUER_SCOPE_UNCONFIRMED", "automated_conclusion": "BLOCKED"}))
    return tuple(warnings)
