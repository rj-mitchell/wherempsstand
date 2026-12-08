/** Script for the static pages (methodology, status and the like): styles, a cookie-free page count, live status. */
import "./styles.css";
import { api } from "./api";
import { reportSent } from "./measure";
import { setUpNavMore } from "./navMore";
import { setUpSortable } from "./sortable";
import { fmtDate } from "./render";
import { KIND_ALIASES, MAX_WORDS, NAMED_PAGE, showStatementsForPage, statementProblem, wordCount } from "./statements";

void api.hit(window.location.pathname, document.referrer);

// A link to the Donate page goes where the server's settings say ([site] donate_url); text marked data-donate-text
// stays hidden until one is set
async function showDonate() {
  const links = document.querySelectorAll<HTMLAnchorElement>("a[data-donate]");
  if (!links.length) return;
  try {
    const { donate_url } = (await (await fetch("/api/site")).json()) as { donate_url: string | null };
    if (!donate_url) return;
    for (const a of links) {
      a.href = donate_url;
      a.hidden = false;
    }
    for (const el of document.querySelectorAll<HTMLElement>("[data-donate-text]")) el.hidden = false;
  } catch {
    /* no link: nothing to show */
  }
}
void showDonate();

// the current page's link; of links to parts of one page (the devolved parliaments), only the part shown
for (const a of document.querySelectorAll<HTMLAnchorElement>(".page-nav a")) {
  if (a.pathname === window.location.pathname.replace(/\.html$/, "") && (!a.hash || a.hash === window.location.hash))
    a.setAttribute("aria-current", "page");
}
setUpNavMore();
setUpSortable();

interface Status {
  archive_start: string;
  latest_record: string | null;
  latest_vote?: string | null;
  last_update: { finished_at: string | null; status: string } | null;
  briefings: "available" | "paused" | "unavailable";
  briefings_note: string | null;
  passages: number;
  meaning_search_coverage: number;
}

const BRIEFINGS: Record<Status["briefings"], string> = {
  available: "Available",
  paused: "Paused",
  unavailable: "Unavailable (sources only)",
};

function row(dl: HTMLElement, term: string, value: string, state?: string) {
  const dt = document.createElement("dt");
  dt.textContent = term;
  const dd = document.createElement("dd");
  dd.textContent = value;
  if (state) dd.dataset.state = state;
  dl.append(dt, dd);
}

async function showStatus(el: HTMLElement) {
  try {
    const resp = await fetch("/api/status");
    if (!resp.ok) throw new Error(String(resp.status));
    const s = (await resp.json()) as Status;
    const dl = document.createElement("dl");
    dl.className = "status-list";
    row(dl, "Briefings", BRIEFINGS[s.briefings] + (s.briefings_note ? `. ${s.briefings_note}` : ""), s.briefings);
    row(dl, "Search", "Available", "available");
    row(dl, "Most recent record", s.latest_record ? fmtDate(s.latest_record) : "Not yet loaded");
    if (s.latest_vote !== undefined) {
      // votes more than a month behind the debates mean the vote import has stalled
      const behind =
        !!s.latest_vote && !!s.latest_record && Date.parse(s.latest_record) - Date.parse(s.latest_vote) > 31 * 86_400_000;
      row(
        dl,
        "Most recent vote",
        s.latest_vote ? fmtDate(s.latest_vote) + (behind ? " (behind the debates: votes are being caught up)" : "") : "Not yet loaded",
        behind ? "paused" : undefined,
      );
    }
    if (s.last_update?.finished_at) {
      const at = new Date(s.last_update.finished_at);
      row(
        dl,
        "Last update",
        `${fmtDate(s.last_update.finished_at.slice(0, 10))} at ${at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" })} (${s.last_update.status === "ok" ? "completed" : s.last_update.status})`,
        s.last_update.status === "ok" ? "available" : "paused",
      );
    }
    row(dl, "Archive", `From ${fmtDate(s.archive_start)}: ${s.passages.toLocaleString("en-GB")} passages`);
    row(
      dl,
      "Meaning-based search",
      `Covers ${Math.round(s.meaning_search_coverage * 100)}% of passages so far (newest first); keyword search covers all of them`,
    );
    el.replaceChildren(dl);
  } catch {
    el.textContent = "The status service could not be reached. If this page loads but briefings do not, the site may be restarting.";
  }
}

