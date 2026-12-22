// End-to-end smoke test for the real FastAPI + browser workflow.
// CI starts the API at http://127.0.0.1:8000 before running this file.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    page.setDefaultTimeout(15000);
    page.setDefaultNavigationTimeout(15000);
    await page.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
    await page.waitForFunction(() => document.querySelector("#mode-note")?.innerText.includes("API"));
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true,
      "mobile layout should not overflow horizontally");
    const unlabeledControls = await page.locator("input, textarea, select").evaluateAll((nodes) =>
      nodes.filter((node) => !node.labels?.length && !node.getAttribute("aria-label")).map((node) => node.id || node.tagName));
    assert.deepEqual(unlabeledControls, [], "form controls should have accessible labels");
    const unnamedButtons = await page.locator("button").evaluateAll((nodes) =>
      nodes.filter((node) => !node.innerText.trim() && !node.getAttribute("aria-label") && !node.getAttribute("title")).length);
    assert.equal(unnamedButtons, 0, "buttons should have accessible names");

    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#clear-workspace").click();
    await page.locator("#client-text").fill("We need a website for our business.");
    await page.locator("#project-type").selectOption("web");
    await page.locator("#analyse-button").click();
    await page.waitForFunction(() => document.querySelector("#review-content .readiness"));
    assert.match(await page.locator("#questions").innerText(), /website include/i);

    await page.locator("#reply-text").fill("Actually, we want a mobile app instead of a website.");
    await page.locator("#reply-button").click();
    await page.waitForFunction(() => document.querySelector("#project-type").value === "mobile");
    const questions = await page.locator("#questions").innerText();
    assert.match(questions, /iOS, Android/i);
    assert.doesNotMatch(questions, /website include/i);
    assert.match(await page.locator("#review-content").innerText(), /Target platforms/i);

    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.locator("#project-type").inputValue(), "mobile");
    assert.equal(await page.locator("#client-text").inputValue(), "We need a website for our business.");
    assert.match(await page.locator("#questions").innerText(), /iOS, Android/i);
    const restoredReplyState = await page.evaluate(() => {
      const value = JSON.parse(localStorage.getItem("briefready.workspace.v1") || "null")?.value;
      return value?.response ? {
        prior_replies: value.response.prior_replies,
        reply_text: value.response.reply_text,
        history_count: value.response.analysis?.history?.length,
      } : null;
    });
    console.log("Restored reply state:", JSON.stringify(restoredReplyState));
    assert.equal(await page.locator("#reply-history").isVisible(), true, "reply history should be available after reload");
    await page.locator("#reply-history summary").click();
    assert.match(await page.locator("#history-content").innerText(), /Actually, we want a mobile app/i);

    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#clear-workspace").click();
    assert.equal(await page.locator("#client-text").inputValue(), "");
    assert.match(await page.locator("#review-content").innerText(), /Analyse a request/i);
    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.workspace.v1")), null,
      "clear action should remove the saved client workspace");
    console.log("Playwright mobile E2E passed: capture, analyse, deliverable switch, questions, reload persistence, history, accessibility labels, and clear.");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
