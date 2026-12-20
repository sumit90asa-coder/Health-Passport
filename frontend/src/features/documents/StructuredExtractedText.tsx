import { Fragment, type ReactNode } from "react";
import {
  Activity,
  Building2,
  CalendarDays,
  ClipboardList,
  FileText,
  FlaskConical,
  Microscope,
  Pill,
  Stethoscope,
  UserRound,
} from "lucide-react";
import { cleanMinorOcrTypos, normalizeForQuoteMatch } from "../../lib/textFormat";
import { MedicationScheduleBadges } from "../../components/MedicationScheduleBadges";
import { useI18n } from "../../i18n/LanguageContext";
import { formatMessage } from "../../i18n/translations";

export interface KeyValueItem {
  label: string;
  value: string;
  rawLine: string;
}

export interface LabResultRow {
  testName: string;
  result: string;
  referenceRange: string | null;
  rawLine: string;
}

export interface MedicationEntry {
  title: string;
  details: string[];
  rawLines: string[];
}

export interface ParsedPageSections {
  headers: string[];
  prescriberDetails: Array<KeyValueItem | string>;
  patientDetails: KeyValueItem[];
  dates: KeyValueItem[];
  vitals: KeyValueItem[];
  labResults: LabResultRow[];
  medications: MedicationEntry[];
  investigations: string[];
  clinicalSummary: Array<KeyValueItem | string>;
  followUp: Array<KeyValueItem | string>;
  otherMetadata: KeyValueItem[];
  notes: string[];
}

type ActiveBlock =
  | "none"
  | "patient"
  | "dates"
  | "vitals"
  | "medications"
  | "investigations"
  | "clinical"
  | "followup";

const DATE_KEY_RE =
  /\b(date|dob|birth|collected|admitted|discharged|issued|prescribing|review date|follow\s*-?\s*up\s+date)\b/i;
const PRESCRIBER_KEY_RE =
  /^(reg\.?\s*no\.?|mob\.?\s*no\.?|ph|phone|clinic|hospital|facility|doctor|physician|dr\.?|prescriber|provider|consultant|department|timing|closed|signature)$/i;
const PATIENT_KEY_RE =
  /^(patient|patient's name|patient name|name|age|age\s*\/\s*sex|sex|gender|mrn|uhid|id|patient id|ward|bed|contact|address|phone or address)$/i;
const VITALS_KEY_RE =
  /^(bp|blood pressure|pulse|hr|heart rate|temp|temperature|spo2|o2 sat|oxygen|weight|wt|height|ht|bmi|rr|respiratory rate|vitals?)$/i;
const CLINICAL_KEY_RE =
  /^(dx|diagnosis|provisional diagnosis|final diagnosis|assessment|impression|event|chief complaint|chief complaints|complaints?|symptoms?|history|clinical history|findings|examination|on examination|o\/e|summary|condition|indication|reason|procedures?|treatment|allergies)$/i;
const INVESTIGATIONS_KEY_RE =
  /^(investigations?|tests? advised|labs? advised|lab tests?|diagnostics?|imaging|radiology)$/i;
const FOLLOWUP_KEY_RE =
  /^(follow[\s-]?up|advice|advice given|instructions?|plan|refills?|precautions?|diet|next visit|review|recommendations?)$/i;
const MEDS_KEY_RE =
  /^(rx|medications?|prescribed medicines?|medicines?|drugs?|treatment given)$/i;

const LAB_TABLE_HEADER_RE =
  /^(test(\s+name)?|parameter|analyte|investigation)\s+(result|value|observed)/i;
const MED_TABLE_HEADER_RE =
  /^(medicine\s+(name|dose)|often)$/i;
const LAB_LINE_RE =
  /^([A-Za-z][A-Za-z0-9\s/().,%-]{1,42}?)\s+(-?\d+(?:\.\d+)?\s*(?:g\/dL|mg\/dL|mmol\/L|mEq\/L|IU\/L|U\/L|ng\/mL|pg\/mL|ug\/dL|µg\/dL|K\/uL|M\/uL|cells\/uL|mm\/hr|sec|%|fL|pg|g\/L|mg\/L|U\/mL|mIU\/L|ng\/dL))(?:\s+(.+))?$/i;
const MED_START_RE =
  /^(?:\d+\s*[.)]?\s*)?(?:tab\.?|tablet|cap\.?|capsule|syr\.?|syrup|inj\.?|injection|drop|drops|ointment|cream|gel|inhaler|spray)\b/i;
