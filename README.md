# Where MPs Stand

Ask a question about Parliament in your own words, and [Where MPs Stand](https://wherempsstand.com) brings together
what was said: who said what, from which side and in what role, with their exact words, each linked to the Hansard
record it came from. Briefings are written by AI from the official record only, and every quotation is checked word
for word before you see it. Around them are pages built straight from the record, with no AI, for every MP and peer,
debate, bill, vote and committee since 1997. It's free, needs no account and doesn't track you. It is a
[Where They Stand](https://wheretheystand.uk) project, in beta (open to everyone, in regular use, still being
improved), and its record is updated twice a day.

Where MPs Stand is independent. It is not affiliated with or endorsed by the UK Parliament. It does not use
Parliament's logo or the crowned portcullis.

## How it works

- The record. The twice-daily update reads Hansard's XML from TheyWorkForYou and member data from mySociety's parlparse,
  stores it as Parquet files queried with DuckDB, and indexes it in LanceDB for keyword search and search by meaning
  with a small local model. It covers the Commons from the 1997 general election, the Lords from November 1999,
  Westminster Hall, written answers and statements, Public Bill Committees, every division, the devolved parliaments
  from their first sittings, select committee evidence, early day motions, the register of interests, donations and
  election results.
- A briefing. A question becomes a filter plan (dates, Houses, parties, regions, speakers, roles, seat types),
  shown as chips the reader can change. Retrieval and ranking pick evidence across ministers, the opposition,
  committee chairs, backbenchers in city, town and rural seats, and peers, the same way every time. Anthropic's
  model writes the briefing from those sources alone. If nothing relevant is found, the site says "No records found."
  and no model is called.
- The checking. Every citation is checked against its source's text, every quotation word for word, and
  sentences no source supports are flagged and counted on the page. Judgemental words in the briefing's own voice are
  underlined. Some errors still get through, which is why every point links to the record.
- The code. `src/hansard/` is the Python package (ingestion, the search index, retrieval and ranking, the
  FastAPI app and the `hansard` command-line tool). `web/` is the front end: TypeScript, React for the briefing page,
  Vite, and static pages for the rest. [wts-core](https://github.com/rj-mitchell/wts-core), shared by the Where They
  Stand sites, provides settings, spending caps, the answer cache, saved briefings, the checks on briefings, the
  model client, reports and the right of reply, backups and the evaluation harness. `web/public/family/` is the
  family's design kit, copied in from the charity's repository and never edited here, and `web/partials/privacy/`
  the wording every Where They Stand site's privacy notice shares, from the same kit. `config/` holds the settings
  and topic briefings, `data_static/` lookups and saved reference data, `eval/` the test set and `deploy/` the
  server's Docker Compose setup, Caddy configuration and timers.

[docs/METHOD.md](docs/METHOD.md) has the full method, with a diagram, and the known limitations. The Python package
is called `hansard`, and the server checkout `/opt/hansardgpt`, for historical reasons
([docs/OPERATIONS.md](docs/OPERATIONS.md#names-kept-from-earlier)).

## Running it locally

With Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and Node 22, the offline sample needs no downloads and
no API key:

```bash
uv sync --extra embed
(cd web && npm ci && npm run build)
uv run hansard bootstrap --sample     # a small set of real Hansard excerpts and a simple offline embedder
uv run hansard serve                  # then open http://127.0.0.1:8000
```

Briefings need an Anthropic API key (`uv run hansard set-key`, or `HANSARD_ANTHROPIC_API_KEY`); without one the
site shows the chosen sources only. To run the full site with real Hansard in Docker, see
[docs/OPERATIONS.md](docs/OPERATIONS.md#running-the-full-site-locally).

## Testing

```bash
uv run ruff check src tests scripts
uv run pytest                          # offline, with the model faked; no API key needed
cd web && npm run typecheck && npm test && npm run build
```

A `data/settings.local.toml` left by `hansard bootstrap --sample` can change what some tests see: move it aside
while they run. CI also checks the family kit's copy, builds the Docker image, starts the site in it on the sample
data, and checks every page for accessibility problems with axe (`scripts/a11y.mjs`).
[CONTRIBUTING.md](CONTRIBUTING.md) explains the tests that need explaining (the fixtures, the golden files, the
privacy checks) and the conventions.

## Documentation

[docs/README.md](docs/README.md) lists every document and who it is for. The main ones:

- [docs/METHOD.md](docs/METHOD.md): how the record is read and searched, how evidence is chosen, how briefings are
  checked, and the known limitations
- [docs/DECISIONS.md](docs/DECISIONS.md): product decisions, with their dates
- [docs/DESIGN.md](docs/DESIGN.md): the design, the family kit and accessibility
- [docs/OPERATIONS.md](docs/OPERATIONS.md): running the site, deploying and backups
- [docs/HOSTING.md](docs/HOSTING.md): setting up the server shared with the other sites

## Data sources and licences

Hansard and member data come from TheyWorkForYou and parlparse (mySociety) and the UK Parliament's APIs, under the
Open Parliament Licence. Other sources include the devolved parliaments, the Electoral Commission, Companies House,
the ONS and the House of Commons Library. [ATTRIBUTION.md](ATTRIBUTION.md) lists every source, its licence and how
it is credited.

Quote it, share it, use it: just say where it came from. The code is licensed under the GNU Affero General Public
License v3.0 ([LICENSE](LICENSE)): anyone who runs a changed version as a public website must offer its source code
to its users under the same licence. Text written by the site (briefings) is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); quotations from Hansard remain under the Open Parliament
Licence. Data is under each publisher's terms ([ATTRIBUTION.md](ATTRIBUTION.md)). The name and mark are not covered
by these licences.

Where They Stand is applying to register as a charity in England and Wales.

Made by [Rob Mitchell](https://wheretheystand.uk/about#rob-mitchell), for [Where They Stand](https://wheretheystand.uk).
