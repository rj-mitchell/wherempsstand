"""The security headers, security.txt and SECURITY.md (the charity's privacy plan of December 2026, Part C, items
5 and 6; docs/DECISIONS.md, 71)."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CADDYFILE = (REPO / "deploy" / "Caddyfile").read_text()
BLOCKS = {"this site's": CADDYFILE.split("{$DOMAIN} {", 1)[1].split("\n}\n", 1)[0],
          "other_site": CADDYFILE.split("(other_site) {", 1)[1].split("\n}\n", 1)[0],
          "other_site_measured": CADDYFILE.split("(other_site_measured) {", 1)[1].split("\n}\n", 1)[0]}


def header(block: str, name: str) -> str:
    (value,) = re.findall(rf'^\s*[?+]?{name} "([^"]*)"$', block, flags=re.M)
    return value


def test_the_front_door_sends_the_familys_security_headers_for_every_site_on_the_server():
    """The same set on Where MPs Stand and on each site served through the two snippets: the family's policy, HSTS
    for a year with no preload, nosniff, the referrer policy, and a permissions policy that turns off what no page
    uses."""
    for name, block in BLOCKS.items():
        policy = dict(d.split(" ", 1) for d in header(block, "Content-Security-Policy").split("; "))
        assert policy["default-src"] == "'self'", name
        assert policy["object-src"] == "'none'" and policy["base-uri"] == "'none'", name
        # no inline styles, on any site served through the front door (the audit of 6 December 2026; decision 78)
        assert policy["style-src"] == "'self'", name
        assert "'unsafe-inline'" not in header(block, "Content-Security-Policy"), name
        assert policy["form-action"] == "'self'" and policy["frame-ancestors"] == "'none'", name
        assert "*" not in header(block, "Content-Security-Policy"), name
        hsts = header(block, "Strict-Transport-Security")
        assert hsts.startswith("max-age=31536000") and "preload" not in hsts, name
        assert header(block, "X-Content-Type-Options") == "nosniff", name
        assert header(block, "Referrer-Policy") == "strict-origin-when-cross-origin", name
        assert header(block, "Permissions-Policy") == "camera=(), microphone=(), geolocation=(), payment=(), usb=()", name
        assert header(block, "X-Frame-Options") == "DENY", name
    # only the measured snippet names another site, and only Google's hosts for the tag
    for name in ("this site's", "other_site"):
        assert "https://" not in header(BLOCKS[name], "Content-Security-Policy"), name


def test_security_txt_is_the_sites_own_and_is_not_about_to_expire():
    """RFC 9116, at web/public/.well-known/security.txt, which the build copies and the site serves. The charity's
    nightly check warns 60 days before Expires; this fails once it has passed."""
    text = (REPO / "web" / "public" / ".well-known" / "security.txt").read_text()
    fields = dict(re.findall(r"^([A-Za-z-]+): (.+)$", text, flags=re.M))
    assert fields["Contact"] == "mailto:admin@wherempsstand.com"
    assert fields["Canonical"] == "https://wherempsstand.com/.well-known/security.txt"
    assert fields["Preferred-Languages"] == "en"
    assert fields["Policy"] == "https://github.com/rj-mitchell/wherempsstand/blob/main/SECURITY.md"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T00:00:00Z", fields["Expires"])
    expires = datetime.fromisoformat(fields["Expires"].replace("Z", "+00:00"))
    assert expires > datetime.now(UTC), "security.txt has expired: set Expires a year ahead and publish the site"
    assert expires < datetime.now(UTC) + timedelta(days=400)  # never more than about a year ahead (RFC 9116)
    assert len(re.findall(r"^Expires:", text, flags=re.M)) == 1


def test_security_md_says_how_to_report_privately():
    words = " ".join((REPO / "SECURITY.md").read_text().split())
    assert "Email admin@wherempsstand.com." in words and "Please do not open a public issue" in words
    assert "We acknowledge a report within 5 working days." in words
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text()
    assert "gitleaks" in ci and "sha256sum --check" in ci and "python3 scripts/check_fixtures.py" in ci
    assert "bash scripts/measure-ci.sh" in ci


def test_the_tests_hold_no_email_address_that_could_be_a_real_persons():
    """scripts/check_fixtures.py, which CI's "secrets" job runs: here too, so it is run with the tests."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("check_fixtures", REPO / "scripts" / "check_fixtures.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    assert check.found(check.tracked(), check.allow_list()) == []
    assert check.allowed_domain("example.org") and check.allowed_domain("member.example")
    assert check.allowed_domain("wherempsstand.com") and not check.allowed_domain("parliament.uk")
    assert not check.allowed_domain("example.org.uk") and not check.allowed_domain("gmail.com")
    # (put together here, so that this file holds no address the check itself would stop at)
    (found,) = check.ADDRESS.findall("write to Someone.Real@" + "parliament.uk. Thanks")
    assert found == ("Someone.Real", "parliament.uk")
    assert check.ADDRESS.findall("uses: actions/checkout@v4 and pkg@2.0.1") == []