const MED_LINE_WITH_DOSE_RE =
  /^([A-Za-z][A-Za-z0-9\s.-]{1,40})\s+(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units?))(?!\s*\/)\b(.*)$/i;
const MED_CONTINUATION_RE =
  /^(?:\d+\s*(?:mg|mcg|g|ml|tab|tablet|cap|capsule|drop|puff|ml|tsp)|mg\b|mcg\b|\(?\s*(?:before|after)\s*food|tot\s*:|take\b|apply\b|inhale\b|once\b|twice\b|thrice\b|three times|every\b|sos\b|s0s\b|prn\b|od\b|bd\b|tid\b|qid\b|hs\b|with food|for \d+)/i;

function isSectionHeading(line: string): boolean {
  const clean = line.replace(/[:\-_]+$/, "").trim();
  if (!clean || clean.length > 68) return false;
  if (
    /^(laboratory report|prescription|discharge summary|clinical summary|medical report|pathology report|radiology report|outpatient summary|sample\s*:)/i.test(
      clean
    )
  ) {
    return true;
  }
  if (/^(AVOID|CHOICE TO PRINT)/i.test(clean)) return false;
  const lettersOnly = clean.replace(/[^A-Za-z]/g, "");
  return lettersOnly.length >= 4 && clean === clean.toUpperCase() && !/\d/.test(clean);
}

function classifyHeadingBlock(label: string): ActiveBlock | null {
  const clean = label.replace(/[:\-_]+$/, "").trim();
  if (MEDS_KEY_RE.test(clean)) return "medications";
  if (VITALS_KEY_RE.test(clean)) return "vitals";
  if (INVESTIGATIONS_KEY_RE.test(clean)) return "investigations";
  if (CLINICAL_KEY_RE.test(clean)) return "clinical";
  if (FOLLOWUP_KEY_RE.test(clean)) return "followup";
  if (PATIENT_KEY_RE.test(clean)) return "patient";
  if (DATE_KEY_RE.test(clean)) return "dates";
  return null;
}

function parseKeyValue(line: string): KeyValueItem | null {
  const match = line.match(/^([A-Za-z][A-Za-z0-9\s.'()/ -]{1,36}):\s*(.*)$/);
  if (!match) return null;
  const label = match[1].trim();
  const value = match[2].trim();
  if (!label || /^(http|https|sample)$/i.test(label)) return null;
  return { label, value, rawLine: line };
}

function parseLabRow(line: string): LabResultRow | null {
  if (line.includes("|") || line.includes("\t")) {
    const parts = line
      .split(/\s*\|\s*|\t+/)
      .map((p) => p.trim())
      .filter(Boolean);
    if (parts.length >= 2 && /\d/.test(parts[1])) {
      return {
        testName: parts[0],
        result: parts[1],
        referenceRange: parts.slice(2).join(" ") || null,
        rawLine: line,
      };
    }
  }

  const m = line.match(LAB_LINE_RE);
  if (!m) return null;
  return {
    testName: m[1].trim(),
    result: m[2].trim(),
    referenceRange: m[3]?.trim() || null,
    rawLine: line,
  };
}

function tryParseInlinePatientOrDateLine(
  line: string,
  sections: ParsedPageSections
): boolean {
  let matchedAny = false;

  // e.g. "Patient's name Sameer Khan Age 41 Sex Male"
  const nameMatch = line.match(
    /Patient'?s?\s+name\s+([A-Za-z][A-Za-z.\s]{1,40}?)(?=\s+(?:Age|Sex|Gender|Date|Patient\s*ID)\b|$)/i
  );
  if (nameMatch) {
    sections.patientDetails.push({
      label: "Patient",
      value: nameMatch[1].trim(),
      rawLine: line,
    });
    matchedAny = true;
  }

  const ageMatch = line.match(/\bAge\s*:?\s*(\d{1,3}(?:\s*(?:yrs?|years?|y))?)\b/i);
  if (ageMatch) {
    sections.patientDetails.push({
      label: "Age",
      value: ageMatch[1].trim(),
      rawLine: line,
    });
    matchedAny = true;
  }

  const sexMatch = line.match(/\b(?:Sex|Gender)\s*:?\s*(Male|Female|Other|M|F)\b/i);
  if (sexMatch) {
    sections.patientDetails.push({
      label: "Sex",
      value: sexMatch[1].trim(),
      rawLine: line,
    });
    matchedAny = true;
  }

  const idMatch = line.match(/\bPatient\s*ID\s*:?\s*([A-Za-z0-9-]{3,24})\b/i);
  if (idMatch) {
    sections.patientDetails.push({
      label: "Patient ID",
      value: idMatch[1].trim(),
      rawLine: line,
    });
    matchedAny = true;
  }

  const inlineDateMatch = line.match(
    /\b(Review\s+date|Follow[\s-]?up\s+date|Date)\s*:?\s*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}(?:[^.]*)?|\d{4}-\d{2}-\d{2})/i
  );
  if (inlineDateMatch && !line.includes(":")) {
    sections.dates.push({
      label: inlineDateMatch[1].trim(),
      value: inlineDateMatch[2].trim(),
      rawLine: line,
    });
    matchedAny = true;
  }

  return matchedAny;
}

function tryParseVitalsLine(line: string): KeyValueItem[] | null {
  // Clean off OCR-merged Rx column header suffixes like "Medicine Dose How When Days Qty"
  const cleaned = line
    .replace(/\bMedicine\s+Dose\s+How(?:\s+often)?\s+When\s+Days\s+Qty\b/gi, "")
    .replace(/\bSAMPLE\s*PRESCRIPTION\b/gi, "")
    .trim();
  if (!cleaned) return null;

  const hasVitalKeyword =
    /\b(weight|wt|bp|blood pressure|pulse|temp|temperature|spo2|height|bmi)\b/i.test(
      cleaned
    );
  if (!hasVitalKeyword) return null;

  const items: KeyValueItem[] = [];
  const weightMatch = cleaned.match(/\b(?:Weight|Wt)\s*:?\s*(\d+(?:\.\d+)?\s*(?:kg|lbs?)?)/i);
  if (weightMatch) {
    items.push({ label: "Weight", value: weightMatch[1].trim(), rawLine: line });
  }
  const bpMatch = cleaned.match(/\b(?:BP|Blood Pressure)\s*:?\s*(\d{2,3}\s*\/\s*\d{2,3}(?:\s*mmHg)?)/i);
  if (bpMatch) {
    items.push({ label: "BP", value: bpMatch[1].trim(), rawLine: line });
  }
  const pulseMatch = cleaned.match(/\b(?:Pulse|HR|Heart Rate)\s*:?\s*(\d{2,3}(?:\s*\/\s*min|\s*bpm)?)/i);
  if (pulseMatch) {
    items.push({ label: "Pulse", value: pulseMatch[1].trim(), rawLine: line });
  }
  const tempMatch = cleaned.match(/\b(?:Temperature|Temp)\s*:?\s*(?:deg\s*)?(\d{2,3}(?:\.\d+)?(?:\s*[°]?[FC])?)/i);
  if (tempMatch) {
    items.push({ label: "Temperature", value: tempMatch[1].trim(), rawLine: line });
  }
  const spo2Match = cleaned.match(/\b(?:SpO2|Oxygen)\s*:?\s*(\d{2,3}\s*%?)/i);
  if (spo2Match) {
    items.push({ label: "SpO2", value: spo2Match[1].trim(), rawLine: line });
  }

  return items.length > 0 ? items : null;
}

function isPrescriberLine(line: string): boolean {
  if (/^dr(?:\.|\s)\s*[a-z0-9]/i.test(line) && line.length <= 64) return true;
  if (/^(reg\.?\s*no|mob\.?\s*no|sunrise clinic|.*clinic.*phone|monday to |m\.b\.b\.s)/i.test(line)) {
    return true;
  }
  return false;
}

export function parseExtractedPageText(text: string): ParsedPageSections {
  const sections: ParsedPageSections = {
    headers: [],
    prescriberDetails: [],
    patientDetails: [],
    dates: [],
    vitals: [],
    labResults: [],
    medications: [],
    investigations: [],
    clinicalSummary: [],
    followUp: [],
    otherMetadata: [],
    notes: [],
  };

  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length > 0);

  let activeBlock: ActiveBlock = "none";
  let pendingRefRangeLabel = false;
  let lastClinicalHeading = "";

  for (let i = 0; i < lines.length; i++) {
    let line = lines[i];

    // Skip explicit column header noise lines
    if (LAB_TABLE_HEADER_RE.test(line) || MED_TABLE_HEADER_RE.test(line)) {
      continue;
    }

    // Strip leaked Rx table column header from an otherwise valid line
    if (/Medicine\s+Dose\s+How\s+When\s+Days\s+Qty/i.test(line)) {
      line = line.replace(/\bMedicine\s+Dose\s+How\s+When\s+Days\s+Qty\b/gi, "").trim();
      if (!line) continue;
    }

    // Handle 2-column OCR bleed like "Complaints TAB.PARACETAMOL 1 1-1-1 After 3 9"
    const bleedMedMatch = line.match(
      /^(Complaints|Findings|Diagnosis|Tests advised|Advice)\s+((?:TAB\.?|CAP\.?|SYR\.?|INJ\.?|mg\b).+)$/i
    );
    if (bleedMedMatch) {
      const heading = bleedMedMatch[1].trim();
      const medPart = bleedMedMatch[2].trim();
      const nextBlock = classifyHeadingBlock(heading);
      if (MED_START_RE.test(medPart)) {
        sections.medications.push({ title: medPart, details: [], rawLines: [line] });
      } else if (sections.medications.length > 0) {
        const lastMed = sections.medications[sections.medications.length - 1];
        lastMed.details.push(medPart);
        lastMed.rawLines.push(line);
      }
      if (nextBlock) {
        activeBlock = nextBlock;
        lastClinicalHeading = heading;
      }
      continue;
    }

    // Standalone block section headings (with or without colon)
    const standaloneBlock = classifyHeadingBlock(line);
    if (standaloneBlock && !line.includes(": ")) {
      if (line.endsWith(":") || !parseKeyValue(line)) {
        activeBlock = standaloneBlock;
        if (standaloneBlock === "clinical") lastClinicalHeading = line;
        continue;
      }
    }

    // Prescriber & clinic info
    if (isPrescriberLine(line)) {
      sections.prescriberDetails.push(line);
      continue;
    }

    // Vitals lines (even interleaved inside 2-column OCR!)
    const vitalsItems = tryParseVitalsLine(line);
    if (vitalsItems) {
      sections.vitals.push(...vitalsItems);
      continue;
    }
    if (/^mmHg,\s*pulse/i.test(line)) {
      const pulseInLine = tryParseVitalsLine(line.replace(/^mmHg,\s*/i, ""));
      if (pulseInLine) {
        sections.vitals.push(...pulseInLine);
        continue;
      }
    }

    // Inline patient / date fields without colons
    if (tryParseInlinePatientOrDateLine(line, sections)) {
      continue;
    }

    // Document banners
    if (isSectionHeading(line)) {
      activeBlock = "none";
      sections.headers.push(line);
      continue;
    }

    // Medication continuations (e.g. "650 mg tablet food tablets", "(BeforeFood) Tot:20Tab")
    if (
      sections.medications.length > 0 &&
      MED_CONTINUATION_RE.test(line)
    ) {
      const lastMed = sections.medications[sections.medications.length - 1];
      lastMed.details.push(line);
      lastMed.rawLines.push(line);
      continue;
    }

    // Lab rows before Key:Value / Medication so "Haemoglobin 13.4 g/dL ..." stays in Lab Results
    const labFirst = parseLabRow(line);
    if (labFirst) {
      sections.labResults.push(labFirst);
      continue;
    }

    const kv = parseKeyValue(line);
    if (kv) {
      if (kv.value === "") {
        const nextBlock = classifyHeadingBlock(kv.label);
        if (nextBlock) {
          activeBlock = nextBlock;
          if (nextBlock === "clinical") lastClinicalHeading = kv.label;
          continue;
        }
      }

      if (/^reference range$/i.test(kv.label) && sections.labResults.length > 0) {
        const lastLab = sections.labResults[sections.labResults.length - 1];
        if (!lastLab.referenceRange) {
          lastLab.referenceRange = kv.value;
          lastLab.rawLine = `${lastLab.rawLine} ${line}`;
          pendingRefRangeLabel = true;
          continue;
        }
      }

      pendingRefRangeLabel = false;
      activeBlock = "none";

      if (DATE_KEY_RE.test(kv.label)) {
        sections.dates.push(kv);
      } else if (PRESCRIBER_KEY_RE.test(kv.label)) {
        sections.prescriberDetails.push(kv);
      } else if (VITALS_KEY_RE.test(kv.label)) {
        sections.vitals.push(kv);
      } else if (PATIENT_KEY_RE.test(kv.label)) {
        sections.patientDetails.push(kv);
      } else if (CLINICAL_KEY_RE.test(kv.label)) {
        sections.clinicalSummary.push(kv);
      } else if (INVESTIGATIONS_KEY_RE.test(kv.label)) {
        sections.investigations.push(kv.value ? `${kv.label}: ${kv.value}` : kv.label);
      } else if (FOLLOWUP_KEY_RE.test(kv.label)) {
        sections.followUp.push(kv);
      } else {
        const kvAsLab = parseLabRow(`${kv.label} ${kv.value}`);
        if (kvAsLab) {
          sections.labResults.push({ ...kvAsLab, rawLine: line });
        } else {
          sections.otherMetadata.push(kv);
        }
      }
      continue;
    }

    pendingRefRangeLabel = false;

    if (
      activeBlock === "medications" ||
      MED_START_RE.test(line) ||
      MED_LINE_WITH_DOSE_RE.test(line)
    ) {
      sections.medications.push({
        title: line,
        details: [],
        rawLines: [line],
      });
      continue;
    }

    // Handle "continues" or "continues Signature" completing a previous Review date
    if (/^continues(?:\s+signature)?$/i.test(line)) {
      if (sections.dates.length > 0) {
        const lastDate = sections.dates[sections.dates.length - 1];
        if (!/continues/i.test(lastDate.value)) {
          lastDate.value = `${lastDate.value} continues`;
          lastDate.rawLine = `${lastDate.rawLine} ${line}`;
        }
      }
      if (/signature/i.test(line)) {
        sections.prescriberDetails.push("Signature");
      }
      continue;
    }

    if (activeBlock === "investigations") {
      sections.investigations.push(line);
      continue;
    }
    if (activeBlock === "clinical") {
      let clinicalLine = line;
      const trailedDose = clinicalLine.match(
        /^(.+?)\s+(\d+\s*(?:mg|mcg|g|ml)\s+(?:tablet|capsule|tab|cap)s?(?:\s+food\s+(?:tablet|capsule)s?)?)$/i
      );
      if (trailedDose && sections.medications.length > 0) {
        clinicalLine = trailedDose[1].trim();
        const lastMed = sections.medications[sections.medications.length - 1];
        lastMed.details.push(trailedDose[2].trim());
        lastMed.rawLines.push(line);
      }

      if (lastClinicalHeading) {
        sections.clinicalSummary.push({
          label: lastClinicalHeading,
          value: clinicalLine,
          rawLine: line,
        });
        lastClinicalHeading = "";
      } else if (sections.clinicalSummary.length > 0 && /^[a-z]/.test(clinicalLine)) {
        const prev = sections.clinicalSummary[sections.clinicalSummary.length - 1];
        if (typeof prev === "string") {
          sections.clinicalSummary[sections.clinicalSummary.length - 1] = `${prev} ${clinicalLine}`;
        } else {
          prev.value = `${prev.value} ${clinicalLine}`;
          prev.rawLine = `${prev.rawLine} ${line}`;
        }
      } else {
        sections.clinicalSummary.push(clinicalLine);
      }
      continue;
    }
    if (activeBlock === "followup") {
      if (
        sections.followUp.length > 0 &&
        typeof sections.followUp[sections.followUp.length - 1] === "string" &&
        !/^\d+[.)]\s*/.test(line)
      ) {
        const prev = sections.followUp[sections.followUp.length - 1] as string;
        sections.followUp[sections.followUp.length - 1] = `${prev} ${line}`;
      } else {
        sections.followUp.push(line);
      }
      continue;
    }

    if (!pendingRefRangeLabel) {
      sections.notes.push(line);
    }
  }

  return sections;
}

