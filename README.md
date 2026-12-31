# provenancehelpers

A small, dependency-free convention for the provenance of data files: what a
file was made from, and how. The block is JSON, stored in the `provenance` key
of the Parquet schema metadata, so that each file describes itself, even when
it is copied alone.

```json
{
  "provenance_version": 1,
  "created": "2026-12-23T09:00:00+00:00",
  "producer": {"name": "urbanstreets", "version": "0.4.1", "format_version": "0.4"},
  "software": {"urbanstreets": "0.4.1", "pandasgraph": "1.0.2"},
  "sources": [
    {
      "file": "BDT_3-5_GPKG_LAMB93_R93-ED2026-03-15.gpkg",
      "edition": "2026-03-15",
      "dataset": "BDTOPO/Sources/bdtopo",
      "modified": "2026-03-26T11:56:04Z"
    }
  ],
  "parameters": {"rural": false},
  "steps": [
    {"name": "parser", "created": "2026-12-23T08:50:00+00:00", "parameters": {"tolerance": 1}},
    {"name": "filter", "created": "2026-12-23T09:00:00+00:00", "parameters": {"length": 20}}
  ]
}
```

Only `provenance_version`, `created` and `producer.name` are required. A
source `file` is a name, never a path: a path would publish the user's folders.
`dataset` refers to a dataset of a catalog (`theme/category/dataset`, see
cataloghelpers).

## Write

```python
import pyarrow.parquet as pq
import provenancehelpers as ph

prov = ph.make_provenance(
    "urbanstreets",
    format_version="0.4",
    software=["pandasgraph", "geometryhelpers"],
    sources=[ph.source(path, edition="2026-03-15")],
    parameters={"rural": False},
)
prov = ph.add_step(prov, "filter", {"length": 20})

table = ph.attach(table, prov)  # a pyarrow Table; other metadata (geo) is kept
pq.write_table(table, "roads.parquet")  # or pyarrow.dataset.write_dataset
```

## Read

```python
ph.read_provenance("roads.parquet")  # needs pyarrow
ph.from_metadata(schema.metadata)  # from any Parquet schema metadata
ph.validate(prov)  # list of problems, empty if valid
```

`from_metadata` also reads a block stored in the DataFrame attrs by geopandas
(`PANDAS_ATTRS`) or pandas (`attributes` of the `pandas` key).

## Columns

The columns can be documented too, each in the metadata of its Parquet field
(keys `description`, `unit`, `values`, `source_column`, `reference`,
`reference_edition` and `defines`; only `description` is required). `values` lists the codes of a column and their labels; its keys
are read back as text.

```python
columns = {
    "longueur": {"description": "Longueur de l'arc", "unit": "m"},
    "amenagement": {
        "description": "Type d'aménagement cyclable",
        "values": {"P": "Piste", "B": "Bande"},
        "source_column": "amenagement_cyclable",
    },
}
ph.validate_columns(columns)  # list of problems, empty if valid
table = ph.attach_columns(table, columns)  # a pyarrow Table or Schema
ph.read_columns("roads.parquet")  # needs pyarrow, reads the footer only
ph.columns_from_schema(schema)  # from any pyarrow Schema
```

A column of identifiers names their type in `reference`, and their year or ISO
date in `reference_edition`. The column that describes these identifiers, one row
for each, has `defines` instead:

```python
{"commune": {"description": "Commune", "reference": "commune", "reference_edition": "2026"}}
{"code_commune": {"description": "Code INSEE", "defines": "commune"}}
```

The types are free short names (lower case letters, digits and `_`): the tools
that read the files know those that they can check.

`attach_columns` replaces only its own keys of a field metadata and ignores
the declared columns absent from the table. Field metadata is lost through a
pandas or geopandas DataFrame: attach the columns to the pyarrow Table just
before writing it.

## Install

```bash
pixi add --channel https://prefix.dev/urbandev provenancehelpers
```
