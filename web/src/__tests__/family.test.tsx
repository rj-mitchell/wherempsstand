import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SiteFooter } from "../components/SiteFooter";
import { FAMILY, PROJECTS, sister } from "../family";

const web = resolve(__dirname, "../..");
const read = (path: string) => readFileSync(join(web, path), "utf8");
const pages = readdirSync(web).filter((f) => f.endsWith(".html"));

/** Every file under a folder, as paths relative to it. */
const walk = (dir: string, prefix = ""): string[] =>
  readdirSync(dir).flatMap((f) =>
    statSync(join(dir, f)).isDirectory() ? walk(join(dir, f), `${prefix}${f}/`) : [`${prefix}${f}`],
  );

describe("the Where They Stand family binding", () => {
  it("is the kit's copy, unedited", () => {
    // sync.mjs writes a hash of every file it copies into VERSION; editing a copy here breaks the match. To change
    // anything in public/family/, change the kit and sync again (docs/DESIGN.md, "The family kit").
    const dir = join(web, "public/family");
    const version = read("public/family/VERSION");
    const hash = createHash("sha256");
    for (const path of walk(dir).filter((p) => p !== "VERSION").sort()) {
      hash.update(path).update("\0").update(readFileSync(join(dir, path))).update("\0");
    }
    expect(version).toContain("site mps");
    expect(version).toContain(`sha256 ${hash.digest("hex")}`);
  });

  it("is on every page: the head, the endorsement, the footer shelf and the family's headings", () => {
    expect(read("partials/head.html")).toContain("<!--#include family/head-->\n<!--#include family/publisher-->");
    // the link-preview tags every page shares, the manifest and the font preloads are the kit's (kit 2.5.0)
    expect(read("partials/head.html")).not.toMatch(/og:site_name|og:locale|twitter:card|rel="manifest"|rel="preload"/);
    expect(read("partials/header.html")).toContain('<div class="family-endorse"><!--#include family/endorsement--></div>');
    expect(read("partials/footer.html")).toContain('<div class="family-shelf"><!--#include family/shelf--></div>');
    expect(read("partials/footer.html")).toContain('<div class="family-foot"><!--#include family/footer--></div>');
    expect(pages.length).toBeGreaterThan(30);
    for (const page of pages) {
      const html = read(page);
      expect(html, page).toContain("<!--#include head-->");
      // the kit's page, type, links and focus ring, its headings and Commons green (kit 2.5.0)
      expect(html, page).toContain('<body class="wts-base wts-headings wts-cloth--mps">');
      expect(html, page).toMatch(/<main id="main" tabindex="-1" class="wts-wrap /);
      // one set of icons and one theme colour: the kit's
      expect(html, page).not.toMatch(/rel="(icon|apple-touch-icon)"|name="theme-color"/);
    }
    expect(read("partials/head.html")).not.toMatch(/rel="(icon|apple-touch-icon)"|name="theme-color"|og:image/);
  });

  it("every page's footer reaches the same pages, in the family's order, and If you're named is a step away", () => {
    for (const page of pages) expect(read(page), page).toContain("<!--#include footer-->");
    const partial = document.createElement("div");
    partial.innerHTML = FAMILY.footer;
    expect(partial.querySelector("nav")?.getAttribute("aria-label")).toBe("About this site");
    const links = [...partial.querySelectorAll(".wts-foot__links a")].map((a) => [a.textContent, a.getAttribute("href")]);
    // at most six, in this order (family/GLOSSARY.md, "Footer links"); "If you're named" is not one of them
    expect(links.map(([label]) => label)).toEqual(["About", "Methodology", "Corrections", "Accessibility", "Privacy", "Source code"]);
    for (const page of ["corrections.html", "about.html"]) {
      expect(read(page), page).toContain('<a href="/named">If you’re named on this site</a>');
    }
  });

  it("the home page's footer is the static pages' footer: the kit's, with the site's licence sentence", () => {
    const { container } = render(<SiteFooter />);
    const kit = document.createElement("div");
    kit.innerHTML = FAMILY.shelf;
    expect(container.querySelector(".family-shelf")?.innerHTML).toBe(kit.innerHTML);
    expect(container.querySelectorAll(".family-shelf .wts-book")).toHaveLength(6);  // five sites and Understudy: Lumaya
    // the kit's footer.html, with the licence sentence (partials/notices.html) where the kit leaves room for it
    const foot = read("public/family/footer.html");
    expect(foot).toContain("<!-- wts:notices -->");
    expect(FAMILY.footer).toBe(foot.replace("<!-- wts:notices -->", read("partials/notices.html").trim()));
    expect(container.querySelector(".family-foot")?.innerHTML).toBe(FAMILY.footer);
    const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, " ").trim();
    const notices = container.querySelectorAll(".wts-foot__notices");
    expect(notices).toHaveLength(1);
    // the independence line's short form (family/GLOSSARY.md), then the licence paragraph, in one paragraph, led by
    // the permission ("Use and quote", the owner, 5 December 2026)
    expect(text(notices[0])).toMatch(/^Independent\. Not affiliated with the UK Parliament\. Quote it, share it, use it: just say where it came from\. The code is under AGPL-3\.0 and the briefings under CC BY 4\.0\. Contains Parliamentary information/);
    // the static pages build the same: partials/footer.html includes the kit's footer, filled in by vite.config.ts
    expect(read("vite.config.ts")).toContain('readFileSync(here("./partials/notices.html"), "utf8").trim()');
  });

  it("says the family's words where the glossary fixes them, in the static pages and in the app", () => {
    // family/GLOSSARY.md (1 December 2026): the phase banner, the skip link, the menu's label, the 404 page, the
    // footer pages' names, and no donations policy
    const banner =
      'This site is still being improved. <a href="/corrections#report">Report a problem</a>';
    const header = read("partials/header.html");
    const app = read("src/App.tsx");
    expect(header).toContain(`<strong class="wts-phase__tag">Beta</strong> <span>${banner}</span>`);
    expect(app).toContain(banner);
    expect(header).toContain('<a class="wts-skip" href="#main">Skip to main content</a>');
    expect(app).toContain("Skip to main content");
    for (const text of [header, app]) expect(text).toContain('aria-label="Main"');
    const missing = read("404.html");
    expect(missing).toContain("There is no page at this address. It may have been mistyped, or the page may have moved.");
    expect(missing).toContain('If a link on this site brought you here, please <a href="/corrections#report">tell us</a>.');
    for (const [page, name] of [["about", "About"], ["methodology", "Methodology"], ["corrections", "Corrections"], ["accessibility", "Accessibility"], ["privacy", "Privacy"]]) {
      expect(read(`${page}.html`), page).toContain(`<title>${name} | Where MPs Stand</title>`);
      expect(read(`${page}.html`), page).toContain(`<h1>${name}</h1>`);
    }
    const about = read("about.html");
    expect(about).toContain("are paid for by the founder and by donations.");
    expect(about).toContain("Where MPs Stand is independent. It is not affiliated with or endorsed by the UK Parliament.\n");
    expect(about).toContain('<h2 id="who">Running the site</h2>');
    expect(about).not.toMatch(/Donations policy|donations from readers|£500/);
  });

  it("follows the owner's decisions of 2 December 2026 in the glossary (decision 56)", () => {
    // the home page's title: the name, a colon and what the site does
    expect(read("index.html")).toContain("<title>Where MPs Stand: what MPs and peers have said and done in Parliament</title>");
    // the Terms' liability sentence, the same on every site
    expect(read("terms.html").replace(/\s+/g, " ")).toContain(
      "To the extent the law allows, Where They Stand is not liable for any loss arising from use of, or reliance on, the site or its briefings.",
    );
    // Methodology's section on staying fair to every party is "Impartiality", and its old address still lands there
    const method = read("methodology.html");
    expect(method).toContain('<span id="neutrality"></span>\n        <h2 id="impartiality">Impartiality</h2>');
    expect(method).not.toMatch(/Neutrality|href="#neutrality"/);
    // the press page is "Press", as its link, title and heading
    expect(read("press.html")).toContain("<title>Press | Where MPs Stand</title>");
    expect(read("press.html")).toContain("<h1>Press</h1>");
    expect(read("about.html")).toContain('<a href="/press">Press</a>');
    // and it opens, straight after its heading, with the family's permission to use it ("Use and quote", the owner,
    // 5 December 2026)
    expect(read("press.html").replace(/\s+/g, " ")).toContain(
      "<h1>Press</h1> <p class=\"intro-text wts-lede\"> Use it. Quote it, cite it, screenshot it and share it, in print, " +
        "on air or online, commercial or not. That’s what it’s for. Just say where it came from: credit Where MPs " +
        "Stand and link to the page. </p>",
    );
    // the kinds of briefing beside the question box
    const app = read("src/App.tsx");
    expect(app).toContain("Detailed briefing <span");
    expect(app).not.toContain("Chronological");
    // the mark links home as the name does; only the name is met by Tab and screen readers
    const header = read("partials/header.html");
    expect(header).toContain('<a href="/" class="home-link wts-masthead__mark" tabindex="-1" aria-hidden="true">');
    expect(header).toContain('<a href="/" class="wordmark wts-masthead__name">Where MPs Stand</a>');
    expect(app).toContain('<a href="/" className="home-link wts-masthead__mark" tabIndex={-1} aria-hidden="true">');
    // About opens with one paragraph saying what the site is, before its first heading after the title
    expect(read("about.html")).toMatch(/<h1>About<\/h1>\s*<p class="intro-text wts-lede">/);
  });

  it("browsers that ask for the icons at the root get the kit's", () => {
    for (const f of ["favicon.ico", "apple-touch-icon.png"]) {
      expect(readFileSync(join(web, "public", f)).equals(readFileSync(join(web, "public/family", f))), f).toBe(true);
    }
    // the web manifest is the kit's (head.html links /family/site.webmanifest): white, in Commons green, no copy here
    expect(existsSync(join(web, "public", "manifest.webmanifest"))).toBe(false);
    const manifest = JSON.parse(read("public/family/site.webmanifest")) as { theme_color: string; background_color: string };
    expect(manifest.theme_color.toLowerCase()).toBe("#1d4535");
    expect(manifest.background_color.toLowerCase()).toBe("#ffffff");
  });

  it("knows each sister site by its name, address and spine", () => {
    expect(PROJECTS.map((p) => p.id)).toEqual(["mps", "councils", "landlords", "countries", "lives"]);
    expect(sister("councils")).toMatchObject({ name: "Where Councils Stand", url: "https://wherecouncilsstand.com/" });
    expect(sister("countries")?.spine).toMatch(/^<svg class="wts-spine wts-cloth--countries"[\s\S]*<\/svg>$/);
  });
});