export function renderHighlightedText(text: string, quote: string | null) {
  if (!quote || !quote.trim()) return text;
  const trimmedQuote = quote.trim();
  const lowerText = text.toLowerCase();
  const lowerQuote = trimmedQuote.toLowerCase();
  const idx = lowerText.indexOf(lowerQuote);
  if (idx !== -1) {
    const before = text.slice(0, idx);
    const match = text.slice(idx, idx + trimmedQuote.length);
    const after = text.slice(idx + trimmedQuote.length);
    return (
      <>
        {before}
        <mark className="rounded bg-amber-200 px-1 py-0.5 font-medium text-[#16171d] shadow-2xs">
          {match}
        </mark>
        {after}
      </>
    );
  }

  const normText = normalizeForQuoteMatch(text);
  const normQuote = normalizeForQuoteMatch(trimmedQuote);
  if (normText && normQuote && (normText.includes(normQuote) || (normQuote.length >= 6 && normQuote.includes(normText) && normText.length >= 6))) {
    return (
      <mark className="rounded bg-amber-200 px-1 py-0.5 font-medium text-[#16171d] shadow-2xs">
        {text}
      </mark>
    );
  }
  return text;
}

function lineMatchesQuote(rawText: string, quote: string | null): boolean {
  if (!quote || !quote.trim()) return false;
  const q = quote.trim().toLowerCase();
  const raw = rawText.toLowerCase();
  if (raw.includes(q) || (q.length >= 6 && q.includes(raw) && raw.length >= 6)) {
    return true;
  }
  const nq = normalizeForQuoteMatch(quote);
  const nraw = normalizeForQuoteMatch(rawText);
  return Boolean(
    nq && nraw && (nraw.includes(nq) || (nq.length >= 6 && nq.includes(nraw) && nraw.length >= 6))
  );
}

