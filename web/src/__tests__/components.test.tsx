import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AnswerView } from "../components/AnswerView";
import { Controls, recencyLabel } from "../components/Controls";
import { chipsFor, PlanChips } from "../components/PlanChips";
import { SourceDrawer } from "../components/Sources";
import type { Answer, Meta, Plan, SourceCard, Turn } from "../types";

const plan: Plan = {
  question: "q",
  search_text: "agricultural planning",
  filters: {
    date_from: "2018-01-01",
    date_to: "2022-12-31",
    houses: ["commons"],
    regions: ["North East"],
    parties: [],
    person_ids: [],
    offices: ["gov"],
    record_types: [],
  },
  portfolios: ["environment"],
  wants_votes: true,
  speakers: [],
  unresolved_speakers: [],
  interpretation: "Northern MPs, 2018-2022",
  parser: "model",
};

describe("filter chips", () => {
  it("lists every applied filter", () => {
    const labels = chipsFor(plan, null).map((c) => c.label);
    expect(labels).toEqual([
      "From 1 January 2018",
      "To 31 December 2022",
      "House of Commons",
      "MPs in North East",
      "Government ministers",
      "Boost: environment",
    ]);
  });

  it("states the runner-up filter as the fact it is, and the grouping", () => {
    const labels = chipsFor(
      { ...plan, filters: { ...plan.filters, runner_up_parties: ["reform", "independent"] }, group_by: "runner_up" },
      null,
    ).map((c) => c.label);
    expect(labels).toContain("Seats where Reform UK (formerly the Brexit Party) came second (last election before they spoke)");
    expect(labels).toContain("Seats where an independent candidate came second (last election before they spoke)");
    expect(labels).toContain("Grouped by party that came second in their seat");
    expect(labels.join(" ")).not.toMatch(/threat|risk|target/i);
  });

  it("names party groups as membership on published evidence", () => {
    const meta = { parties: [], portfolios: {}, party_groups: [{ id: "mainstream", name: "Mainstream", named: "Mainstream", party: "Labour" }] } as unknown as Meta;
    const labels = chipsFor({ ...plan, filters: { ...plan.filters, groups: ["mainstream"] }, group_by: "group" }, meta).map((c) => c.label);
    expect(labels).toContain("Members of Mainstream (on published evidence)");
    expect(labels).toContain("Grouped by party group or caucus");
  });

  it("re-runs with a removed chip", () => {
    const onRerun = vi.fn();
    render(<PlanChips plan={plan} meta={null} onRerun={onRerun} busy={false} />);
    fireEvent.click(screen.getByLabelText("Remove MPs in North East"));
    fireEvent.click(screen.getByText("Re-run with these filters"));
    expect(onRerun.mock.calls[0][0].filters.regions).toEqual([]);
  });
});

describe("controls", () => {
  it("describes the recency slider in plain words", () => {
    expect(recencyLabel(0)).toMatch(/Off/);
    expect(recencyLabel(1)).toBe("Half-life 6 months");
    expect(recencyLabel(0.25)).toBe("Half-life 2.0 years");
    expect(recencyLabel(0.5)).toBe("Half-life 1.0 year");
    expect(recencyLabel(1, 2)).toBe("Half-life 2.0 years");
  });

  it("changes the role weighting", () => {
    const onChange = vi.fn();
    render(
      <Controls
        settings={{ mode: "summary", recency: 0.5, roleWeight: 1.5, scope: { written: true, pbc: true, votes: true } }}
        onChange={onChange}
      />,
    );
    fireEvent.change(screen.getByLabelText(/Role weighting/), { target: { value: "2" } });
    expect(onChange.mock.calls[0][0].roleWeight).toBe(2);
    fireEvent.click(screen.getByLabelText(/Written answers/));
    expect(onChange.mock.calls[1][0].scope.written).toBe(false);
  });
});

const answer: Answer = {
  segments: [
    { text: "The minister blamed inflation", sources: [1], cited: [{ source: 1, cited_text: "inflation in costs" }], status: "cited" },
  ],
  markdown: "",
  no_records: false,
  citations_total: 1,
  citations_invalid: 0,
  grounded_ratio: 1,
  unsupported_segments: 0,
};

const turnOf = (a: Answer, extra: Partial<Turn> = {}): Turn => ({
  id: "t1", question: "q", settings: {} as Turn["settings"], sources: [], streamText: "", answer: a, status: "done", ...extra,
});

