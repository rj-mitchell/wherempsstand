"""The server's mail script (deploy/mail.sh), run against a stand-in for curl: a letter addressed "To: owner" goes
to the alerts address in the server's own settings, so a site can write to the owner with no address in its
repository; and the script itself names no mailbox (docs/DECISIONS.md, 72)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
CURL = '#!/usr/bin/env bash\nprintf "%s\\n" "$@" >> "$STUB/curl"\n'


def send(tmp_path: Path, letter: str) -> tuple[int, str, str]:
    stub, bin_ = tmp_path / "stub", tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    bin_.mkdir(exist_ok=True)
    (bin_ / "curl").write_text(CURL)
    (bin_ / "curl").chmod(0o755)
    conf = tmp_path / "mail.env"
    conf.write_text("MAIL_FROM=ops@example.org\nMAIL_APP_PASSWORD=abcdabcdabcdabcd\nMAIL_TO=alerts@example.org\n")
    path = tmp_path / "landlords-20261206-update.txt"
    path.write_text(letter)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "STUB": str(stub), "MAIL_CONF": str(conf),
           "MAIL_STATE": str(tmp_path / "state"), "MAIL_PAUSE": "0"}
    out = subprocess.run(["bash", str(DEPLOY / "mail.sh"), "send", str(path)], env=env, capture_output=True, text=True,
                         timeout=60)
    asked = (stub / "curl").read_text() if (stub / "curl").exists() else ""
    return out.returncode, out.stdout + out.stderr, asked


def test_a_letter_to_the_owner_goes_to_the_alerts_address(tmp_path):
    code, said, asked = send(tmp_path, "To: owner\nSubject: New pages to approve\n\nThe weekly update is ready.\n")
    assert code == 0, said
    assert "to alerts@example.org" in said
    assert "--mail-rcpt\nalerts@example.org\n" in asked and "owner" not in asked.replace("--netrc-file", "")


def test_a_letter_to_an_address_goes_there_and_one_with_no_address_is_refused(tmp_path):
    code, said, asked = send(tmp_path, "To: someone@example.org\nSubject: A request\n\nDear all.\n")
    assert code == 0 and "--mail-rcpt\nsomeone@example.org\n" in asked and "alerts@example.org" not in asked
    (tmp_path / "second").mkdir()
    code, said, asked = send(tmp_path / "second", "Subject: No address\n\nText.\n")
    assert code != 0 and "must start with To: and Subject: lines" in said and asked == ""


def test_the_script_and_the_documents_name_no_mailbox():
    """The charity's operations address is in the server's settings and the charity's own notes, never here."""
    repo = DEPLOY.parent
    tracked = subprocess.run(["git", "-C", str(repo), "grep", "-l", "-I", "-i", "-E", r"[a-z0-9._-]+@gmail\.com"],
                             capture_output=True, text=True).stdout.split()
    assert tracked == []
    assert 'read -rp "The operations mailbox\'s Gmail address: " from' in (DEPLOY / "mail.sh").read_text()
