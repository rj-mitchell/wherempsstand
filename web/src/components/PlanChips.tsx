import { useState } from "react";
import { AGE_BAND_LABEL, GENDER_LABEL, MAJORITY_LABEL, runnerUpName, TENURE_LABEL } from "../people";
import { fmtDate } from "../render";
import type { Meta, Plan } from "../types";

interface Props {
  plan: Plan;
  meta: Meta | null;
  onRerun: (plan: Plan) => void;
  busy: boolean;
}

const OFFICE_LABEL: Record<string, string> = {
  gov: "Government ministers",
  shadow: "Shadow ministers",
  chair: "Committee chairs",
  backbench: "Backbenchers",
};

const AGE_BANDS = ["under-40", "40-54", "55-69", "70-plus"];
const GROUP_LABEL: Record<string, string> = {
  role: "Role and seat type",
  gender: "Gender",
  age: "Age on the day",
  tenure: "First term or re-elected",
  majority: "Majority (marginal or safe)",
  runner_up: "Party that came second in their seat",
  group: "Party group or caucus",
};
const MAJORITY_BANDS = ["marginal", "middle", "safe"];
const SEAT_TYPES = ["city", "town", "rural"];
const SEAT_TYPE_LABEL: Record<string, string> = { city: "City seats", town: "Town seats", rural: "Rural seats" };

type ChipDef = { key: string; label: string; remove: (p: Plan) => Plan };

export function chipsFor(plan: Plan, meta: Meta | null): ChipDef[] {
  const f = plan.filters;
  const without = (field: keyof Plan["filters"], value: string) => (p: Plan) => ({
    ...p,
    filters: { ...p.filters, [field]: ((p.filters[field] as string[] | undefined) ?? []).filter((v) => v !== value) },
  });
  const chips: ChipDef[] = [];
  if (f.date_from) chips.push({ key: "from", label: `From ${fmtDate(f.date_from)}`, remove: (p) => ({ ...p, filters: { ...p.filters, date_from: null } }) });
  if (f.date_to) chips.push({ key: "to", label: `To ${fmtDate(f.date_to)}`, remove: (p) => ({ ...p, filters: { ...p.filters, date_to: null } }) });
  f.houses.forEach((h) => chips.push({ key: `h-${h}`, label: h === "lords" ? "House of Lords" : "House of Commons", remove: without("houses", h) }));
  f.regions.forEach((r) => chips.push({ key: `r-${r}`, label: `MPs in ${r}`, remove: without("regions", r) }));
  f.parties.forEach((x) =>
    chips.push({ key: `p-${x}`, label: meta?.parties.find((p) => p.id === x)?.name ?? x, remove: without("parties", x) }),
  );
  f.offices.forEach((o) => chips.push({ key: `o-${o}`, label: OFFICE_LABEL[o] ?? o, remove: without("offices", o) }));
  (f.genders ?? []).forEach((g) => chips.push({ key: `g-${g}`, label: GENDER_LABEL[g] ?? g, remove: without("genders", g) }));
  (f.age_bands ?? []).forEach((b) =>
    chips.push({ key: `a-${b}`, label: `Aged ${(AGE_BAND_LABEL[b] ?? b).toLowerCase()} on the day`, remove: without("age_bands", b) }),
  );
  (f.tenure ?? []).forEach((t) => chips.push({ key: `t-${t}`, label: TENURE_LABEL[t] ?? t, remove: without("tenure", t) }));
  (f.majority_bands ?? []).forEach((b) =>
    chips.push({ key: `m-${b}`, label: `Majority: ${(MAJORITY_LABEL[b] ?? b).toLowerCase()}`, remove: without("majority_bands", b) }),
  );
  (f.seat_types ?? []).forEach((t) =>
    chips.push({ key: `st-${t}`, label: `MPs for ${(SEAT_TYPE_LABEL[t] ?? t).toLowerCase()}`, remove: without("seat_types", t) }),
  );
  // the fact only: which party came second at the election before they spoke, never a judgement about the next one
  (f.runner_up_parties ?? []).forEach((x) =>
    chips.push({
      key: `ru-${x}`,
      label: `Seats where ${runnerUpName(x, meta?.parties.find((p) => p.id === x)?.name)} came second (last election before they spoke)`,
      remove: without("runner_up_parties", x),
    }),
  );
  // membership on published evidence only: the chip says so
  (f.groups ?? []).forEach((x) =>
    chips.push({
      key: `pg-${x}`,
      label: `Members of ${meta?.party_groups?.find((g) => g.id === x)?.named ?? x} (on published evidence)`,
      remove: without("groups", x),
    }),
  );
  if (plan.group_by && plan.group_by !== "role")
    chips.push({ key: "group", label: `Grouped by ${GROUP_LABEL[plan.group_by].toLowerCase()}`, remove: (p) => ({ ...p, group_by: "role" }) });
  plan.speakers.forEach((s) =>
    chips.push({
      key: `s-${s.person_id}`,
      label: `Speaker: ${s.name}`,
      remove: (p) => ({
        ...p,
        speakers: p.speakers.filter((x) => x.person_id !== s.person_id),
        filters: { ...p.filters, person_ids: p.filters.person_ids.filter((x) => x !== s.person_id) },
      }),
    }),
  );
  plan.portfolios.forEach((x) =>
    chips.push({
      key: `b-${x}`,
      label: `Boost: ${meta?.portfolios[x]?.split(":")[0] ?? x}`,
      remove: (p) => ({ ...p, portfolios: p.portfolios.filter((v) => v !== x) }),
    }),
  );
  return chips;
}

