"""Measurement for Google Ad Grants, [ads] in config/settings.toml (docs/DECISIONS.md, 50; hansard/api/measure.py).

Off, as it ships: every page is the built file as it is, byte for byte, the site sends no content security policy
of its own (the front door sends it), /privacy is today's notice, and the measurement notice is at no address. On,
with a tag: every page loads the family kit's measure.js once, in its head, with the tag and this site's five
conversions; the static pages' footer has "Measurement choices" on a line of its own after the notices; /privacy is
the measurement notice; and every answer carries the front door's policy with exactly the kit's hosts added. An
unfinished notice stops the site, and `hansard check-settings`, before anything starts. The pages' marks and the
React footer are tested in web/src/__tests__/measure.test.tsx; the front door in tests/test_deploy.py.

The pages are the site's own sources with their partials put in, as the build does (web/vite.config.ts), so this
runs without a build of the app, as CI's Python job does.

The blocks every Where They Stand site's privacy notice shares are the family kit's (kit 2.9.0; docs/DECISIONS.md,
73): the build puts them into the two notices from web/partials/privacy/, a folder that is not served. The tests at
the end hold each notice, as it is served, to the kit's words, once each, and the folder to no address. That the
folder is the kit's copy, unedited, is tested in web/src/__tests__/privacy.test.ts."""

from __future__ import annotations

import dataclasses
import html as entities
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner
from wts_core.settings import SettingsError

from hansard import cli
from hansard.api import measure
from hansard.api.app import create_app
from hansard.config import REPO_ROOT, load_settings

from .test_api import make_app

WEB = REPO_ROOT / "web"
TAG = "AW-123456789"
KIT_CSP = json.loads((WEB / "public" / "family" / "measure-csp.json").read_text())
# what of Google only the measurement notice has: the tag, its cookies and its terms (today's notice names Google only
# as the home of the charity's email, docs/DECISIONS.md, 57)
GOOGLE = re.compile(r"googletagmanager|doubleclick|_gcl_|Google tag|Ad Grants|business\.safety\.google", re.I)
PAGES = ["/", "/about", "/methodology", "/corrections", "/named", "/privacy", "/small-print", "/use-it",
         "/no-such-page"]


# The kit's privacy blocks, in a folder of the site's source that the build reads and does not copy
PRIVACY = WEB / "partials" / "privacy"


def built(html: str) -> str:
    """A page source with its partials put in, as web/vite.config.ts does at build time (withPartials): the site's
    own, the kit's family elements (family/) and the kit's privacy blocks (privacy/, privacy/measurement/)."""
    for _ in range(5):
        html = re.sub(r"<!--#include (family/|privacy/(?:measurement/)?)?([\w-]+)-->", lambda m: (
            WEB / "public" / "family" / f"{m[2]}.html" if m[1] == "family/"
            else WEB / "partials" / f"{m[1] or ''}{m[2]}.html").read_text(encoding="utf-8"), html)
    # the kit's footer leaves a place for the site's licence sentence, partials/notices.html
    return html.replace("<!-- wts:notices -->", (WEB / "partials" / "notices.html").read_text().strip())


def finished(html: str) -> str:
    """The measurement notice as the owner finishes it before turning measurement on."""
    return html.replace("NNNNNNN", "1234567").replace(
        "Last updated 6 December 2026 (draft, for when measurement is turned on).", "Last updated 1 March 2027.")


@pytest.fixture
def dist(tmp_path) -> Path:
    """The built site, as far as these tests need it: every page, the kit's files, the notice finished."""
    out = tmp_path / "dist"
    (out / "assets").mkdir(parents=True)
    (out / "family").mkdir()
    for page in WEB.glob("*.html"):
        html = built(page.read_text(encoding="utf-8"))
        (out / page.name).write_text(finished(html) if page.name == measure.NOTICE else html, encoding="utf-8")
    for name in ("measure.js", "measure-csp.json", "family.css"):
        (out / "family" / name).write_bytes((WEB / "public" / "family" / name).read_bytes())
    return out


def switched(settings, dist: Path, measurement: bool, tag: str = TAG):
    return dataclasses.replace(settings, raw={**settings.raw, "ads": {"measurement": measurement, "tag": tag},
                                              "paths": {**settings.raw.get("paths", {}), "web_dist": str(dist)}})


@pytest.fixture
def site(indexed_settings, tmp_path, dist):
    """The site with the switch as given, on the built pages above."""

    def start(measurement: bool, tag: str = TAG, folder: str = "s") -> TestClient:
        here = tmp_path / folder
        here.mkdir()
        app, _, _ = make_app(switched(indexed_settings, dist, measurement, tag), here, auth=False)
        return TestClient(app)

    return start


