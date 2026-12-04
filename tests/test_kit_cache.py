"""How long browsers and Cloudflare may keep the family kit's files (docs/DECISIONS.md, 62): PageSpeed Insights found
the style sheets kept for an hour, though every page asks for them with the kit's hash in the address."""
from __future__ import annotations

import re

from .test_measure import WEB, dist, site  # noqa: F401 - the fixtures

FAMILY = WEB / "public" / "family"


def test_the_kits_files_are_kept_as_long_as_they_safely_can_be(site, dist):  # noqa: F811
    (dist / "family" / "fonts").mkdir()
    for name in ("VERSION", "favicon.ico", "fonts/source-serif-4-normal-latin.woff2"):
        (dist / "family" / name).write_bytes((FAMILY / name).read_bytes())
    kit_hash = re.search(r"sha256 ([0-9a-f]{12})", (FAMILY / "VERSION").read_text(encoding="utf-8"))[1]
    client = site(False)
    current = client.get(f"/family/family.css?v={kit_hash}")
    assert current.status_code == 200 and current.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert client.get("/family/family.css").headers["cache-control"] == "no-cache"  # no hash: checked each time
    assert client.get("/family/family.css?v=000000000000").headers["cache-control"] == "no-cache"  # an old hash
    font = client.get("/family/fonts/source-serif-4-normal-latin.woff2")
    assert font.status_code == 200 and font.headers["cache-control"] == "public, max-age=604800"
    assert "cache-control" not in client.get("/family/favicon.ico").headers
    # the pages ask for the style sheets with that hash (web/vite.config.ts), and the front door leaves it to the app
    assert "?v=${kitHash}" in (WEB / "vite.config.ts").read_text(encoding="utf-8")
    assert "/family/" not in (WEB.parent / "deploy" / "Caddyfile").read_text(encoding="utf-8").split("(other_site)")[0]
