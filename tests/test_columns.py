"""Documentation of the columns, in the field metadata."""

import json

import pytest

import provenancehelpers as ph

try:
    import pyarrow as pa
    import pyarrow.parquet as pq
except ImportError:  # the oldest environment has no pyarrow
    pa = pq = None

needs_arrow = pytest.mark.skipif(pa is None, reason="pyarrow is not installed")

COLUMNS = {
    "longueur": {"description": "Longueur de l'arc", "unit": "m"},
    "amenagement": {
        "description": "Type d'aménagement cyclable",
        "values": {"P": "Piste", "B": "Bande"},
        "source_column": "amenagement_cyclable",
    },
    "absente": {"description": "Colonne non écrite"},
}


def table():
    t = pa.table({"longueur": [12.5], "amenagement": ["P"], "autre": [1]})
    return t.replace_schema_metadata({b"geo": b"{}"})


@pytest.mark.parametrize(
    "columns, ok",
    [
        (COLUMNS, True),
        ({"a": {"description": "x", "values": {1: "un", 2: "deux"}}}, True),
        ({"a": {"unit": "m"}}, False),
        ({"a": {"description": ""}}, False),
        ({"a": {"description": "x", "other": 1}}, False),
        ({"a": {"description": "x", "values": {}}}, False),
        ({"a": {"description": "x", "values": {True: "oui"}}}, False),
        ({"a": {"description": "x", "values": {"P": ""}}}, False),
        ({"a": {"description": "x", "unit": 3}}, False),
        ({"": {"description": "x"}}, False),
        ({"a": "x"}, False),
        (["a"], False),
    ],
)
def test_validate_columns(columns, ok):
    assert (ph.validate_columns(columns) == []) is ok


@needs_arrow
def test_attach_and_read(tmp_path):
    t = ph.attach(table(), ph.make_provenance("pytest"))
    t = ph.attach_columns(t, COLUMNS)
    assert t.schema.metadata[b"geo"] == b"{}"
    pq.write_table(t, tmp_path / "a.parquet")
    columns = ph.read_columns(tmp_path / "a.parquet")
    assert columns == {
        "longueur": {"description": "Longueur de l'arc", "unit": "m"},
        "amenagement": {
            "description": "Type d'aménagement cyclable",
            "values": {"P": "Piste", "B": "Bande"},
            "source_column": "amenagement_cyclable",
        },
    }
    assert ph.read_provenance(tmp_path / "a.parquet")["producer"]["name"] == "pytest"


@needs_arrow
def test_attach_replaces_and_keeps_other_field_metadata():
    t = table()
    field = t.schema.field("longueur").with_metadata({b"ARROW:extension:name": b"x"})
    t = t.cast(t.schema.set(0, field))
    t = ph.attach_columns(t, {"longueur": {"description": "v1", "unit": "km"}})
    t = ph.attach_columns(t, {"longueur": {"description": "v2"}})
    metadata = t.schema.field("longueur").metadata
    assert metadata[b"ARROW:extension:name"] == b"x"
    assert metadata[b"description"] == b"v2"
    assert b"unit" not in metadata


@needs_arrow
def test_integer_codes_read_back_as_text():
    schema = ph.attach_columns(
        pa.schema([("n", pa.int8())]), {"n": {"description": "x", "values": {1: "un"}}}
    )
    assert isinstance(schema, pa.Schema)
    assert json.loads(schema.field("n").metadata[b"values"]) == {"1": "un"}
    assert ph.columns_from_schema(schema)["n"]["values"] == {"1": "un"}


@needs_arrow
def test_invalid_declaration():
    with pytest.raises(ValueError, match="description"):
        ph.attach_columns(table(), {"longueur": {"unit": "m"}})


@needs_arrow
def test_invalid_values_json_left_out():
    field = pa.field("a", pa.int8(), metadata={b"description": b"x", b"values": b"{"})
    assert ph.columns_from_schema(pa.schema([field])) == {"a": {"description": "x"}}