const live = document.getElementById("status-live");
if (live) void showStatus(live);

// corrections page

interface Correction {
  date: string;
  kind: "withdrawn" | "correction" | "complaint" | "takedown" | "data-protection" | "general";
  briefing_id: string | null;
  question: string | null;
  note: string;
}

async function showCorrections(el: HTMLElement) {
  try {
    const resp = await fetch("/api/corrections");
    if (!resp.ok) throw new Error(String(resp.status));
    const { corrections } = (await resp.json()) as { corrections: Correction[] };
    if (!corrections.length) {
      const p = document.createElement("p");
      p.textContent = "Nothing yet. When we put something right, it’s listed here with the date.";
      el.replaceChildren(p);
      return;
    }
    const ol = document.createElement("ol");
    ol.className = "corrections-list";
    for (const c of corrections) {
      const li = document.createElement("li");
      const when = document.createElement("time");
      when.dateTime = c.date;
      when.textContent = fmtDate(c.date);
      const what = document.createElement("strong");
      what.textContent = c.kind === "withdrawn" ? "Briefing withdrawn" : "Correction";
      const body = document.createElement("p");
      body.textContent = (c.question ? `“${c.question}”. ` : "") + c.note;
      li.append(when, " ", what, body);
      ol.append(li);
    }
    el.replaceChildren(ol);
  } catch {
    el.textContent = "The list of corrections did not load. Reload the page to try again.";
  }
}

const correctionsEl = document.getElementById("corrections-live");
if (correctionsEl) void showCorrections(correctionsEl);

const reportForm = document.getElementById("report-form") as HTMLFormElement | null;

function presetReport(form: HTMLFormElement, search: string) {
  const params = new URLSearchParams(search);
  const asked = (params.get("kind") ?? "").toLowerCase();
  if (asked === "statement") {
    window.location.replace(`${NAMED_PAGE}#statement-form`);
    return;
  }
  // "A statement in your own words" is one of the family's five choices, but statements have their own form (the
  // sender's identity is checked): choosing it shows the way there in place of this form's fields
  const statementNote = document.getElementById("report-statement");
  // "A complaint about how we handle your information" says what happens next (the family glossary's hint)
  const complaintNote = document.getElementById("report-complaint");
  const showKind = () => {
    const chosen = form.querySelector<HTMLInputElement>("input[name=kind]:checked")?.value;
    const statement = chosen === "statement";
    for (const el of Array.from(form.children) as HTMLElement[]) {
      if (el.tagName === "FIELDSET") continue;
      if (el === complaintNote) el.hidden = chosen !== "data-protection";
      else if (el === statementNote) el.hidden = !statement;
      else if (el.id !== "report-error") el.hidden = statement;
      else if (statement) el.hidden = true;
    }
  };
  for (const radio of form.querySelectorAll<HTMLInputElement>("input[name=kind]")) radio.addEventListener("change", showKind);
  const kind = KIND_ALIASES[asked];
  const radio = kind ? form.querySelector<HTMLInputElement>(`input[name=kind][value="${kind}"]`) : null;
  if (radio) radio.checked = true;
  showKind(); // also when the browser restores a choice made before the page was reloaded
  const page = params.get("page");
  const address = form.querySelector<HTMLInputElement>("input[name=briefing]");
  if (page && address && !address.value && /^(\/|https:\/\/(www\.)?wherempsstand\.com\/)/.test(page))
    address.value = page.startsWith("/") ? `https://wherempsstand.com${page}` : page;
}
if (reportForm) presetReport(reportForm, window.location.search);

