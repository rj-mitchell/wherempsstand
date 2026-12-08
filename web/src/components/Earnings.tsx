// An MP's outside earnings in the last 12 months, from the register (docs/DECISIONS.md, 95): the total, what it
// counts, and every entry the site could not read, in the register's own words. A plain figure: no ranking.
import { fmtDate } from "../render";

export interface UnreadEntry {
  entry: number | null;
  role: string;
  text: string;
  why: string;
}

export interface MemberEarnings {
  read_on: string;
  from: string;
  to: string;
  definition: string;
  source: string;
  total: number;
  payments: number;
  expected: number;
  unread: UnreadEntry[];
  official: string | null;
}

const pounds = (n: number) => `£${Math.round(n).toLocaleString("en-GB")}`;
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);

export function EarningsSection({ e }: { e: MemberEarnings }) {
  return (
    <section aria-labelledby="h-earnings">
      <h2 id="h-earnings">Outside earnings in the last 12 months</h2>
      <p>
        <strong>{pounds(e.total)}</strong> registered as received for employment and earnings outside Parliament from{" "}
        {fmtDate(e.from)} to {fmtDate(e.to)}
        {e.payments > 0 &&
          `, from ${e.payments.toLocaleString("en-GB")} ${plural(e.payments, "payment or ongoing arrangement", "payments or ongoing arrangements")}`}
        .
      </p>
      {e.unread.length > 0 && (
        <>
          <p>
            {e.unread.length} {plural(e.unread.length, "entry", "entries")} could not be read, so{" "}
            {plural(e.unread.length, "is", "are")} not in the total:
          </p>
          <ul>
            {e.unread.map((u, i) => (
              <li key={`${u.entry ?? i}`}>
                {u.role}: “{u.text}” <span className="muted small">({u.why})</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {e.expected > 0 && (
        <p className="small">
          {e.expected} {plural(e.expected, "payment", "payments")} listed as expected but not yet received{" "}
          {plural(e.expected, "is", "are")} not counted.
        </p>
      )}
      <p className="small">{e.definition}</p>
      <p className="small muted">
        Read from the register on {fmtDate(e.read_on)}. {e.source} A registered interest is a declaration, not a
        finding of wrongdoing.
      </p>
      <p className="small">
        {e.official && (
          <>
            <a href={e.official}>The entries on the UK Parliament website</a>.{" "}
          </>
        )}
        <a href="/interests">Every MP’s total, and by party</a>.
      </p>
    </section>
  );
}
