import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, askBody, askStream } from "./api";
import { AnswerView } from "./components/AnswerView";
import { Controls } from "./components/Controls";
import { Login } from "./components/Login";
import { PlanChips } from "./components/PlanChips";
import { announcement, tabTitle } from "./components/Wait";
import { ElsewhereForSearch } from "./elsewhere";
import { EvidenceBar } from "./components/Evidence";
import { SourceDrawer, SourceList } from "./components/Sources";
import { BriefingStatements, useStatements } from "./components/Statements";
import { SupportReminder } from "./components/SupportReminder";
import { TopicHeader } from "./components/TopicHeader";
import { BRAND } from "./brand";
import { Mark } from "./components/Mark";
import { fmtDate } from "./render";
import { FamilyEndorsement, FamilyPhase } from "./components/Family";
import { SameQuestion } from "./components/SameQuestion";
import { SiteFooter } from "./components/SiteFooter";
import { Proof } from "./components/WhyChatbot";
import { followUpsFor, historyFor } from "./followups";
import { Failed, NOT_UPDATED, serverText } from "./serverText";
import { briefingGone } from "./gone";
import { COMPARE_HANDOVER, MENUS, NAV } from "./nav";
import type {
  Answer,
  CompareSide,
  Evidence,
  Highlight,
  InterestFlag,
  Meta,
  Plan,
  Settings,
  SourceCard,
  Turn,
} from "./types";
import { withInterests } from "./types";

const SHARED = /^\/b\/([a-km-z2-9]{10})\/?$/;
// a topic's or a saved briefing's readable copy, which the server puts in the page (plaintext.py): kept in view if the
// briefing itself cannot be fetched, rather than a "not found" that is not true
const TEXT = serverText(document.querySelector("#root > main.thread"));
/** The briefing could not be fetched, though the page has it (a network failure, or a renderer refused the data). */
const unreachable = (e: unknown) => TEXT !== null && !(e instanceof ApiError && e.status < 500);
const plainCopy = (id: string, settings: Settings): Turn => ({
  id,
  question: "",
  settings,
  sources: [],
  streamText: "",
  status: "error",
  error: NOT_UPDATED,
  fallbackHtml: TEXT ?? "",
});
const TOPIC = /^\/topics\/([a-z0-9-]+)\/?$/;
// the home page's live element (the latest week's most discussed debates), which the server puts in the page as it
// sends it (hansard/api/live.py), kept as it is when the app takes over: the server's own markup, from the record
const LIVE = document.querySelector("#root .home-live .wts-live")?.outerHTML ?? "";

/**
 * Example questions, one set a day. Each set spans parties, both Houses, the nations and kinds of seat, and
 * party-specific examples use topics that party itself campaigns on, not other parties' attack lines.
 * Every question was checked to have plenty of evidence in the record (October 2026), and is specific and recent:
 * a named bill, measure or event rather than a broad subject.
 */
export const EXAMPLE_SETS: string[][] = [
  [
    "How have ministers justified ending winter fuel payments for most pensioners?",
    "What have peers said about the Terminally Ill Adults (End of Life) Bill?",
    "What have SNP MPs said about new North Sea oil and gas licences?",
    "What have Conservative MPs said about inheritance tax on family farms?",
  ],
  [
    "How have ministers explained the plan to raise defence spending to 2.5% of GDP?",
    "What have MPs for rural seats said about bus services since 2024?",
    "What have Northern Ireland MPs said about the Windsor Framework?",
    "What have Liberal Democrat MPs said about carer's allowance overpayments?",
  ],
  [
    "What have select committee chairs said about delays to Post Office Horizon compensation?",
    "What have Welsh MPs said about steel jobs at Port Talbot?",
    "What have Reform UK MPs said about small boat crossings?",
    "What have Green Party MPs said about the cost of renting?",
  ],
  [
    "What have Labour MPs said about banning exploitative zero-hours contracts?",
    "What have peers said about protecting creative works from AI training in the Data (Use and Access) Bill?",
    "What have Plaid Cymru MPs said about rail funding for Wales?",
    "What have MPs for town seats said about high street closures?",
  ],
];

export function examplesFor(day: Date): string[] {
  return EXAMPLE_SETS[Math.floor(day.getTime() / 86_400_000) % EXAMPLE_SETS.length];
}

// Saved settings carry a version and are migrated once when loaded. Version 1 searched the devolved parliaments and
// committee evidence only on request. Before version 3 a recency value s meant a half-life of 2 / s years rather
// than 0.5 / s, so a saved value is divided by 4 to keep the reader's half-life, and the old default becomes the
// current default.
const SETTINGS_VERSION = 3;
const OLD_DEFAULT_RECENCY = 0.5;

