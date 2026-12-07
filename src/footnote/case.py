"""A case file lists filings, where they came from and when the public could first read them."""

from __future__ import annotations

import hashlib
import tomllib
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from .mapping import Override
from .models import FootnoteError

OVERRIDE_KEYS = {"field", "page", "label", "reason"}
TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Entry:
    company: str
    path: Path
    url: str
    sha256: str
    published: date
    basis: str
    note: str
    pages: Mapping[str, int] | None
    overrides: tuple[Override, ...]


@dataclass(frozen=True)
class Case:
    title: str
    entries: tuple[Entry, ...]


def _override(raw: Mapping[str, Any]) -> Override:
    if missing := OVERRIDE_KEYS - raw.keys():
        raise FootnoteError(f"override is missing {', '.join(sorted(missing))}")
    if extra := raw.keys() - OVERRIDE_KEYS:
        raise FootnoteError(f"override may only point to a row; remove {', '.join(sorted(extra))}")
    return Override(**raw)


def _entry(raw: Mapping[str, Any], folder: Path) -> Entry:
    path = folder / raw["file"]
    if not path.resolve().is_relative_to(folder.resolve()):
        raise FootnoteError(f"{raw['file']} is outside the case folder")
    return Entry(
        company=raw["company"], path=path, url=raw["url"], sha256=raw["sha256"],
        published=raw["published"], basis=raw.get("basis", "consolidated"),
        note=raw.get("note", ""), pages=raw.get("pages"),
        overrides=tuple(_override(o) for o in raw.get("override", ())),
    )


def load_case(path: Path) -> Case:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        return Case(raw["title"], tuple(_entry(f, path.parent) for f in raw["filing"]))
    except FileNotFoundError as error:
        raise FootnoteError(f"{path} not found") from error
    except (tomllib.TOMLDecodeError, KeyError) as error:
        raise FootnoteError(f"{path.name} is not a valid case file: {error}") from error


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return bytes(response.read())


def fetch(entry: Entry, download: Callable[[str], bytes] = _download) -> None:
    """Save the filing only if it is byte for byte the one the case was built on."""
    if not entry.url.startswith("https://"):
        raise FootnoteError(f"refusing {entry.url}: only https sources are fetched")
    body = download(entry.url)
    if hashlib.sha256(body).hexdigest() != entry.sha256:
        raise FootnoteError(f"{entry.url} no longer matches the recorded hash")
    entry.path.parent.mkdir(parents=True, exist_ok=True)
    entry.path.write_bytes(body)
