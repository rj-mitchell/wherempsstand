import { describe, expect, it } from "vitest";
import { setUpSortable } from "../sortable";

const TABLE = `<table data-sortable><thead><tr>
  <th scope="col" aria-sort="ascending" data-sort-type="text">Member</th>
  <th scope="col" data-sort-type="number">Votes</th>
  <th scope="col">Note</th></tr></thead><tbody>
  <tr><th scope="row" data-sort="Baroness A">Baroness A</th><td data-sort="12">12</td><td>x</td></tr>
  <tr><th scope="row" data-sort="Lord C">Lord C</th><td data-sort="-1">not in the record</td><td>y</td></tr>
  <tr><th scope="row" data-sort="Lord B">Lord B</th><td data-sort="1,204">1,204 <span>from 1 May</span></td><td>z</td></tr>
</tbody></table>`;

const names = (t: HTMLTableElement) => Array.from(t.tBodies[0]!.rows).map((r) => r.cells[0]!.textContent);

describe("sortable tables", () => {
  it("makes each marked heading a button that sorts by its column and says how", () => {
    document.body.innerHTML = TABLE;
    setUpSortable(document);
    const table = document.querySelector("table")!;
    const [member, votes, note] = Array.from(table.tHead!.rows[0]!.cells);
    expect(note!.querySelector("button")).toBeNull(); // not marked: not sortable
    votes!.querySelector("button")!.click();
    expect(names(table)).toEqual(["Lord B", "Baroness A", "Lord C"]); // a count is first sorted from the most
    expect(votes!.getAttribute("aria-sort")).toBe("descending");
    expect(member!.hasAttribute("aria-sort")).toBe(false);
    votes!.querySelector("button")!.click();
    expect(names(table)).toEqual(["Lord C", "Baroness A", "Lord B"]);
    expect(votes!.getAttribute("aria-sort")).toBe("ascending");
    member!.querySelector("button")!.click();
    expect(names(table)).toEqual(["Baroness A", "Lord B", "Lord C"]);
    expect(member!.querySelector("button")!.textContent).toBe("Member"); // the heading's words, now in its button
    setUpSortable(document); // a second call adds nothing
    expect(member!.querySelectorAll("button")).toHaveLength(1);
  });
});
