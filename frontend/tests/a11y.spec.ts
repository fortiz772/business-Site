import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

// Section 11/19: "Accessibility checks pass." One scan per nav destination
// covers the whole app shell (nav, skip link, theme) plus each page's own
// content. Pages work without a live backend (they render loading/error
// states), so this suite has no backend dependency.
const PAGES = [
  "/",
  "/chief-of-staff",
  "/agents",
  "/projects",
  "/approvals",
  "/notifications",
  "/activity",
  "/memory",
  "/connections",
  "/settings",
];

for (const path of PAGES) {
  test(`${path || "/"} has no serious or critical accessibility violations`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");

    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();

    const seriousOrWorse = results.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical"
    );

    if (seriousOrWorse.length > 0) {
      console.log(JSON.stringify(seriousOrWorse, null, 2));
    }
    expect(seriousOrWorse, `violations on ${path}`).toEqual([]);
  });
}