describe("answer view", () => {
  it("opens a source's full details from its passage, with the quoted words", () => {
    const onCite = vi.fn();
    const quoted: Answer = {
      ...answer,
      segments: [{ text: 'The minister said "we face inflation in costs"', sources: [1], cited: [{ source: 1, cited_text: "x" }], status: "cited" }],
      quotes_total: 1,
      quotes_unverified: 0,
    };
    render(<AnswerView turn={turnOf(quoted, { sources: [source] })} onCite={onCite} />);
    fireEvent.click(screen.getByRole("button", { name: "Source 1 Hilary Benn, Commons, 7 March 2018" }));
    fireEvent.click(screen.getByRole("button", { name: "All the details of this source" }));
    expect(onCite).toHaveBeenCalledWith({ source: 1, quotes: ["we face inflation in costs"] });
    expect(screen.getByText(/Written by AI \(Claude\) from the cited Hansard records only/)).toBeInTheDocument();
  });

  it("says no records were found, with no AI label, when no briefing was written", () => {
    const none: Answer = {
      ...answer,
      segments: [{ text: "No records found. The archive contains no records matching this question and these filters.", sources: [], cited: [], status: "connective" }],
      markdown: "No records found.",
      no_records: true,
      citations_total: 0,
    };
    const { container } = render(<AnswerView turn={turnOf(none)} onCite={vi.fn()} />);
    expect(container.textContent).toBe(
      "No records found. The archive contains no records matching this question and these filters.",
    );
    expect(container.textContent).not.toMatch(/AI/);
  });

  it("asks whether the briefing was useful and sends the answer once", () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 200 }));
    render(<AnswerView turn={turnOf(answer, { briefingKey: "k1" })} onCite={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "No" }));
    expect(screen.getByText("Thank you for the feedback.")).toBeInTheDocument();
    expect(JSON.parse(spy.mock.calls[0][1]!.body as string)).toEqual({ question: "q", useful: false, briefing_key: "k1" });
    spy.mockRestore();
  });

  it("flags judgemental words in the briefing's own voice", () => {
    const flagged: Answer = {
      ...answer,
      segments: [{ ...answer.segments[0], text: "The minister admitted inflation", loaded: [{ start: 13, end: 21, word: "admitted" }] }],
      loaded_words: 1,
    };
    const { container } = render(<AnswerView turn={turnOf(flagged)} onCite={vi.fn()} />);
    expect(container.querySelector(".wts-loaded")?.textContent).toBe("admitted (flagged as a judgemental word)");
    expect(screen.getByText(/1 judgemental word in the briefing’s own voice/)).toBeInTheDocument();
  });
});

const source: SourceCard = {
  n: 1,
  kind: "record",
  title: "t",
  url: "https://hansard.parliament.uk/Commons/2018-03-07",
  date: "2018-03-07",
  chamber: "House of Commons",
  text: "We face inflation in costs.\n\nSecond paragraph.",
  twfy_url: "https://www.theyworkforyou.com/debates/?id=2018-03-07a.1.1",
  official_url: "https://hansard.parliament.uk/Commons/2018-03-07",
  url_kind: "sitting",
  colnum: "827",
  heading: "HS2",
  speaker: {
    person_id: "uk.org.publicwhip/person/10669",
    date: "2018-03-07",
    name: "Hilary Benn",
    house: "commons",
    constituency: "Leeds Central",
    region: "Yorkshire and The Humber",
    party: "Labour",
    offices: [{ kind: "chair", title: "Chair, Exiting the European Union Committee" }],
    other_names: [],
  },
};

