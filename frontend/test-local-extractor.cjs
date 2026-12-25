// Run with: node frontend/test-local-extractor.cjs
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
require("./field-rules.js");
require("./local-extractor.js");

const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "../backend/tests/dataset_20_cases.json"), "utf8"));
for (const item of cases) {
  const analysis = globalThis.BriefReadyLocal.analyse({ client_text: item.text, project_type: "web" }).analysis;
  assert.deepEqual(analysis.confirmed.map((x) => x.field).sort(), [...item.confirmed].sort(), `${item.id} confirmed`);
  assert.deepEqual(analysis.unclear.map((x) => x.field).sort(), [...item.unclear].sort(), `${item.id} unclear`);
  assert.deepEqual(analysis.unclear.filter((x) => x.conflict).map((x) => x.field).sort(), [...item.conflicts].sort(), `${item.id} conflicts`);
}

const updated = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a bakery website with online ordering. Launch in two weeks; launch in two months.",
  project_type: "web", reply_text: "Launch in two months. Budget between $4,000 and $6,000. Follow brand guidelines.",
}).analysis;
assert.equal(updated.confirmed.find((x) => x.field === "launch_date").value, "two months");
assert.match(updated.confirmed.find((x) => x.field === "budget").value, /between/);
assert.match(updated.confirmed.find((x) => x.field === "core_features").value, /online ordering/);

const question = globalThis.BriefReadyLocal.analyse({
  client_text: "Can you share brand guidelines or a design reference?",
  project_type: "web",
}).analysis;
assert.equal(question.confirmed.some((x) => x.field === "design_style"), false);
assert.equal(question.unclear.find((x) => x.field === "design_style").verification, "unsupported");

const overlapping = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a modern bakery website.",
  project_type: "web",
}).analysis;
assert.equal(overlapping.unclear.some((x) => x.field === "deliverable" && x.conflict), false);
const bakeryReply = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a modern bakery website with online ordering.",
  project_type: "web",
  reply_text: "The website should have five pages. We will provide images and written content.",
}).analysis;
assert.equal(bakeryReply.confirmed.find((x) => x.field === "deliverable").value, "modern bakery website");
assert.match(bakeryReply.confirmed.find((x) => x.field === "core_features").value, /online ordering/);

const replacementReply = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  reply_text: "Actually, we want a mobile app instead of a website.",
}).analysis;
assert.equal(replacementReply.confirmed.find((x) => x.field === "deliverable").value, "mobile app");
assert.equal(replacementReply.unclear.some((x) => x.field === "deliverable"), false);
assert.equal(replacementReply.confirmed.find((x) => x.field === "deliverable").evidence.some((x) => x.active === false), true);

const changedDeliverable = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  reply_text: "Actually, we need a mobile app.",
}).analysis;
assert.equal(changedDeliverable.unclear.find((x) => x.field === "deliverable").conflict, true);


const resolvedDeliverable = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  prior_replies: ["Actually, we want a mobile app instead of a website."],
  reply_text: "Correction: we will use a website after all.",
}).analysis;
assert.equal(resolvedDeliverable.unclear.some((x) => x.field === "deliverable"), false);
assert.equal(resolvedDeliverable.confirmed.find((x) => x.field === "deliverable").value, "website");
assert.equal(resolvedDeliverable.confirmed.find((x) => x.field === "deliverable").evidence.some((x) => x.active === false), true);

console.log(`Browser-only extractor passed ${cases.length} labelled cases and reply checks.`);

const dayFirstDate = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website with a launch date of 1 March 2027.",
  project_type: "web", reply_text: "Actually, the launch date is 1 April 2027.",
}).analysis;
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").value, "1 April 2027");
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.some((x) => x.source === "client"), true);
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.some((x) => x.source === "reply"), true);
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.find((x) => x.source === "client").active, false);
assert.equal(dayFirstDate.confirmed.find((x) => x.field === "launch_date").evidence.find((x) => x.source === "reply").active, true);
const unresolvedQuestions = globalThis.BriefReadyLocal.analyse({
  client_text: "We need both a website and a mobile app.",
  project_type: "web",
}).analysis;
assert.deepEqual(unresolvedQuestions.questions.map((x) => x.field), ["deliverable"]);
const brandingQuestions = globalThis.BriefReadyLocal.analyse({ client_text: "We need a new brand identity.", project_type: "branding" }).analysis;
assert.equal(brandingQuestions.missing.find((x) => x.field === "core_features").label, "Brand assets");
assert.match(brandingQuestions.questions.map((x) => x.text).join(" "), /brand personality/i);
assert.doesNotMatch(brandingQuestions.questions.map((x) => x.text).join(" "), /website pages/i);
const resolvedQuestions = globalThis.BriefReadyLocal.analyse({
  client_text: "We need both a website and a mobile app.",
  project_type: "web",
  reply_text: "Correction: we only need a website.",
}).analysis;
assert.equal(resolvedQuestions.unclear.some((x) => x.field === "deliverable"), false);
assert.equal(resolvedQuestions.confirmed.find((x) => x.field === "deliverable").value, "website");
assert.ok(resolvedQuestions.questions.every((x) => x.field !== "deliverable"));

