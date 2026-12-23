"""The provenance block: what a data file was made from, and how.

A JSON object stored in the ``provenance`` key of the Parquet schema metadata,
so that each file describes itself, even copied alone. Keys:

- ``provenance_version`` (1);
- ``created``: ISO 8601 date and time of the file;
- ``producer``: ``{name, version, format_version}``, the package that wrote the
  file and the version of its output format;
- ``software``: ``{package: version}``, the versions that change the result;
- ``sources``: ``[{file, edition, dataset, modified}]``, ``file`` being a name,
  never a path (a path would publish the user's folders);
- ``parameters``: the parameters of the whole processing;
- ``steps``: ``[{name, created, parameters}]``, the processing steps in order.

Only ``provenance_version``, ``created`` and ``producer.name`` are required.
"""

import json
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path, PurePath

PROVENANCE_VERSION = 1
METADATA_KEY = b"provenance"
"""Key of the Parquet schema metadata."""

KEYS = (
    "provenance_version",
    "created",
    "producer",
    "software",
    "sources",
    "parameters",
    "steps",
)
PRODUCER_KEYS = ("name", "version", "format_version")
SOURCE_KEYS = ("file", "edition", "dataset", "modified")
STEP_KEYS = ("name", "created", "parameters")


def now() -> str:
    """The current UTC time, ISO 8601, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def versions(packages: Iterable[str]) -> dict[str, str | None]:
    """Installed versions of packages, None for a missing one."""
    res = {}
    for name in packages:
        try:
            res[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            res[name] = None
    return res


def source(
    path: str | PurePath,
    edition: str | None = None,
    dataset: str | None = None,
    modified: str | None = None,
) -> dict:
    """A source: the name of a file (never its folder) and what is known of it.

    Args:
        path: The source file; only its name is kept.
        edition: Its edition, an ISO date when known (``"2026-03-15"``).
        dataset: Its dataset in a catalog, ``theme/category/dataset``.
        modified: Its last change, ISO 8601.
    """
    res = {"file": PurePath(path).name}
    for key, value in (
        ("edition", edition),
        ("dataset", dataset),
        ("modified", modified),
    ):
        if value is not None:
            res[key] = value
    return res


def make_provenance(
    producer: str,
    *,
    format_version: str | None = None,
    software: Iterable[str] = (),
    sources: Iterable[Mapping] = (),
    parameters: Mapping | None = None,
    steps: Iterable[Mapping] = (),
    created: str | None = None,
) -> dict:
    """Builds a provenance block.

    Args:
        producer: Name of the installed package that writes the file; its
            version is read with ``importlib.metadata``.
        format_version: Version of the producer's output format.
        software: Other packages whose version changes the result.
        sources: Sources, see ``source()``.
        parameters: Parameters of the processing (JSON values).
        steps: Steps, see ``step()``.
        created: Creation time, ``now()`` by default.
    """
    producer_block = {"name": producer, "version": versions([producer])[producer]}
    if format_version is not None:
        producer_block["format_version"] = format_version
    block = {
        "provenance_version": PROVENANCE_VERSION,
        "created": created or now(),
        "producer": producer_block,
        "software": versions([producer, *software]),
        "sources": [dict(s) for s in sources],
        "parameters": dict(parameters or {}),
        "steps": [dict(s) for s in steps],
    }
    _check_json(block)
    return block


def step(
    name: str, parameters: Mapping | None = None, created: str | None = None
) -> dict:
    """A processing step."""
    return {
        "name": name,
        "created": created or now(),
        "parameters": dict(parameters or {}),
    }


def add_step(provenance: Mapping, name: str, parameters: Mapping | None = None) -> dict:
    """A copy of a provenance block with a step added at the end."""
    res = dict(provenance)
    res["steps"] = [*res.get("steps", []), step(name, parameters)]
    _check_json(res)
    return res


def _check_json(block: Mapping) -> None:
    try:
        json.dumps(block)
    except (TypeError, ValueError) as e:
        raise TypeError(f"The provenance must hold JSON values: {e}") from None


def _is_iso(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _unknown(where: str, mapping: Mapping, allowed: tuple[str, ...]) -> list[str]:
    extra = set(mapping) - set(allowed)
    return [f"{where}: unknown keys {', '.join(sorted(extra))}"] if extra else []


def validate(provenance) -> list[str]:
    """Returns the problems of a provenance block (empty if it is valid)."""
    if not isinstance(provenance, Mapping):
        return ["the provenance must be a mapping"]
    problems = []
    unknown = set(provenance) - set(KEYS)
    if unknown:
        problems.append(f"unknown keys: {', '.join(sorted(unknown))}")
    if provenance.get("provenance_version") != PROVENANCE_VERSION:
        problems.append(f"'provenance_version' must be {PROVENANCE_VERSION}")
    if not _is_iso(provenance.get("created")):
        problems.append("'created' must be an ISO 8601 date and time")

    producer = provenance.get("producer")
    if not isinstance(producer, Mapping) or not isinstance(producer.get("name"), str):
        problems.append("'producer' must have a 'name'")
    else:
        problems += _unknown("producer", producer, PRODUCER_KEYS)

    software = provenance.get("software", {})
    if not isinstance(software, Mapping) or not all(
        isinstance(k, str) and (v is None or isinstance(v, str))
        for k, v in software.items()
    ):
        problems.append("'software' must map package names to versions")

    sources = provenance.get("sources", [])
    if not isinstance(sources, list):
        problems.append("'sources' must be a list")
    else:
        for i, s in enumerate(sources, 1):
            if not isinstance(s, Mapping) or not isinstance(s.get("file"), str):
                problems.append(f"source {i} must have a 'file'")
                continue
            problems += _unknown(f"source {i}", s, SOURCE_KEYS)
            if "/" in s["file"] or "\\" in s["file"]:
                problems.append(f"source {i}: 'file' must be a name, not a path")
            dataset = s.get("dataset")
            if dataset is not None and (
                not isinstance(dataset, str) or len(dataset.split("/")) != 3
            ):
                problems.append(f"source {i}: 'dataset' must be theme/category/dataset")
            if "modified" in s and not _is_iso(s["modified"]):
                problems.append(f"source {i}: 'modified' must be an ISO 8601 date")

    if not isinstance(provenance.get("parameters", {}), Mapping):
        problems.append("'parameters' must be a mapping")

    steps = provenance.get("steps", [])
    if not isinstance(steps, list):
        problems.append("'steps' must be a list")
    else:
        for i, s in enumerate(steps, 1):
            if not isinstance(s, Mapping) or not isinstance(s.get("name"), str):
                problems.append(f"step {i} must have a 'name'")
                continue
            problems += _unknown(f"step {i}", s, STEP_KEYS)
            if "created" in s and not _is_iso(s["created"]):
                problems.append(f"step {i}: 'created' must be an ISO 8601 date")
    return problems


# --- Parquet metadata -------------------------------------------------------


def to_metadata(provenance: Mapping) -> dict[bytes, bytes]:
    """The Parquet schema metadata entry of a provenance block."""
    return {METADATA_KEY: json.dumps(provenance, ensure_ascii=False).encode()}


def attach(table, provenance: Mapping):
    """A copy of a pyarrow Table (or Schema) with the provenance in its metadata.

    The other metadata (``geo``, ``pandas``…) is kept. Write the table with
    ``pyarrow.parquet.write_table`` or ``pyarrow.dataset.write_dataset``.
    """
    existing = (
        dict(table.schema.metadata or {})
        if hasattr(table, "schema")
        else (dict(table.metadata or {}))
    )
    existing.update(to_metadata(provenance))
    if hasattr(table, "replace_schema_metadata"):
        return table.replace_schema_metadata(existing)
    return table.with_metadata(existing)


def _json(value):
    if isinstance(value, bytes | str):
        try:
            return json.loads(value)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
    return None


def from_metadata(metadata: Mapping | None) -> dict | None:
    """The provenance stored in Parquet schema metadata, None if absent.

    Reads the ``provenance`` key, or else the ``provenance`` entry of the
    DataFrame attrs written by geopandas (``PANDAS_ATTRS`` key) or by pandas
    (``attributes`` of the ``pandas`` key), as urbanstreets did before this
    package. The block is returned as stored, not validated: an older block
    has no ``provenance_version``.
    """
    if not metadata:
        return None
    md = {k.encode() if isinstance(k, str) else k: v for k, v in metadata.items()}
    value = _json(md.get(METADATA_KEY))
    if isinstance(value, dict):
        return value
    attrs = _json(md.get(b"PANDAS_ATTRS"))
    if isinstance(attrs, dict) and isinstance(attrs.get("provenance"), dict):
        return attrs["provenance"]
    pandas = _json(md.get(b"pandas"))
    if isinstance(pandas, dict):
        prov = (pandas.get("attributes") or {}).get("provenance")
        if isinstance(prov, dict):
            return prov
    return None


def read_provenance(path: str | Path) -> dict | None:
    """The provenance of a Parquet file (its footer only), None if absent.

    Needs pyarrow (not a dependency of this package).
    """
    try:
        import pyarrow.parquet as pq
    except ImportError:  # pragma: no cover - depends on the environment
        raise ImportError("read_provenance needs pyarrow.") from None
    return from_metadata(pq.read_schema(path).metadata)