def test_the_switch_ships_off_with_no_tag(settings, dist):
    s = load_settings(env={})
    assert s.section("ads") == {"measurement": False, "tag": ""}
    assert measure.measure_tag(s) == ""
    assert measure.measure_tag(switched(s, dist, True, "")) == "", "on without a tag is still off"
    assert measure.measure_tag(switched(s, dist, True, 'AW-1"><script>')) == ""
    assert measure.measure_tag(switched(s, dist, False)) == ""
    assert measure.measure_tag(switched(s, dist, True)) == TAG
    # the server sets it in deploy/.env
    on = load_settings(env={"HANSARD_ADS_MEASUREMENT": "true", "HANSARD_ADS_TAG": TAG})
    assert measure.measure_tag(on) == TAG
    assert measure.measure_tag(load_settings(env={"HANSARD_ADS_TAG": TAG})) == ""


def test_off_every_page_is_the_built_file_byte_for_byte_and_no_policy_is_sent(site, dist):
    client = site(False)
    for path in PAGES:
        r = client.get(path)
        name = {"/no-such-page": "404", "/": "index"}.get(path, path.strip("/"))
        assert r.content == (dist / f"{name}.html").read_bytes(), path
        assert "content-security-policy" not in r.headers, path
        assert not re.search(r"measure\.js|data-wts-measure-open|Measurement choices", r.text), path
    privacy = client.get("/privacy").text
    assert "This site sets no cookies for readers, uses no advertising or tracking, and needs no account." in " ".join(privacy.split())
    assert 'id="measurement"' not in privacy and not GOOGLE.search(privacy)
    # the measurement notice is never at an address of its own
    for path in ("/privacy-measurement", "/privacy-measurement.html"):
        r = client.get(path)
        assert r.status_code == 404 and r.content == (dist / "404.html").read_bytes(), path
    assert "content-security-policy" not in client.get("/api/health").headers


def test_on_every_page_loads_measure_js_once_and_the_footer_has_measurement_choices(site):
    client = site(True)
    for path in PAGES:
        r = client.get(path)
        head, _, body = r.text.partition("</head>")
        assert head.count(measure.script(TAG)) == 1 and r.text.count("measure.js") == 1, path
        assert measure.script(TAG) == (
            '<script src="/family/measure.js" data-tag="AW-123456789" data-privacy="/privacy" '
            'data-measures="briefing_read source_opened download donate_click report_sent" defer></script>')
        assert "googletagmanager" not in r.text, path  # only measure.js loads it, and only after "Accept"
        assert int(r.headers["content-length"]) == len(r.content), path
        assert "etag" not in r.headers, path
        footers = re.findall(r'<footer class="footer">.*?</footer>', body, flags=re.S)
        assert footers, path
        for footer in footers:
            # still the family's eight links (kit 2.8.0); "Measurement choices" a second line of notices after the
            # first, and the maker's credit last
            assert len(re.findall(r"<a ", footer.split('<ul class="wts-foot__links">')[1].split("</ul>")[0])) == 8
            assert re.search(r'<p class="wts-foot__notices">Independent\. .*?mySociety</a>\.</p>\s*'
                             + re.escape(measure.CHOICES) + r'\s*<p class="wts-foot__maker">.*?</p>\s*</div>\s*</div>',
                             footer, flags=re.S), path
            assert footer.count("Measurement choices") == 1, path
    # a HEAD answer says what the GET would send
    head = client.head("/about")
    assert head.status_code == 200 and int(head.headers["content-length"]) == len(client.get("/about").content)
    # the API and the kit's files are left as they are
    assert client.get("/api/health").json()
    assert client.get("/family/measure.js").content == (WEB / "public" / "family" / "measure.js").read_bytes()


def test_on_the_privacy_notice_is_the_measurement_version(site, dist):
    client = site(True)
    for path in ("/privacy", "/privacy.html"):
        r = client.get(path)
        assert r.status_code == 200
        assert r.text == measure.measured((dist / measure.NOTICE).read_text(), TAG), path
    html = client.get("/privacy").text
    # The measurement section, "Outside the UK" and "Your rights" are the kit's since kit 2.9.0 (docs/DECISIONS.md,
    # 73), each paragraph on one line, so three of these changed with it: the list of actions and "this does not
    # affect measurement made before you withdrew it" no longer break across lines, and the kit says of Google's
    # certification "where Google is also certified under the UK Extension" and, of what the tag sends, "under the
    # same certification" (it was "Google is certified under the UK Extension to the EU–US Data Privacy Framework").
    for words in ("Google Ad Grants", '<h2 id="measurement">',
                  "finish reading a briefing, open a source, download a briefing",
                  "independent controller", "The legal basis is your consent", "90 days",
                  'href="https://policies.google.com/technologies/retention"',
                  'href="https://business.safety.google/privacy/"',
                  'href="https://business.safety.google/adscontrollerterms/"', "“Measurement choices”",
                  "Nothing is loaded from Google until you choose",
                  "only the path is sent, never anything after a “?” or a “#”, so a question in a page’s address", "No ads are ever shown",
                  "nothing on them is personalised", "registered in England and Wales (charity number 1234567)",
                  "Last updated 1 March 2027.", '<link rel="canonical" href="https://wherempsstand.com/privacy" />',
                  "Google LLC, in the United States", "“_gcl_”", "local storage, not in a cookie",
                  "this does not affect measurement made before you withdrew it",
                  "where Google is also certified under the UK Extension",
                  "what the Google tag sends goes to Google LLC in the United States, under the same certification"):
        assert words in html, words
    # and still never at an address of its own
    assert client.get("/privacy-measurement").status_code == 404


