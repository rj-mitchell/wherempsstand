import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { homePage, withPartials } from "../../vite.config";

// The home page arrives with a drawing of the app's home page in its root (web/index.html, <template
// id="home-static">; vite.config.ts, homePage), which the app replaces when it starts. These tests keep the drawing
// the same as what the app draws, so nothing moves or changes when the app takes over.

const web = (p: string) => readFileSync(join(resolve(__dirname, "../.."), p), "utf8");

/** web/index.html with its partials in, by the build's own html-partials step */
const built = (): string => withPartials(web("index.html"));

/** an element's shape: its tag, classes and text, and the same for its children, comments left out */
function shape(el: Element): string {
  const own = `${el.tagName.toLowerCase()}${el.className ? "." + String(el.className).trim().split(/\s+/).sort().join(".") : ""}`;
  const kids = [...el.childNodes]
    .map((n) =>
      n.nodeType === Node.ELEMENT_NODE ? shape(n as Element) : n.nodeType === Node.TEXT_NODE ? (n.textContent ?? "").replace(/\s+/g, " ").trim() : "",
    )
    .filter(Boolean);
  return kids.length ? `${own}(${kids.join(" ")})` : own;
}

describe("the home page before its scripts", () => {
  it("puts the drawing in home.html's root and leaves it out of index.html", () => {
    const { home, index } = homePage(built());
    expect(index).not.toContain("<template");
    expect(index).not.toContain('class="app home-static"');
    expect(index).toContain('<div id="root"></div>');
    expect(home).toContain('<div id="root"><div class="app home-static">');
    expect(home).not.toContain("<template");
    // the site's name is a link and the page's headline its one h1, as the app draws them (docs/DECISIONS.md, 76)
    expect(home).toContain('<a href="/" class="wordmark wts-masthead__name">Where MPs Stand</a>');
    expect(home).not.toContain('<h1 class="wordmark');
    expect(home.match(/<h1\b/g)).toHaveLength(2); // the drawing's, and the fallback's for readers with scripts off
    expect(home).toContain('<h1 class="wts-display">Ask about the record of Parliament</h1>');
    expect(home).toContain('<a href="/" aria-current="page">Ask</a>');
    // readers with scripts off see the fallback, not the drawing
    expect(home).toContain('<noscript class="home-fallback">');
    // by the style sheet, not a <style> in the page, which the security policy no longer allows (decision 78)
    expect(home).not.toContain("<style");
    expect(readFileSync(join(resolve(__dirname, ".."), "styles.css"), "utf8")).toMatch(
      /@media \(scripting: none\) \{\s*#root > \.home-static \{\s*display: none;/,
    );
  });

  it("draws the home page as the app does", async () => {
    window.history.pushState(null, "", "/");
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response("{}", { status: 404 }));
    const drawn = new DOMParser().parseFromString(homePage(built()).home, "text/html").querySelector("#root")!;
    const { default: App } = await import("../App");
    const { container } = render(<App />);
    const app = container.querySelector(".app")!;

    // the page's opening: the section up to and including the proof, which is what fits on the first screen
    const opening = (root: ParentNode) => {
      const section = root.querySelector("main#main > section.empty")!;
      const kids = [...section.children];
      return kids.slice(0, kids.findIndex((k) => k.classList.contains("proof-holder")) + 1).map(shape);
    };
    expect(opening(drawn)).toEqual(opening(app));
    expect(opening(app)).toHaveLength(4);

    // the header: the same name, phase tag and menu (the app adds signing in once it knows who is reading)
    const header = (root: ParentNode) => shape(root.querySelector("header.masthead .wts-masthead__brand a.wts-masthead__name")!);
    expect(header(drawn)).toEqual(header(app));
    // the page's one h1 is its headline, in the drawing and in the app
    for (const root of [drawn, app]) {
      expect([...root.querySelectorAll("h1")].map((h) => h.textContent)).toEqual(["Ask about the record of Parliament"]);
    }
    const menu = (root: ParentNode) => [...root.querySelectorAll("header.masthead nav.wts-nav > a, header.masthead nav.wts-nav > details")].map(shape);
    expect(menu(drawn)).toEqual(menu(app));
    const phase = (root: ParentNode) => root.querySelector("header.masthead .wts-masthead__brand > a.wts-phase-tag")!.outerHTML;
    expect(phase(drawn)).toEqual(phase(app));
    expect(phase(app)).toContain("This site is still being improved. Report a problem");
    spy.mockRestore();
  });
});
