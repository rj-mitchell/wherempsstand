#!/usr/bin/env node
// The browser test for measurement (family/MEASUREMENT.md, "The browser test"): a real browser against a site whose
// measurement switch is on, to hold what the privacy notices and the law (PECR, as the Information Commission reads
// it: consent before any measurement for advertising) promise. It is consent mode "basic": nothing of Google's is
// loaded until "Accept".
//
//   node measure-check.mjs <address of a page> [--timeout 15000]
//
// It asserts, in a fresh browser each time:
//
//   1. Before a choice: the banner is shown, no request goes to any Google host, no cookie is set, Google's tag is
//      not in the page, and nothing is stored.
//   2. "Accept" and "Reject" are equally prominent: the same kind of element, the same size, weight and colours.
//   3. "Reject" stores only the choice (localStorage "wts-measure-choice"), sets no cookie, and still asks Google
//      for nothing.
//   4. "Accept" loads the Google tag, and only then.
//   5. Withdrawing ("Measurement choices", then "Reject") deletes the _gcl_ cookies, and the page that comes back
//      asks Google for nothing.
//
// No request ever reaches Google: each is caught, counted and answered here (the tag's address with a few lines
// that set a _gcl_ cookie, as the real tag does), so the test needs no network but the site's own, and no real tag.
// Needs Node 22 and Playwright with Chromium. Exits 1 if anything fails, and prints every check either way.
//
// The kit keeps this file; each site keeps a copy as scripts/measure-check.mjs and runs it in CI against a test
// build with its switch on. Change it here, then copy it.

import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

export const KEY = "wts-measure-choice";
// Any host of Google's that the tag, its cookies or its reports could use
export const GOOGLE = /(^|\.)(google|googletagmanager|googleadservices|googlesyndication|google-analytics|doubleclick|gstatic)\.[a-z.]+$/i;
// What stands in for Google's tag: it sets the cookie the real one sets on the site
const STAND_IN = 'document.cookie = "_gcl_au=1.1.stand-in; path=/; max-age=7776000"; window.__wtsStandInTag = true;';

function loadPlaywright() {
  const require = createRequire(import.meta.url);
  try {
    return require("playwright");
  } catch {
    for (const dir of (process.env.NODE_PATH || "").split(":").filter(Boolean)) {
      try {
        return createRequire(`${dir}/`)("playwright");
      } catch {}
    }
    throw new Error("Playwright is not installed: run `npm install --no-save playwright` (or set NODE_PATH).");
  }
}

// A fresh browser context whose requests to Google are caught and listed in `asked`
async function fresh(browser) {
  const context = await browser.newContext();
  const asked = [];
  await context.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (!GOOGLE.test(url.hostname)) return route.continue();
    asked.push(url.href);
    if (url.hostname === "www.googletagmanager.com" && url.pathname === "/gtag/js") {
      return route.fulfill({ status: 200, contentType: "application/javascript", body: STAND_IN });
    }
    return route.fulfill({ status: 204, body: "" });
  });
  return { context, asked };
}

const stored = (page) => page.evaluate(() => ({ local: { ...localStorage }, session: { ...sessionStorage } }));
const cookieNames = async (context) => (await context.cookies()).map((c) => c.name).sort();
const tagInPage = (page) => page.evaluate(() => !!document.querySelector('script[src*="googletagmanager"]'));

// How a button looks, for comparing "Accept" with "Reject"
const look = (button) => button.evaluate((el) => {
  const s = getComputedStyle(el);
  const box = el.getBoundingClientRect();
  return {
    element: el.tagName.toLowerCase(), type: el.getAttribute("type"), class: el.className,
    fontSize: s.fontSize, fontWeight: s.fontWeight, fontFamily: s.fontFamily, color: s.color,
    background: s.backgroundColor, border: `${s.borderTopWidth} ${s.borderTopStyle} ${s.borderTopColor}`,
    padding: s.padding, height: Math.round(box.height), width: Math.round(box.width),
    visible: box.width > 0 && box.height > 0 && s.visibility !== "hidden",
  };
});

async function open(context, address, timeout) {
  const page = await context.newPage();
  await page.goto(address, { waitUntil: "load", timeout });
  return page;
}

