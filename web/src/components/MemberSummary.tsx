import { fmtDate } from "../render";

export interface Summary {
  briefing_id: string;
  path: string;
  text: string;
  prepared_at: string;
  records_up_to: string | null;
}

/** A sitting MP's summary: the opening of a checked briefing on what they have raised since the general election,
 * written by hand for every sitting MP (decision 51), and the briefing in full at its own address. The server
 * writes the same into the page (plaintext.py, member_summary_text). */
export function MemberSummary({ name, summary }: { name: string; summary: Summary }) {
  return (
    <section aria-labelledby="h-summary" className="member-summary">
      <h2 id="h-summary">Since the 2024 election</h2>
      <p>{summary.text}</p>
      <p className="muted small">
        A summary written by AI from {name}’s own words in Hansard, with every citation checked. Prepared on{" "}
        {fmtDate(summary.prepared_at.slice(0, 10))}
        {summary.records_up_to && `, from the record up to ${fmtDate(summary.records_up_to)}`}.{" "}
        <a href={summary.path}>Read the checked briefing</a>.
      </p>
    </section>
  );
}