const autoMobile = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website for our business.",
  project_type: "web",
  reply_text: "Actually, we want a mobile app instead of a website.",
});
assert.equal(autoMobile.project_type, "mobile");
assert.equal(autoMobile.analysis.missing.some((x) => x.field === "platform"), true);
assert.equal(autoMobile.analysis.missing.some((x) => x.field === "page_count"), false);
assert.match(autoMobile.analysis.questions.map((x) => x.text).join(" "), /iOS, Android/i);
assert.doesNotMatch(autoMobile.analysis.questions.map((x) => x.text).join(" "), /website include/i);

const autoWeb = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a mobile app.",
  project_type: "mobile",
  reply_text: "Correction: we need a website instead of a mobile app.",
});
assert.equal(autoWeb.project_type, "web");
assert.equal(autoWeb.analysis.missing.some((x) => x.field === "page_count"), true);
assert.equal(autoWeb.analysis.missing.some((x) => x.field === "platform"), false);

const autoBranding = globalThis.BriefReadyLocal.analyse({
  client_text: "We need a website.",
  project_type: "web",
  reply_text: "Correction: we need a brand identity instead of a website.",
});
assert.equal(autoBranding.project_type, "branding");
assert.equal(autoBranding.analysis.missing.some((x) => x.field === "usage"), true);
assert.equal(autoBranding.analysis.missing.some((x) => x.field === "page_count" || x.field === "platform"), false);

const ambiguousType = globalThis.BriefReadyLocal.analyse({
  client_text: "We need both a website and a mobile app.",
  project_type: "web",
});
assert.equal(ambiguousType.project_type, "web");

const initialFoodDelivery = globalThis.BriefReadyLocal.analyse({
  client_text: "I want a food delivery application. It should have customer login and restaurant listings.",
  project_type: "web",
}).analysis;
assert.ok(initialFoodDelivery.confirmed.some((x) => x.field === "deliverable" && /food delivery application/i.test(x.value)));
assert.ok(initialFoodDelivery.questions.every((x) => x.field !== "deliverable"));

const test04Reply = globalThis.BriefReadyLocal.analyse({
  client_text: "I want a food delivery application. It should have customer login, restaurant listings, order tracking and payment integration. My budget is ₹1 lakh. However, my finance department has approved only ₹60,000.",
  project_type: "web",
  reply_text: "The final approved budget is ₹60,000. Please develop an MVP with customer login, restaurant listings, basic order tracking and UPI payment integration. We want the first version delivered within 45 days. We will provide the restaurant details and food images.",
}).analysis;
assert.match(test04Reply.confirmed.find((x) => x.field === "deliverable")?.value || "", /food delivery application.*MVP/i);
assert.match(test04Reply.confirmed.find((x) => x.field === "launch_date")?.value || "", /45 days/);
const test04Features = test04Reply.confirmed.find((x) => x.field === "core_features")?.value || "";
for (const expected of ["customer login", "restaurant listings", "basic order tracking", "UPI payment integration"]) {
  assert.ok(test04Features.toLowerCase().includes(expected.toLowerCase()), "missing " + expected + ": " + test04Features);
}
assert.equal(test04Features.toLowerCase().includes("; order tracking"), false);
assert.equal(test04Features.toLowerCase().includes("; payment integration"), false);


