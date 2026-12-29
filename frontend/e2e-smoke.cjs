// End-to-end smoke test for the real FastAPI + browser workflow.
// CI starts the API at http://127.0.0.1:8000 before running this file.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: "http://127.0.0.1:8000" });
    await context.addInitScript(() => {
      window.print = () => { document.documentElement.dataset.printRequested = "true"; };
    });
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    page.setDefaultNavigationTimeout(15000);
    let demoStatusAttempts = 0;
    await page.route("**/api/demo/status", async (route) => {
      demoStatusAttempts += 1;
      if (demoStatusAttempts === 1) {
        await route.fulfill({
          status: 502,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Temporary gateway failure for retry test." }),
        });
      } else {
        await route.continue();
      }
    });
    await page.goto("http://127.0.0.1:8000", { waitUntil: "networkidle" });
    await page.waitForFunction(() => document.querySelector("#workspace-connect-status")?.innerText.includes("Public demo workspace connected"));
    assert.equal(demoStatusAttempts, 2, "a transient workspace 502 should be retried once and recover");
    await page.waitForFunction(() => document.querySelector("#mode-note")?.innerText.includes("API"));
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true,
      "mobile layout should not overflow horizontally");
    const unlabeledControls = await page.locator("input, textarea, select").evaluateAll((nodes) =>
      nodes.filter((node) => !node.labels?.length && !node.getAttribute("aria-label")).map((node) => node.id || node.tagName));
    assert.deepEqual(unlabeledControls, [], "form controls should have accessible labels");
    const unnamedButtons = await page.locator("button").evaluateAll((nodes) =>
      nodes.filter((node) => !node.innerText.trim() && !node.getAttribute("aria-label") && !node.getAttribute("title")).length);
    assert.equal(unnamedButtons, 0, "buttons should have accessible names");

    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.workspace.optin.v1")), null,
      "client data must not be stored before the user opts in");
    await page.locator("#client-text").fill("   ");
    await page.locator("#analyse-button").click();
    await page.waitForFunction(() => !document.querySelector("#api-notice").hidden);
    assert.match(await page.locator("#api-error").innerText(), /enter a client request/i,
      "empty submissions should show clear validation feedback");
    await page.locator("#client-text").fill("We need an internal tool for finance operations.");
    await page.locator("#project-type").selectOption("software");
    await page.locator("#analyse-button").click();
    await page.waitForFunction(() => document.querySelector("#project-type").value === "software");
    assert.match(await page.locator("#review-content").innerText(), /Deliverable/i,
      "software projects should be accepted by the analysis workflow");
    await page.locator("#local-save-toggle").click();
    assert.equal(await page.locator("#local-save-toggle").getAttribute("aria-pressed"), "true");
    await page.locator("#client-text").fill("We need a website for our business. Budget $5,000.");
    await page.locator("#project-type").selectOption("web");
    await page.locator("#analyse-button").click();
    await page.waitForFunction(() => /website include/i.test(document.querySelector("#questions").innerText));
    assert.match(await page.locator("#questions").innerText(), /website include/i);

    await page.getByRole("button", { name: "Edit Budget" }).click();
    await page.locator("#edit-value").fill("$5,000");
    await page.locator("#edit-source").selectOption("client");
    await page.locator("#edit-quote").fill("Budget $5,000.");
    await page.locator("#edit-form button[type=submit]").click();
    await page.waitForFunction(() => document.querySelector("#review-content").innerText.includes("Reviewed"));
    await page.locator("#copy-brief").click();
    await page.waitForFunction(() => document.querySelector("#toast").textContent === "Brief copied.");
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /Budget: \$5,000/);

    const exportPopupPromise = page.waitForEvent("popup");
    await page.locator("#export-pdf").click();
    const exportPage = await exportPopupPromise;
    await exportPage.waitForLoadState("domcontentloaded");
    await exportPage.waitForFunction(() => document.body.innerText.includes("Original client request"));
    const exportedText = await exportPage.locator("body").innerText();
    assert.match(exportedText, /\$5,000/i);
    assert.match(exportedText, /Budget \$5,000\./i);
    assert.match(exportedText, /Questions to clarify/i);
    await exportPage.close();

    await page.locator("#reply-text").fill("Actually, we want a mobile app instead of a website.");
    await page.locator("#reply-button").click();
    await page.waitForFunction(() => document.querySelector("#project-type").value === "mobile");
    const questions = await page.locator("#questions").innerText();
    assert.match(questions, /iOS, Android/i);
    assert.doesNotMatch(questions, /website include/i);
    assert.match(await page.locator("#review-content").innerText(), /Target platforms/i);
    await page.locator("#copy-questions").click();
    await page.waitForFunction(() => document.querySelector("#toast").textContent === "Questions copied for messaging.");
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /iOS, Android/i);
    await page.locator("#copy-brief").click();
    await page.waitForFunction(() => document.querySelector("#toast").textContent === "Brief copied.");
    assert.match(await page.evaluate(() => navigator.clipboard.readText()), /mobile project/i);

    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.clients-projects.v1")), null,
      "the client/project workspace should start empty");
    const demoClientName = "Demo Bakery " + Date.now();
    const demoClientEmail = "owner+" + Date.now() + "@example.com";
    await page.locator("#new-client-name").fill(demoClientName);
    await page.locator("#new-client-email").fill(demoClientEmail);
    await page.locator("#new-client-company").fill("Demo Foods");
    const clientForm = page.locator("#client-create-form");
    const formIsValid = await clientForm.evaluate((form) => form.checkValidity());
    assert.equal(formIsValid, true, "demo client form should be valid before submission");
    const createClientResponse = page.waitForResponse((response) =>
      response.url().includes("/api/demo/clients") && response.request().method() === "POST"
    );
    const listClientsResponse = page.waitForResponse((response) =>
      response.url().includes("/api/demo/clients") && response.request().method() === "GET"
    );
    // requestSubmit() exercises native validation and the form's real submit handler.
    await clientForm.evaluate((form) => form.requestSubmit());
    const clientResponse = await createClientResponse;
    const clientResponseBody = await clientResponse.text();
    assert.equal(
      clientResponse.status(),
      201,
      "demo client creation failed (HTTP " + clientResponse.status() + "): " + clientResponseBody
    );
    const createdClient = JSON.parse(clientResponseBody);
    const clientsListResponse = await listClientsResponse;
    const clientsListBody = await clientsListResponse.text();
    assert.equal(
      clientsListResponse.status(),
      200,
      "demo client refresh failed (HTTP " + clientsListResponse.status() + "): " + clientsListBody
    );
    assert.ok(
      JSON.parse(clientsListBody).some((client) => client.name === demoClientName),
      "saved client missing from GET /api/demo/clients: " + clientsListBody
    );
    await page.waitForFunction(() => document.querySelector("#project-client-select").options.length >= 1);
    await page.waitForFunction((createdClientId) =>
      document.querySelector("#project-client-select")?.value === createdClientId,
      createdClient.id,
      { timeout: 15000 }
    );
    await page.waitForFunction(() => {
      const select = document.querySelector("#saved-project-select");
      return !!select && select.options.length >= 1 && select.options[0].value === "";
    });
    // The public demo database may already contain records. Treat the current
    // list as the baseline instead of assuming the workspace is globally empty.
    const baselineProjectCount = await page.locator("#saved-project-select option").count() - 1;
    await page.locator("#new-project-title").fill("Bakery ordering app");
    await page.locator("#new-project-type").selectOption("mobile");
    await page.locator("#new-project-request").fill("We need a mobile app for bakery orders.");
    await page.locator("#new-project-budget").fill("₹50,000");
    const createProjectResponse = page.waitForResponse((response) =>
      response.url().includes("/api/demo/projects") && response.request().method() === "POST"
    );
    await page.locator("#project-create-form button[type=submit]").click();
    const projectResponse = await createProjectResponse;
    const projectResponseBody = await projectResponse.text();
    assert.equal(projectResponse.status(), 201,
      "project creation failed (HTTP " + projectResponse.status() + "): " + projectResponseBody);
    const createdProject = JSON.parse(projectResponseBody);
    await page.waitForFunction((expectedCount) =>
      document.querySelector("#saved-project-select").options.length === expectedCount,
      baselineProjectCount + 2
    );
    await page.locator("#saved-project-select").selectOption(createdProject.id);
    const projectStatus = page.locator('[data-project-status="' + createdProject.id + '"]');
    await projectStatus.selectOption("ready");
    await page.waitForFunction(() => document.querySelector("#workspace-connect-status")?.innerText.includes("Project status and its change history were saved"));
    assert.equal(
      await page.locator("#saved-project-select").inputValue(),
      createdProject.id,
      "selected project should remain selected after its status refresh"
    );
    const firstHistoryResponse = page.waitForResponse((response) =>
      response.url().includes("/api/demo/projects/" + createdProject.id) &&
      response.request().method() === "GET"
    );
    await page.locator("#view-project-history").click();
    const firstHistory = await firstHistoryResponse;
    assert.equal(firstHistory.status(), 200, "project history API should return HTTP 200");
    await page.waitForFunction(() =>
      /Bakery ordering app/.test(document.querySelector("#project-history-title")?.innerText || "")
    );
    assert.match(await page.locator("#project-history-title").innerText(), /Bakery ordering app/,
      "history view should load for the selected project");
    await page.locator("#sync-current-brief").click();
    await page.waitForFunction(() => document.querySelector("#workspace-connect-status")?.innerText.includes("Demo project updated"));
    const updatedHistoryResponse = page.waitForResponse((response) =>
      response.url().includes("/api/demo/projects/" + createdProject.id) &&
      response.request().method() === "GET"
    );
    await page.locator("#view-project-history").click();
    const updatedHistory = await updatedHistoryResponse;
    assert.equal(updatedHistory.status(), 200, "updated project history API should return HTTP 200");
    await page.waitForFunction(() =>
      /Bakery ordering app/.test(document.querySelector("#project-history-title")?.innerText || "")
    );
    assert.match(await page.locator("#project-history-title").innerText(), /Bakery ordering app/);
    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.clients-projects.v1")), null,
      "client and project records should be stored by the demo API, not browser localStorage");

    await page.reload({ waitUntil: "networkidle" });
    await page.waitForFunction(() => document.querySelector("#workspace-connect-status")?.innerText.includes("Public demo workspace connected"));
    assert.equal(await page.locator("#project-client-select").inputValue() !== "", true,
      "server-stored client should be restored after reload");
    await page.waitForFunction((projectId) =>
      Array.from(document.querySelector("#saved-project-select")?.options || [])
        .some((option) => option.value === projectId),
      createdProject.id,
      { timeout: 15000 }
    );
    assert.equal(
      await page.locator("#saved-project-select option").evaluateAll((options, projectId) =>
        options.some((option) => option.value === projectId),
        createdProject.id
      ),
      true,
      "server-stored project should be restored after reload"
    );
    await page.locator("#saved-project-select").selectOption(createdProject.id);
    const backupDownload = page.waitForEvent("download");
    await page.locator("#workspace-export").click();
    const backup = await backupDownload;
    assert.equal(backup.suggestedFilename(), "briefready-public-demo-workspace-backup.json");
    const backupData = JSON.parse(require("node:fs").readFileSync(await backup.path(), "utf8"));
    assert.equal(backupData.format, "briefready-public-demo-workspace");
    assert.equal(backupData.clients.some((client) => client.name === demoClientName), true);
    assert.equal(backupData.projects.some((project) => project.title === "Bakery ordering app"), true);
    assert.equal(await page.locator("#workspace-import").isDisabled(), true,
      "public demo backup import must remain disabled until implemented");
    assert.equal(await page.locator("#workspace-import").isHidden(), true,
      "an unavailable import control must not be presented as a working feature");

    await page.reload({ waitUntil: "networkidle" });
    assert.equal(await page.locator("#project-type").inputValue(), "mobile");
    assert.equal(await page.locator("#client-text").inputValue(), "We need a website for our business. Budget $5,000.");
    assert.match(await page.locator("#questions").innerText(), /iOS, Android/i);
    assert.equal(await page.locator("#reply-history").isVisible(), true, "reply history should be available after reload");
    await page.locator("#reply-history summary").click();
    assert.match(await page.locator("#history-content").innerText(), /Actually, we want a mobile app/i);

    page.once("dialog", (dialog) => dialog.accept());
    await page.locator("#local-save-toggle").click();
    assert.equal(await page.locator("#local-save-toggle").getAttribute("aria-pressed"), "false");
    assert.equal(await page.locator("#client-text").inputValue(), "We need a website for our business. Budget $5,000.",
      "stopping local saving should not erase the active tab");
    assert.equal(await page.evaluate(() => localStorage.getItem("briefready.workspace.optin.v1")), null,
      "opt-out should remove the saved client workspace");
    console.log("Playwright mobile E2E passed: privacy default, opt-in saving, capture, analysis, deliverable switch, reload restore, history, accessibility labels, and opt-out clear.");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
