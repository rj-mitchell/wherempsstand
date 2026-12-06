# Design

The visual design of Where MPs Stand, which follows version 2.8.0 of the Where They Stand family kit (decisions 54, 55, 56, 63 and 65).
The site's own styles are in `web/src/styles.css`; the kit's shared tokens, fonts, page, controls, header, footer and
briefing parts are in `web/public/family/`.

## Layout

- White pages and no grey boxes (kit 2.8.0; decision 65): blocks are set apart by space, a rule above them, a thin
  edge for a passage of the record, or the kit's panel, a book's spine down its left edge (`wts-panel`, on the home
  page's proof). Only a warning, an error or a success keeps a tint. Type is large: the kit's headings, its lede, and
  on the home page one display heading (`wts-display`).
- The family's header (the kit's `wts-masthead`, `wts-nav` and phase tag, since kit 2.8.0; decision 52): a solid band
  of Commons green across the top of every page, holding the site's mark, its name, the family endorsement and the
  menu in white (the mark and the name both link to the home page, and only the name is met by Tab and screen
  readers; decision 56), with the kit's phase tag beside the name ("Beta", linking to the report form; its words for
  a screen reader are the glossary's "Beta. This site is still being improved. Report a problem"). The menu is Ask, This
  week and three drop-downs (People, Parliaments, Explore), at 17px on a computer and 16px on a phone, where it is
  one line under the name from 360px wide and wraps to a second line on narrower screens. The kit sets the sizes,
  the gaps, the current page's mark and the phone layout. The site's stylesheet adds only the drop-downs: each is a
  `<details>` with its list as a panel under the name, closed by Escape, a click elsewhere or another menu opening
  (`web/src/navMore.ts`), and the menu a page is in is marked as the kit marks the current page.
- Every part of a page lines up to one column, the same width as the header band and the footer (the kit's 72rem
  with its gutter). Running text is held to the kit's reading width (`--measure` is `--wts-reading`, 46rem), left-aligned; panels, tables,
  grids and lists of sources use the full column.
- Nearly square corners: panels have none (`--radius` is 0), and buttons, fields, tags and citation numbers have a
  small radius (`--radius-small`, 3px).
- On the home page the question box has the latest week's most discussed debates beside it from 56rem (the kit's
  `wts-ask-live` and `wts-live`, put in by the server as it sends the page: `src/hansard/api/live.py`), and above it
  on a phone. Then the proof of the checking on the kit's panel: the family's line on how briefings are written, the
  pair (a sentence of a real briefing beside the passage it quotes), the kit's line "Every quotation is checked word
  for word against the record before you see it." with "How it's checked", and the fold-out; then the example
  questions beside other ways in. Under a briefing
  the question box is pinned to the foot of the screen.
- One marker for every fold-out (`<details>`): a triangle in the accent colour that turns down when it is open (the
  turn is animated only for people who have not asked for reduced motion). The header's menus and the Export menu
  keep their ▾ (the header's is drawn, not a character, so that it is the same width with any fonts).
- Colour only where it carries meaning: the House, a citation, a warning.

The site's mark is the bound record, open: handwriting and a pen on the left page, the same words found by search on
the right, under a magnifying glass. It is drawn in `web/public/icon.svg`, `web/partials/seal.html` and
`web/src/components/Mark.tsx`, which are kept the same by hand.

## Colour and type

| Token (`styles.css`) | Use | Value |
|---|---|---|
| `--paper`, `--panel`, `--ink` | Page, panels and text | The kit's white page, light grey panel and near-black ink by day; its dark equivalents by night |
| `--band`, `--cloth-commons` | The header band, Commons source numbers | The kit's Commons green, `#1D4535` (`#2F7056` in dark mode) |
| `--commons` (also `--accent`) | The Commons, links, focus rings, primary buttons | The kit's Commons green text colour, `#1D4535` (`#93C9AC` in dark mode) |
| `--lords`, `--cloth-lords` | The Lords | Lords red, `oklch(43% 0.13 24)` light, `oklch(75% 0.11 22)` dark |
| `--warn`, `--danger` | Warnings, errors | Amber and red, always with words (a briefing's marks use the kit's `--wts-warn`) |

The House decides the colour: green for the Commons and red for the Lords, as on the bound volumes and the benches.
These describe the Houses, not a side in any vote. Each source's number is set on its House's colour.

Votes have no colour. Every vote is shown in words and numbers ("Voted Aye", "Ayes 312, Noes 198", a table of each
party's ayes and noes), and nothing is green for aye or red for no, which would imply that one way is right. If
votes are ever drawn as marks, they should use the family's neutral marks, as Where Councils Stand and Where
Countries Stand do: filled for aye, outlined for no, hatched for abstained, always beside the word.

Charts draw each series with a different marker shape as well as a colour, so they can be read without colour.

Headings are in Source Serif 4 and everything else in Source Sans 3, both under the SIL Open Font Licence and both
served from the site itself by the kit's `fonts.css`, the same files as on every Where They Stand site (since kit
2.5.0; before, the site carried its own copy of Source Serif 4 with the optical-size axis). Nothing is loaded from
Google. Labels and headings are in sentence case at normal letter spacing.

Dark mode follows the system setting. The CSS uses logical properties, colour tokens that hold both the light and
dark values (`light-dark()`), the kit's fluid type scale (the site's `--step-*` and `--space-*` name the kit's
sizes), hover styles only where a mouse is present,
visible focus rings, animation only for people who have not asked for reduced motion, a print stylesheet that opens
collapsed sources, and a forced-colours mode.