const ambiguousClothing = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a website for my clothing business. Customers should be able to view products and contact us. I also want an online shopping option, but I am not sure whether payments should happen on the website or through WhatsApp. I need it soon, and my budget is around ₹50,000. I already have a logo, but I have not decided on the design.",
  project_type: "web",
}).analysis;
assert.equal(ambiguousClothing.confirmed.find((x) => x.field === "deliverable")?.value, "website");
const clothingFeatures = ambiguousClothing.unclear.find((x) => x.field === "core_features") || ambiguousClothing.confirmed.find((x) => x.field === "core_features");
assert.ok(clothingFeatures, "core features should be extracted");
assert.match(clothingFeatures.value.toLowerCase(), /view products/);
assert.match(clothingFeatures.value.toLowerCase(), /contact us/);
assert.match(clothingFeatures.value.toLowerCase(), /online shopping/);
assert.equal(ambiguousClothing.confirmed.find((x) => x.field === "budget")?.value, "around ₹50,000");
assert.ok(ambiguousClothing.confirmed.some((x) => x.field === "existing_assets" && /logo/i.test(x.value)));
assert.ok(ambiguousClothing.questions.some((x) => /payment|shopping/i.test(x.text)));
assert.ok(ambiguousClothing.questions.some((x) => /product photos and descriptions/i.test(x.text)));
assert.equal(ambiguousClothing.missing.some((x) => x.field === "launch_date"), false);
assert.equal(ambiguousClothing.unclear.some((x) => x.field === "launch_date"), true);
assert.doesNotMatch(clothingFeatures.value, /WhatsApp/i);
assert.ok(clothingFeatures.evidence.some((x) => /view products/i.test(x.value) && x.supported));
assert.ok(clothingFeatures.evidence.some((x) => /contact us/i.test(x.value) && x.supported));
assert.equal(clothingFeatures.value.toLowerCase().includes("payments"), false);
const paymentChannel = ambiguousClothing.unclear.find((x) => x.field === "payment_channel");
assert.ok(paymentChannel, "payment route should be a separate optional decision");
assert.match(paymentChannel.value, /website or through WhatsApp/i);
assert.equal(paymentChannel.required, false);
assert.match(paymentChannel.question, /website or through WhatsApp/i);
assert.equal(paymentChannel.evidence[0].supported, true);
assert.equal(ambiguousClothing.questions.filter((x) => /payment/i.test(x.text)).length, 1);
assert.equal(ambiguousClothing.questions.find((x) => /payment/i.test(x.text)).field, "payment_channel");


const clothingReplyResolution = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a website for my clothing business. Customers should be able to view products and contact us. I also want an online shopping option, but I am not sure whether payments should happen on the website or through WhatsApp. I have not decided on the design yet. I need it soon, and my budget is around ₹50,000. I already have a logo, but I will provide product photos.",
  project_type: "web",
  reply_text: "We want to launch within 1 month. Payments should be processed through the website, but customers should also be able to place orders through WhatsApp. The website should have 5 pages: Home, About Us, Products, Contact and Cart. I will provide all product photos and descriptions. Please suggest a modern and simple design. Our budget is around ₹50,000, and we can increase it slightly if required."
}).analysis;
assert.equal(clothingReplyResolution.confirmed.find((x) => x.field === "payment_channel")?.value, "website");
assert.ok(clothingReplyResolution.confirmed.some((x) => x.field === "design_style" && /modern/i.test(x.value)));
assert.ok(clothingReplyResolution.confirmed.some((x) => x.field === "existing_assets" && /logo/i.test(x.value)));
assert.ok(clothingReplyResolution.confirmed.some((x) => x.field === "content_owner" && /descriptions/i.test(x.value)));
assert.equal(clothingReplyResolution.questions.some((x) => /payment|design/i.test(x.text)), false);
assert.equal(clothingReplyResolution.confirmed.find((x) => x.field === "budget")?.value.endsWith(","), false);

const portfolioReply = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a modern and attractive portfolio website. It should look premium, be professional and impress visitors. Include my projects, skills and contact information.",
  project_type: "web",
  reply_text: "I prefer a minimalist design with a dark theme, purple highlights and smooth animations. I will share a reference website later."
}).analysis;
assert.ok(portfolioReply.confirmed.some((x) => x.field === "deliverable" && /portfolio website/i.test(x.value)));
const portfolioFeatures = portfolioReply.confirmed.find((x) => x.field === "core_features");
assert.ok(portfolioFeatures, "portfolio features should be confirmed from the original request");
for (const feature of ["projects", "skills", "contact information"]) {
  assert.match(portfolioFeatures.value.toLowerCase(), new RegExp(feature));
}
const portfolioStyle = portfolioReply.confirmed.find((x) => x.field === "design_style");
assert.ok(portfolioStyle, "design preferences from the reply should be confirmed");
for (const preference of ["minimalist", "dark", "purple", "smooth animations"]) {
  assert.match(portfolioStyle.value.toLowerCase(), new RegExp(preference));
}
assert.ok(portfolioReply.missing.some((x) => x.field === "design_reference"),
  "a promised reference website must remain missing until a URL or reference is supplied");
