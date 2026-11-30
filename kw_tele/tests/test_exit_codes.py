"""§3 exit-code table, plus in-process `main()` and `python3 -m kw_tele` parity."""

import contextlib
import json
import subprocess

import pytest

from helpers.cli_case import CliCase
from helpers import kwdb
from kw_tele import db
from helpers.constants import ROOT

EP = "http://collector.test:4318/v1/logs"


class TestExitCodes(CliCase):
    USAGE_ERRORS = [
        [],
        ["frobnicate"],
        ["upload", "--force", "--dry-run"],
        ["info", "--export", "--pending"],
        ["consent", "--set"],
        ["consent", "--set", "no", "--include-history"],
        ["consent", "--set", "maybe"],
        ["consent", "--include-history"],
        ["config", "--set-batch-size", "0"],
    ]

    def test_2_usage_errors_change_nothing(self):
        self.sb.make_db()
        got = {" ".join(args): self.sb.run(*args).code for args in self.USAGE_ERRORS}
        assert got == {" ".join(args): 2 for args in self.USAGE_ERRORS}
        assert not self.sb.config_path.exists()

    # Each read-only command calls _query itself, so each needs one case; info takes all three states.
    @pytest.mark.parametrize(
        "args, db_state, code",
        [
            (["info"], "no-db", 6),
            (["info"], "no-sent_at-column", 4),
            (["info"], "not-a-database", 6),
            (["info", "--export"], "no-db", 6),
            (["info", "--pending"], "no-db", 6),
            (["upload", "--dry-run"], "no-db", 6),
        ],
    )
    def test_4_and_6_database_problems(self, args, db_state, code):
        if db_state == "no-sent_at-column":
            self.sb.make_db(with_sent_at=False)
        elif db_state == "not-a-database":
            self.sb.data_dir.mkdir(parents=True)
            self.sb.db.write_bytes(b"this is not a sqlite database\n" * 20)
        self.sb.configure(endpoint=EP)
        res = self.sb.run(*args)
        assert "Traceback" not in res.err, res
        assert res.code == code, res

    @pytest.mark.parametrize(
        "args", [["upload", "--force"], ["upload"]], ids=["force", "background"]
    )
    def test_1_internal_error_is_not_a_traceback_exit(self, args):
        stub = self.serve()
        self.seed(1, endpoint=stub.url)
        self.sb.state_dir.write_text("not a directory")
        res = self.sb.run(*args)
        assert res.code == 1, res
        assert "Traceback" not in res.err
        if args == ["upload"]:
            assert (res.out, res.err) == ("", "")
        assert stub.requests == []
        assert kwdb.sent_map(self.sb.db) == {1: None}

    @pytest.mark.parametrize(
        "args, consent",
        [
            (["upload", "--force"], True),
            (["consent", "--set", "yes"], False),
        ],
        ids=["upload", "consent-set-yes"],
    )
    def test_1_locked_database_is_reported_not_a_traceback(
        self, monkeypatch, args, consent
    ):
        """D31: a database kw holds locked; kw_tele waits DB_LOCK_TIMEOUT_SECONDS, then gives up."""
        monkeypatch.setattr(db, "DB_LOCK_TIMEOUT_SECONDS", 0.2)
        stub = self.serve()
        self.seed(2, endpoint=stub.url, consent=consent)
        with contextlib.closing(kwdb.connect(self.sb.db)) as holder:
            holder.execute("BEGIN EXCLUSIVE")
            code, _, err = self.call(args)
        assert code == 1, err
        assert err.strip(), "the reason goes to stderr"
        assert stub.requests == []
        assert set(kwdb.sent_map(self.sb.db).values()) == {None}
        assert self.sb.config_path.exists() == consent


class TestZipapp(CliCase):
    def test_built_archive_runs_without_the_source_tree(self, tmp_path):
        out = tmp_path / "kw_tele"
        build = subprocess.run(
            ["sh", str(ROOT / "build.sh"), str(out)],
            capture_output=True,
            timeout=60,
            check=False,
        )
        assert build.returncode == 0, build
        env = self.sb.env()
        # With src/ on the path the test would exercise the source tree, not the archive.
        env.pop("PYTHONPATH")

        def run(*args):
            proc = subprocess.run(
                [str(out), *args],
                env=env,
                cwd=str(self.sb.root),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
                check=False,
            )
            return proc.returncode, proc.stdout.decode().strip()

        assert run("bogus")[0] == 2
        assert run("upload", "--dry-run")[0] == 6
        self.seed(1, consent=False)
        assert run("upload", "--force")[0] == 3
        self.sb.configure()
        assert run("consent") == (0, "yes")


class TestInProcess(CliCase):
    def test_kw_tele_now_is_ignored_without_the_test_flag(self):
        self.seed(1)
        env = self.sb.env(now=1)
        env.pop("KW_TELE_TEST")
        code, out, _ = self.call(["upload", "--dry-run"], env)
        assert code == 0
        observed = json.loads(out)["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]
        assert int(observed["observedTimeUnixNano"]) > 1_700_000_000 * 10**9