function loadSettings(defaults?: Meta["defaults"]): Settings {
  try {
    const saved = localStorage.getItem("hgpt.settings");
    if (saved) {
      const s = JSON.parse(saved) as Settings;
      const version = s.version ?? 1;
      if (version < SETTINGS_VERSION) {
        const up = { ...s, version: SETTINGS_VERSION };
        if (version < 2) up.scope = { ...s.scope, devolved: true, evidence: true };
        // half-life was 2 / s years, and is now 0.5 / s: the same half-life is a quarter of the old value
        up.recency = s.recency === OLD_DEFAULT_RECENCY ? defaults?.recency ?? 0.25 : s.recency / 4;
        return up;
      }
      return s;
    }
  } catch {
    /* storage unavailable */
  }
  return {
    version: SETTINGS_VERSION,
    mode: "summary",
    recency: defaults?.recency ?? 0.25,
    roleWeight: defaults?.role_weight ?? 1.5,
    scope: { written: true, pbc: true, votes: true, edms: true, devolved: true, evidence: true },
  };
}

/** ``typed``: a question typed into the home page's box before the app started, and ``typing``: whether the cursor
 * was still in the box (main.tsx). */
export default function App({ typed = "", typing = false }: { typed?: string; typing?: boolean } = {}) {
  const [auth, setAuth] = useState<"unknown" | "in" | "out">("unknown");
  const [user, setUser] = useState<string | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [settings, setSettings] = useState<Settings>(() => loadSettings());
  const [turns, setTurns] = useState<Turn[]>([]);
  // a follow-up's new briefing, to bring into view once it is on the page
  const scrollToTurn = useRef<string | null>(null);
  useEffect(() => {
    const id = scrollToTurn.current;
    const el = id ? document.getElementById(`turn-${id}`) : null;
    if (!el) return;
    scrollToTurn.current = null;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
  }, [turns]);
  // a question handed over from another page, such as an MP's page ("What has … said about …?")
  const [question, setQuestion] = useState(() => {
    if (typed) return typed.slice(0, 500);
    try {
      return new URLSearchParams(window.location.search).get("q")?.slice(0, 500) ?? "";
    } catch {
      return "";
    }
  });
  // sides to compare, handed over from the Compare page (?compare=party:labour,party:conservative)
  const [compare, setCompare] = useState<CompareSide[]>(() => {
    try {
      const raw = new URLSearchParams(window.location.search).get("compare") ?? "";
      return raw
        .split(",")
        .map((x) => x.split(":"))
        .filter(([k, id]) => ["party", "person", "nation"].includes(k) && id)
        .slice(0, 3)
        .map(([k, id]) => ({ kind: k as CompareSide["kind"], id }));
    } catch {
      return [];
    }
  });
  const compareLabels = (() => {
    try {
      return (new URLSearchParams(window.location.search).get("sides") ?? "").split("|").filter(Boolean).slice(0, 3);
    } catch {
      return [];
    }
  })();
  const questionRef = useRef<HTMLTextAreaElement>(null);
  // the cursor stays in the box if the reader was typing in the home page's first drawing when the app started
  useEffect(() => {
    if (typing) questionRef.current?.focus();
  }, [typing]);
  const compareStarted = useRef(false);
  const [drawer, setDrawer] = useState<{ turn: string; h: Highlight } | null>(null);
  const [showControls, setShowControls] = useState(false);
  // a written briefing, or the sources only (no AI): remembered for the next visit
  const [sourcesOnly, setSourcesOnly] = useState(() => {
    try {
      return localStorage.getItem("wts.kind") === "sources";
    } catch {
      return false;
    }
  });
  const [hint, setHint] = useState(false); // Ask pressed with nothing typed
  const [supportCount, setSupportCount] = useState(0); // > 0: show the note on what the site costs
  const abortRef = useRef<AbortController | null>(null);
  const briefingUrl = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const me = await api.me();
      setUser(me.email);
      setAuth("in");
      const m = await api.meta();
      setMeta(m);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setAuth("out");
      else setAuth("in");
    }
  }, []);

  useEffect(() => {
    void refresh();
    void api.hit(window.location.pathname, document.referrer); // cookie-free page count
  }, [refresh]);

  // The question box pinned under a briefing grows with its settings and their choices, so its real height is kept in
  // --composer-h: the record beside the briefing fits above it, and its foot can always be reached.
  const docked = turns.length > 0;
  useEffect(() => {
    const dock = document.querySelector<HTMLElement>(".composer-dock");
    if (!dock || typeof ResizeObserver === "undefined") return;
    const root = document.documentElement;
    const set = () => root.style.setProperty("--composer-h", `${dock.offsetHeight}px`);
    set();
    const watch = new ResizeObserver(set);
    watch.observe(dock);
    return () => {
      watch.disconnect();
      root.style.removeProperty("--composer-h");
    };
  }, [docked]);

  // a topic address (/topics/<slug>) opens that topic's current briefing
  useEffect(() => {
    const m = window.location.pathname.match(TOPIC);
    if (!m) return;
    const slug = m[1];
    api
      .topic(slug)
      .then(({ topic, briefing: b, versions }) => {
        document.title = `${topic.title}: where MPs and peers stand | Where MPs Stand`;
        setTurns([
          b
            ? {
                id: b.id,
                question: b.question,
                settings,
                plan: b.plan ?? undefined,
                sources: withInterests(b.sources, b.interests, b.answer),
                candidates: b.candidates,
                semantic: b.semantic,
                evidence: b.evidence,
                streamText: "",
                answer: b.answer,
                status: "done",
                briefingId: b.id,
                preparedAt: b.created_at,
                recordsUpTo: b.records_up_to,
                topic: { ...topic, versions },
              }
            : {
                id: slug,
                question: topic.question,
                settings,
                sources: [],
                streamText: "",
                status: "error",
                error: "This topic briefing has not been written yet. It will appear here after a coming update.",
                topic: { ...topic, versions },
              },
        ]);
      })
      .catch((e: unknown) =>
        setTurns([
          unreachable(e)
            ? plainCopy(slug, settings)
            : {
                id: slug,
                question: "Topic not found",
                settings,
                sources: [],
                streamText: "",
                status: "error",
                error: "There is no topic at this address. The list of topics is at /topics.",
              },
        ]),
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on arrival
  }, []);

  // a shared address (/b/<id>) opens that briefing, exactly as it was prepared
  useEffect(() => {
    const m = window.location.pathname.match(SHARED);
    if (!m) return;
    const id = m[1];
    api
      .briefing(id)
      .then((b) =>
        setTurns([
          {
            id,
            question: b.question,
            settings,
            plan: b.plan ?? undefined,
            sources: withInterests(b.sources, b.interests, b.answer),
            candidates: b.candidates,
            semantic: b.semantic,
            evidence: b.evidence,
            streamText: "",
            answer: b.answer,
            status: "done",
            briefingId: b.id,
            preparedAt: b.created_at,
            recordsUpTo: b.records_up_to,
            shared: true,
            setBySite: b.settings?.kind === "member_summary",
            follows: b.settings?.follows ?? undefined,
          },
        ]),
      )
      .catch((e: unknown) =>
        setTurns([
          unreachable(e)
            ? plainCopy(id, settings)
            : {
                id,
                question: briefingGone(e).question,
                settings,
                sources: [],
                streamText: "",
                status: "error",
                error: briefingGone(e).error,
              },
        ]),
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, on arrival
  }, []);

  // An open source counts as a step in the browser's history, so a phone's Back button closes it (returning to the
  // citation) instead of leaving the briefing.
  const drawerOpen = drawer !== null;
  useEffect(() => {
    if (drawerOpen) void api.event("source");
  }, [drawerOpen]);
  useEffect(() => {
    if (!drawerOpen) return;
    if (!(window.history.state as { sourceDrawer?: boolean } | null)?.sourceDrawer) {
      window.history.pushState({ sourceDrawer: true }, "", window.location.href);
    }
    const onPop = () => {
      setDrawer(null);
      // a briefing finished while its source was open: its address applies to the step we are back on too
      if (briefingUrl.current && window.location.pathname !== briefingUrl.current) {
        window.history.replaceState(window.history.state, "", briefingUrl.current);
      }
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [drawerOpen]);
  const closeDrawer = useCallback(() => {
    if ((window.history.state as { sourceDrawer?: boolean } | null)?.sourceDrawer) window.history.back();
    else setDrawer(null);
  }, []);

  // "Change what is searched" under a briefing links to #settings: open the panel there
  useEffect(() => {
    const open = () => {
      if (window.location.hash === "#settings") setShowControls(true);
    };
    open();
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem("wts.kind", sourcesOnly ? "sources" : "briefing");
    } catch {
      /* ignore */
    }
  }, [sourcesOnly]);

  useEffect(() => {
    try {
      localStorage.setItem("hgpt.settings", JSON.stringify(settings));
    } catch {
      /* ignore */
    }
  }, [settings]);

  const update = (id: string, patch: Partial<Turn> | ((t: Turn) => Partial<Turn>)) =>
    setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, ...(typeof patch === "function" ? patch(t) : patch) } : t)));

  const busy = turns.some((t) => !["done", "error"].includes(t.status));

  async function run(q: string, plan?: Plan, replaceId?: string, sourcesOnly = false) {
    const id = replaceId ?? crypto.randomUUID();
    const previous = turns.filter((t) => t.id !== id && t.status === "done").at(-1)?.question;
    const turn: Turn = {
      id,
      question: q,
      settings,
      sources: [],
      streamText: "",
      status: "planning",
      plan,
      follows: previous,
      sourcesOnly,
    };
    if (!replaceId && turns.length) scrollToTurn.current = id; // a follow-up: show where its answer is written
    setTurns((ts) => (replaceId ? ts.map((t) => (t.id === id ? turn : t)) : [...ts, turn]));
    const earlier = turns.filter((t) => t.id !== id && t.status === "done");
    // what each earlier question searched for, so a follow-up ("what about the Lords?") keeps the topic and filters
    const history = historyFor(earlier);
    const follows = earlier.at(-1)?.question;
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const sides = plan ? [] : compare;
      if (sides.length) {
        setCompare([]); // the comparison applies to the question it came with
        update(id, { comparing: compareLabels.length === sides.length ? compareLabels : [] });
      }
      // The text arrives a few words at a time: it is drawn at most every 80 milliseconds, so a phone keeps up, and
      // never held back past the next event of another kind.
      let pending = "";
      let timer = 0;
      const flush = () => {
        window.clearTimeout(timer);
        timer = 0;
        if (!pending) return;
        const more = pending;
        pending = "";
        update(id, (t) => ({ streamText: t.streamText + more }));
      };
      for await (const ev of askStream(askBody(q, settings, plan, history, sourcesOnly, sides, follows), ctrl.signal)) {
        if (ev.type === "text") {
          pending += ev.text as string;
          if (!timer) timer = window.setTimeout(flush, 80);
          continue;
        }
        flush();
        if (ev.type === "progress") {
          if (typeof ev.passages === "number") update(id, { passages: ev.passages });
          if (ev.step === "checking") update(id, { status: "verifying" });
        } else if (ev.type === "plan") update(id, { plan: ev.plan as Plan, status: "searching" });
        else if (ev.type === "sources")
          update(id, {
            sources: ev.sources as SourceCard[],
            candidates: ev.candidates as number,
            semantic: ev.semantic as boolean,
            evidence: ev.evidence as Evidence,
            status: "answering",
          });
        else if (ev.type === "citation")
          // the model has cited a record: its card in the pile is marked "Cited"
          update(id, (t) => {
            const n = t.sources[ev.search_result_index as number]?.n;
            return n === undefined || t.cited?.includes(n) ? {} : { cited: [...(t.cited ?? []), n] };
          });
        else if (ev.type === "final")
          update(id, (t) => ({
            live: true,
            sources: withInterests(t.sources, ev.interests as InterestFlag[] | undefined, ev.answer as Answer | null),
            answer: (ev.answer as Answer | null) ?? null,
            briefingKey: (ev.briefing_key as string | undefined) ?? undefined,
            briefingId: (ev.briefing_id as string | undefined) ?? undefined,
            preparedAt: (ev.prepared_at as string | undefined) ?? undefined,
            recordsUpTo: (ev.records_up_to as string | null | undefined) ?? undefined,
            note: ev.cached
              ? "This briefing was written earlier for the same question and settings, from the same data."
              : (ev.note as string | undefined),
            status: "done",
          }));
        else if (ev.type === "error") update(id, { status: "error", error: ev.message as string });
        if (ev.type === "final" && typeof ev.support_reminder === "number") setSupportCount(ev.support_reminder);
        if (ev.type === "final" && typeof ev.briefing_id === "string") {
          // the address bar becomes this briefing's permanent link (keeping an open source's history step)
          briefingUrl.current = `/b/${ev.briefing_id}`;
          window.history.replaceState(window.history.state, "", briefingUrl.current);
        }
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") update(id, { status: "error", error: (e as Error).message });
    }
  }

  function submit(e?: React.FormEvent) {
    e?.preventDefault();
    const q = question.trim();
    if (busy) return;
    if (q.length < 3) {
      setHint(true);
      questionRef.current?.focus();
      return;
    }
    setHint(false);
    setQuestion("");
    void run(q, undefined, undefined, sourcesOnly);
  }

  // a comparison chosen on the Compare page starts at once. Only from there: a shared link with the same
  // parameters fills in the question but waits for Ask, so following a link never spends money by itself.
  useEffect(() => {
    if (compareStarted.current || auth !== "in" || !meta || compare.length < 2) return;
    let pending: string | null = null;
    try {
      pending = sessionStorage.getItem(COMPARE_HANDOVER);
      sessionStorage.removeItem(COMPARE_HANDOVER);
    } catch {
      pending = null;
    }
    const q = question.trim();
    if (!pending || pending !== q) return;
    compareStarted.current = true;
    setQuestion("");
    void run(q);
  }, [auth, meta, compare, question]); // eslint-disable-line react-hooks/exhaustive-deps

  // The page is drawn at once, before the server has said whether this reader may use the site: the public site
  // never asks anyone to sign in, so waiting for the answer only kept every reader on a loading line. A server that
  // does ask (a private copy) answers 401, and the sign-in form takes the page's place then.
  if (auth === "out") return <Login onDone={() => void refresh()} />;

  // Once a briefing is being written it comes first; how it was found (the search, its filters, the spread of
  // speakers) folds away under it. Before that, and for sources-only results, the search is the content.
  const answerFirst = (t: Turn) => !!(t.streamText || (t.answer && !t.answer.no_records));
  const howFound = (t: Turn) => (
    <>
      {t.plan && <PlanChips key={JSON.stringify(t.plan)} plan={t.plan} meta={meta} busy={busy} onRerun={(p) => void run(t.question, p, t.id)} />}
      <EvidenceBar
        evidence={t.evidence}
        scope={t.status === "done" && !t.shared && !t.topic ? t.settings.scope : undefined}
        demographics={
          !!t.plan &&
          (["gender", "age"].includes(t.plan.group_by ?? "role") ||
            !!t.plan.filters.genders?.length ||
            !!t.plan.filters.age_bands?.length)
        }
        seats={
          !!t.plan &&
          (["tenure", "majority", "runner_up"].includes(t.plan.group_by ?? "role") ||
            !!t.plan.filters.tenure?.length ||
            !!t.plan.filters.majority_bands?.length ||
            !!t.plan.filters.runner_up_parties?.length)
        }
        partyGroups={!!t.plan && (t.plan.group_by === "group" || !!t.plan.filters.groups?.length)}
      />
    </>
  );
  const drawerTurn = drawer ? turns.find((t) => t.id === drawer.turn) : undefined;
  const drawerSource = drawerTurn?.sources.find((s) => s.n === drawer?.h.source) ?? null;

  const settingsPanel = showControls && (
    <Controls settings={settings} onChange={setSettings} minHalfLife={meta?.defaults.min_half_life_years} />
  );
  // On the home page the settings open under the question box; under a briefing the box is pinned to the foot of
  // the screen, so they open just above it, inside the pinned area.
  const composer = (className: string) => {
    const form = (
      <form className={`wts-ask ${className}`} onSubmit={submit} role="search" aria-label="Ask a question">
        <label htmlFor="q" className="wts-visually-hidden">
          Your question
        </label>
        <textarea
          id="q"
          className="wts-field wts-ask__box"
          value={question}
          placeholder={
            turns.length ? "Ask a follow-up, or a new question" : "Ask a question about what Parliament has said or done"
          }
          rows={2}
          ref={questionRef}
          onChange={(e) => {
            setQuestion(e.target.value);
            if (hint) setHint(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          aria-describedby={hint ? "q-hint" : undefined}
        />
        <button type="submit" className="wts-button wts-ask__go" disabled={busy}>
          {sourcesOnly ? "Find" : "Ask"}
        </button>
        <div className="wts-ask__under">
          <fieldset className="wts-ask__kind">
            <legend className="wts-visually-hidden">What to show</legend>
            <label className="wts-choice">
              <input
                type="radio"
                name="kind"
                checked={!sourcesOnly && settings.mode === "summary"}
                onChange={() => {
                  setSourcesOnly(false);
                  setSettings({ ...settings, mode: "summary" });
                }}
              />
              Executive summary <span className="wts-ask__note">(AI)</span>
            </label>
            <label className="wts-choice">
              <input
                type="radio"
                name="kind"
                checked={!sourcesOnly && settings.mode === "comprehensive"}
                onChange={() => {
                  setSourcesOnly(false);
                  setSettings({ ...settings, mode: "comprehensive" });
                }}
              />
              Detailed briefing <span className="wts-ask__note">(AI, longer)</span>
            </label>
            <label className="wts-choice">
              <input type="radio" name="kind" checked={sourcesOnly} onChange={() => setSourcesOnly(true)} />
              Sources only <span className="wts-ask__note">(no AI)</span>
            </label>
          </fieldset>
          {/* the site's own: the search's settings, under the box with the choices */}
          <button
            type="button"
            id="settings"
            className="link ask-settings"
            onClick={() => setShowControls(!showControls)}
            aria-expanded={showControls}
            aria-controls="search-settings"
          >
            Settings
          </button>
          <p id="q-hint" className="wts-ask__hint" role="status">
            {hint ? "Type a question first." : ""}
          </p>
        </div>
      </form>
    );
    return className.includes("composer-inline") ? (
      <>
        {form}
        {settingsPanel}
      </>
    ) : (
      <div className="composer-dock wts-wrap">
        {settingsPanel}
        {form}
      </div>
    );
  };

  return (
    <div className={drawerSource ? "app with-drawer" : "app"}>
      <TabTitle turn={turns.at(-1)} />
      <a className="wts-skip" href="#main">
        Skip to main content
      </a>
      {/* the family's header (the kit's wts-masthead, wts-nav and phase tag), the same as partials/header.html */}
      <header className="masthead">
        <div className="masthead-band wts-masthead">
          <div className="masthead-row wts-wrap wts-masthead__inner">
            {/* the name comes first, so Tab reaches the home link before the menu. The mark and the name both link
                home, as on every family site; the name is the link a keyboard and a screen reader meet (decision 56) */}
            <div className="title-block wts-masthead__brand">
              <a href="/" className="home-link wts-masthead__mark" tabIndex={-1} aria-hidden="true">
                <Mark />
              </a>
              {/* the site's name is a link, as on every family site; the page's own heading is its h1: the home page's
                  headline, a briefing's question or a topic's title (the owner, 6 December 2026; decision 76) */}
              <a href="/" className="wordmark wts-masthead__name">
                {BRAND.name}
              </a>
              <FamilyPhase />
              <FamilyEndorsement />
            </div>
            <nav className="masthead-actions page-nav wts-nav" aria-label="Main">
              {NAV.map((n) => (
                <a key={n.href} href={n.href} aria-current={n.href === "/" ? "page" : undefined}>
                  {n.label}
                </a>
              ))}
              {MENUS.map((m) => (
                <details key={m.label} className="nav-more">
                  <summary>{m.label}</summary>
                  <div className="nav-more-list">
                    {m.items.map((n) => (
                      <a key={n.href} href={n.href}>
                        {n.label}
                      </a>
                    ))}
                  </div>
                </details>
              ))}
              {user && (
                <button type="button" onClick={() => void api.logout().then(() => setAuth("out"))}>
                  Sign out
                </button>
              )}
            </nav>
          </div>
        </div>
      </header>

      {supportCount > 0 && meta?.donate_url && (
        <SupportReminder count={supportCount} donateUrl={meta.donate_url} onClose={() => setSupportCount(0)} />
      )}
      {compare.length > 0 && (
        <div className="wts-wrap">
          <aside className="banner" aria-label="Comparison">
            Comparing {compareLabels.length === compare.length ? compareLabels.join(" and ") : "the chosen sides"}: each is
            searched separately and given an equal share of the sources.{" "}
            <button type="button" className="link" onClick={() => setCompare([])}>
              Cancel the comparison
            </button>
          </aside>
        </div>
      )}
      {meta && !meta.answers_enabled && (
        <div className="wts-wrap">
          <aside className="banner" aria-label="Service notice">
            Briefings need an Anthropic API key on the server. Until one is set you will see the balanced evidence set only.
          </aside>
        </div>
      )}

      <main className="wts-wrap thread" id="main" tabIndex={-1}>
        {turns.length === 0 && (
          <section className="empty">
            <h1 className="wts-display">Ask about the record of Parliament</h1>
            <p className="intro-text wts-lede">
              Ask in your own words. You’ll get a short briefing on who said what, from which side and in what role, with
              every point cited to Hansard, or the most relevant records on their own, without AI.
            </p>
            {/* the question box, with the latest week's most discussed debates beside it (the kit's wts-ask-live) */}
            <div className="wts-ask-live home-ask">
              <div className="home-ask__box">
                {composer("composer composer-inline")}
                {/* the research plan of 8 December 2026, M4: the postcode box on /people, in one line */}
                <p className="home-mp small">
                  <a href="/people#your-mp">Who is my MP?</a> Find them by postcode.
                </p>
              </div>
              <div className="home-live" dangerouslySetInnerHTML={{ __html: LIVE }} />
            </div>
            <Proof />
            <div className="home-grid">
              <div className="home-try">
                <h2 className="examples-head">Example questions</h2>
                <ul className="examples">
                  {examplesFor(new Date()).map((ex) => (
                    <li key={ex}>
                      <button type="button" className="example" onClick={() => {
                          setQuestion(ex);
                          setHint(false);
                          questionRef.current?.focus();
                        }}>
                        {ex}
                      </button>
                    </li>
                  ))}
                </ul>
                <h2 className="examples-head">Searching by meaning</h2>
                <p>
                  Hansard’s own search and TheyWorkForYou list every mention of the words you type, in date order, for
                  you to read through. Here the question is read for its meaning, so the MPs and peers who spoke on it
                  are found even when they put it differently, and the speeches, answers, statements and votes since{" "}
                  {meta ? meta.archive_start.slice(0, 4) : "1997"} that answer it are brought together in one briefing.
                </p>
              </div>
              <div className="home-side">
                <p className="and-more">
                  As well as MPs, the record covers peers, select committees and their witnesses, and the Scottish
                  Parliament, the Senedd and the Northern Ireland Assembly.
                </p>
                <nav className="start-from" aria-labelledby="start-from-head">
                  <h2 className="examples-head" id="start-from-head">Other ways in</h2>
                  <ul>
                    <li><a href="/topics">Topic briefings</a></li>
                    <li><a href="/this-week">This week in Parliament</a></li>
                    <li><a href="/bills">Bills</a></li>
                    <li><a href="/committees">Committees</a></li>
                    <li><a href="/timeline">Timelines</a></li>
                    <li><a href="/compare">Compare</a></li>
                    <li><a href="/developers">Data and API</a></li>
                  </ul>
                </nav>
                <p className="ai-caution">
                  AI can make mistakes, so check the cited sources before relying on a briefing. To see the most
                  relevant records without a written briefing, choose &ldquo;Sources only&rdquo;. To find every mention
                  of a word, use{" "}
                  <a href="https://hansard.parliament.uk/search" target="_blank" rel="noreferrer">
                    Hansard’s own search
                  </a>
                  . The <a href="/resources">other resources</a> page lists more sites worth using alongside this one.
                </p>
              </div>
            </div>
          </section>
        )}
        {turns.map((t, i) =>
          t.fallbackHtml ? (
            <article key={t.id} id={`turn-${t.id}`} className="turn">
              <Failed text={t.fallbackHtml}>{t.error}</Failed>
            </article>
          ) : (
          <article key={t.id} id={`turn-${t.id}`} className="turn">
            {t.topic && <TopicHeader topic={t.topic} preparedAt={t.preparedAt} recordsUpTo={t.recordsUpTo} />}
            {t.comparing !== undefined && (
              <p className="page-context">
                Comparison{t.comparing.length ? `: ${t.comparing.join(" and ")}` : ""}.{" "}
                <a href="/compare">Compare something else</a>
              </p>
            )}
            {t.follows && t.follows !== t.question && (
              <p className="page-context follows">Follow-up to &ldquo;{t.follows}&rdquo;</p>
            )}
            {t.shared && (
              <p className="page-context asked-by">
                {t.setBySite ? "Question set by this site, the same for every MP" : "Question asked by a reader"}
              </p>
            )}
            {/* the question is the page's one h1 (the owner, 6 December 2026; decision 76), still labelled "Question
                asked by a reader" on a saved briefing (decision 36); a topic's own title is its h1, and a follow-up's
                question is an h2 */}
            {i === 0 && !t.topic ? (
              <h1 className="question">{t.question}</h1>
            ) : (
              <h2 className="question">{t.question}</h2>
            )}
            {t.shared && t.preparedAt && (
              <p className="shared-note">
                A saved briefing, prepared {fmtDate(t.preparedAt.slice(0, 10))}. The record may have changed since.{" "}
                <button type="button" className="link" disabled={busy} onClick={() => void run(t.question)}>
                  Ask again for an up-to-date briefing
                </button>
              </p>
            )}
            {/* one region announces each stage once, and the result in words at the end */}
            <p className="wts-visually-hidden" role="status">
              {announcement(t)}
            </p>
            <AnswerView turn={t} meta={meta} onCite={(h) => setDrawer({ turn: t.id, h })} />
            {["done", "error"].includes(t.status) && !answerFirst(t) && howFound(t)}
            {t.briefingId && t.status === "done" && <BriefingStatements paths={statementPaths(t)} sources={t.sources} />}
            {t.note && <p className="muted small">{t.note}</p>}
            {answerFirst(t) && (
              <details className="page-more how-found">
                <summary>The search behind this briefing: its filters and who the sources are from</summary>
                {howFound(t)}
              </details>
            )}
            <InterestsNote sources={t.sources} />
            {t.status === "done" && t.id === turns.at(-1)?.id && !busy && followUpsFor(t).length > 0 && (
              <nav className="follow-ups" aria-label="Follow-up questions">
                <span className="muted small">Ask a follow-up:</span>
                {followUpsFor(t).map((f) => (
                  <button key={f} type="button" className="follow-up" onClick={() => void run(f)}>
                    {f}
                  </button>
                ))}
                <span className="muted small">or type your own below.</span>
              </nav>
            )}
            {t.status === "error" && (
              <p className="error" role="alert">
                {t.error}
              </p>
            )}
            {/* while a briefing is prepared, the records found are the pile beside it (AnswerView) */}
            {["done", "error"].includes(t.status) && (
            <SourcesWithStatements
              paths={t.briefingId && t.status === "done" ? statementPaths(t) : null}
              sources={t.sources}
              onOpen={(h) => setDrawer({ turn: t.id, h })}
              open={!t.answer && t.status === "done"}
              writing={t.status === "answering" && !t.sourcesOnly}
            />
            )}
            {t.status === "done" && <SameQuestion question={t.question} plan={t.plan} />}
            {t.status === "done" && t.plan && (
              <ElsewhereForSearch
                words={t.plan.search_text}
                from={t.plan.filters.date_from}
                to={t.plan.filters.date_to}
                noRecords={!!t.answer?.no_records || t.sources.length === 0}
              />
            )}
            {t.status === "done" && t.semantic === false && (
              <p className="muted small">Meaning-based search is still being built; these results used keyword search.</p>
            )}
          </article>
          ),
        )}
      </main>

      {turns.length > 0 && composer("composer")}

      <SourceDrawer source={drawerSource} quotes={drawer?.h.quotes ?? []} onClose={closeDrawer} />

      <SiteFooter>
        <p className="print-only">
          From {BRAND.name} (beta), wherempsstand.com. Briefings are written by AI from the cited Hansard records; check the
          sources.
        </p>
      </SiteFooter>
    </div>
  );
}

/** The tab's title while a briefing asked in this visit is prepared (Wait.tsx, tabTitle), and the page's own title
 * again once the reader has seen it is ready. */
function TabTitle({ turn }: { turn: Turn | undefined }) {
  const plain = useRef<string | null>(null);
  const words = turn && (turn.status !== "done" || turn.live) ? tabTitle(turn) : null;
  const finished = !turn || turn.status === "done" || turn.status === "error";
  useEffect(() => {
    if (!finished) {
      if (plain.current === null) plain.current = document.title;
      if (words) document.title = `${words} | ${BRAND.name}`;
      return;
    }
    const before = plain.current;
    if (before === null) return;
    plain.current = null;
    if (!words) {
      document.title = before;
      return;
    }
    const ready = `${words} | ${BRAND.name}`;
    document.title = ready;
    let timer = 0;
    // back to the page's title a few seconds after the reader can see the page, unless a new question has begun
    const restore = () => {
      if (document.hidden) return;
      document.removeEventListener("visibilitychange", restore);
      timer = window.setTimeout(() => {
        if (document.title === ready) document.title = before;
      }, 4000);
    };
    document.addEventListener("visibilitychange", restore);
    restore();
    return () => {
      document.removeEventListener("visibilitychange", restore);
      window.clearTimeout(timer);
      if (document.title === ready) document.title = before;
    };
  }, [finished, words]);
  return null;
}

/** Under a briefing: which quoted members had registered interests that may relate to what they said. */
function InterestsNote({ sources }: { sources: SourceCard[] }) {
  const flagged = sources.filter((s) => s.interest);
  if (!flagged.length) return null;
  const names = [...new Map(flagged.map((s) => [s.interest!.person_id, s.interest!.name])).values()];
  const list = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0];
  return (
    <p className="interests-note">
      <span className="interest-flag">Registered interests</span> {list}{" "}
      {names.length === 1 ? "had an entry" : "had entries"} in the register of interests, made before they spoke, that
      may relate to what they said ({flagged.length === 1 ? "source" : "sources"} {flagged.map((s) => s.n).join(", ")}). Open a
      source for the details.
      Matched by AI. It is a link to check and is not a finding of wrongdoing.
    </p>
  );
}

/** The addresses statements about a briefing may be filed under: its own, and the topic address it is shown at. */
function statementPaths(t: Turn): string[] {
  return [`/b/${t.briefingId}`, ...(t.topic ? [`/topics/${t.topic.slug}`] : [])];
}

/** The source list, with any statements about the briefing beside the cards of the members they are from. */
function SourcesWithStatements({ paths, ...props }: { paths: string[] | null } & Parameters<typeof SourceList>[0]) {
  const statements = useStatements(paths ? { paths } : null);
  return <SourceList {...props} statements={statements} />;
}
