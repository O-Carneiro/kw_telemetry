"""§1.1: parsing and rewriting of telemetry.config / telemetry.state, observed through
`consent` and `config`."""

import os

from helpers.cli_case import CliCase
from helpers import kvfile
from helpers.constants import CONFIG_KEYS

DEFAULTS = {
    "upload_interval": "86400",
    "upload_backoff": "3600",
    "batch_size": "500",
    "endpoint": "http://localhost:4318/v1/logs",
    "exclude_fields": "",
}


def listing(res):
    return kvfile.parse_kv(res.out)


class TestConfigGrammar(CliCase):
    def test_missing_files_mean_defaults(self):
        res = self.sb.run("config")
        assert res.code == 0, res
        out = listing(res)
        assert {k: out[k] for k in DEFAULTS} == DEFAULTS
        assert (out["last_attempt_at"], out["consecutive_failures"]) == ("0", "0")

    def test_every_construct_of_the_grammar_in_one_file(self):
        # CRLF, comments, blank lines, padding, duplicate keys, inline "#", "=" inside a value
        # and a last line without newline.
        self.sb.write_config(
            "# batch_size=9\r\n"
            "\n"
            "   \n"
            "  # upload_backoff=9\n"
            "  upload_interval \t=\t 77  \r\n"
            "batch_size=5\n"
            "batch_size=7\r\n"
            "upload_backoff=9 # nine\n"
            "telemetry_consent=yes\n"
            "instance_id=i\n"
            "consented_endpoint=http://h/x?a=b&c=d\n"
            "endpoint=http://h/x?a=b&c=d"
        )
        out = listing(self.sb.run("config"))
        assert {k: out[k] for k in CONFIG_KEYS} == {
            "telemetry_consent": "yes",
            "instance_id": "i",
            "consented_endpoint": "http://h/x?a=b&c=d",
            "endpoint": "http://h/x?a=b&c=d",
            "upload_interval": "77",
            "upload_backoff": "3600",
            "batch_size": "7",
            "exclude_fields": "",
        }
        assert self.sb.run("consent").out.strip() == "yes"

    # Each file sets every validated key; the three numbers share one integer grammar.
    FILES = [
        (
            {
                "batch_size": "1",
                "upload_interval": "1",
                "upload_backoff": "31536000",
                "exclude_fields": " a.b ,, c.d , a.b ,not.a.key",
                "endpoint": "https://collector.example.org:4318/v1/logs",
            },
            {
                "batch_size": "1",
                "upload_interval": "1",
                "upload_backoff": "31536000",
                "exclude_fields": "a.b,c.d,not.a.key",
                "endpoint": "https://collector.example.org:4318/v1/logs",
            },
        ),
        (
            {
                "batch_size": "5000",
                "upload_interval": "31536000",
                "upload_backoff": "007",
                "exclude_fields": ",,,",
                "endpoint": "ftp://host/x",
            },
            {
                "batch_size": "5000",
                "upload_interval": "31536000",
                "upload_backoff": "3600",
                "exclude_fields": "",
                "endpoint": DEFAULTS["endpoint"],
            },
        ),
        (
            {
                "batch_size": "5001",
                "upload_interval": "31536001",
                "upload_backoff": "31536001",
                "exclude_fields": "",
                "endpoint": "http:///v1/logs",
            },
            DEFAULTS,
        ),
        (
            {
                "batch_size": "",
                "upload_interval": "0",
                "upload_backoff": "abc",
                "exclude_fields": "",
                "endpoint": "",
            },
            DEFAULTS,
        ),
        (
            {
                "batch_size": "08",
                "upload_interval": "abc",
                "upload_backoff": "0",
                "exclude_fields": "",
                "endpoint": "",
            },
            DEFAULTS,
        ),
    ]

    def test_values_follow_their_grammar_or_fall_back_to_the_default(self):
        got, expected = [], []
        for written, listed in self.FILES:
            self.sb.write_config("".join(f"{k}={v}\n" for k, v in written.items()))
            out = listing(self.sb.run("config"))
            got.append({k: out[k] for k in DEFAULTS})
            expected.append(listed)
        assert got == expected


class TestStateGrammar(CliCase):
    def test_integers_follow_the_config_grammar_and_unknown_status_is_empty(self):
        self.seed(1)
        self.sb.write_state()
        self.sb.state_path.write_bytes(
            b"last_attempt_at=-5\r\nlast_success_at=999999999999999999\n"
            b"last_status=exploded\r\nconsecutive_failures=+3"
        )
        res = self.sb.run("config")
        out = listing(res)
        assert (
            out["last_attempt_at"],
            out["last_success_at"],
            out["consecutive_failures"],
            out["last_status"],
        ) == ("0", "999999999999999999", "0", "")
        # an 18-digit time is valid state and must not crash the summary
        assert self.sb.run("info").code == 0

    def test_every_documented_status_is_accepted(self):
        statuses = [
            "ok",
            "partial",
            "http-503",
            "error:timeout",
            "error:connection",
            "error:schema",
            "error:nodb",
            "error:internal",
        ]
        got = []
        for status in statuses:
            self.sb.write_state(last_status=status)
            got.append(listing(self.sb.run("config"))["last_status"])
        assert got == statuses


class TestRewrite(CliCase):
    def test_rewrite_keeps_unknown_lines_comments_and_key_positions(self):
        self.sb.write_config(
            "# keep me\nfoo=bar\nbatch_size=5\n\nzzz = 1\nupload_backoff=60"
        )
        alias = self.sb.root / "alias.config"
        os.link(self.sb.config_path, alias)
        res = self.sb.run(
            "config", "--set-batch-size", "9", "--set-upload-interval", "100"
        )
        assert res.code == 0, res
        assert self.sb.read_config_text() == (
            "# keep me\nfoo=bar\nbatch_size=9\n\nzzz = 1\nupload_backoff=60\nupload_interval=100\n"
        )
        # A hard link to the old inode proves the file was replaced, not edited in place.
        assert alias.read_text().startswith("# keep me\nfoo=bar\nbatch_size=5\n")
        assert [p.name for p in self.sb.config_path.parent.iterdir()] == [
            "telemetry.config"
        ]

    def test_consent_rewrite_keeps_unknown_lines_and_exclude_fields(self):
        self.sb.write_config(
            "# note\nfoo=bar\nendpoint=http://h/x\nexclude_fields=a.b, c.d\n"
        )
        assert self.sb.run("consent", "--set", "yes").code == 0
        lines = self.sb.read_config_text().splitlines()
        assert lines[:4] == [
            "# note",
            "foo=bar",
            "endpoint=http://h/x",
            "exclude_fields=a.b, c.d",
        ]
        assert self.sb.run("config", "--set-batch-size", "9").code == 0
        assert "exclude_fields=a.b, c.d" in self.sb.read_config_text().splitlines()
        assert listing(self.sb.run("config"))["exclude_fields"] == "a.b,c.d"
        assert self.sb.read_config()["consented_endpoint"] == "http://h/x"
