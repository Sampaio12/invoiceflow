"""JSON storage with atomic writes, a .bak backup and schema versioning.
A corrupt store is never silently overwritten: load() raises StoreError."""

from __future__ import annotations

import json
import os
import shutil
import tempfile

SCHEMA_VERSION = 1


class StoreError(Exception):
    pass


def empty_store() -> dict:
    return {"schema_version": SCHEMA_VERSION, "counters": {"client": 0, "invoice": 0},
            "clients": [], "invoices": []}


class JsonStore:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> dict:
        if not os.path.exists(self.path):
            return empty_store()
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise StoreError(f"data file is corrupt ({e}); restore from {self.path}.bak or fix it manually")
        except OSError as e:
            raise StoreError(f"cannot read data file: {e}")
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            raise StoreError("unsupported or missing schema_version in data file")
        for key in ("clients", "invoices", "counters"):
            if key not in data:
                raise StoreError(f"data file is missing '{key}'")
        return data

    def save(self, data: dict) -> None:
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        if os.path.exists(self.path):
            try:
                shutil.copyfile(self.path, self.path + ".bak")
            except OSError:
                pass  # backup is best-effort; the atomic write below is the guarantee
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            os.replace(tmp, self.path)
        except OSError as e:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise StoreError(f"cannot write data file: {e}")
