import json

import pytest

import provenancehelpers as ph
from provenancehelpers import (
    add_step,
    from_metadata,
    make_provenance,
    source,
    step,
    to_metadata,
    validate,
)


@pytest.fixture
def block():
    return make_provenance(
        "provenancehelpers",
        format_version="1.0",
        software=["pytest", "not-installed-package"],
        sources=[source("/home/me/data/BDT_ED2026-03-15.gpkg", edition="2026-03-15")],
        parameters={"tolerance": 1.0},
        steps=[step("parse", {"rural": False})],
    )


def test_make_provenance(block):
    assert block["provenance_version"] == 1
    assert block["producer"]["name"] == "provenancehelpers"
    assert block["producer"]["format_version"] == "1.0"
    assert block["producer"]["version"] == block["software"]["provenancehelpers"]
    assert block["software"]["not-installed-package"] is None
    assert block["software"]["pytest"]
    assert block["parameters"] == {"tolerance": 1.0}
    assert [s["name"] for s in block["steps"]] == ["parse"]
    assert validate(block) == []


def test_source_keeps_only_the_name():
    s = source("/Users/someone/Library/OneDrive/BDT.gpkg", dataset="BDTOPO/Sources/x")
    assert s == {"file": "BDT.gpkg", "dataset": "BDTOPO/Sources/x"}


def test_make_provenance_minimal():
    block = make_provenance("provenancehelpers", created="2026-12-23T09:00:00+00:00")
    assert block["created"] == "2026-12-23T09:00:00+00:00"
    assert block["sources"] == [] and block["steps"] == []
    assert validate(block) == []


def test_make_provenance_requires_json():
    with pytest.raises(TypeError, match="JSON"):
        make_provenance("provenancehelpers", parameters={"x": object()})


def test_add_step(block):
    res = add_step(block, "filter", {"length": 20})
    assert [s["name"] for s in res["steps"]] == ["parse", "filter"]
    assert res["steps"][-1]["parameters"] == {"length": 20}
    assert [s["name"] for s in block["steps"]] == ["parse"]  # a copy
    assert validate(res) == []


@pytest.mark.parametrize(
    "change, message",
    [
        ({"provenance_version": 2}, "'provenance_version' must be 1"),
        ({"created": "yesterday"}, "'created' must be an ISO 8601"),
        ({"producer": {"version": "1"}}, "'producer' must have a 'name'"),
        ({"producer": {"name": "x", "author": "y"}}, "producer: unknown keys author"),
        ({"software": {"x": 1}}, "'software' must map"),
        ({"sources": {}}, "'sources' must be a list"),
        ({"sources": [{"edition": "2026"}]}, "source 1 must have a 'file'"),
        ({"sources": [{"file": "a/b.gpkg"}]}, "must be a name, not a path"),
        ({"sources": [{"file": "a", "url": "x"}]}, "source 1: unknown keys url"),
        ({"sources": [{"file": "a", "dataset": "x/y"}]}, "theme/category/dataset"),
        ({"sources": [{"file": "a", "modified": "?"}]}, "'modified' must be"),
        ({"parameters": []}, "'parameters' must be a mapping"),
        ({"steps": {}}, "'steps' must be a list"),
        ({"steps": [{"created": "2026-01-01"}]}, "step 1 must have a 'name'"),
        ({"steps": [{"name": "a", "x": 1}]}, "step 1: unknown keys x"),
        ({"steps": [{"name": "a", "created": "?"}]}, "step 1: 'created' must be"),
        ({"other": 1}, "unknown keys: other"),
    ],
)
def test_validate(block, change, message):
    problems = validate(block | change)
    assert any(message in p for p in problems), problems


def test_validate_not_a_mapping():
    assert validate([]) == ["the provenance must be a mapping"]


def test_validate_old_urbanstreets_block():
    old = {"format": "0.4", "source": {"fichier": "BDT.gpkg"}, "parser": {}}
    problems = validate(old)
    assert "'provenance_version' must be 1" in problems


# --- Parquet metadata -------------------------------------------------------


def test_to_and_from_metadata(block):
    md = to_metadata(block)
    assert list(md) == [b"provenance"]
    assert from_metadata(md) == block
    assert from_metadata({"provenance": md[b"provenance"]}) == block


@pytest.mark.parametrize("metadata", [None, {}, {b"provenance": b"not json"}])
def test_from_metadata_absent(metadata):
    assert from_metadata(metadata) is None


def test_from_metadata_geopandas_attrs():
    old = {"format": "0.4"}
    md = {b"PANDAS_ATTRS": json.dumps({"provenance": old, "crs": "x"}).encode()}
    assert from_metadata(md) == old


def test_from_metadata_pandas_attributes():
    old = {"format": "0.4"}
    md = {b"pandas": json.dumps({"attributes": {"provenance": old}}).encode()}
    assert from_metadata(md) == old


def test_provenance_key_first(block):
    md = {
        **to_metadata(block),
        b"PANDAS_ATTRS": json.dumps({"provenance": {"old": 1}}).encode(),
    }
    assert from_metadata(md) == block


def test_attach_and_read(block, tmp_path):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    table = pa.table({"id": [1]}).replace_schema_metadata({b"geo": b"{}"})
    table = ph.attach(table, block)
    assert table.schema.metadata[b"geo"] == b"{}"
    pq.write_table(table, tmp_path / "a.parquet")
    assert ph.read_provenance(tmp_path / "a.parquet") == block


def test_attach_schema(block):
    pa = pytest.importorskip("pyarrow")
    schema = ph.attach(pa.schema([("id", pa.int64())]), block)
    assert from_metadata(schema.metadata) == block


def test_write_dataset_keeps_provenance(block, tmp_path):
    pa = pytest.importorskip("pyarrow")
    ds = pytest.importorskip("pyarrow.dataset")
    table = ph.attach(pa.table({"id": [1, 2], "year": [2025, 2026]}), block)
    ds.write_dataset(
        table,
        tmp_path,
        format="parquet",
        partitioning=["year"],
        partitioning_flavor="hive",
    )
    files = sorted(tmp_path.rglob("*.parquet"))
    assert len(files) == 2
    assert all(ph.read_provenance(f) == block for f in files)
