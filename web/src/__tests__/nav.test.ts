import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { HEADER_LINKS, MENUS, NAV } from "../nav";

/** The links inside a partial's (or one of the kit's files') <nav> element. */
const links = (file: string) => {
  const html = readFileSync(resolve(__dirname, "../..", file.includes("/") ? file : `partials/${file}`), "utf8");
  const nav = html.slice(html.indexOf("<nav"), html.indexOf("</nav>"));
  return [...nav.matchAll(/<a href="([^"]+)">([^<]+)<\/a>/g)].map((m) => ({ href: m[1], label: m[2] }));
};

describe("site navigation", () => {
  it("the static pages' header matches the home page's, with Ask first", () => {
    expect(links("header.html")).toEqual(HEADER_LINKS);
    expect(NAV.map((l) => l.label)).toEqual(["Ask", "This week"]);
    expect(NAV[0]).toEqual({ href: "/", label: "Ask" });
  });

  it("the menu is Ask, This week and three drop-downs: People, Parliaments, Explore (decisions 52 and 56)", () => {
    const html = readFileSync(resolve(__dirname, "../../partials/header.html"), "utf8");
    expect(MENUS.map((m) => m.label)).toEqual(["People", "Parliaments", "Explore"]);
    expect([...html.matchAll(/<summary>([^<]+)<\/summary>/g)].map((m) => m[1])).toEqual(MENUS.map((m) => m.label));
    // the drop-downs hold what they held under their longer names
    expect(MENUS.map((m) => m.items.map((l) => l.href))).toEqual([
      ["/people", "/donations", "/directorships", "/groups"],
      ["/bills", "/committees", "/witnesses", "/edms", "/devolved#h-scottish-parliament", "/devolved#h-senedd", "/devolved#h-ni-assembly"],
      ["/topics", "/compare", "/timeline", "/charts", "/lighter-side"],
    ]);
    // nothing about the site itself is in the header: those pages are in the footer or on the About page
    const header = new Set(HEADER_LINKS.map((l) => l.href));
    for (const href of ["/about", "/methodology", "/glossary", "/corrections"]) expect(header.has(href), href).toBe(false);
  });

  it("the header is the family's: the kit's band, brand, phase tag and menu, in the static pages and the app", () => {
    const html = readFileSync(resolve(__dirname, "../../partials/header.html"), "utf8");
    const app = readFileSync(resolve(__dirname, "../App.tsx"), "utf8");
    const kit = readFileSync(resolve(__dirname, "../../public/family/family.css"), "utf8");
    for (const rule of [".wts-masthead {", ".wts-masthead__inner {", ".wts-masthead__brand {", ".wts-nav {", ".wts-phase-tag {"])
      expect(kit, rule).toContain(rule);
    for (const classes of [
      "masthead-band wts-masthead",
      "masthead-row wts-wrap wts-masthead__inner",
      "title-block wts-masthead__brand",
      "home-link wts-masthead__mark",
      "wordmark wts-masthead__name",
      "masthead-actions page-nav wts-nav",
    ]) {
      expect(html, classes).toContain(`class="${classes}"`);
      expect(app, classes).toContain(`className="${classes}"`);
    }
    // the phase tag beside the name is the kit's phase.html (kit 2.8.0), and the strip under the band is gone
    expect(html).toContain('<a href="/" class="wordmark wts-masthead__name">Where MPs Stand</a>\n        <!--#include family/phase-->');
    expect(app).toContain("<FamilyPhase />");
    for (const text of [html, app]) expect(text).not.toMatch(/phase-banner|wts-phase"|wts-phase__tag/);
    // the kit decides the menu's size, gaps, current-page mark and phone layout: the site's stylesheet sets none
    const css = readFileSync(resolve(__dirname, "../styles.css"), "utf8");
    // its band, link colour and focus ring come from the cloth class on every page (kit 2.5.0)
    expect(css).not.toContain("--wts-band:");
    expect(html).toContain('<a class="wts-skip" href="#main">Skip to main content</a>');
    expect(css).not.toMatch(/\.(masthead-row|title-block|page-nav|phase-tag)\b[^{]*\{/);
  });

  it("the header's name and home link come before its menu, so Tab reaches them first", () => {
    const html = readFileSync(resolve(__dirname, "../../partials/header.html"), "utf8");
    const app = readFileSync(resolve(__dirname, "../App.tsx"), "utf8");
    expect(html.indexOf('class="title-block ')).toBeGreaterThan(-1);
    expect(html.indexOf('class="title-block ')).toBeLessThan(html.indexOf('class="masthead-actions'));
    expect(app.indexOf('className="title-block ')).toBeGreaterThan(-1);
    expect(app.indexOf('className="title-block ')).toBeLessThan(app.indexOf('className="masthead-actions'));
  });

  it("the footer is the kit's everywhere and holds the family's pages about the site, none of them in the header", () => {
    const footer = links("public/family/footer.html");
    expect(footer.map((l) => l.label)).toEqual(["About", "Methodology", "Use it", "Corrections", "Privacy", "The small print", "Status", "Source code"]);
    expect(footer.find((l) => l.label === "Source code")?.href).toBe("https://github.com/rj-mitchell/wherempsstand");
    const header = new Set(HEADER_LINKS.map((l) => l.href));
    expect(footer.filter((l) => header.has(l.href))).toEqual([]);
  });
});

describe("the report form's trap for spam", () => {
  it("is in the form but never drawn, so its words are not in the page's text", () => {
    const css = readFileSync(resolve(__dirname, "../styles.css"), "utf8");
    expect(css).toMatch(/\.report-form \.trap \{\s*display: none;\s*\}/);
    for (const page of ["../../corrections.html", "../../named.html"]) {
      const html = readFileSync(resolve(__dirname, page), "utf8");
      expect(html).toMatch(/<label class="trap" aria-hidden="true">\s*Leave this empty\s*<input name="website" tabindex="-1"/);
    }
  });
});
