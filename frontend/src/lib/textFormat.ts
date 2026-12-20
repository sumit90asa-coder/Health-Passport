/**
 * Conservative display-only cleanup for minor OCR spacing and spelling glitches.
 * Raw extracted strings remain untouched for raw text inspection and API payloads.
 */
const OCR_WORD_FIXES: Array<[RegExp, string]> = [
  [/\bMoming\b/g, "Morning"],
  [/\bSiguature\b/g, "Signature"],
  [/\bBeforeFood\b/gi, "Before Food"],
  [/\bAfterFood\b/gi, "After Food"],
  [/\bFollowUp\s*:/gi, "Follow-up: "],
  [/\bTempdeg\s*(\d)/gi, "Temp $1°"],
  [/\b(\d+)(Days|Tab|Tabs|Cap|Caps)\b/gi, "$1 $2"],
  [/\bTot:\s*(?=\S)/gi, "Tot: "],
  [/\bPatient\s+ID(?=[A-Z0-9])/g, "Patient ID "],
];

export function cleanMinorOcrTypos(text: string): string {
  if (!text) return text;
  let out = text.trim();

  // Apply unambiguous minor OCR word/spacing fixes
  for (const [pattern, replacement] of OCR_WORD_FIXES) {
    out = out.replace(pattern, replacement);
  }

  // Add missing space after prescription form prefixes: TAB.PARACETAMOL -> TAB. PARACETAMOL
  out = out.replace(/\b(TAB|CAP|SYR|INJ)\.(?=[A-Z])/gi, "$1. ");

  // Add missing space before trailing strength digit on known med patterns (e.g. CETIRIZINE10 -> CETIRIZINE 10)
  out = out.replace(/\b([A-Z]{5,})(\d{1,4})(?=\s|$)/g, "$1 $2");

  // Add missing space after comma before letters, or letter-comma-digit (keeps 1,000 intact)
  out = out
    .replace(/,(?=[A-Za-z])/g, ", ")
    .replace(/([A-Za-z]),(?=\d)/g, "$1, ");

  // Add missing space after sentence-ending period before Capitalized word (avoids Reg.No. or Dr.S. or decimals)
  out = out.replace(/([a-z]{2,})\.([A-Z][a-z])/g, "$1. $2");

  // Clean stray leading/trailing commas like "mmHg, pulse 96/min,"
  out = out.replace(/^(?:mmHg|deg)[,\s]+/i, "").replace(/,\s*$/, "");

  // Collapse accidental multi-spaces
  out = out.replace(/\s{2,}/g, " ").trim();

  return out;
}

export function normalizeForQuoteMatch(text: string): string {
  return text.toLowerCase().replace(/[\s,.:;]+/g, "");
}

export type MedicineTimeSlot =
  | "Morning"
  | "Afternoon"
  | "Evening"
  | "Night"
  | "Once daily"
  | "As needed (SOS)";

export type MealRelation = "Before food" | "After food";

export interface MedicationSchedule {
  times: MedicineTimeSlot[];
  meal: MealRelation | null;
}

function slotHasDose(token: string): boolean {
  const clean = token.trim();
  if (!clean) return false;
  if (clean.includes("/")) {
    const [num] = clean.split("/");
    return Number(num) > 0;
  }
  const n = Number(clean);
  return Number.isFinite(n) && n > 0;
}

export function parseMedicationSchedule(text: string): MedicationSchedule {
  const times = new Set<MedicineTimeSlot>();
  if (!text) return { times: [], meal: null };

  // Match 3-slot or 4-slot numeric regimens like 1-1-1, 1-0-1, 0-0-1, 1/2-0-1/2, 1-1-1-1
  // Guard against calendar dates (e.g. 09-11-2026) by restricting each slot to 1-2 digits or fraction.
  const patternRegex =
    /(?:^|\s)((?:\d{1,2}(?:\/\d)?)-(?:\d{1,2}(?:\/\d)?)-(?:\d{1,2}(?:\/\d)?)(?:-(?:\d{1,2}(?:\/\d)?))?)(?=\s|$|[.,;)])/g;
  for (const m of text.matchAll(patternRegex)) {
    const parts = m[1].split("-");
    if (parts.length === 3) {
      if (slotHasDose(parts[0])) times.add("Morning");
      if (slotHasDose(parts[1])) times.add("Afternoon");
      if (slotHasDose(parts[2])) times.add("Night");
    } else if (parts.length === 4) {
      if (slotHasDose(parts[0])) times.add("Morning");
      if (slotHasDose(parts[1])) times.add("Afternoon");
      if (slotHasDose(parts[2])) times.add("Evening");
      if (slotHasDose(parts[3])) times.add("Night");
    }
  }

  // Explicit time-of-day words (including common OCR forms like "Morning1 At,1 Eve,1Night")
  if (/\b(morning|subah)\b/i.test(text) || /morning\d/i.test(text)) {
    times.add("Morning");
  }
  if (/\b(afternoon|aft|dopahar)\b/i.test(text) || /\b\d\s*At\b/.test(text)) {
    times.add("Afternoon");
  }
  if (/\b(evening|eve|shaam)\b/i.test(text)) {
    times.add("Evening");
  }
  if (/\b(night|bedtime|hs|raat)\b/i.test(text) || /\d\s*night\b/i.test(text)) {
    times.add("Night");
  }

  if (times.size === 0) {
    if (/\b(three times daily|thrice daily|tid)\b/i.test(text)) {
      times.add("Morning");
      times.add("Afternoon");
      times.add("Night");
    } else if (/\b(twice daily|two times daily|bd|bid)\b/i.test(text)) {
      times.add("Morning");
      times.add("Night");
    } else if (/\b(once daily|one time daily|od)\b/i.test(text)) {
      times.add("Once daily");
    }
  }

  if (/\b(sos|s0s|prn|as needed)\b/i.test(text)) {
    times.add("As needed (SOS)");
  }

  let meal: MealRelation | null = null;
  if (
    /\b(before\s*food|before\s*meals?|empty\s*stomach)\b/i.test(text) ||
    /\bbefore\b.{0,45}\bfood\b/i.test(text)
  ) {
    meal = "Before food";
  } else if (
    /\b(after\s*food|after\s*meals?|with\s*food|with\s*meals?)\b/i.test(text) ||
    /\bafter\b.{0,45}\bfood\b/i.test(text)
  ) {
    meal = "After food";
  }

  const order: MedicineTimeSlot[] = [
    "Morning",
    "Afternoon",
    "Evening",
    "Night",
    "Once daily",
    "As needed (SOS)",
  ];
  return {
    times: order.filter((slot) => times.has(slot)),
    meal,
  };
}

