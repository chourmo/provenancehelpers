"""Documentation of the columns of a data file, stored with each column.

A declaration maps column names to what is known of them::

    COLUMNS = {
        "longueur": {"description": "Length of the arc", "unit": "m"},
        "amenagement": {
            "description": "Bike lane type",
            "values": {"P": "Bike path", "B": "Bike lane"},
            "source_column": "amenagement_cyclable",
        },
        "commune": {
            "description": "Commune of the arc",
            "reference": "commune",
            "reference_edition": "2026",
        },
    }

Keys: ``description`` (required), ``unit``, ``values`` (``{code: label}`` of a
coded column), ``source_column`` (its name in the source), ``reference``,
``reference_edition`` and ``defines``. They are
written in the metadata of each Arrow field (``values`` as JSON), so that the
Parquet file documents itself, even copied alone. The codes of ``values`` are
JSON object keys: they are read back as text.

A column of identifiers of something described elsewhere gives their type in
``reference`` (``commune``, ``adresse_ban``…), a short name shared by the
files that use it, and in ``reference_edition`` the year or the ISO date of the
identifiers, which change with time. The column of the file that describes them,
one row per identifier, has ``defines`` instead. The types are not listed
here: the tools that read the files know those that they can check.

pandas and geopandas drop field metadata: attach the columns to the pyarrow
Table that is written, after any DataFrame step.
"""

import json
import re
from collections.abc import Mapping
from pathlib import Path

COLUMN_KEYS = (
    "description",
    "unit",
    "values",
    "source_column",
    "reference",
    "reference_edition",
    "defines",
)
"""Keys of a column declaration, also the keys of the field metadata."""

_REFERENCE_TYPE = re.compile(r"[a-z][a-z0-9_]*")
_EDITION = re.compile(r"\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?")

_FIELD_KEYS = {key: key.encode() for key in COLUMN_KEYS}


def validate_columns(columns) -> list[str]:
    """Returns the problems of a columns declaration (empty if valid)."""
    if not isinstance(columns, Mapping):
        return ["columns must map column names to their documentation"]
    problems = []
    for name, column in columns.items():
        if not isinstance(name, str) or not name:
            problems.append(f"column name {name!r} must be a non-empty text")
            continue
        if not isinstance(column, Mapping):
            problems.append(f"column '{name}' must be a mapping")
            continue
        unknown = set(column) - set(COLUMN_KEYS)
        if unknown:
            problems.append(
                f"column '{name}': unknown keys {', '.join(sorted(unknown))}"
            )
        for key in ("description", "unit", "source_column"):
            value = column.get(key)
            if (key in column or key == "description") and not (
                isinstance(value, str) and value.strip()
            ):
                problems.append(f"column '{name}': '{key}' must be a non-empty text")
        problems += _reference_problems(name, column)
        values = column.get("values")
        if "values" in column and not (
            isinstance(values, Mapping)
            and values
            and all(
                isinstance(code, str | int) and not isinstance(code, bool)
                for code in values
            )
            and all(isinstance(label, str) and label for label in values.values())
        ):
            problems.append(
                f"column '{name}': 'values' must map codes (text or integer) to labels"
            )
    return problems


def _reference_problems(name: str, column: Mapping) -> list[str]:
    problems = []
    for key, pattern, expected in (
        ("reference", _REFERENCE_TYPE, "a type: lower case letters, digits and _"),
        ("defines", _REFERENCE_TYPE, "a type: lower case letters, digits and _"),
        ("reference_edition", _EDITION, "an ISO date: '2026', '2026-03-15'"),
    ):
        value = column.get(key)
        if key in column and not (isinstance(value, str) and pattern.fullmatch(value)):
            problems.append(f"column '{name}': '{key}' must be {expected}")
    if "reference" in column and "defines" in column:
        problems.append(f"column '{name}': give 'reference' or 'defines', not both")
    if "reference_edition" in column and "reference" not in column:
        problems.append(f"column '{name}': 'reference_edition' needs 'reference'")
    return problems


def _field_metadata(column: Mapping) -> dict[bytes, bytes]:
    result = {}
    for key in COLUMN_KEYS:
        if key not in column:
            continue
        value = column[key]
        if key == "values":
            value = json.dumps(
                {str(k): v for k, v in value.items()}, ensure_ascii=False
            )
        result[_FIELD_KEYS[key]] = value.encode()
    return result


def attach_columns(table, columns: Mapping):
    """A copy of a pyarrow Table (or Schema) with the columns documented.

    Each declared column present in the table gets its documentation in its
    field metadata, replacing a previous one; the other field metadata
    (GeoArrow extension…) and the schema metadata (``geo``, provenance) are
    kept. Declared columns absent from the table are ignored, so that a
    library can declare all the columns it may write.

    Raises:
        ValueError: If the declaration is not valid (see ``validate_columns``).
    """
    problems = validate_columns(columns)
    if problems:
        raise ValueError("; ".join(problems))
    schema = table.schema if hasattr(table, "schema") else table
    for i, field in enumerate(schema):
        if field.name not in columns:
            continue
        metadata = {
            k: v
            for k, v in (field.metadata or {}).items()
            if k not in _FIELD_KEYS.values()
        }
        metadata.update(_field_metadata(columns[field.name]))
        schema = schema.set(i, field.with_metadata(metadata))
    return table.cast(schema) if hasattr(table, "schema") else schema


def columns_from_schema(schema) -> dict[str, dict]:
    """The documentation of the columns of a pyarrow Schema, by name.

    Only the documented columns are returned; a ``values`` that is not valid
    JSON is left out.
    """
    result = {}
    for field in schema:
        metadata = field.metadata or {}
        column = {}
        for key, field_key in _FIELD_KEYS.items():
            if field_key not in metadata:
                continue
            value = metadata[field_key].decode(errors="replace")
            if key == "values":
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    continue
            column[key] = value
        if column:
            result[field.name] = column
    return result


def read_columns(path: str | Path) -> dict[str, dict]:
    """The documentation of the columns of a Parquet file (its footer only).

    Needs pyarrow (not a dependency of this package).
    """
    try:
        import pyarrow.parquet as pq
    except ImportError:  # pragma: no cover - depends on the environment
        raise ImportError("read_columns needs pyarrow.") from None
    return columns_from_schema(pq.read_schema(path))
