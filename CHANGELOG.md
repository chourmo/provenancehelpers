# Changelog

Changes of provenancehelpers, by version. Versions are published on the
`https://prefix.dev/urbandev` conda channel.

## 0.3.0 (2026-12-31)

- Keys `reference`, `reference_edition` and `defines` of a column: the type of its
  identifiers (`commune`, `adresse_ban`…), their year or date, and the column that
  describes them, one row per identifier.
- The conda package constrains pyarrow (`>=24.0.0,<27`) when it is installed,
  and pip has it as the `parquet` extra. Tests also run on macOS and Windows.

## 0.2.0 (2026-12-23)

- Documentation of the columns, in the metadata of the Parquet fields: keys
  `description` (required), `unit`, `values` (codes and labels) and
  `source_column`, with `COLUMN_KEYS`, `validate_columns`, `attach_columns`,
  `columns_from_schema` and `read_columns`.

## 0.1.0 (2026-12-23)

- First version: the provenance block (version 1) and its helpers:
  `make_provenance`, `source`, `step`, `add_step`, `versions`, `now`,
  `validate`, `to_metadata`, `from_metadata`, `attach`, `read_provenance`.
