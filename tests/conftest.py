from __future__ import annotations

import os

# A test that reads a command's help must have Typer's colours off before Typer is imported: GitHub Actions makes
# Typer colour its help, which splits an option's name in two.
os.environ["_TYPER_FORCE_DISABLE_TERMINAL"] = "1"
os.environ["NO_COLOR"] = "1"
# and a wide terminal: Typer wraps its usage errors to the terminal's width, and a long temporary folder's path in
# one would break across lines differently from one machine to the next
os.environ["COLUMNS"] = "200"

import shutil  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from hansard.config import STATIC_DIR, load_settings  # noqa: E402
from hansard.reference.build import build_reference, write_reference  # noqa: E402
from hansard.reference.profiles import ProfileResolver  # noqa: E402
from hansard.replies import site_corrections as _SITE_CORRECTIONS  # noqa: E402
from hansard.sources.demographics import load_demographics  # noqa: E402
from hansard.sources.elections import load_elections  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent / "golden"))  # tests/golden/shared.py: the scenarios the goldens hold

FIXTURES = Path(__file__).parent / "fixtures"
MEMBERS = FIXTURES / "members"
XML = FIXTURES / "xml"
GEO_CSV = STATIC_DIR / "geo" / "constituencies.csv"
DEMOGRAPHICS = FIXTURES / "demographics.json"   # real values for the fixture members, same format as the cache
ELECTIONS = FIXTURES / "elections.json"         # real seats and results for the fixture members

CAMERON = "uk.org.publicwhip/person/10777"
BENN = "uk.org.publicwhip/person/10669"
GREENING = "uk.org.publicwhip/person/11771"


@pytest.fixture(scope="session")
def reference(tmp_path_factory):
    ref = build_reference(MEMBERS, GEO_CSV, demographics=load_demographics(DEMOGRAPHICS),
                          elections=load_elections(ELECTIONS, snapshot=False))
    out = tmp_path_factory.mktemp("reference")
    write_reference(ref, out)
    return ref, out


@pytest.fixture(scope="session")
def reference_dir(reference) -> Path:
    return reference[1]


@pytest.fixture(scope="session")
def resolver(reference_dir) -> ProfileResolver:
    return ProfileResolver(reference_dir)


@pytest.fixture()
def settings(tmp_path, monkeypatch):
    """Settings pointing at an empty temporary data directory."""
    monkeypatch.setenv("HANSARD_DATA_DIR", str(tmp_path / "data"))
    return load_settings(**{"embedding.backend": "hashing", "embedding.dim": 64})


@pytest.fixture(scope="session")
def indexed_settings(tmp_path_factory):
    """A complete, offline data directory built from the fixtures (hashing embedder)."""
    return _indexed(tmp_path_factory, "indexed")


@pytest.fixture(scope="session")
def divided_settings(tmp_path_factory):
    """The same, with a debate in which divisions were held (fixtures/divided: the Finance (No. 2) Bill debate of
    16 December 2025, whose two divisions are in the fixtures), kept apart so that every other test reads the
    fixtures as they were recorded. Only such debates are offered to search engines (docs/DECISIONS.md, 97)."""
    return _indexed(tmp_path_factory, "divided", FIXTURES / "divided")


def _indexed(tmp_path_factory, name: str, extra: Path | None = None):
    import dataclasses
    from datetime import date

    from wts_core.adapters.hashing import HashingEmbedder

    from hansard.index.build import Indexer, embed_pending
    from hansard.index.lance import search_index
    from hansard.ingest import ingest
    from hansard.store.state import StateDB

    root = tmp_path_factory.mktemp(name)
    base = load_settings(**{"embedding.backend": "hashing", "embedding.dim": 64})
    s = dataclasses.replace(base, data_dir=root / "data")
    shutil.copytree(XML, s.raw_xml_dir)
    if extra is not None:
        shutil.copytree(extra, s.raw_xml_dir, dirs_exist_ok=True)
    write_reference(build_reference(MEMBERS, GEO_CSV, demographics=load_demographics(DEMOGRAPHICS),
                                    elections=load_elections(ELECTIONS, snapshot=False)), s.reference_dir)
    state = StateDB(s.state_db)
    ingest(s, workers=1, since=date(2010, 1, 1), state=state)
    embedder = HashingEmbedder(64)
    idx = search_index(s.index_dir, embedder)
    Indexer(s, idx, state).index_pending()
    idx.build_indexes()
    embed_pending(s, idx, state, embedder)
    return s


@pytest.fixture()
def xml_mirror(settings) -> Path:
    """Copy the XML fixtures into the settings' raw mirror directory."""
    dest = settings.raw_xml_dir
    shutil.copytree(XML, dest)
    return dest


def model_of(sdk):
    """The site's model client over a faked Anthropic SDK (``None`` stays ``None``: no model at all)."""
    from wts_core.adapters.anthropic import BASE_URL, AnthropicClient

    return None if sdk is None else AnthropicClient("test-key", base_url=BASE_URL, client=sdk)



@pytest.fixture(scope="session", autouse=True)
def _no_site_corrections():
    """The corrections log's own entries (config/corrections.toml, ``[[correction]]``; docs/DECISIONS.md, 79) stay out
    of the tests that replay the log as it was recorded, from the start of the session (some replay it in a fixture
    shared by a module), unless a test is marked ``site_corrections``."""
    import hansard.replies

    patch = pytest.MonkeyPatch()
    patch.setattr(hansard.replies, "site_corrections", lambda path=None: ())
    yield
    patch.undo()


@pytest.fixture(autouse=True)
def _site_corrections_when_marked(request, monkeypatch):
    if request.node.get_closest_marker("site_corrections") is not None:
        import hansard.replies

        monkeypatch.setattr(hansard.replies, "site_corrections", _SITE_CORRECTIONS)
