"""Builds chronological TimelineEvent records from a processed document's verified facts."""

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.extracted_fact import ExtractedFact
from app.models.timeline_event import TimelineEvent
from app.services.timeline.date_parser import parse_clinical_date

# Map (document_type, fact field_name) -> (event_type, title_prefix)
_DATE_EVENT_MAP: dict[tuple[str, str], tuple[str, str]] = {
    ("lab_report", "specimen_date"): ("lab_specimen", "Lab specimen collected"),
    ("lab_report", "report_date"): ("lab_report", "Lab report issued"),
    ("prescription", "prescribing_date"): ("prescription", "Prescription recorded"),
    ("discharge_summary", "admission_date"): ("hospital_admission", "Hospital admission"),
    ("discharge_summary", "discharge_date"): ("hospital_discharge", "Hospital discharge"),
}


def find_duplicate_document(db: Session, doc: Document) -> Document | None:
    """Detect an earlier upload with the same checksum for the same patient."""
    return (
        db.query(Document)
        .filter(
            Document.patient_id == doc.patient_id,
            Document.checksum == doc.checksum,
            Document.id != doc.id,
        )
        .order_by(Document.created_at.asc())
        .first()
    )


def _summarize_document(doc: Document, facts: list[ExtractedFact]) -> str:
    if doc.document_type == "lab_report":
        results = [f.extracted_value for f in facts if f.field_name == "lab_result" and f.extracted_value]
        if results:
            return "Documented results: " + ", ".join(results[:4])
    elif doc.document_type == "prescription":
        meds = [
            f.extracted_value for f in facts if f.field_name == "medication_name" and f.extracted_value
        ]
        if meds:
            return "Medications: " + ", ".join(meds[:4])
    elif doc.document_type == "discharge_summary":
        notes = [
            f.extracted_value
            for f in facts
            if f.field_name in ("documented_event", "follow_up_instructions") and f.extracted_value
        ]
        if notes:
            return notes[0][:240]
    return f"Source document: {doc.original_filename}"


def rebuild_timeline_for_document(db: Session, doc: Document) -> list[TimelineEvent]:
    """Create or refresh timeline events for a document without overwriting human corrections."""
    facts = (
        db.query(ExtractedFact)
        .filter(ExtractedFact.document_id == doc.id, ExtractedFact.patient_id == doc.patient_id)
        .all()
    )

    # Keep human-corrected events intact; replace only unreviewed auto-generated events.
    existing_corrected = (
        db.query(TimelineEvent)
        .filter(
            TimelineEvent.document_id == doc.id,
            TimelineEvent.date_review_status == "corrected",
        )
        .all()
    )
    corrected_keys = {(e.event_type, e.date_type) for e in existing_corrected}

    db.query(TimelineEvent).filter(
        TimelineEvent.document_id == doc.id,
        TimelineEvent.date_review_status != "corrected",
    ).delete()
    db.flush()

    duplicate_of = find_duplicate_document(db, doc)
    is_dup = duplicate_of is not None
    description = _summarize_document(doc, facts)
    created: list[TimelineEvent] = []
    seen_event_keys: set[tuple[str, str | None]] = set()

    for fact in facts:
        mapping = _DATE_EVENT_MAP.get((doc.document_type, fact.field_name))
        if mapping is None or not fact.extracted_value:
            continue

        event_type, title = mapping
        if (event_type, fact.field_name) in corrected_keys:
            continue

        parsed = parse_clinical_date(fact.extracted_value)
        dedup_key = (event_type, parsed.original_text)
        if dedup_key in seen_event_keys:
            continue
        seen_event_keys.add(dedup_key)

        review_status = "needs_review" if is_dup else parsed.review_status
        event = TimelineEvent(
            patient_id=doc.patient_id,
            document_id=doc.id,
            source_page_id=fact.page_id,
            event_type=event_type,
            event_title=title,
            event_description=description,
            clinical_event_date=parsed.normalized_date,
            original_date_text=parsed.original_text,
            date_type=fact.field_name,
            date_confidence=parsed.confidence,
            date_review_status=review_status,
            is_duplicate_candidate=is_dup,
            duplicate_of_document_id=duplicate_of.id if duplicate_of else None,
        )
        db.add(event)
        created.append(event)

    # If no clinical date event exists (and none were manually corrected), surface under "Date needs review".
    if not created and not existing_corrected:
        first_page_id = facts[0].page_id if facts else None
        if first_page_id is None and doc.pages:
            first_page_id = doc.pages[0].id
        event = TimelineEvent(
            patient_id=doc.patient_id,
            document_id=doc.id,
            source_page_id=first_page_id,
            event_type="undated_document",
            event_title="Document date needs review",
            event_description=description,
            clinical_event_date=None,
            original_date_text=None,
            date_type="unknown",
            date_confidence=0.0,
            date_review_status="needs_review",
            is_duplicate_candidate=is_dup,
            duplicate_of_document_id=duplicate_of.id if duplicate_of else None,
        )
        db.add(event)
        created.append(event)

    db.commit()
    for ev in created:
        db.refresh(ev)
    return created