describe("source drawer", () => {
  it("shows speaker, role on the date, column, links and highlighted verbatim text", () => {
    render(<SourceDrawer source={source} quotes={["inflation in costs"]} onClose={() => {}} />);
    expect(screen.getByText("Chair, Exiting the European Union Committee")).toBeInTheDocument();
    expect(screen.getByText("827")).toBeInTheDocument();
    expect(screen.getByText("Leeds Central (Yorkshire and The Humber)")).toBeInTheDocument();
    expect(screen.getByText("inflation in costs").tagName).toBe("MARK");
    expect(screen.getByRole("link", { name: "Hansard for 7 March 2018, col. 827" })).toHaveAttribute("href", source.official_url);
    expect(screen.getByRole("link", { name: /TheyWorkForYou/ })).toHaveAttribute("href", source.twfy_url);
    expect(screen.getByText(/Open Parliament Licence/)).toBeInTheDocument();
  });

  it("shows a written question's answer under it", () => {
    const q: SourceCard = {
      ...source,
      record_type: "question",
      text: "To ask the Chancellor what assessment he has made of capital allowances.",
      replies: [{ record_id: "x.r0", date: source.date, text: "Information on the costs is published by HMRC.", speaker_name_raw: "David Gauke" }],
    };
    render(<SourceDrawer source={q} quotes={[]} onClose={() => {}} />);
    expect(screen.getByText("Answer:")).toBeInTheDocument();
    expect(screen.getByText("Information on the costs is published by HMRC.")).toBeInTheDocument();
  });

  it("shows who came second in the seat at the time, by the party's name then", () => {
    const sp = {
      ...source.speaker!,
      date: "2021-03-01",
      majority_then: { majority: 3571, pct: 10.1, band: "middle", election: "2019 general election", date: "2019-12-12" },
      runner_up: "reform",
      runner_up_then: { party: "The Brexit Party", party_id: "reform", votes: 11233, majority: 3571, election: "2019 general election", date: "2019-12-12" },
    };
    render(<SourceDrawer source={{ ...source, speaker: sp }} quotes={[]} onClose={() => {}} />);
    expect(screen.getByText("Second at the 2019 general election")).toBeInTheDocument();
    expect(screen.getByText("The Brexit Party, now Reform UK (majority over them: 3,571 votes)")).toBeInTheDocument();
  });

  it("shows a speaker's party groups with the evidence, linked", () => {
    const sp = {
      ...source.speaker!,
      party_groups: [
        {
          id: "tribune-group",
          name: "Tribune Group of Labour MPs",
          evidence: [
            {
              kind: "declared" as const,
              date: "2022-02-02",
              parliament: "2019–24",
              label: "Said in the Commons on 2 February 2022: “I am privileged to chair the Tribune group of Labour MPs.”",
              url: "https://hansard.parliament.uk/x",
            },
          ],
        },
      ],
    };
    render(<SourceDrawer source={{ ...source, speaker: sp }} quotes={[]} onClose={() => {}} />);
    expect(screen.getByText("Party groups (2019–24 Parliament)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /I am privileged to chair/ })).toHaveAttribute("href", "https://hansard.parliament.uk/x");
    expect(screen.getByText(/no evidence is not evidence of not belonging/)).toBeInTheDocument();
  });

  it("shows a speaker's own declaration of an interest", () => {
    const declared = "I refer the House to my entry in the Register of Members' Financial Interests.";
    render(<SourceDrawer source={{ ...source, declared }} quotes={[]} onClose={() => {}} />);
    expect(screen.getByText("Declared an interest")).toBeInTheDocument();
    expect(screen.getByText(`“${declared}”`, { exact: false })).toBeInTheDocument();
  });

  it("labels a witness's evidence to a committee as theirs, not Parliament's", () => {
    const evidence: SourceCard = {
      n: 3,
      kind: "evidence",
      title: "Ann Expert",
      url: "/evidence/77#t1",
      date: "2024-03-05",
      chamber: "Committee evidence",
      text: "Oral evidence to the Transport Committee...\n\nFares have risen faster than wages.",
      twfy_url: "",
      committee: "Transport Committee",
      inquiry: "Rail fares",
      inquiry_id: 900,
      session_id: 77,
      witness: { name: "Ann Expert", role: "Chief Executive", organisation: "Passenger Watch" },
    };
    render(<SourceDrawer source={evidence} quotes={["faster than wages"]} onClose={() => {}} />);
    expect(screen.getByRole("heading", { name: "Ann Expert" })).toBeInTheDocument();
    expect(screen.getByText("Chief Executive, Passenger Watch")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rail fares" })).toHaveAttribute("href", "/inquiries/900");
    expect(screen.getByText("faster than wages").tagName).toBe("MARK");
    expect(screen.getByText(/not the committee’s view or Parliament’s/)).toBeInTheDocument();
  });
});

describe("example questions", () => {
  it("rotate daily through balanced sets", async () => {
    const { EXAMPLE_SETS, examplesFor } = await import("../App");
    const days = [0, 1, 2, 3].map((d) => examplesFor(new Date(Date.UTC(2026, 9, 10 + d))));
    expect(new Set(days.map((d) => d.join("|"))).size).toBe(EXAMPLE_SETS.length);
    for (const set of EXAMPLE_SETS) expect(set).toHaveLength(4);
    const all = EXAMPLE_SETS.flat().join(" ");
    for (const name of ["Labour", "Conservative", "Liberal Democrat", "SNP", "Reform UK", "Plaid Cymru", "peers", "Welsh", "Northern Ireland"]) {
      expect(all).toContain(name);
    }
  });
});

describe("shared briefings", () => {
  it("shows when the briefing was prepared and offers its link", () => {
    render(
      <AnswerView
        turn={turnOf(answer, { briefingId: "abcdefghjk", preparedAt: "2026-10-10T09:00:00+00:00", recordsUpTo: "2026-10-08" })}
        onCite={vi.fn()}
      />,
    );
    expect(screen.getByText(/Prepared 10 October 2026 from records up to 8 October 2026/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy link|Share/ })).toBeInTheDocument();
  });

  it("says an MP's summary answers the site's own question, not a reader's", async () => {
    window.history.pushState(null, "", "/b/abcdefghjm");
    const replies: Record<string, unknown> = {
      "/api/me": { email: null, is_admin: false, auth_required: false },
      "/api/briefings/abcdefghjm": {
        id: "abcdefghjm", question: "What has A Member raised?", created_at: "2026-10-10T09:00:00+00:00",
        records_up_to: "2026-10-08", settings: { kind: "member_summary" }, plan: null, sources: [], answer,
      },
    };
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      const body = replies[String(url)];
      return new Response(JSON.stringify(body ?? {}), { status: body ? 200 : 404 });
    });
    const { default: App } = await import("../App");
    render(<App />);
    expect(await screen.findByText("Question set by this site, the same for every MP")).toBeInTheDocument();
    expect(screen.queryByText("Question asked by a reader")).toBeNull();
    spy.mockRestore();
    window.history.pushState(null, "", "/");
  });

  it("opens the briefing at a shared address", async () => {
    window.history.pushState(null, "", "/b/abcdefghjk");
    const replies: Record<string, unknown> = {
      "/api/me": { email: null, is_admin: false, auth_required: false },
      "/api/briefings/abcdefghjk": {
        id: "abcdefghjk", question: "What has been said about jury trials?", created_at: "2026-10-10T09:00:00+00:00",
        records_up_to: "2026-10-08", plan: null, sources: [], answer,
      },
    };
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      const body = replies[String(url)];
      return new Response(JSON.stringify(body ?? {}), { status: body ? 200 : 404 });
    });
    const { default: App } = await import("../App");
    render(<App />);
    expect(await screen.findByText("What has been said about jury trials?")).toBeInTheDocument();
    expect(screen.getByText(/A saved briefing, prepared 10 October 2026/)).toBeInTheDocument();
    // the question is the reader's, and is labelled so; the page's title is the server's neutral one
    expect(screen.getByText("Question asked by a reader")).toBeInTheDocument();
    expect(document.title).not.toContain("jury trials");
    spy.mockRestore();
    window.history.pushState(null, "", "/");
  });
});

