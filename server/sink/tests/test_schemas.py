"""GET /analysis/schemas and /analysis/schema/{schema}/attributes (D58)."""
from conftest import eid, ex, get_ok, payload, post_json, post_recs, record, s

LABEL = "kw.executed.command_label"


def attrs(*pairs):
    return [{"name": n, "records": c} for n, c in sorted(pairs)]


def no_body_record():
    rec = record("executed", eid(), {})
    rec["body"] = {}  # a record without a schema is not a schema of its own
    return rec


# ---- /analysis/schemas

def test_schemas_empty_store(client):
    assert get_ok(client, "/analysis/schemas") == {"schemas": []}


def test_schemas_lists_records_and_installs_sorted_without_attributes(client):
    post_recs(client, [ex(), ex(), record("timebox", eid(), {"kw.timebox.tag": s("t")}),
                       no_body_record()], instance="a")
    post_recs(client, [ex(extra={"kw.hardware.gpu": s("rtx")}), ex()], instance="b")

    assert get_ok(client, "/analysis/schemas") == {"schemas": [
        {"schema": "executed", "records": 4, "installs": 2},
        {"schema": "timebox", "records": 1, "installs": 1},
    ]}


def test_schemas_installs_ignore_empty_and_null_ids(client):
    post_recs(client, [ex()], instance="a")
    post_recs(client, [ex()], instance="")
    # A resource with no service.instance.id at all gives a NULL install id.
    body = payload([ex()])
    body["resourceLogs"][0]["resource"]["attributes"] = []
    assert post_json(client, body).status_code == 200

    assert get_ok(client, "/analysis/schemas") == {
        "schemas": [{"schema": "executed", "records": 3, "installs": 1}]}


# ---- /analysis/schema/{schema}/attributes

def test_attributes_sorted_with_record_counts(client):
    post_recs(client, [ex(), ex(extra={"kw.hardware.gpu": s("rtx")}),
                       record("timebox", eid(), {"kw.timebox.tag": s("t")})])

    assert get_ok(client, "/analysis/schema/executed/attributes") == {
        "schema": "executed",
        "attributes": attrs(("kw.event.id", 2), ("kw.event.kind", 2), (LABEL, 2),
                            ("kw.executed.status", 2), ("kw.executed.elapsed_time_in_secs", 2),
                            ("kw.hardware.gpu", 1)),
    }


def test_attributes_unknown_schema_is_404(client):
    post_recs(client, [ex()])
    r = client.get("/analysis/schema/executed /attributes")  # a near miss of a present schema
    assert r.status_code == 404
    assert r.json() == {"error": "unknown schema: executed "}

