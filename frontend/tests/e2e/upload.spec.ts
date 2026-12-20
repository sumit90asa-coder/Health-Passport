import path from "node:path";
import { expect, test } from "@playwright/test";

test("uploads a synthetic lab report PDF and navigates to the cited source page", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Health Passport" })).toBeVisible();
  await expect(page.getByText("API connected")).toBeVisible({ timeout: 10_000 });

  const fixturePath = path.resolve(
    process.cwd(),
    "../backend/tests/fixtures/synthetic_lab_report.pdf"
  );
  await page.getByLabel("Choose medical document file").setInputFiles(fixturePath);

  await expect(page.getByText("synthetic_lab_report.pdf").first()).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText("Lab Report").first()).toBeVisible();
  await expect(page.getByText("13.4 g/dL", { exact: true })).toBeVisible();

  // Click the page 2 fact and confirm source preview navigates to page 2.
  await page.getByText("4.2 mmol/L", { exact: true }).click();
  await expect(page.getByText("Source preview · Page 2 of 2")).toBeVisible();
  await expect(page.getByText("Extracted text (page 2)")).toBeVisible();
  await expect(page.locator("mark")).toContainText("Potassium 4.2 mmol/L");

  // Clean up test document from UI.
  const deleteBtn = page.getByRole("button", { name: "Delete synthetic_lab_report.pdf" });
  while ((await deleteBtn.count()) > 0) {
    await deleteBtn.first().click();
    await page.waitForTimeout(300);
  }
  await expect(page.getByText("No documents yet")).toBeVisible({ timeout: 10_000 });
});