export function PlanChips({ plan, meta, onRerun, busy }: Props) {
  const [draft, setDraft] = useState<Plan>(plan);
  const [editing, setEditing] = useState(false);
  const chips = chipsFor(draft, meta);
  const changed = JSON.stringify(draft) !== JSON.stringify(plan);

  return (
    <div className="plan" aria-label="Search filters used">
      <div className="plan-head">
        <span className="muted small">{plan.interpretation || "Filters"}</span>
        <button type="button" className="link small" onClick={() => setEditing(!editing)}>
          {editing ? "Close" : "Edit filters"}
        </button>
      </div>
      {plan.see && plan.see.length > 0 && (
        <ul className="plan-see small">
          {plan.see.map((x) => (
            <li key={x.path}>
              <a href={x.path}>{x.text}</a>
            </li>
          ))}
        </ul>
      )}
      <ul className="filter-tags">
        <li className="filter-tag search-text" title="Words used for retrieval">
          “{draft.search_text}”
        </li>
        {chips.map((c) => (
          <li key={c.key} className="filter-tag">
            {c.label}
            <button type="button" aria-label={`Remove ${c.label}`} onClick={() => setDraft(c.remove(draft))}>
              ×
            </button>
          </li>
        ))}
        {plan.unresolved_speakers.length > 0 && (
          <li className="filter-tag warn">No member found for: {plan.unresolved_speakers.join(", ")}</li>
        )}
      </ul>
      {editing && <PlanEditor draft={draft} meta={meta} onChange={setDraft} />}
      {(changed || editing) && (
        <button type="button" className="wts-button wts-button--secondary" disabled={busy} onClick={() => onRerun(draft)}>
          Re-run with these filters
        </button>
      )}
    </div>
  );
}