describe("elsewhere", () => {
  it("offers Hansard search for the same words, labelled as an alternative when nothing was found", async () => {
    const { ElsewhereForSearch } = await import("../elsewhere");
    const { container } = render(<ElsewhereForSearch words="rail fares" from="2023-01-01" noRecords />);
    expect(container.textContent).toMatch(/^Try instead:/);
    expect(screen.getByRole("link", { name: "Hansard search" }).getAttribute("href")).toContain("searchTerm=rail%20fares&startDate=2023-01-01");
    expect(screen.getByRole("link", { name: "email alerts" })).toBeInTheDocument();
  });
});

describe("the tab's title while a briefing is prepared", () => {
  it("names each stage, then says the briefing is ready", async () => {
    const { tabTitle } = await import("../components/Wait");
    const t = turnOf(answer, { status: "planning", sources: [] });
    expect(tabTitle(t)).toBe("Searching the record…");
    expect(tabTitle({ ...t, status: "answering", sources: [source] })).toBe("Writing…");
    expect(tabTitle({ ...t, status: "verifying", sources: [source] })).toBe("Checking…");
    expect(tabTitle({ ...t, status: "done" })).toBe("✓ Briefing ready");
    expect(tabTitle({ ...t, status: "done", answer: { ...answer, no_records: true } })).toBeNull();
    expect(tabTitle({ ...t, status: "error" })).toBeNull();
  });
});
