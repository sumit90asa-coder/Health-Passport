import re

from app.schemas.extraction import ClassificationResult

_SIGNALS: dict[str, tuple[tuple[str, float], ...]] = {
    "prescription": (
        (r"\bprescription\b", 0.45),
        (r"\brx\b", 0.35),
        (r"\btake\s+\d+\b", 0.25),
        (r"\btwice daily\b|\bonce daily\b|\bthree times daily\b|\bqd\b|\bbid\b|\btid\b", 0.25),
        (r"\brefills?\b", 0.25),
        (r"\bprescriber\b|\bprescribing date\b|\bsig\s*:", 0.30),
        (r"\b(?:mg|mcg|ml|tablet|capsule)s?\b", 0.15),
    ),
    "lab_report": (
        (r"\blab(?:oratory)?\s+report\b", 0.50),
        (r"\breference\s+range\b", 0.35),
        (r"\bspecimen\s+date\b|\bcollected\b", 0.30),
        (r"\breport\s+date\b", 0.20),
        (r"\bresult\b.*\bunit\b|\btest\s+name\b", 0.30),
        (r"\b(?:g/dl|mg/dl|mmol/l|u/l|10\^9/l|10\^12/l|%|fL)\b", 0.20),
    ),
    "discharge_summary": (
        (r"\bdischarge\s+summary\b", 0.55),
        (r"\badmission\s+date\b", 0.30),
        (r"\bdischarge\s+date\b", 0.30),
        (r"\bfollow[- ]?up\b", 0.25),
        (r"\bhospital\s+course\b|\bdocumented\s+events?\b", 0.30),
        (r"\badmitted\b", 0.15),
    ),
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

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_type, best_score = ranked[0]
    second_score = ranked[1][1]

    if best_score < 0.30:
        return ClassificationResult(
            document_type="unknown",
            confidence=round(best_score, 2),
            needs_review=True,
            reasons=["No document type matched with sufficient confidence."],
        )

    ambiguous = (best_score - second_score) < 0.15 and second_score >= 0.30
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
