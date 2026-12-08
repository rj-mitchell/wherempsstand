import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { divisionPath } from "../components/Sources";
import { TellersNote, WHIPS_NOT_RECORDED } from "../components/VoteKind";
import { span } from "../components/Donations";
import type { SourceCard } from "../types";

// the research plan of 8 December 2026, M1 and M4a (docs/DECISIONS.md, 88)
describe("divisions", () => {
  it("links a division's source card to its own page", () => {
    const card = { chamber: "House of Commons", date: "2021-10-20", number: 91 } as SourceCard;
    expect(divisionPath(card)).toBe("/divisions/commons/2021-10-20/91");
    expect(divisionPath({ ...card, chamber: "House of Lords" })).toBe("/divisions/lords/2021-10-20/91");
    expect(divisionPath({ ...card, chamber: "Westminster Hall" })).toBeNull();
    expect(divisionPath({ ...card, number: undefined })).toBeNull();
  });

  it("says what the totals are, links to votes.parliament.uk and says when no whipping is recorded", () => {
    const { container } = render(<TellersNote path="/divisions/commons/2021-10-20/91" />);
    expect(container.textContent).toContain("Totals are the tellers’ count; the names recorded can differ slightly.");
    expect(container.querySelector("a")?.getAttribute("href")).toBe("/divisions/commons/2021-10-20/91/parliament");
    expect(container.textContent).toContain(WHIPS_NOT_RECORDED);
    const whipped = render(<TellersNote vt={{ kind: "other", label: "", note: "", question: "", outcome: "", whip_text: "Labour: aye" }} />);
    expect(whipped.container.textContent).not.toContain(WHIPS_NOT_RECORDED);
    expect(whipped.container.querySelector("a")).toBeNull();
  });

  it("gives the dates a donations total covers", () => {
    expect(span("2021-03-03", "2025-05-04")).toBe(", from 3 March 2021 to 4 May 2025");
    expect(span("2021-03-03", "2021-03-03")).toBe(", on 3 March 2021");
    expect(span(null, null)).toBe("");
  });
});