// Run every check against `address`. Returns [{ name, ok, note }].
export async function checkMeasurement(browser, address, { timeout = 15_000 } = {}) {
  const results = [];
  const check = (name, ok, note = "") => results.push({ name, ok: Boolean(ok), note: ok ? "" : note });
  const banner = "#wts-measure";
  const settle = (page) => page.waitForTimeout(400);

  // 1 and 2: before a choice
  let { context, asked } = await fresh(browser);
  let page = await open(context, address, timeout);
  const shown = await page.waitForSelector(`${banner} button[data-choice="accepted"]`, { timeout }).then(() => true, () => false);
  check("the banner is shown before a choice", shown, "no #wts-measure banner with an Accept button: is the site's measurement switch on?");
  if (!shown) {
    await context.close();
    return results;
  }
  await settle(page);
  const before = await stored(page);
  check("no request goes to a Google host before a choice", asked.length === 0, asked.join(", "));
  check("no cookie is set before a choice", (await cookieNames(context)).length === 0, (await cookieNames(context)).join(", "));
  check("Google's tag is not in the page before a choice", !(await tagInPage(page)), "a script from googletagmanager is in the page");
  check("nothing is stored before a choice", !(KEY in before.local), `${KEY} = ${before.local[KEY]}`);

  const accept = await look(page.locator(`${banner} button[data-choice="accepted"]`));
  const reject = await look(page.locator(`${banner} button[data-choice="rejected"]`));
  const same = ["element", "type", "class", "fontSize", "fontWeight", "fontFamily", "color", "background", "border", "padding", "height"];
  const differs = same.filter((k) => accept[k] !== reject[k]);
  check("Accept and Reject are the same kind of element, size, weight and colours", !differs.length && accept.visible && reject.visible,
    differs.map((k) => `${k}: ${accept[k]} against ${reject[k]}`).join("; ") || "one of them is not visible");
  // their words differ by a letter's width at most: neither is made wider to stand out
  check("neither button is wider than its words need", Math.abs(accept.width - reject.width) <= Math.max(8, accept.width * 0.1),
    `Accept is ${accept.width}px wide, Reject ${reject.width}px`);

  // 3: Reject
  await page.click(`${banner} button[data-choice="rejected"]`);
  await settle(page);
  const after = await stored(page);
  const added = Object.keys(after.local).filter((k) => !(k in before.local));
  check("Reject stores only the choice", added.length === 1 && added[0] === KEY && /^rejected \d{4}-\d{2}-\d{2}$/.test(after.local[KEY] || ""),
    `added to localStorage: ${added.join(", ") || "nothing"}; ${KEY} = ${after.local[KEY]}`);
  check("Reject changes nothing in sessionStorage", JSON.stringify(after.session) === JSON.stringify(before.session), JSON.stringify(after.session));
  check("Reject sets no cookie", (await cookieNames(context)).length === 0, (await cookieNames(context)).join(", "));
  await page.reload({ waitUntil: "load", timeout });
  await settle(page);
  check("after Reject, nothing is asked of Google, on this page or the next", asked.length === 0 && !(await tagInPage(page)), asked.join(", "));
  await context.close();

  // 4: Accept
  ({ context, asked } = await fresh(browser));
  page = await open(context, address, timeout);
  await page.waitForSelector(`${banner} button[data-choice="accepted"]`, { timeout });
  await settle(page);
  check("still nothing is asked of Google until Accept is pressed", asked.length === 0, asked.join(", "));
  await page.click(`${banner} button[data-choice="accepted"]`);
  await page.waitForFunction(() => window.__wtsStandInTag === true, null, { timeout }).catch(() => {});
  const tag = asked.filter((u) => u.startsWith("https://www.googletagmanager.com/gtag/js?id="));
  check("Accept loads the Google tag", tag.length === 1, `asked of Google: ${asked.join(", ") || "nothing"}`);
  check("Accept stores the choice", /^accepted \d{4}-\d{2}-\d{2}$/.test((await stored(page)).local[KEY] || ""), (await stored(page)).local[KEY]);
  const set = await cookieNames(context);
  check("the tag's cookie is set after Accept (the stand-in's _gcl_au)", set.includes("_gcl_au"), set.join(", ") || "no cookies");

  // 5: withdrawing
  const opener = page.locator("[data-wts-measure-open]").first();
  const hasOpener = (await opener.count()) > 0;
  check("every page has “Measurement choices”", hasOpener, "no element with data-wts-measure-open");
  if (hasOpener) {
    await opener.click();
    await page.waitForSelector(`${banner} button[data-choice="rejected"]`, { timeout });
    asked.length = 0;
    await Promise.all([
      page.waitForEvent("load", { timeout }).catch(() => {}),
      page.click(`${banner} button[data-choice="rejected"]`),
    ]);
    await settle(page);
    const left = (await cookieNames(context)).filter((n) => n.startsWith("_gcl_"));
    check("withdrawing deletes the _gcl_ cookies", left.length === 0, left.join(", "));
    check("withdrawing stores the new choice", /^rejected /.test((await stored(page)).local[KEY] || ""), (await stored(page)).local[KEY]);
    check("after withdrawing, the page asks Google for nothing", asked.length === 0 && !(await tagInPage(page)), asked.join(", "));
  }
  await context.close();
  return results;
}

export function report(results, address) {
  const lines = results.map((r) => `${r.ok ? "ok  " : "FAIL"} ${r.name}${r.note ? `: ${r.note}` : ""}`);
  const failed = results.filter((r) => !r.ok).length;
  lines.push(failed ? `${failed} of ${results.length} checks failed at ${address}` : `All ${results.length} checks passed at ${address}`);
  return { text: lines.join("\n"), failed };
}

async function main() {
  const args = process.argv.slice(2);
  const at = args.indexOf("--timeout");
  const timeout = at === -1 ? 15_000 : Number(args.splice(at, 2)[1]);
  const address = args[0];
  if (!address || args.includes("--help")) {
    console.log("usage: node measure-check.mjs <address of a page on a site with measurement on> [--timeout 15000]");
    process.exit(address ? 0 : 2);
  }
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch();
  try {
    const { text, failed } = report(await checkMeasurement(browser, address, { timeout }), address);
    console.log(text);
    process.exitCode = failed ? 1 : 0;
  } finally {
    await browser.close();
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] || "").href) await main();
