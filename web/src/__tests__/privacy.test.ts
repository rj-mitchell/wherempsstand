import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { describe, expect, it } from "vitest";
import config, { withoutNotes, withPartials } from "../../vite.config";

// The blocks every Where They Stand site's privacy notice shares ("Data controller", the paragraph about Cloudflare,
// "Outside the UK", "Your rights", "Complaints" and, while measurement is on, "Measuring visits for Google's
// advertising grant") are worded once, in the family kit, and written into partials/privacy/ by its sync.mjs
// --privacy (kit 2.9.0; docs/DECISIONS.md, 73). The build puts them into the two notices (vite.config.ts,
// withPartials). These tests hold the folder to the kit's copy, the notices as built to the kit's words, once each,
// and the folder to no address on the site.

const web = resolve(__dirname, "../..");
const read = (path: string) => readFileSync(join(web, path), "utf8");
const FOLDER = "partials/privacy";

/** Every file under a folder, as paths relative to it, with "/". */
const walk = (dir: string, prefix = ""): string[] =>
  readdirSync(dir).flatMap((f) =>
    statSync(join(dir, f)).isDirectory() ? walk(join(dir, f), `${prefix}${f}/`) : [`${prefix}${f}`],
  );

type Block = { heading?: string; id?: string; paragraphs: string[] };
const kit = JSON.parse(read(`${FOLDER}/privacy.json`)) as Record<"plain" | "measurement", Record<string, Block>>;

const LINK = /\[([^\]]+)\]\(([^)\s]+)\)/g;
/** A paragraph of privacy.json as the reader sees it: a link written [words](address) is its words. */
const plain = (paragraph: string) => paragraph.replace(LINK, "$1");
const words = (el: Element) => (el.textContent ?? "").replace(/\s+/g, " ").trim();

/** A notice as the build makes it: its partials put in and the maintainers' notes left out. */
function built(page: string): Element {
  const html = withoutNotes(withPartials(read(page)));
  expect(html).not.toContain("<!--#include");
  const main = new DOMParser().parseFromString(html, "text/html").querySelector("main");
  if (!main) throw new Error(`${page} has no <main>`);
  return main;
}

