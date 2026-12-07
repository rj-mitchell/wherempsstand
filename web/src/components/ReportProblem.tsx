import { useId, useState } from "react";
import { api, ApiError, type ReportInput } from "../api";
import { reportSent } from "../measure";

// the routes of the charity's impartiality policy, section 7.1, by their names in the family glossary
const KINDS: { value: ReportInput["kind"]; label: string }[] = [
  { value: "correction", label: "An error: a fact, quotation, label or grouping in this briefing is wrong" },
  { value: "complaint", label: "An unfair description: the record is right, but the briefing isn’t fair" },
  { value: "general", label: "Something else" },
];

/** Report a problem with a briefing. Reports are private; corrections are listed publicly on /corrections. */
export function ReportProblem({ briefingId }: { briefingId?: string }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<ReportInput["kind"]>("correction");
  const [message, setMessage] = useState("");
  const [contact, setContact] = useState("");
  const [website, setWebsite] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  if (state === "sent") {
    return (
      <p className="report-sent muted small" role="status">
        Thank you. We have your report. Every report is read by a person, and spotting mistakes is how the record
        stays right. {contact ? "We’ll reply if we need to. " : ""}Corrections are listed on the{" "}
        <a href="/corrections">Corrections page</a>.
      </p>
    );
  }
  if (!open) {
    return (
      <button type="button" className="link small report-open wts-noprint" onClick={() => setOpen(true)}>
        Report a problem
      </button>
    );
  }
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (message.trim().length < 10) {
      setError("Please say what is wrong, in a few words."); // the family's wording
      return;
    }
    setState("sending");
    try {
      await api.report({ kind, message, briefing_id: briefingId ?? null, contact: contact || null, website });
      reportSent();
      setState("sent");
    } catch (err) {
      setState("idle");
      setError(err instanceof ApiError ? err.message : "The report could not be sent. Please try again.");
    }
  };
  return (
    <form className="report-form" onSubmit={submit} aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>Report a problem</h2>
      <fieldset>
        <legend className="wts-label">What is wrong?</legend>
        {KINDS.map((k) => (
          <label key={k.value} className="wts-choice">
            <input type="radio" name={`${id}-kind`} checked={kind === k.value} onChange={() => setKind(k.value)} />
            {k.label}
          </label>
        ))}
      </fieldset>
      <p className="muted small">
        Named in this briefing? You can also <a href={`/named${briefingId ? `?item=/b/${briefingId}` : ""}#statement-form`}>
          add a statement in your own words
        </a>{" "}
        beside it.
      </p>
      <label>
        <span className="wts-label">Details</span>
        <textarea
          className="wts-field"
          required
          minLength={10}
          maxLength={4000}
          rows={4}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder="For example, which statement is wrong and what the record says."
        />
      </label>
      <label>
        <span className="wts-label">Your email (optional, only so we can reply)</span>
        <input type="email" maxLength={200} autoComplete="email" value={contact} onChange={(e) => setContact(e.target.value)} className="wts-field" />
      </label>
      <label className="trap" aria-hidden="true">
        Leave this empty
        <input tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" className="wts-button wts-button--secondary" disabled={state === "sending"}>
          {state === "sending" ? "Sending…" : "Send report"}
        </button>
        <button type="button" className="link small" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
      <p className="muted small">
        Reports are private. Your email is deleted once the report is dealt with. See the{" "}
        <a href="/privacy">privacy notice</a>.
      </p>
    </form>
  );
}