## The family kit

Where MPs Stand carries the same family elements as every Where They Stand site, from the charity's family kit,
copied into `web/public/family/` by the kit's `sync.mjs`:

- the header (new in kit 2.4.0): the band in the site's cloth (`--wts-band`), the mark, the name, the menu and the phase
  tag (`phase.html`, kit 2.8.0, which replaced the grey phase strip; `FamilyPhase` in the app), on the kit's classes
  in `web/partials/header.html` and `web/src/App.tsx` (Layout, above);
- the endorsement under the site's name in the header band: the site's spine and "A Where They Stand project",
  linking to wheretheystand.uk;
- the family shelf at the foot of every page: the charity, its status, wheretheystand.uk, the Donate page, and every
  project's spine with a link to each;
- the favicon, theme colour and link card: the site's open-book mark on its Commons green tile, and the theme
  colour `#1D4535`. The kit's `head.html` replaces the site's own icon links and theme colour, so there is one set;
  the kit's web manifest (`/family/site.webmanifest`) points at the same icons, and `/favicon.ico` and `/apple-touch-icon.png` are copies of the kit's.
  Every page without an image of its own shares the kit's link card (`/family/card.png`); a saved briefing and each
  topic page have their own ("Share cards", below);
- the kit's tokens, fonts and focus ring, and Source Serif 4 for headings through `class="wts-headings"` on `<body>`;
- since kit 2.5.0 (decision 54), the page and its controls: `wts-base wts-cloth--mps` on `<body>`, `wts-wrap` for the
  column, `wts-lede` for each page's opening sentence, `wts-skip`, `wts-visually-hidden`, `wts-button` (and
  `--secondary`), `wts-field`, `wts-label` and `wts-choice` on every form; the footer (`wts-foot`, from the kit's
  `footer.html`, with the site's licence paragraph from `web/partials/notices.html` in its notices slot); and the
  briefing's parts: the question box (`wts-ask`), the briefing and its record column (`wts-briefing`, 24rem), the
  source cards (`wts-sources`, `wts-source`), judgemental words (`wts-loaded`) and the run-up (`is-pending`);
- the kit's consent banner and Google tag loader, `measure.js`, and the hosts the content security policy adds for
  it, `measure-csp.json`, both unused while measurement for Google Ad Grants is off, as it ships (decision 50). On,
  the server adds `measure.js` to every page's head as it sends it, with "Measurement choices" after the footer's
  notices (`src/hansard/api/measure.py`; the React footer draws the same line when the page loads the script), and
  serves `web/privacy-measurement.html` at `/privacy`. The banner's styles are the kit's (`.wts-measure` in
  `family.css`). The pages mark each conversion with the kit's inert `data-wts-conversion` attributes: the end of a
  finished briefing (`p.ai-note`, with `data-wts-briefing`), each chip, source card and link to the record, the Word
  download and "Print or save as PDF", and the Donate links; a report or statement sent is said by the forms'
  scripts (`web/src/measure.ts`).

The kit's files are used as they are and never edited here. The static pages include them at build time
(`<!--#include family/shelf-->` in the partials, `web/vite.config.ts`), and the React pages read the same files
(`web/src/family.ts`), so the two cannot drift. A test (`web/src/__tests__/family.test.tsx`) checks the copy against
the hash in its `VERSION` file, and that every page carries the family elements; CI checks the kit version.

Since kit 2.9.0 (decision 73) the kit also words the six blocks every Where They Stand site's privacy notice shares:
"Data controller", the paragraph about Cloudflare, "Outside the UK", "Your rights", "Complaints" and, in the notice
used while measurement is on, "Measuring visits for Google's advertising grant". The kit's `sync.mjs --privacy
<folder>` writes them for this site into `web/partials/privacy/`: a `VERSION` with a hash of the rest,
`privacy.json` (the blocks as data, which this site does not read), five HTML files for today's notice, and
`measurement/` with six for the measurement version. `web/privacy.html` and `web/privacy-measurement.html` take each
block with a line such as `<!--#include privacy/rights-->` or `<!--#include privacy/measurement/rights-->`, put in at
build time by the same step (`withPartials` in `web/vite.config.ts`); the sections between the blocks are the
site's own. The folder is beside the site's other partials and not under `web/public/`, so the build reads it and
never copies it, and nothing in it has an address on the site: the measurement version is a draft until the charity
is registered, and says "charity number NNNNNNN". `web/src/__tests__/privacy.test.ts` checks the folder against the
hash in its `VERSION` and against the kit version of `web/public/family/`, and that each notice as built holds each
block once; `tests/test_measure.py` checks the same of the notice as served, and that a request for one of the
folder's files is not answered with it.

To update the kit, from a checkout of the charity's repository:

```bash
node <charity checkout>/family/kit/sync.mjs --site mps --out web/public/family --privacy web/partials/privacy
cp web/public/family/favicon.ico web/public/family/apple-touch-icon.png web/public/
```

Then raise the version in the `kit` job of `.github/workflows/ci.yml` in the same change. To check a copy without
writing anything, add `--check` to the first command.

## The briefing

A briefing looks and behaves as on the family's other briefing sites, in Commons green: the kit's `briefing.css`
(linked by the pages that show briefings or their marks: the app's page and the methodology) and the markup and words
of the charity's `family/BRIEFINGS.md`. The site adds only the layout around the kit's parts (`styles.css`, "A checked
briefing"). The parts are drawn in `web/src/components/AnswerView.tsx`, `CheckStrip.tsx`, `Record.tsx` and
`Wait.tsx`, and the text by `render.ts`, from the rules in `checked.ts` (decisions 45 to 47).

- The check strip at the top: "Checked against Hansard" and three counts in words (citations matched, quotations
  found word for word, sentences without a source), from the answer as shown. The counts are wts-core's
  `check_counts`; the web app counts the same way, and `web/src/__tests__/fixtures/briefings/counts.json` holds the two to the
  same answers. A count with something to check says "To check" and links to the first one. The full note, "How this
  briefing was checked", is at the end with the verifier's own counts.
- The text: the record's own words in the record's typeface on its highlight, with "✓ word for word"; a quotation not
  found word for word underlined and saying so; chips naming who said it, where and when after each cited passage;
  text with no source underlined in dots, the first tagged "No source". Every mark has words for screen readers, and
  each chip is named by its own words.
- The record: beside the text on wide screens (64rem and over), a sticky panel open on the first source cited,
  following the reader, with a line from the chosen chip to its passage; on narrower screens a bottom sheet. Either
  links to the official report and to the source panel with every detail of the source.
- Printing keeps the chips' numbers and the list of sources; the Word download puts the check summary first.

## The wait

While a briefing is prepared, the page shows its stages from the stream's events: the family's spines, the question
as read in large chips, the records found dealt as cards in the form of a Hansard column into a pile (down the side
on wide screens, along a shelf on phones), each marked "Cited" as the text cites it, and, when the briefing ends, the
strip's counts running up through the real results before the pile settles into the record panel. With reduced
motion the stages are the same, without movement. Nothing waits for an animation (decision 47).

## The home page

Under the question box, the kit's proof block (`wts-proof`): the three steps, a real sentence of the topic briefing on
the cost of living with its record quotation and chip, and the Hansard column it came from with the same words
highlighted. It is plain HTML in the page (`web/partials/proof.html`, included in `index.html` for readers without
scripts and shown by the app from the same file).

## Share cards

A saved briefing's link preview is its own card (`/b/<id>/card.png`), and each topic page has one
(`/topics/<slug>/card.png`): wts-core's `briefing_card`, drawn once with Pillow in Commons green with Source Serif 4
and Source Sans 3 from `data_static/fonts/` and the site's mark, and kept in the data folder's `cards/`
(`src/hansard/api/cards.py`; raise `CARD_VERSION` when what a card shows changes). A briefing's card has its neutral
title, a topic's the topic's own title, never a reader's question (decision 36), and the check strip's counts.

## Links to sister sites

A link to a sister site always names it and shows its spine, drawn by the family kit (the same SVG as on the footer
shelf, read from `web/public/family/shelf.html`, never drawn here), so readers know they are moving to another site.

- Under a briefing, live or saved, a short line offers the same question on a sister site: "Ask the same question
  on Where Councils Stand" when the question as read touches local services, "Ask the same question on Where
  Countries Stand" when it touches foreign affairs. The rule (`web/src/sisters.ts`, decision 43) works from the
  policy areas in the plan the site made when it read the question, with no further AI. Both sites take the
  question in `?q=` on their home page.
- On a sitting MP's page, "Councils" lists the councils whose areas overlap the seat, in a quiet block headed "On
  Where Councils Stand" with that site's spine, as Where Councils Stand shows its own links to sister sites. Each
  council links to its page there. The county council comes first, then the others by how much of the seat they
  cover (decision 41).
- On a member's page, "Quoted in" lists the topic briefings whose checked citations quote them, newest first, each
  with the day it was prepared (decision 42). These are this site's own pages.

The server writes the councils and "Quoted in" into the member's page for readers and search engines that do not run
scripts (`src/hansard/api/plaintext.py`); the briefing's line is drawn by the app.

## Accessibility

The target is WCAG 2.2 AA. CI runs axe (`scripts/a11y.mjs`) on the main pages, light and dark, at desktop and phone
widths, against the built site on sample data, and on three real saved briefings with every kind of mark (from
`web/src/__tests__/fixtures/briefings/`, with the bottom sheet open on a phone) and on the wait part-way through. The site's accessibility statement is a section of
the small print, [/small-print#accessibility](https://wherempsstand.com/small-print#accessibility).
