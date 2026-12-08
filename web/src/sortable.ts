/** Tables the server marks `data-sortable` (the Lords' counts by session, the register's earnings totals): each
 * column heading with a `data-sort-type` becomes a button that sorts the rows by that column, and says how they are
 * sorted with `aria-sort`. A cell's `data-sort` is the value sorted on, where its text is not (a count with a note,
 * a name with a title); without scripts the table stays in the server's order. */

type Direction = "ascending" | "descending";

function value(row: HTMLTableRowElement, column: number, numeric: boolean): string | number {
  const cell = row.cells[column];
  const raw = cell?.dataset.sort ?? cell?.textContent ?? "";
  if (!numeric) return raw.trim().toLocaleLowerCase("en-GB");
  const n = Number(raw.replace(/[^\d.-]/g, ""));
  return Number.isFinite(n) ? n : -1;
}

export function sortTable(table: HTMLTableElement, column: number, direction: Direction): void {
  const body = table.tBodies[0];
  const heads = Array.from(table.tHead?.rows[0]?.cells ?? []);
  const numeric = heads[column]?.dataset.sortType === "number";
  const rows = Array.from(body?.rows ?? []);
  const sign = direction === "ascending" ? 1 : -1;
  rows.sort((a, b) => {
    const x = value(a, column, numeric);
    const y = value(b, column, numeric);
    const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "en-GB");
    // ties keep the first column's order (names), so the same sort always gives the same table
    return order * sign || value(a, 0, false).toString().localeCompare(value(b, 0, false).toString(), "en-GB");
  });
  body?.append(...rows);
  heads.forEach((th, i) => {
    if (i === column) th.setAttribute("aria-sort", direction);
    else th.removeAttribute("aria-sort");
  });
}

export function setUpSortable(root: ParentNode = document): void {
  for (const table of root.querySelectorAll<HTMLTableElement>("table[data-sortable]")) {
    const heads = Array.from(table.tHead?.rows[0]?.cells ?? []);
    heads.forEach((th, column) => {
      if (!th.dataset.sortType || th.querySelector("button")) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "sort-button";
      button.append(...Array.from(th.childNodes));
      th.append(button);
      button.addEventListener("click", () => {
        const now = th.getAttribute("aria-sort");
        // a count is first sorted from the most, a name or party from A
        const first: Direction = th.dataset.sortType === "number" ? "descending" : "ascending";
        const next: Direction = now === first ? (first === "ascending" ? "descending" : "ascending") : first;
        sortTable(table, column, next);
      });
    });
  }
}
