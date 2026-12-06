import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Proof } from "../components/WhyChatbot";

// The family's wording (family/GLOSSARY.md in the charity's repository, "AI briefings").
const LINE = "Briefings are written by AI from the official record only, and every citation is checked.";
const SUMMARY = "How the briefings are checked";
const POINTS = [
  "The AI is given only the Hansard and other parliamentary records found for your question",
  "Each point links to its source.",
  "Hansard is read in twice a day.",
  "If the record holds nothing relevant, the site says “No records found”.",
  "Evidence is drawn from across ministers, the opposition and backbenchers.",
];

const page = (name: string) => readFileSync(resolve(__dirname, "../..", name), "utf8").replace(/\s+/g, " ");

describe("How the briefings are checked", () => {
  it("is one line and a plain fold-out in the proof under the question box, with the first five points and no bold lead-ins", () => {
    const { container } = render(<Proof />);
    expect(container.querySelector(".wts-proof .proof__line")?.textContent?.replace(/\s+/g, " ").startsWith(LINE)).toBe(true);
    const details = container.querySelector("details");
    expect(details?.open).toBe(false); // closed until the reader opens it, so it takes two lines of the page
    expect(details?.querySelector("summary")?.textContent).toBe(SUMMARY);
    const items = [...(details?.querySelectorAll("li") ?? [])].map((li) => li.textContent?.replace(/\s+/g, " ") ?? "");
    expect(items).toHaveLength(5);
    POINTS.forEach((p, i) => expect(items[i].startsWith(p), p).toBe(true));
    expect(container.querySelector("li strong")).toBeNull();
    // the kit's line under the pair, and "How it's checked" (family/GLOSSARY.md, "The proof on a home page"); no
    // numbered steps since kit 2.8.0
    expect(container.querySelector(".wts-proof__line")?.textContent?.replace(/\s+/g, " ")).toBe(
      "Every quotation is checked word for word against the record before you see it. How it’s checked",
    );
    expect(screen.getByRole("link", { name: "How it’s checked" }).getAttribute("href")).toBe("/methodology#ai-briefings");
    expect(container.querySelector(".wts-proof__steps")).toBeNull();
    // said once: the line is the proof's own, not a line straight above a block that says the same
    expect(page("index.html").split(LINE).length).toBe(1);
  });

  it("is said at more length on the About and methodology pages, under the heading AI briefings", () => {
    for (const name of ["about.html", "methodology.html"]) {
      const html = page(name);
      const start = html.indexOf('<h2 id="ai-briefings">');
      expect(start, name).toBeGreaterThan(0);
      const section = html.slice(start, html.indexOf("<h2 ", start + 10));
      expect(section).toContain('<h2 id="ai-briefings">AI briefings</h2>');
      // the methodology's section is long enough for short sections of its own; About says it in three paragraphs
      if (name === "methodology.html") {
        expect(section).toContain("<h3>What the model is given</h3>");
        expect(section).toContain("<h3>How it is checked</h3>");
      }
      expect(section).toContain("Briefings are written by AI from the official record only, and every citation is checked.");
      expect(section).not.toMatch(/chatbot/i); // no comparison with other AI services (family/GLOSSARY.md)
      expect(section).toContain("sentences that no source supports are flagged");
      expect(section).toContain("“No records found”");
      expect(section).not.toContain("<strong>");
      if (name === "methodology.html") expect(html).toContain('<li><a href="#ai-briefings">AI briefings</a></li>');
    }
  });
});