function renderKeyValueContent(item: KeyValueItem, highlightQuote: string | null) {
  const displayValue = cleanMinorOcrTypos(item.value);
  const matched = lineMatchesQuote(item.rawLine, highlightQuote);
  if (
    matched &&
    highlightQuote &&
    !normalizeForQuoteMatch(item.value).includes(normalizeForQuoteMatch(highlightQuote))
  ) {
    return (
      <mark className="rounded bg-amber-200 px-1 py-0.5 font-semibold text-[#16171d]">
        {cleanMinorOcrTypos(item.rawLine)}
      </mark>
    );
  }
  return renderHighlightedText(displayValue || "—", highlightQuote);
}

function KeyValueList({
  items,
  highlightQuote,
  stacked = false,
}: {
  items: KeyValueItem[];
  highlightQuote: string | null;
  stacked?: boolean;
}) {
  return (
    <dl className={stacked ? "space-y-2" : "space-y-1.5"}>
      {items.map((item, idx) => {
        const matched = lineMatchesQuote(item.rawLine, highlightQuote);
        return (
          <div
            key={`${item.label}-${idx}`}
            className={
              stacked
                ? `min-w-0 rounded-xl px-3 py-2 ${matched ? "bg-amber-100/90" : "bg-slate-50/80"}`
                : `flex min-w-0 flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 rounded-lg px-2.5 py-1.5 ${
                    matched ? "bg-amber-100/90" : "bg-slate-50/70"
                  }`
            }
          >
            <dt className={stacked ? "text-[11px] font-semibold text-[#545768]" : "font-medium text-[#545768]"}>
              {item.label}
            </dt>
            <dd className={stacked ? "mt-0.5 break-words [overflow-wrap:anywhere] leading-relaxed text-[#16171d]" : "break-words [overflow-wrap:anywhere] font-semibold text-[#16171d]"}>
              {renderKeyValueContent(item, highlightQuote)}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

function MixedSectionList({
  items,
  highlightQuote,
}: {
  items: Array<KeyValueItem | string>;
  highlightQuote: string | null;
}) {
  return (
    <div className="space-y-2">
      {items.map((entry, idx) => {
        if (typeof entry === "string") {
          const matched = lineMatchesQuote(entry, highlightQuote);
          return (
            <p
              key={idx}
              className={`min-w-0 break-words [overflow-wrap:anywhere] rounded-xl px-3 py-2 leading-relaxed text-[#16171d] ${
                matched ? "bg-amber-100/90" : "bg-slate-50/80"
              }`}
            >
              {renderHighlightedText(cleanMinorOcrTypos(entry), highlightQuote)}
            </p>
          );
        }
        const matched = lineMatchesQuote(entry.rawLine, highlightQuote);
        return (
          <div
            key={`${entry.label}-${idx}`}
            className={`min-w-0 rounded-xl px-3 py-2 ${matched ? "bg-amber-100/90" : "bg-slate-50/80"}`}
          >
            <p className="text-[11px] font-semibold text-[#545768]">{entry.label}</p>
            <p className="mt-0.5 break-words [overflow-wrap:anywhere] leading-relaxed text-[#16171d]">
              {renderKeyValueContent(entry, highlightQuote)}
            </p>
          </div>
        );
      })}
    </div>
  );
}

function SectionBlock({
  title,
  icon,
  children,
}: {
  title: string;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-white/80 bg-white/82 p-3.5 shadow-2xs">
      <div className="mb-2.5 flex items-center gap-2 border-b border-slate-200/60 pb-2">
        <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-[#ecebff] text-[#4d5396]">
          {icon}
        </span>
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-[#4d5060]">
          {title}
        </h4>
      </div>
      {children}
    </section>
  );
}

export function StructuredExtractedText({
  text,
  highlightQuote,
}: {
  text: string;
  highlightQuote: string | null;
}) {
  const { t } = useI18n();
  const sections = parseExtractedPageText(text);
  const hasAnySection =
    sections.headers.length > 0 ||
    sections.prescriberDetails.length > 0 ||
    sections.patientDetails.length > 0 ||
    sections.dates.length > 0 ||
    sections.vitals.length > 0 ||
    sections.labResults.length > 0 ||
    sections.medications.length > 0 ||
    sections.investigations.length > 0 ||
    sections.clinicalSummary.length > 0 ||
    sections.followUp.length > 0 ||
    sections.otherMetadata.length > 0 ||
    sections.notes.length > 0;

  if (!hasAnySection) {
    return (
      <p className="rounded-2xl border border-white/80 bg-white/80 p-4 text-xs text-[#545768]">
        {t.preview.noText}
      </p>
    );
  }

  return (
    <div className="space-y-3 text-xs text-[#1e202b]">
      {/* Document Header Banner */}
      {sections.headers.length > 0 && (
        <div className="rounded-2xl border border-white/85 bg-gradient-to-r from-[#ecebff]/90 via-white/90 to-[#fceef1]/90 px-4 py-3">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-[#5b5e70]">
            {t.structured.headingBanner}
          </p>
          <div className="mt-1 space-y-0.5">
            {sections.headers.map((h, i) => (
              <p key={`${h}-${i}`} className="text-[13px] font-semibold tracking-tight text-[#16171d]">
                {renderHighlightedText(cleanMinorOcrTypos(h), highlightQuote)}
              </p>
            ))}
          </div>
        </div>
      )}

      {/* Prescriber & Clinic + Patient Info */}
      {(sections.prescriberDetails.length > 0 ||
        sections.patientDetails.length > 0 ||
        sections.otherMetadata.length > 0) && (
        <div className="grid gap-3 sm:grid-cols-2">
          {sections.prescriberDetails.length > 0 && (
            <SectionBlock
              title={t.structured.prescriberClinic}
              icon={<Building2 className="h-3.5 w-3.5" />}
            >
              <MixedSectionList
                items={sections.prescriberDetails}
                highlightQuote={highlightQuote}
              />
            </SectionBlock>
          )}

          {(sections.patientDetails.length > 0 || sections.otherMetadata.length > 0) && (
            <SectionBlock
              title={t.structured.patientRecordInfo}
              icon={<UserRound className="h-3.5 w-3.5" />}
            >
              <KeyValueList
                items={[...sections.patientDetails, ...sections.otherMetadata]}
                highlightQuote={highlightQuote}
              />
            </SectionBlock>
          )}
        </div>
      )}

      {/* Clinical Dates + Vitals */}
      {(sections.dates.length > 0 || sections.vitals.length > 0) && (
        <div className="grid gap-3 sm:grid-cols-2">
          {sections.dates.length > 0 && (
            <SectionBlock
              title={t.structured.clinicalDates}
              icon={<CalendarDays className="h-3.5 w-3.5" />}
            >
              <KeyValueList items={sections.dates} highlightQuote={highlightQuote} />
            </SectionBlock>
          )}

          {sections.vitals.length > 0 && (
            <SectionBlock
              title={t.structured.vitalsMeasurements}
              icon={<Activity className="h-3.5 w-3.5" />}
            >
              <KeyValueList items={sections.vitals} highlightQuote={highlightQuote} />
            </SectionBlock>
          )}
        </div>
      )}

      {/* Structured Laboratory Results Table */}
      {sections.labResults.length > 0 && (
        <SectionBlock
          title={formatMessage(t.structured.laboratoryResults, {
            count: sections.labResults.length,
          })}
          icon={<FlaskConical className="h-3.5 w-3.5" />}
        >
          <div className="overflow-hidden rounded-xl border border-slate-200/75 bg-white/90">
            <div className="hidden grid-cols-12 gap-2 border-b border-slate-200/75 bg-slate-50/90 px-3 py-2 text-[10px] font-semibold uppercase tracking-wider text-[#5b5e70] sm:grid">
              <span className="col-span-5">{t.structured.testName}</span>
              <span className="col-span-3">{t.structured.result}</span>
              <span className="col-span-4 text-right">{t.structured.referenceRange}</span>
            </div>
            <div className="divide-y divide-slate-100">
              {sections.labResults.map((row, idx) => {
                const isRowMatch = lineMatchesQuote(row.rawLine, highlightQuote);
                const cols = (
                  <Fragment>
                    <span className="break-words [overflow-wrap:anywhere] font-semibold text-[#16171d] sm:col-span-5">
                      {row.testName}{" "}
                    </span>
                    <div className="flex flex-wrap items-baseline justify-between gap-2 sm:contents">
                      <span className="font-mono font-semibold text-[#16171d] sm:col-span-3">
                        {!isRowMatch && <span className="sr-only">{t.structured.valueSrPrefix}</span>}
                        {row.result}
                        {row.referenceRange ? " " : ""}
                      </span>
                      <span className="font-mono text-[11px] text-[#545768] sm:col-span-4 sm:text-right">
                        {row.referenceRange ?? "—"}
                      </span>
                    </div>
                  </Fragment>
                );

                return (
                  <div
                    key={`${row.testName}-${idx}`}
                    className={`px-3 py-2 ${isRowMatch ? "bg-amber-50/75" : ""}`}
                  >
                    {isRowMatch ? (
                      <mark className="flex flex-col gap-1 rounded-lg bg-amber-200 px-2 py-1.5 text-[#16171d] shadow-2xs sm:grid sm:grid-cols-12 sm:items-center sm:gap-2">
                        {cols}
                      </mark>
                    ) : (
                      <div className="flex flex-col gap-1 sm:grid sm:grid-cols-12 sm:items-center sm:gap-2">
                        {cols}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </SectionBlock>
      )}

      {/* Medications & Prescriptions */}
      {sections.medications.length > 0 && (
        <SectionBlock
          title={formatMessage(t.structured.medicationsRegimen, {
            count: sections.medications.length,
          })}
          icon={<Pill className="h-3.5 w-3.5" />}
        >
          <ul className="space-y-2">
            {sections.medications.map((med, idx) => {
              const combinedRaw = med.rawLines.join(" ");
              const matched = lineMatchesQuote(combinedRaw, highlightQuote);
              return (
                <li
                  key={`${med.title}-${idx}`}
                  className={`rounded-xl border border-slate-200/70 p-3 ${
                    matched ? "bg-amber-100/90" : "bg-slate-50/80"
                  }`}
                >
                  <p className="font-semibold text-[#16171d]">
                    {renderHighlightedText(cleanMinorOcrTypos(med.title), highlightQuote)}
                  </p>
                  {med.details.length > 0 && (
                    <div className="mt-1 flex flex-wrap gap-1.5 text-[11px] text-[#4b4e5e]">
                      {med.details.map((d, dIdx) => (
                        <span
                          key={dIdx}
                          className="rounded-lg border border-slate-200/70 bg-white/85 px-2 py-0.5"
                        >
                          {renderHighlightedText(cleanMinorOcrTypos(d), highlightQuote)}
                        </span>
                      ))}
                    </div>
                  )}
                  <MedicationScheduleBadges text={[med.title, ...med.details].join(" ")} />
                </li>
              );
            })}
          </ul>
        </SectionBlock>
      )}

      {/* Clinical Summary + Investigations */}
      {(sections.clinicalSummary.length > 0 || sections.investigations.length > 0) && (
        <div className="grid gap-3 sm:grid-cols-2">
          {sections.clinicalSummary.length > 0 && (
            <SectionBlock
              title={t.structured.clinicalAssessment}
              icon={<Stethoscope className="h-3.5 w-3.5" />}
            >
              <MixedSectionList
                items={sections.clinicalSummary}
                highlightQuote={highlightQuote}
              />
            </SectionBlock>
          )}

          {sections.investigations.length > 0 && (
            <SectionBlock
              title={formatMessage(t.structured.investigationsTests, {
                count: sections.investigations.length,
              })}
              icon={<Microscope className="h-3.5 w-3.5" />}
            >
              <ul className="space-y-1.5">
                {sections.investigations.map((item, idx) => (
                  <li
                    key={idx}
                    className="rounded-xl bg-slate-50/80 px-3 py-2 text-[#16171d]"
                  >
                    {renderHighlightedText(cleanMinorOcrTypos(item), highlightQuote)}
                  </li>
                ))}
              </ul>
            </SectionBlock>
          )}
        </div>
      )}

      {/* Follow-up & Instructions */}
      {sections.followUp.length > 0 && (
        <SectionBlock
          title={t.structured.followUpAdvice}
          icon={<ClipboardList className="h-3.5 w-3.5" />}
        >
          <MixedSectionList items={sections.followUp} highlightQuote={highlightQuote} />
        </SectionBlock>
      )}

      {/* General Extracted Notes */}
      {sections.notes.length > 0 && (
        <SectionBlock
          title={t.structured.additionalNotes}
          icon={<FileText className="h-3.5 w-3.5" />}
        >
          <div className="space-y-1.5 leading-relaxed text-[#2c2e3b]">
            {sections.notes.map((line, idx) => (
              <p
                key={idx}
                className="min-w-0 break-words [overflow-wrap:anywhere] rounded-lg bg-slate-50/70 px-2.5 py-1.5"
              >
                {renderHighlightedText(cleanMinorOcrTypos(line), highlightQuote)}
              </p>
            ))}
          </div>
        </SectionBlock>
      )}
    </div>
  );
}
