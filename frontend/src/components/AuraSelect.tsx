import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface AuraSelectOption<T extends string = string> {
  value: T;
  label: string;
  description?: string;
}

interface AuraSelectProps<T extends string = string> {
  id?: string;
  ariaLabel: string;
  value: T;
  options: AuraSelectOption<T>[];
  onChange: (value: T) => void;
  disabled?: boolean;
  icon?: ReactNode;
  className?: string;
  menuAlign?: "left" | "right";
  nativeSelectForTest?: boolean;
}

export function AuraSelect<T extends string = string>({
  id,
  ariaLabel,
  value,
  options,
  onChange,
  disabled = false,
  icon,
  className = "",
  menuAlign = "left",
  nativeSelectForTest = false,
}: AuraSelectProps<T>) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const generatedId = useId();
  const listboxId = `${id ?? generatedId}-listbox`;

  const selectedOption =
    options.find((opt) => opt.value === value) ?? options[0];

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (!containerRef.current?.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className={`relative inline-block ${className}`}>
      {nativeSelectForTest && (
        <select
          id={id}
          aria-label={ariaLabel}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value as T)}
          className="sr-only"
          tabIndex={-1}
        >
          {options.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      )}

      <button
        id={nativeSelectForTest ? undefined : id}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listboxId : undefined}
        aria-label={nativeSelectForTest ? undefined : ariaLabel}
        onClick={() => setOpen((prev) => !prev)}
        className="flex min-h-[38px] sm:min-h-[34px] w-full items-center justify-between gap-2 rounded-xl border border-white/80 bg-white/85 px-3 py-1.5 text-left text-xs font-medium text-[#16171d] shadow-2xs backdrop-blur-md transition hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#16171d] disabled:cursor-not-allowed disabled:opacity-60"
      >
        <span className="flex min-w-0 items-center gap-1.5">
          {icon && <span className="shrink-0 text-[#5b63a6]">{icon}</span>}
          <span className="truncate">{selectedOption?.label ?? value}</span>
        </span>
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-[#5e6070] transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {open && !disabled && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={ariaLabel}
          className={`absolute z-50 mt-1.5 min-w-full w-max max-w-[min(290px,calc(100vw-2rem))] max-h-72 overflow-y-auto overflow-x-hidden rounded-2xl border border-white/90 bg-white/95 p-1.5 shadow-[0_20px_50px_-14px_rgba(32,26,64,0.28)] backdrop-blur-2xl ${
            menuAlign === "right" ? "right-0" : "left-0"
          }`}
        >
          {options.map((opt) => {
            const isSelected = opt.value === value;
            return (
              <li key={opt.value} role="option" aria-selected={isSelected}>
                <button
                  type="button"
                  onClick={() => {
                    onChange(opt.value);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between gap-2.5 rounded-xl px-3 py-2 text-left text-xs transition ${
                    isSelected
                      ? "bg-gradient-to-r from-[#ecebff] via-[#f4eefb] to-[#fceef1] font-semibold text-[#16171d]"
                      : "font-medium text-[#3b3d4a] hover:bg-[#f3f1fc] hover:text-[#16171d]"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="truncate">{opt.label}</div>
                    {opt.description && (
                      <div className="mt-0.5 text-[10px] font-normal text-[#656878]">
                        {opt.description}
                      </div>
                    )}
                  </div>
                  {isSelected && (
                    <Check className="h-3.5 w-3.5 shrink-0 text-[#5b63a6]" />
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
