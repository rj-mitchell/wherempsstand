import type { ReactNode } from "react";
import { FamilyFoot, FamilyShelf } from "./Family";

/** The footer every page shows (partials/footer.html is the same for the static pages): the family shelf, then the
 *  kit's footer, with the site's links, the independence line and the licence sentence (and "Measurement choices"
 *  while the page measures: hansard/api/measure.py). */
export function SiteFooter({ children }: { children?: ReactNode }) {
  return (
    <footer className="footer">
      <FamilyShelf />
      <FamilyFoot />
      {children}
    </footer>
  );
}
