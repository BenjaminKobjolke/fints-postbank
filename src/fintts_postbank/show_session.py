"""Show session mode - pick a saved session file and print what it contains.

Read-only: no bank contact, no credentials needed.
"""

from __future__ import annotations

import sys
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from fints.client import DATA_BLOB_MAGIC
from fints.types import SegmentSequence
from fints.utils import decompress_datablob

from fintts_postbank.config.settings import _get_project_root
from fintts_postbank.ui import get_valid_choice


def decode_session(blob: bytes) -> tuple[int, dict[str, Any]]:
    """Decode a session datablob into (blob version, data dict).

    Raises:
        ValueError: If the blob is not a python-fints session datablob.
    """
    try:
        return decompress_datablob(DATA_BLOB_MAGIC, blob)
    except zlib.error as e:
        raise ValueError(f"Not a valid session file: {e}") from e


def _bank_name(data: dict[str, Any]) -> str:
    bpa_bin = data.get("bpa_bin")
    if not bpa_bin:
        return "-"
    return str(getattr(SegmentSequence(bpa_bin).segments[0], "bank_name", "-"))


def _tan_methods(data: dict[str, Any]) -> list[tuple[str, str]]:
    bpd_bin = data.get("bpd_bin")
    if not bpd_bin:
        return []
    hitans = SegmentSequence(bpd_bin).find_segment_first("HITANS")
    if hitans is None:
        return []
    return [
        (str(p.security_function), str(p.name))
        for p in hitans.parameter.twostep_parameters
    ]


def _print_session(path: Path, version: int, data: dict[str, Any]) -> None:
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    selected = data.get("selected_security_function")

    print(f"\nFile:          {path.name}")
    print(f"Size:          {stat.st_size} bytes")
    print(f"Last modified: {modified}")
    print(f"Blob version:  {version}")
    print(f"Bank:          {_bank_name(data)}")
    print(f"System ID:     {data.get('system_id')}")
    print(f"BPD version:   {data.get('bpd_version')}")
    print(f"TAN medium:    {data.get('selected_tan_medium') or '-'}")

    methods = _tan_methods(data)
    print(f"\nTAN methods offered by the bank ({len(methods)}):")
    for function, name in methods:
        marker = "  *" if function == selected else ""
        print(f"  {function:<6} {name}{marker}")
    print(f"  * = selected in session ({selected or 'none'})")

    shown = {
        "system_id", "bpd_version", "selected_tan_medium",
        "selected_security_function", "bpd_bin", "bpa_bin",
    }
    other = {k: v for k, v in data.items() if k not in shown}
    if other:
        print("\nOther fields:")
        for key, value in other.items():
            if key.endswith("_bin"):
                value = f"<{len(value) if value else 0} bytes>"
            print(f"  {key}: {value}")


def main() -> int:
    """List session files, let the user choose one, print its contents."""
    files = sorted(_get_project_root().glob(".fints_session*"))
    if not files:
        print("No session files found.")
        return 1

    if len(files) == 1:
        path = files[0]
    else:
        print("Session files:")
        for i, f in enumerate(files):
            print(f"  {i} {f.name}")
        path = files[get_valid_choice("Choice: ", len(files) - 1)]

    try:
        version, data = decode_session(path.read_bytes())
    except ValueError as e:
        print(f"\n{path.name}: {e}")
        return 1

    _print_session(path, version, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