assert.equal(portfolioReply.questions.some((x) => /projects|skills|contact information|design style|dark theme/i.test(x.text)), false,
  "do not ask again for requirements or design preferences already supplied");

// Initial portfolio request: adjectives alone must not confirm a concrete style.
const portfolioInitialCheck = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a modern and attractive portfolio website. It should look premium, be professional and impress visitors. Include my projects, skills and contact information.",
  project_type: "web",
}).analysis;
assert.equal(portfolioInitialCheck.confirmed.find((x) => x.field === "deliverable")?.value, "portfolio website");
assert.match(portfolioInitialCheck.confirmed.find((x) => x.field === "core_features")?.value || "", /projects.*skills.*contact information/i);
assert.equal(portfolioInitialCheck.unclear.some((x) => x.field === "design_style"), true);
assert.equal(portfolioInitialCheck.missing.some((x) => x.field === "design_reference"), true);
assert.ok(portfolioInitialCheck.questions.some((x) => x.field === "design_style" && /minimalist.*colourful.*corporate/i.test(x.text)));

const deferredScopeReply = globalThis.BriefReadyLocal.analyse({
  client_text: "I want a food delivery application. It should have customer login, restaurant listings, order tracking and payment integration. My budget is ₹1 lakh. However, my finance department has approved only ₹60,000.",
  project_type: "mobile",
  reply_text: "Our final approved budget is ₹60,000. All four features are required, but we can postpone advanced features until the next version."
}).analysis;
assert.equal(deferredScopeReply.confirmed.find((x) => x.field === "budget")?.value, "₹60,000");
const deferredFeatures = deferredScopeReply.confirmed.find((x) => x.field === "core_features");
assert.ok(deferredFeatures, "all four original features must remain confirmed");
for (const feature of ["customer login", "restaurant listings", "order tracking", "payment integration"]) {
  assert.match(deferredFeatures.value.toLowerCase(), new RegExp(feature));
}
const deferredScope = deferredScopeReply.unclear.find((x) => x.field === "deferred_scope");
assert.ok(deferredScope, "postponed features must be tracked separately as unclear");
assert.equal(deferredScope.value.toLowerCase(), "advanced features");
assert.ok(deferredScope.evidence.some((entry) => entry.supported));
assert.ok(deferredScopeReply.questions.some((x) => x.field === "deferred_scope" && /which specific advanced features/i.test(x.text)));



const test06 = globalThis.BriefReadyLocal.analyse({
  client_text: "I need a portfolio website with Home, About, Projects and Contact pages. It should include a downloadable resume. The deadline is 20 days.",
  project_type: "web",
  reply_text: "I now want a blog section and an admin panel to publish articles and update projects. I can extend the deadline to 30 days."
}).analysis;
const test06Features = test06.confirmed.find((x) => x.field === "core_features");
assert.ok(test06Features, "Test 06 features should remain confirmed");
for (const feature of ["home", "about", "projects", "contact", "downloadable resume", "blog section", "admin panel", "publish articles", "update projects"]) {
  assert.ok(test06Features.value.toLowerCase().includes(feature), `Test 06 missing feature: ${feature}`);
}
assert.equal((test06Features.value.toLowerCase().match(/downloadable resume/g) || []).length, 1,
  "Test 06 should not duplicate the downloadable resume");
const test06Deadline = test06.confirmed.find((x) => x.field === "launch_date");
assert.ok(test06Deadline && /30 days/i.test(test06Deadline.value),
  "Test 06 should use the client's extended 30-day deadline");
assert.ok(test06Deadline.evidence.some((x) => /20 days/i.test(x.quote) && x.active === false),
  "Test 06 should preserve the original 20-day deadline as inactive history");
assert.ok(test06Deadline.evidence.some((x) => /30 days/i.test(x.quote) && x.active !== false),
  "Test 06 should cite the new 30-day deadline");
