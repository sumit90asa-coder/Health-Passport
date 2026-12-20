import re

from app.schemas.extraction import ClassificationResult

_SIGNALS: dict[str, tuple[tuple[str, float], ...]] = {
    "prescription": (
        (r"\bprescription\b", 0.45),
        (r"\brx\b", 0.35),
        (r"\btake\s+\d+\b", 0.25),
        (r"\b(?:tab|cap|syr|inj|oint|drops?)\.\s*[a-z]", 0.35),
        (r"\b\d+\s*(?:tab|cap|tablet|capsule|drop)s?\b", 0.25),
        (r"\btwice daily\b|\bonce daily\b|\bthree times daily\b|\btimes a day\b|\bqd\b|\bbid\b|\btid\b|\bs[o0]s\b", 0.25),
        (r"\bafter meals\b|\bbefore meals\b|\brefills?\b", 0.20),
        (r"\bprescriber\b|\bprescribing date\b|\bsig\s*:|\bdx\s*:", 0.25),
        (r"\d+(?:\.\d+)?\s*(?:mg|mcg|ml|tablet|capsule)s?\b", 0.20),
        (r"\bdr\.?\s+[a-z].*\b(?:mbbs|md)\b|\breg\.?\s*no\b", 0.20),
        (r"\bcomplaints\b|\bdiagnosis\b|\badvice\b|\breview\s+date\b", 0.15),
    ),
    "lab_report": (
        (r"\blab(?:oratory)?\s+report\b", 0.50),
        (r"\breference\s+range\b", 0.35),
        (r"\bspecimen\s+date\b|\bcollected\b", 0.30),
        (r"\breport\s+date\b", 0.20),
        (r"\bresult\b.*\bunit\b|\btest\s+name\b", 0.30),
        (r"\d+(?:\.\d+)?\s*(?:g/dl|mg/dl|mmol/l|u/l|10\^9/l|10\^12/l|%|fl)\b", 0.20),
    ),
    "discharge_summary": (
        (r"\bdischarge\s+summary\b", 0.65),
        (r"\badmission\s+date\b|\bdate\s+of\s+admission\b|\badmitted\s+on\b", 0.30),
        (r"\bdischarge\s+date\b|\bdate\s+of\s+discharge\b|\bdischarged\s+on\b", 0.30),
        (r"\bfollow[- ]?up\b", 0.25),
        (r"\bhospital\s+course\b|\bdocumented\s+events?\b|\bfinal\s+diagnosis\b", 0.30),
        (r"\badmitted\b|\bdischarge\s+type\b", 0.15),
    ),
}

# A discharge summary often embeds meds/labs; a lab report may mention orders.
# Use specificity priority when scores tie or both have an explicit header match.
_SPECIFICITY_PRIORITY = {
    "discharge_summary": 3,
    "lab_report": 2,
    "prescription": 1,
}

CONFIDENCE_REVIEW_THRESHOLD = 0.6


def classify_document(full_text: str) -> ClassificationResult:
    text = full_text.lower()
    if len(text.strip()) < 20:
        return ClassificationResult(
            document_type="unknown",
            confidence=0.0,
            needs_review=True,
            reasons=["Insufficient extracted text to classify document."],
        )

    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}
    for doc_type, patterns in _SIGNALS.items():
        total = 0.0
        hits: list[str] = []
        for pattern, weight in patterns:
            if re.search(pattern, text):
                total += weight
                hits.append(pattern)
        scores[doc_type] = min(total, 1.0)
        matched[doc_type] = hits

    ranked = sorted(
        scores.items(),
        key=lambda item: (item[1], _SPECIFICITY_PRIORITY.get(item[0], 0)),
        reverse=True,
    )
    best_type, best_score = ranked[0]
    second_score = ranked[1][1]

    if best_score < 0.30:
        return ClassificationResult(
            document_type="unknown",
            confidence=round(best_score, 2),
            needs_review=True,
            reasons=["No document type matched with sufficient confidence."],
        )

    # An explicit "DISCHARGE SUMMARY" header resolves ambiguity caused by embedded discharge meds.
    has_discharge_header = bool(re.search(r"\bdischarge\s+summary\b", text))
    ambiguous = (
        not (best_type == "discharge_summary" and has_discharge_header)
        and (best_score - second_score) < 0.15
        and second_score >= 0.30
    )
    confidence = round(best_score * (0.75 if ambiguous else 1.0), 2)
    needs_review = ambiguous or confidence < CONFIDENCE_REVIEW_THRESHOLD

    reasons = [f"Matched {len(matched[best_type])} signal(s) for {best_type}."]
    if ambiguous:
        reasons.append(f"Close competing score for {ranked[1][0]} ({second_score:.2f}).")
    elif needs_review:
        reasons.append("Classification confidence below review threshold.")

    return ClassificationResult(
        document_type=best_type,  # type: ignore[arg-type]
        confidence=confidence,
        needs_review=needs_review,
        reasons=reasons,
    )
