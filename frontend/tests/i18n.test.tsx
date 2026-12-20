import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LanguageProvider } from "../src/i18n/LanguageContext";
import { MESSAGES } from "../src/i18n/translations";
import { AppLayout } from "../src/layouts/AppLayout";
import { MedicationScheduleBadges } from "../src/components/MedicationScheduleBadges";
import { StructuredExtractedText } from "../src/features/documents/StructuredExtractedText";
import { api } from "../src/lib/api";

vi.spyOn(api, "health").mockResolvedValue({
  status: "ok",
  database: "ok",
  environment: "development",
});

describe("Multi-language support (English, Hindi, Marathi)", () => {
  afterEach(() => {
    localStorage.clear();
    document.documentElement.lang = "en";
  });

  it("provides complete non-empty translation dictionaries for en, hi, and mr", () => {
    const topKeys = Object.keys(MESSAGES.en);
    expect(Object.keys(MESSAGES.hi)).toEqual(topKeys);
    expect(Object.keys(MESSAGES.mr)).toEqual(topKeys);
    expect(MESSAGES.hi.nav.documents).toBe("दस्तावेज़");
    expect(MESSAGES.mr.nav.documents).toBe("कागदपत्रे");
  });

  it("switches UI, schedules, and structured sections cleanly between English, Hindi, and Marathi", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <LanguageProvider>
          <MemoryRouter>
            <AppLayout>
              <MedicationScheduleBadges text="TAB. PARACETAMOL 1 1-1-1 After food" />
              <StructuredExtractedText
                text={"Rx:\nTab. Paracetamol 650 mg"}
                highlightQuote={null}
              />
            </AppLayout>
          </MemoryRouter>
        </LanguageProvider>
      </QueryClientProvider>
    );

    // Defaults to English
    expect(screen.getByRole("link", { name: "Documents" })).toBeInTheDocument();
    expect(screen.getByText("Morning")).toBeInTheDocument();
    expect(screen.getByText("Medications & Regimen (1)")).toBeInTheDocument();

    const selector = screen.getByLabelText("Interface language");
    const user = userEvent.setup();

    // Switch to Hindi
    await user.selectOptions(selector, "hi");
    expect(document.documentElement.lang).toBe("hi");
    expect(localStorage.getItem("hp_language")).toBe("hi");
    expect(screen.getByRole("link", { name: "दस्तावेज़" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "समयरेखा" })).toBeInTheDocument();
    expect(screen.getByText("सुबह")).toBeInTheDocument();
    expect(screen.getByText("दोपहर")).toBeInTheDocument();
    expect(screen.getByText("रात")).toBeInTheDocument();
    expect(screen.getByText("खाने के बाद")).toBeInTheDocument();
    expect(screen.getByText("दवाइयाँ और खुराक (1)")).toBeInTheDocument();

    // Switch to Marathi
    await user.selectOptions(screen.getByLabelText("भाषा चुनें"), "mr");
    expect(document.documentElement.lang).toBe("mr");
    expect(localStorage.getItem("hp_language")).toBe("mr");
    expect(screen.getByRole("link", { name: "कागदपत्रे" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "कालक्रम" })).toBeInTheDocument();
    expect(screen.getByText("सकाळी")).toBeInTheDocument();
    expect(screen.getByText("दुपारी")).toBeInTheDocument();
    expect(screen.getByText("रात्री")).toBeInTheDocument();
    expect(screen.getByText("जेवणानंतर")).toBeInTheDocument();
    expect(screen.getByText("औषधे आणि मात्रा (1)")).toBeInTheDocument();
  });
});
