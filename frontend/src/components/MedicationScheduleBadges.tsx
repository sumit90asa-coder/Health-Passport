import { Clock, Moon, Sun, Sunrise, Sunset, Utensils } from "lucide-react";
import { parseMedicationSchedule, type MedicineTimeSlot } from "../lib/textFormat";
import { useI18n } from "../i18n/LanguageContext";

const SLOT_STYLES: Record<
  MedicineTimeSlot,
  { className: string; icon: typeof Sun }
> = {
  Morning: {
    className: "border-amber-200/90 bg-amber-50/95 text-amber-900",
    icon: Sunrise,
  },
  Afternoon: {
    className: "border-orange-200/90 bg-orange-50/95 text-orange-900",
    icon: Sun,
  },
  Evening: {
    className: "border-rose-200/90 bg-rose-50/95 text-rose-900",
    icon: Sunset,
  },
  Night: {
    className: "border-indigo-200/90 bg-indigo-50/95 text-indigo-900",
    icon: Moon,
  },
  "Once daily": {
    className: "border-sky-200/90 bg-sky-50/95 text-sky-900",
    icon: Clock,
  },
  "As needed (SOS)": {
    className: "border-purple-200/90 bg-purple-50/95 text-purple-900",
    icon: Clock,
  },
};

export function MedicationScheduleBadges({ text }: { text: string }) {
  const { t } = useI18n();
  const { times, meal } = parseMedicationSchedule(text);
  if (times.length === 0 && !meal) return null;

  return (
    <div
      aria-label={t.schedule.ariaLabel}
      className="mt-1.5 flex flex-wrap items-center gap-1.5"
    >
      <span className="text-[10px] font-semibold uppercase tracking-wider text-[#5b5e70]">
        {t.schedule.whenPrefix}
      </span>
      {times.map((slot) => {
        const cfg = SLOT_STYLES[slot];
        const Icon = cfg.icon;
        return (
          <span
            key={slot}
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${cfg.className}`}
          >
            <Icon className="h-2.5 w-2.5" />
            {t.schedule.times[slot]}
          </span>
        );
      })}
      {meal && (
        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200/80 bg-emerald-50/90 px-2 py-0.5 text-[10px] font-semibold text-emerald-900">
          <Utensils className="h-2.5 w-2.5" />
          {t.schedule.meals[meal]}
        </span>
      )}
    </div>
  );
}
