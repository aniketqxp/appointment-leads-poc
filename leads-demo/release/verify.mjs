// Drives the built package in a real browser at desktop and mobile sizes and writes the two screenshots.
//   python -m http.server 4180 --bind 127.0.0.1 --directory release-package
//   PLAYWRIGHT_CORE=<path to playwright-core/index.mjs> CHROME=<path to chrome> node release/verify.mjs
import { pathToFileURL, fileURLToPath } from "node:url";

const { chromium } = await import(pathToFileURL(process.env.PLAYWRIGHT_CORE).href);
const URL_ = "http://127.0.0.1:4180/";
const out = (name) => fileURLToPath(new URL(`../${name}`, import.meta.url));
const browser = await chromium.launch({ executablePath: process.env.CHROME, headless: true });
let failed = 0;
const check = (name, ok, detail = "") => {
  if (!ok) failed++;
  console.log(`${ok ? "PASS" : "FAIL"} ${name} ${detail}`);
};

const sizes = [
  ["desktop", { viewport: { width: 1280, height: 900 } }],
  ["mobile", { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }],
  ["narrow", { viewport: { width: 320, height: 640 }, isMobile: true, hasTouch: true }],
];
for (const [label, options] of sizes) {
  const page = await (await browser.newContext(options)).newPage();
  const requests = [], errors = [];
  page.on("request", (r) => requests.push(r.url()));
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("requestfailed", (r) => errors.push("failed " + r.url()));
  const press = (locator) => (options.hasTouch ? locator.tap() : locator.click());
  const button = (text) => page.locator(`button:text-is('${text}')`).first();
  const decisions = () => page.locator("button", { hasText: /^Decisions/ }).innerText();
  const noOverflow = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  const day = (name) => page.locator(`xpath=//div[text()='${name}']/..`).innerText();

  await page.goto(URL_);
  await page.waitForSelector("text=Your plans");
  check(`${label}: starts with 8 decisions`, (await decisions()) === "Decisions (8)", await decisions());
  check(`${label}: no sideways scroll`, await noOverflow());
  if (label !== "narrow") await page.screenshot({ path: out(`release-${label}.png`) });

  const opener = page.locator("[role=button][aria-expanded]").first();
  const message = page.getByText(/ · Phone chat · /).first();
  for (const key of ["Enter", "Space"]) {
    await opener.focus();
    await page.keyboard.press(key);
    check(`${label}: ${key} opens a focused card`, (await opener.getAttribute("aria-expanded")) === "true" && (await message.isVisible()));
    await page.keyboard.press(key);
    check(`${label}: ${key} closes it`, (await opener.getAttribute("aria-expanded")) === "false");
  }
  await press(page.getByText("Quibble Kitchen").first());
  check(`${label}: tapping a card shows its message`, await page.getByText(/Harriet Quill · Email · /).isVisible());
  await press(button("Yes"));
  await press(button("No"));
  check(`${label}: yes + no`, (await decisions()) === "Decisions (6)", await decisions());
  await page.getByRole("button", { name: /Bin \(1\)/ }).focus();
  await page.keyboard.press("Enter");
  await press(button("Restore"));
  check(`${label}: restore`, (await decisions()) === "Decisions (7)", await decisions());

  await press(page.getByText(/The dentist needs/).locator("xpath=ancestor::div[.//button[text()='Yes']][1]").locator("button:text-is('Yes')"));
  await press(page.locator("button:text-is('Calendar')"));
  check(`${label}: reschedule leaves Wednesday`, !/Dental cleaning/.test(await day("Wed, Oct 28")));
  check(`${label}: reschedule lands Tuesday 4 PM`, /Dental cleaning[\s\S]*4:00 PM/.test(await day("Tue, Oct 27")));
  check(`${label}: calendar has no sideways scroll`, await noOverflow());

  await press(page.locator("button", { hasText: "📥" }));
  check(`${label}: message log marks filtered items`, (await page.getByText("filtered", { exact: true }).count()) > 0);
  await press(button("Close"));

  await press(page.locator("button", { hasText: /^Decisions/ }));
  await press(page.locator("button", { hasText: /Play replay/ }));
  await press(page.locator("button[title=Speed]"));
  await press(page.locator("button[title=Speed]"));
  await page.waitForFunction(() => document.body.innerText.includes("📥 16"), null, { timeout: 20000 });
  check(`${label}: playback reaches 16 messages`, true);

  await press(page.getByText("Results and limits"));
  check(`${label}: results visible`, await page.getByText("0 of 11 appointments found").isVisible());
  const notices = await page.request.get(URL_ + "NOTICES.txt");
  check(`${label}: notices file served`, notices.ok());

  const outside = requests.filter((u) => !u.startsWith(URL_) && !u.startsWith("data:"));
  check(`${label}: no off-origin requests`, outside.length === 0, `(${requests.length} requests) ${outside.join(" ")}`);
  check(`${label}: no page or console errors`, errors.length === 0, errors.join(" | "));
}
await browser.close();
console.log(failed ? `${failed} check(s) failed` : "all checks passed");
process.exit(failed ? 1 : 0);