reportForm?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = new FormData(reportForm);
  if (data.get("kind") === "statement") return; // statements go through their own form, which the page points to
  const errorEl = document.getElementById("report-error")!;
  const message = String(data.get("message") ?? "").trim();
  if (message.length < 10) {
    errorEl.textContent = "Please say what is wrong, in a few words."; // the family's wording
    errorEl.hidden = false;
    return;
  }
  const address = String(data.get("briefing") ?? "").trim();
  const briefing = address.match(/\/b\/([a-km-z2-9]{10})/)?.[1] ?? null;
  const button = reportForm.querySelector("button[type=submit]") as HTMLButtonElement;
  button.disabled = true;
  try {
    const resp = await fetch("/api/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        kind: data.get("kind"),
        message,
        briefing_id: briefing,
        page: briefing ? null : address || null,
        contact: String(data.get("contact") ?? "").trim() || null,
        website: String(data.get("website") ?? ""),
      }),
    });
    if (!resp.ok) {
      const detail = (await resp.json().catch(() => ({}))).detail;
      throw new Error(typeof detail === "string" ? detail : "failed");
    }
    reportForm.hidden = true;
    document.getElementById("report-sent")!.hidden = false;
    reportSent();
  } catch (err) {
    errorEl.textContent =
      err instanceof Error && err.message !== "failed"
        ? err.message
        : "The report could not be sent. Please try again, or email admin@wherempsstand.com.";
    errorEl.hidden = false;
    button.disabled = false;
  }
});

// If you're named: a statement in someone's own words

const statementForm = document.getElementById("statement-form") as HTMLFormElement | null;

if (statementForm) {
  const text = statementForm.querySelector<HTMLTextAreaElement>("textarea[name=text]")!;
  const count = document.getElementById("statement-count")!;
  const showCount = () => {
    const n = wordCount(text.value);
    count.textContent = n > MAX_WORDS ? `${n} words: ${n - MAX_WORDS} over the limit of ${MAX_WORDS}` : `${n} of ${MAX_WORDS} words`;
    count.classList.toggle("over", n > MAX_WORDS);
  };
  text.addEventListener("input", showCount);
  showCount();
  const item = new URLSearchParams(window.location.search).get("item");
  const itemInput = statementForm.querySelector<HTMLInputElement>("input[name=item]")!;
  if (item && /^\/[\w/-]+$/.test(item)) itemInput.value = `https://wherempsstand.com${item}`;

  statementForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = new FormData(statementForm);
    const field = (name: string) => String(data.get(name) ?? "");
    const errorEl = document.getElementById("statement-error")!;
    const body = {
      name: field("name").trim(),
      role: field("role").trim(),
      item: field("item").trim(),
      text: field("text"),
      link: field("link").trim(),
      email: field("email").trim(),
    };
    const problem = statementProblem(body);
    if (problem) {
      errorEl.textContent = problem;
      errorEl.hidden = false;
      return;
    }
    errorEl.hidden = true;
    const button = statementForm.querySelector("button[type=submit]") as HTMLButtonElement;
    button.disabled = true;
    try {
      const resp = await fetch("/api/statements", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, link: body.link || null, website: field("website") }),
      });
      if (!resp.ok) {
        const detail = (await resp.json().catch(() => ({}))).detail;
        throw new Error(typeof detail === "string" ? detail : "failed");
      }
      statementForm.hidden = true;
      reportSent();
      const sent = document.getElementById("statement-sent")!;
      sent.hidden = false;
      sent.focus();
    } catch (err) {
      errorEl.textContent =
        err instanceof Error && err.message !== "failed"
          ? err.message
          : "The statement could not be sent. Please try again, or email admin@wherempsstand.com.";
      errorEl.hidden = false;
      button.disabled = false;
    }
  });
}

// statements about the item a page shows (a debate, a bill, a group), at the end of its main content
void showStatementsForPage(document.getElementById("main"));