function PlanEditor({ draft, meta, onChange }: { draft: Plan; meta: Meta | null; onChange: (p: Plan) => void }) {
  const f = draft.filters;
  const setF = (patch: Partial<Plan["filters"]>) => onChange({ ...draft, filters: { ...f, ...patch } });
  const toggle = (
    field: "houses" | "offices" | "regions" | "genders" | "age_bands" | "tenure" | "majority_bands" | "seat_types",
    value: string,
  ) => {
    const current = f[field] ?? [];
    setF({ [field]: current.includes(value) ? current.filter((v) => v !== value) : [...current, value] });
  };
  return (
    <div className="plan-editor">
      <label>
        Search words
        <input value={draft.search_text} onChange={(e) => onChange({ ...draft, search_text: e.target.value })} className="wts-field" />
      </label>
      <div className="row">
        <label>
          From
          <input type="date" value={f.date_from ?? ""} onChange={(e) => setF({ date_from: e.target.value || null })} className="wts-field" />
        </label>
        <label>
          To
          <input type="date" value={f.date_to ?? ""} onChange={(e) => setF({ date_to: e.target.value || null })} className="wts-field" />
        </label>
      </div>
      <fieldset>
        <legend>House</legend>
        {["commons", "lords"].map((h) => (
          <label key={h}>
            <input type="checkbox" checked={f.houses.includes(h)} onChange={() => toggle("houses", h)} />
            {h === "commons" ? "Commons" : "Lords"}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Speaker role</legend>
        {Object.entries(OFFICE_LABEL).map(([k, v]) => (
          <label key={k}>
            <input type="checkbox" checked={f.offices.includes(k)} onChange={() => toggle("offices", k)} />
            {v}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Gender (as recorded by Parliament)</legend>
        {["F", "M"].map((g) => (
          <label key={g}>
            <input type="checkbox" checked={(f.genders ?? []).includes(g)} onChange={() => toggle("genders", g)} />
            {GENDER_LABEL[g]}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Age on the day they spoke</legend>
        {AGE_BANDS.map((b) => (
          <label key={b}>
            <input type="checkbox" checked={(f.age_bands ?? []).includes(b)} onChange={() => toggle("age_bands", b)} />
            {AGE_BAND_LABEL[b]}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>MPs: first term or re-elected</legend>
        {["first-term", "returning"].map((t) => (
          <label key={t}>
            <input type="checkbox" checked={(f.tenure ?? []).includes(t)} onChange={() => toggle("tenure", t)} />
            {TENURE_LABEL[t]}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>MPs’ majority at the time</legend>
        {MAJORITY_BANDS.map((b) => (
          <label key={b}>
            <input type="checkbox" checked={(f.majority_bands ?? []).includes(b)} onChange={() => toggle("majority_bands", b)} />
            {MAJORITY_LABEL[b]}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>MPs’ seats</legend>
        {SEAT_TYPES.map((t) => (
          <label key={t}>
            <input type="checkbox" checked={(f.seat_types ?? []).includes(t)} onChange={() => toggle("seat_types", t)} />
            {SEAT_TYPE_LABEL[t]}
          </label>
        ))}
      </fieldset>
      <label>
        Party that came second in the MP’s seat (at the last election before they spoke)
        <select
          multiple
          value={f.runner_up_parties ?? []}
          onChange={(e) => setF({ runner_up_parties: Array.from(e.target.selectedOptions).map((o) => o.value) })}
         className="wts-field">
          {(meta?.parties ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </label>
      {(meta?.party_groups ?? []).length > 0 && (
        <label>
          Party group or caucus (members on published evidence for the Parliament they spoke in)
          <select
            multiple
            value={f.groups ?? []}
            onChange={(e) => setF({ groups: Array.from(e.target.selectedOptions).map((o) => o.value) })}
           className="wts-field">
            {(meta?.party_groups ?? []).map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <fieldset>
        <legend>Group speakers by</legend>
        {Object.entries(GROUP_LABEL).map(([k, v]) => (
          <label key={k}>
            <input
              type="radio"
              name="group_by"
              checked={(draft.group_by ?? "role") === k}
              onChange={() => onChange({ ...draft, group_by: k as Plan["group_by"] })}
            />
            {v}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>MPs’ region (Commons only)</legend>
        <div className="grid">
          {(meta?.regions ?? []).map((r) => (
            <label key={r}>
              <input type="checkbox" checked={f.regions.includes(r)} onChange={() => toggle("regions", r)} />
              {r}
            </label>
          ))}
        </div>
      </fieldset>
      <label>
        Party
        <select
          multiple
          value={f.parties}
          onChange={(e) => setF({ parties: Array.from(e.target.selectedOptions).map((o) => o.value) })}
         className="wts-field">
          {(meta?.parties ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