def test_on_every_answer_carries_the_front_doors_policy_with_exactly_the_kits_hosts(site):
    client = site(True)
    for path in ("/", "/privacy", "/api/health", "/family/family.css"):
        policy = client.get(path).headers["content-security-policy"]
        directives = {d.split()[0]: d.split()[1:] for d in policy.split("; ")}
        base = {d.split()[0]: d.split()[1:] for d in measure.FRONT_DOOR_CSP.split("; ")}
        assert directives["script-src"] == ["'self'", *KIT_CSP["script-src"]]
        assert directives["img-src"] == ["'self'", "data:", *KIT_CSP["img-src"]]
        assert directives["connect-src"] == ["'self'", *KIT_CSP["connect-src"]]
        assert directives["frame-src"] == ["'self'", *KIT_CSP["frame-src"]]
        for name in ("default-src", "style-src", "frame-ancestors"):
            assert directives[name] == base[name]
        assert set(directives) == {*base, "script-src", "frame-src"}
        assert "*" not in policy and "'unsafe-inline'" not in policy  # not even for styles (decision 78)
        assert directives["style-src"] == ["'self'"] and directives["base-uri"] == ["'none'"]


def test_the_front_doors_policy_is_the_one_the_site_extends():
    caddyfile = (REPO_ROOT / "deploy" / "Caddyfile").read_text()
    own = caddyfile.split("{$DOMAIN} {", 1)[1].split("\n}\n", 1)[0]
    assert f'?Content-Security-Policy "{measure.FRONT_DOOR_CSP}"' in own


def test_on_then_off_the_pages_are_as_they_were(site):
    off, on, off_again = site(False, folder="1"), site(True, folder="2"), site(False, folder="3")
    before = {p: off.get(p).content for p in PAGES}
    assert all(b"measure.js" in on.get(p).content for p in PAGES)
    assert {p: off_again.get(p).content for p in PAGES} == before


def test_an_unfinished_notice_stops_the_site_and_check_settings(settings, dist, monkeypatch):
    draft = built((WEB / measure.NOTICE).read_text())
    assert "NNNNNNN" in draft and "(draft, for when measurement is turned on)" in draft
    (dist / measure.NOTICE).write_text(draft)
    on = switched(settings, dist, True)
    with pytest.raises(SettingsError, match="NNNNNNN"):
        create_app(on)
    monkeypatch.setattr(cli, "_settings", lambda: on)
    result = CliRunner().invoke(cli.app, ["check-settings"])
    assert result.exit_code == 1 and "measurement privacy notice" in result.output
    # finished, the same settings pass; and off, a draft is no matter
    (dist / measure.NOTICE).write_text(finished(draft))
    measure.check(on, dist)
    (dist / measure.NOTICE).write_text(draft)
    measure.check(switched(settings, dist, False), dist)


def test_the_notice_differs_from_todays_only_where_measurement_needs_it():
    """The measurement notice is today's with the measurement section and the lines that change with it, so a
    change to today's notice that is not made to it too shows here."""
    # as built: five of the headings are the kit's since kit 2.9.0 (docs/DECISIONS.md, 73), so the sources alone
    # no longer hold them
    today = built((WEB / "privacy.html").read_text())
    notice = built((WEB / measure.NOTICE).read_text())
    kept = [p for p in re.findall(r"<(?:h2|dt)[^>]*>.*?</(?:h2|dt)>", today, flags=re.S)]
    assert len(kept) == 19  # eleven headings and the eight kinds of information stored
    for heading in kept:
        assert heading in notice, heading
    assert notice.count("<h2") == today.count("<h2") + 1
    # each notice takes its own version of the kit's blocks, never the other's
    def includes(name: str) -> list[str]:
        return re.findall(r"<!--#include (privacy/[\w/-]+)-->", (WEB / name).read_text())

    assert includes("privacy.html") == [f"privacy/{b}" for b in (
        "controller", "cloudflare", "outside-uk", "rights", "complaints")]
    assert includes(measure.NOTICE) == [f"privacy/measurement/{b}" for b in (
        "controller", "measurement", "cloudflare", "outside-uk", "rights", "complaints")]


