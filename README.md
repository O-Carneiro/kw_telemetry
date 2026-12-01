# kw_telemetry

Opt-in usage telemetry for [kworkflow](https://github.com/kworkflow/kworkflow) (kw), built on
OpenTelemetry. This repository holds the client and the server code. kw's side, the gate that decides
when to upload, lives on the `telemetry` branch of the kw fork,
[O-Carneiro/kworkflow](https://github.com/O-Carneiro/kworkflow/tree/telemetry), a separate repository.

```
kw --spawns--> kw_tele --OTLP/JSON over HTTP--> collector --> sink (SQLite)
```

| path | what |
|---|---|
| `kw_tele/` | `kw_tele`, the uploader kw starts: reads kw's local database and sends the consented records ([README](kw_tele/README.md)) |
| `server/` | OpenTelemetry Collector config and the FastAPI sink ([README](server/README.md)) |

The kw tests need a kw checkout on the `telemetry` branch next to this one:

```sh
git clone https://github.com/O-Carneiro/kw_telemetry
git clone --branch telemetry https://github.com/O-Carneiro/kworkflow
```

## Installing kw with kw_tele

From the kw checkout, `setup.sh` installs kw and `kw_tele`, building it from this checkout:

```sh
cd kworkflow
KW_TELE_PATH=../kw_telemetry/kw_tele ./setup.sh -i
```

Without `KW_TELE_PATH`, `setup.sh` downloads the `kw_tele` file from this repository's latest release.
If the download fails, setup warns and continues without `kw_tele`.

## Tests

kw's telemetry tests run from the kw checkout. They need Linux, bash, sqlite3 and kw's own test
dependencies, including shunit2 (see kw's `documentation/content/tests.rst`):

```sh
( cd kworkflow && ./run_tests.sh test \
    'lib/telemetry_test|unit/telemetry_test|'\
'unit/telemetry_dispatch_test|unit/setup_kw_tele_test|'\
'unit/build_modules_test' )
```

kw_tele and the sink, from this repository:

```sh
( cd kw_tele && python3 -m venv .venv &&
    .venv/bin/pip install -r requirements-dev.txt &&
    .venv/bin/python -m pytest -q -m "not slow" )

( cd server/sink && python3 -m venv .venv &&
    .venv/bin/pip install -r requirements.txt -r requirements-dev.txt &&
    .venv/bin/python -m pytest -q )
```

The end-to-end validation (MOCK users, the real kw, kw_tele, collector and sink) lives in the monograph
repository, which holds this repository and kw as submodules:
[`validacao/run.sh` in tcc-public](https://github.com/O-Carneiro/tcc-public/tree/main/validacao).

This is the code of a capstone project (MAC0499, IME-USP).

## License

GPL-2.0-or-later, like kworkflow: you can redistribute and modify it under the terms of the GNU General
Public License, version 2 or (at your option) any later version. The full text is in [LICENSE](LICENSE).