describe("the privacy notices' shared blocks", () => {
  it("are the kit's copy, unedited, of the kit version the family folder has", () => {
    // sync.mjs --privacy writes into VERSION a hash of every other file in the folder, in the order of their paths:
    // for each, the path, a zero byte, the file's bytes and a zero byte. Editing a block here breaks the match. To
    // change the wording, change the kit (family/kit/privacy.mjs) and sync again.
    const dir = join(web, FOLDER);
    const files = walk(dir).filter((p) => p !== "VERSION").sort();
    expect(files).toEqual([
      "cloudflare.html", "complaints.html", "controller.html",
      "measurement/cloudflare.html", "measurement/complaints.html", "measurement/controller.html",
      "measurement/measurement.html", "measurement/outside-uk.html", "measurement/rights.html",
      "outside-uk.html", "privacy.json", "rights.html",
    ]);
    const hash = createHash("sha256");
    for (const path of files) {
      hash.update(Buffer.from(path, "utf8")).update("\0").update(readFileSync(join(dir, path))).update("\0");
    }
    const version = read(`${FOLDER}/VERSION`).split("\n");
    const family = read("public/family/VERSION").split("\n");
    const kitLine = family.find((line) => /^kit \d+\.\d+\.\d+$/.test(line));
    expect(kitLine).toBeDefined();
    expect(version).toContain(kitLine);
    expect(version).toContain("site mps");
    expect(family).toContain("site mps");
    expect(version).toContain(`sha256 ${hash.digest("hex")}`);
  });

  it("are in a folder the build reads and never copies, so nothing in it has an address", () => {
    // The measurement version says "charity number NNNNNNN" until the charity is registered. Vite copies public/ to
    // the site as it is and writes a page for each of the build's inputs, and nothing else; the server answers
    // from that build alone (tests/test_measure.py asks it for these files).
    expect(read(`${FOLDER}/measurement/controller.html`)).toContain("charity number NNNNNNN");
    expect(FOLDER.split("/")).not.toContain("public");
    expect(config.publicDir ?? "public").toBe("public");
    for (const copied of ["privacy", "partials", "family/privacy", "measurement"]) {
      expect(existsSync(join(web, "public", copied)), copied).toBe(false);
    }
    const inputs = Object.values((config.build?.rolldownOptions?.input ?? {}) as Record<string, string>);
    expect(inputs.length).toBeGreaterThan(30);
    for (const input of inputs) {
      expect(relative(web, input).split(sep), input).toHaveLength(1); // every page built is a file of web/ itself
    }
    // nothing copied as it is holds the draft's placeholder
    for (const path of walk(join(web, "public"))) {
      if (/\.(html|json|txt|xml|js|css|webmanifest)$/.test(path)) expect(read(`public/${path}`), path).not.toContain("NNNNNNN");
    }
  });

  for (const [page, version, sub] of [
    ["privacy.html", "plain", ""],
    ["privacy-measurement.html", "measurement", "measurement/"],
  ] as const) {
    it(`${page} holds each of the kit's blocks, in the kit's words, once`, () => {
      const main = built(page);
      const blocks = kit[version];
      expect(Object.keys(blocks)).toEqual([
        "controller", "cloudflare", "outsideUk", "rights", "complaints", ...(sub ? ["measurement"] : []),
      ]);
      const headings = [...main.querySelectorAll("h2")];
      const text = words(main);
      // every paragraph, list item and definition that holds its words itself (a list item around a paragraph does not)
      const passages = [...main.querySelectorAll("p, li, dd")].filter((el) => !el.querySelector(":scope > p"));
      for (const [name, block] of Object.entries(blocks)) {
        let at: Element | null = null;
        if (block.heading) {
          const found = headings.filter((h) => words(h) === block.heading);
          expect(found, `${name}: one heading "${block.heading}"`).toHaveLength(1);
          expect(found[0].id, name).toBe(block.id ?? "");
          at = found[0];
        }
        expect(block.paragraphs.length, name).toBeGreaterThan(0);
        for (const paragraph of block.paragraphs) {
          const said = passages.filter((p) => words(p) === plain(paragraph));
          expect(said, `${name}: ${plain(paragraph).slice(0, 60)}`).toHaveLength(1);
          expect(text.split(plain(paragraph)), name).toHaveLength(2);
          expect(said[0].tagName, name).toBe("P");
          // under its heading, in the kit's order
          if (at) expect(said[0].previousElementSibling, name).toBe(at);
          if (block.heading) at = said[0];
          // no second, older copy: nothing else opens with the paragraph's opening words
          const opening = plain(paragraph).split(" ").slice(0, 5).join(" ");
          expect(passages.filter((p) => words(p).startsWith(opening)), `${name}: "${opening}"`).toHaveLength(1);
          // and its links go where the kit says
          for (const [, label, address] of paragraph.matchAll(LINK)) {
            const links = [...said[0].querySelectorAll("a")].filter((a) => words(a) === label);
            expect(links.map((a) => a.getAttribute("href")), `${name}: ${label}`).toContain(address);
          }
        }
      }
      // the notice's own source holds none of the kit's headings: each comes from the line that includes its block
      const source = read(page);
      for (const block of Object.values(blocks)) {
        if (block.heading) expect(source, block.heading).not.toContain(`>${block.heading}</h2>`);
      }
      expect(source.match(/<!--#include privacy\/[\w/-]+-->/g)).toEqual(
        ["controller", ...(sub ? ["measurement"] : []), "cloudflare", "outside-uk", "rights", "complaints"].map(
          (name) => `<!--#include privacy/${sub}${name}-->`,
        ),
      );
    });
  }

  it("keep the notices' own sections between them, and one contact address", () => {
    for (const [page, measuring] of [["privacy.html", false], ["privacy-measurement.html", true]] as const) {
      const main = built(page);
      expect([...main.querySelectorAll("h2")].map(words), page).toEqual([
        "Data controller",
        "Information stored",
        ...(measuring ? ["Measuring visits for Google’s advertising grant"] : []),
        "Information about members of Parliament",
        "Where the information comes from",
        "Party groups and caucuses",
        "Other organisations involved",
        "Outside the UK",
        "Legal basis",
        "People named in public records",
        "Your rights",
        "Complaints",
      ]);
      // the paragraph about Cloudflare is still the second of the other organisations, after Anthropic
      const others = [...main.querySelectorAll("h2")].find((h) => words(h) === "Other organisations involved");
      const items = [...(others?.nextElementSibling?.children ?? [])];
      expect(words(items[0]), page).toMatch(/^Anthropic writes the briefings\./);
      expect(words(items[1]), page).toBe(plain(kit.plain.cloudflare.paragraphs[0]));
      // "Legal basis" is the site's own section, and keeps the id other paragraphs link to
      expect(main.querySelector("h2#legal-basis")?.textContent, page).toBe("Legal basis");
      expect(main.querySelector('a[href="#legal-basis"]'), page).not.toBeNull();
      // one address for the site (the owner, 6 December 2026): the charity's own is no longer given beside it
      expect(words(main).split("Contact: "), page).toHaveLength(2);
      expect(words(main), page).toContain("Contact: admin@wherempsstand.com.");
      expect(main.innerHTML, page).not.toContain("admin@wheretheystand.uk");
    }
    // only the measurement notice is a draft, and only it has the section the footer's "Measurement choices" opens
    expect(built("privacy.html").querySelector("#measurement")).toBeNull();
    expect(built("privacy-measurement.html").querySelector("h2#measurement")).not.toBeNull();
    expect(words(built("privacy.html"))).not.toContain("NNNNNNN");
    expect(words(built("privacy.html"))).toContain("Last updated 6 December 2026.");
    expect(words(built("privacy-measurement.html"))).toContain(
      "Last updated 6 December 2026 (draft, for when measurement is turned on).",
    );
  });
});
