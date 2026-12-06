/**
 * The Where They Stand family kit, for the parts React draws. The kit's files are in public/family/, copied in by the
 * kit's sync.mjs and never edited here; the static pages include the same partials at build time (vite.config.ts),
 * so the home page and the static pages show exactly the same endorsement and footer shelf. See docs/DESIGN.md,
 * "The family kit".
 */
import endorsement from "../public/family/endorsement.html?raw";
import footer from "../public/family/footer.html?raw";
import phase from "../public/family/phase.html?raw";
import shelf from "../public/family/shelf.html?raw";
import notices from "../partials/notices.html?raw";

/** The kit's footer.html with the site's licence sentence in the place it leaves for it, as vite.config.ts puts it
 *  in the static pages. */
const foot = footer.replace("<!-- wts:notices -->", notices.trim());

export const FAMILY = { endorsement, shelf, footer: foot, phase };

/** "Measurement choices", while the page measures (hansard/api/measure.py adds the same line to the static pages):
 *  a second line of notices after the first, since it is not one of the six footer links. */
export const MEASUREMENT_CHOICES =
  '<p class="wts-foot__notices"><a href="/privacy#measurement" data-wts-measure-open>Measurement choices</a></p>';

/** The footer under the shelf, with "Measurement choices" after the notices while the page measures. */
export function familyFooter(measuring: boolean): string {
  if (!measuring) return FAMILY.footer;
  const end = FAMILY.footer.indexOf("</p>", FAMILY.footer.indexOf('class="wts-foot__notices"')) + "</p>".length;
  return `${FAMILY.footer.slice(0, end)}\n    ${MEASUREMENT_CHOICES}${FAMILY.footer.slice(end)}`;
}

/** A sister site as the footer shelf shows it: its name, address and spine (an SVG in its cloth). */
export interface Sister {
  id: string;
  name: string;
  url: string;
  spine: string;
}

const BOOK =
  /<a class="wts-book" href="([^"]+)"[^>]*>(<svg class="wts-spine wts-cloth--([\w-]+)"[\s\S]*?<\/svg>)<span class="wts-book__name">([^<]+)<\/span>/g;

/** Every project on the shelf, in the shelf's order (this site included). */
export const PROJECTS: Sister[] = [...shelf.matchAll(BOOK)].map((m) => ({
  url: m[1],
  spine: m[2],
  id: m[3],
  name: m[4].replace(/&amp;/g, "&"),
}));

export function sister(id: string): Sister | undefined {
  return PROJECTS.find((p) => p.id === id);
}