def text(html: str) -> str:
    """A page's words: its <main> without tags, entities as characters, and every run of spaces one space."""
    main = html.split("<main", 1)[1].split("</main>", 1)[0]
    return " ".join(entities.unescape(re.sub(r"<[^>]+>", "", main)).split())


def kit_blocks(version: str) -> dict:
    return json.loads((PRIVACY / "privacy.json").read_text(encoding="utf-8"))[version]


def plain(paragraph: str) -> str:
    """A paragraph of privacy.json as the reader sees it: a link written [words](address) is its words."""
    return re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", paragraph)


@pytest.mark.parametrize("measuring, version, blocks", [
    (False, "plain", ["controller", "cloudflare", "outsideUk", "rights", "complaints"]),
    (True, "measurement", ["controller", "cloudflare", "outsideUk", "rights", "complaints", "measurement"]),
])
def test_the_notice_served_holds_each_of_the_kits_blocks_once(site, measuring, version, blocks):
    """/privacy, with measurement off and on, says each shared block in the kit's words (privacy.json), under the
    kit's heading, once: no copy of a block is left in the notice's own source."""
    html = site(measuring).get("/privacy").text
    assert "<!--#include" not in html
    page = text(html)
    kit = kit_blocks(version)
    assert list(kit) == blocks
    headings = [" ".join(entities.unescape(h).split()) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", html, flags=re.S)]
    for name, block in kit.items():
        if "heading" in block:
            assert headings.count(block["heading"]) == 1, (name, headings)
        assert block["paragraphs"], name
        for paragraph in block["paragraphs"]:
            # the site serves the measurement notice only once it is finished (the `dist` fixture puts a number in)
            paragraph = paragraph.replace("NNNNNNN", "1234567")
            assert page.count(plain(paragraph)) == 1, (name, paragraph)
            # the opening words of a kit paragraph open no other paragraph or list item: a second, older copy
            opening = " ".join(plain(paragraph).split()[:5])
            assert len(re.findall(r"<(?:p|li|dd)\b[^>]*>\s*(?:<p>\s*)?" + re.escape(opening),
                                  entities.unescape(" ".join(html.split())))) == 1, (name, opening)
            for words, address in re.findall(r"\[([^\]]+)\]\(([^)\s]+)\)", paragraph):
                assert f'<a href="{address}">{words}</a>' in html, (name, address)
    # the kit's heading for the measurement section carries the id the footer's "Measurement choices" links to
    assert ('<h2 id="measurement">' in html) is measuring
    assert html.count("Contact: ") == 1 and "admin@wheretheystand.uk" not in page  # one address (6 December 2026)
    # the site's own sections stand between the kit's, in the order they had
    order = ["Data controller", "Information stored", *(["Measuring visits for Google’s advertising grant"] * measuring),
             "Information about members of Parliament", "Where the information comes from",
             "Party groups and caucuses", "Other organisations involved", "Outside the UK", "Legal basis",
             "People named in public records", "Your rights", "Complaints"]
    assert headings == order
    assert '<h2 id="legal-basis">Legal basis</h2>' in html and 'href="#legal-basis"' in html


def test_the_kits_privacy_blocks_are_at_no_address(site, dist):
    """The folder the kit's blocks are in is read by the build and never copied: the measurement version says
    "charity number NNNNNNN" until the charity is registered. Whatever is asked for, the site answers from its
    build alone, so a request for one of the folder's files gets the 404 page, on or off."""
    assert PRIVACY.is_dir() and "public" not in PRIVACY.relative_to(WEB).parts
    files = sorted(p.relative_to(PRIVACY).as_posix() for p in PRIVACY.rglob("*") if p.is_file())
    assert len(files) == 13 and "measurement/controller.html" in files and "privacy.json" in files
    assert "NNNNNNN" in (PRIVACY / "measurement" / "controller.html").read_text()
    for measuring, folder in ((False, "off"), (True, "on")):
        client = site(measuring, folder=folder)
        for name in files:
            for path in (f"/partials/privacy/{name}", f"/privacy/{name}", f"/{name}", f"/family/{name}",
                         f"/family/privacy/{name}", f"/assets/{name}"):
                r = client.get(path)
                assert r.status_code == 404, path
                assert "NNNNNNN" not in r.text and "Data controller" not in r.text, path
    # and nothing the build is given to copy as it is (web/public) holds the draft's placeholder
    for public in (WEB / "public").rglob("*"):
        if public.is_file() and public.suffix in (".html", ".json", ".txt", ".xml", ".js", ".css", ".webmanifest"):
            assert "NNNNNNN" not in public.read_text(encoding="utf-8"), public
