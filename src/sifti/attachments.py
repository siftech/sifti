"""Attachments kept on the server, with small signed records in the browser.

A chat input's uploads are written to an attachment store, keyed by their
SHA-256, and the browser holds only records:

    {"id": "ni:///sha-256;...", "name": "report.pdf", "size": 48213,
     "type": "application/pdf", "sig": "...", "preview": "data:..." (images)}

so files cross the network once, on upload, rather than with every callback.
A callback gets a file's bytes with attachment_bytes(record), which first
checks the record's signature: records come back from the browser, so
anything unsigned, altered, or signed for another scope is refused, and a
file can't be read by guessing or copying its hash.

Stores are pluggable (AttachmentStore); the default, FolderStore, keeps
files in a folder (sifti.server puts it under cache_dir), dropping each a
while after its last use. Files removed from the tray are deleted, unless a
sent message refers to them (mark_sent).

Background callbacks run in other processes: configure_attachments also
records the default store's folder and the key in the environment
(SIFTI_ATTACHMENTS_DIR, SIFTI_ATTACHMENTS_KEY), which those processes inherit.
A store of an app's own must be configured in them likewise.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import io
import json
import logging
import mimetypes
import os
import secrets
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger("sifti")

DIGEST_PREFIX = "ni:///sha-256;"
FOLDER_VARIABLE = "SIFTI_ATTACHMENTS_DIR"
KEY_VARIABLE = "SIFTI_ATTACHMENTS_KEY"
DEFAULT_MAX_SIZE = 25_000_000  # bytes, per file
PREVIEW_PIXELS = 96  # an image preview's longest side


class AttachmentError(Exception):
    """An attachment that can't be used: a record not signed by this server
    (or for this scope), a file too large, or one no longer stored."""


class AttachmentStore(Protocol):
    """Where attachments' bytes live, by their id (digest of their bytes)."""

    def put(self, data: bytes) -> str:
        """Store bytes; returns their id (ni:///sha-256;...)."""
        ...

    def get(self, attachment_id: str) -> bytes:
        """The bytes; KeyError if they're no longer stored."""
        ...

    def delete(self, attachment_id: str) -> None:
        """Forget the bytes (no error if already gone)."""
        ...

    def keep(self, attachment_id: str) -> None:
        """Mark the bytes as referred to by a sent message."""
        ...

    def kept(self, attachment_id: str) -> bool:
        """Whether a sent message refers to the bytes."""
        ...


def digest(data: bytes) -> str:
    """Bytes' identifier: their SHA-256 in RFC 6920's form."""
    raw = hashlib.sha256(data).digest()
    return DIGEST_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


class FolderStore:
    """Attachments as files in a folder, named by their digest. Each expires
    `expire_after` seconds after its last use (put or get), sent or not;
    expired files are swept now and then, as files are stored."""

    SWEEP_EVERY = 600.0  # seconds between sweeps for expired files

    def __init__(self, folder: str | Path, *, expire_after: float = 86400.0) -> None:
        self.folder = Path(folder)
        self.expire_after = expire_after
        self._last_sweep = 0.0
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"FolderStore({str(self.folder)!r})"

    def _path(self, attachment_id: str) -> Path:
        if not attachment_id.startswith(DIGEST_PREFIX):
            raise KeyError(attachment_id)
        name = attachment_id[len(DIGEST_PREFIX) :]
        if not name or any(c not in _URLSAFE for c in name):
            raise KeyError(attachment_id)  # never a path outside the folder
        return self.folder / name

    def put(self, data: bytes) -> str:
        attachment_id = digest(data)
        path = self._path(attachment_id)
        self.folder.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.touch()  # in use again: its expiry starts over
        else:
            # Written whole, then renamed: readers never see half a file.
            with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as part:
                part.write(data)
            Path(part.name).replace(path)
        self._sweep()
        return attachment_id

    def get(self, attachment_id: str) -> bytes:
        path = self._path(attachment_id)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise KeyError(attachment_id) from None
        path.touch()
        return data

    def delete(self, attachment_id: str) -> None:
        path = self._path(attachment_id)
        for each in (path, path.with_name(path.name + ".kept")):
            each.unlink(missing_ok=True)

    def keep(self, attachment_id: str) -> None:
        path = self._path(attachment_id)
        if path.exists():
            path.with_name(path.name + ".kept").touch()

    def kept(self, attachment_id: str) -> bool:
        path = self._path(attachment_id)
        return path.with_name(path.name + ".kept").exists()

    def sweep(self, *, now: float | None = None) -> int:
        """Delete expired files now; returns how many were deleted."""
        moment = time.time() if now is None else now
        removed = 0
        if not self.folder.exists():
            return 0
        for path in self.folder.iterdir():
            if path.suffix == ".kept" or path.name.startswith("tmp"):
                continue
            try:
                idle = moment - path.stat().st_mtime
            except FileNotFoundError:
                continue
            if idle > self.expire_after:
                self.delete(DIGEST_PREFIX + path.name)
                removed += 1
        return removed

    def _sweep(self) -> None:
        with self._lock:
            if time.monotonic() - self._last_sweep < self.SWEEP_EVERY:
                return
            self._last_sweep = time.monotonic()
        removed = self.sweep()
        if removed:
            logger.info("attachments: %d expired files removed", removed)


_URLSAFE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


# --------------------------------------------------------------- settings


class _Settings:
    store: AttachmentStore | None = None
    key: bytes | None = None
    max_size: int = DEFAULT_MAX_SIZE
    scope: Callable[[], str | None] | None = None


_settings = _Settings()


def configure_attachments(
    *,
    store: AttachmentStore | None = None,
    secret_key: str | None = None,
    max_size: int | None = None,
    scope: Callable[[], str | None] | None = None,
) -> None:
    """Where attachments are stored, and how their records are signed. Each
    call changes only what it's given (an app's scope survives sifti.server
    configuring the store and key, in either order).

    store: an AttachmentStore (default: a FolderStore, in the folder named by
    SIFTI_ATTACHMENTS_DIR, else <project>/.cache/sifti/attachments).
    secret_key: what records
    are signed with (sifti.server passes its own; default: the
    SIFTI_ATTACHMENTS_KEY environment variable, else a random key, with a
    warning, valid only in this process). max_size: the largest file
    accepted, in bytes (default 25 MB), checked on the server whatever the
    browser allowed.
    scope: a function naming whose attachments these are (the signed-in user,
    say): records then verify only for the scope they were signed for, so a
    record copied from someone else's page is refused. sifti.server's
    mount_dash calls this with the server's key and a folder under cache_dir.
    """
    if store is not None:
        _settings.store = store
        if isinstance(store, FolderStore):
            os.environ[FOLDER_VARIABLE] = str(store.folder)  # for other processes
    if secret_key:
        _settings.key = secret_key.encode("utf-8")
        os.environ[KEY_VARIABLE] = secret_key  # this program's own processes
    if max_size is not None:
        _settings.max_size = max_size
    if scope is not None:
        _settings.scope = scope


def current_store() -> AttachmentStore:
    """The configured store, else a FolderStore from the environment, else
    one in the project's own folder: <project>/.cache/sifti/attachments,
    never a home or system folder."""
    if _settings.store is None:
        folder = os.environ.get(FOLDER_VARIABLE) or str(
            project_root() / ".cache" / "sifti" / "attachments",
        )
        _settings.store = FolderStore(folder)
    return _settings.store


def project_root(start: str | Path | None = None) -> Path:
    """The project a program runs in: the nearest folder, from `start` (the
    working folder) upward, holding pyproject.toml or .git; else `start`."""
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / "pyproject.toml").exists() or (folder / ".git").exists():
            return folder
    return here


def _key() -> bytes:
    if _settings.key is None:
        given = os.environ.get(KEY_VARIABLE)
        if given:
            _settings.key = given.encode("utf-8")
        else:
            logger.warning(
                "attachments: no key configured (configure_attachments or %s): "
                "a random one, valid only in this process",
                KEY_VARIABLE,
            )
            _settings.key = secrets.token_bytes(32)
    return _settings.key


def _scope() -> str:
    return (_settings.scope() or "") if _settings.scope else ""


def _signature(record: Mapping[str, Any], scope: str) -> str:
    fields = {key: record.get(key) for key in ("id", "name", "size", "type")}
    message = json.dumps([fields, scope], sort_keys=True).encode("utf-8")
    return hmac.new(_key(), message, hashlib.sha256).hexdigest()


# ------------------------------------------------------------- records


def attachment_record(
    data: bytes,
    name: str,
    *,
    media_type: str | None = None,
) -> dict[str, Any]:
    """Store a file and return its signed record (with a preview, for an
    image, when Pillow is installed). Raises AttachmentError for a file over
    the configured max_size."""
    limit = _settings.max_size
    if len(data) > limit:
        raise AttachmentError(
            f"{name} is {format_size(len(data))}; the limit is {format_size(limit)}",
        )
    kind = media_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
    record: dict[str, Any] = {
        "id": current_store().put(data),
        "name": name,
        "size": len(data),
        "type": kind,
    }
    record["sig"] = _signature(record, _scope())
    if kind.startswith("image/"):
        preview = image_preview(data)
        if preview:
            record["preview"] = preview  # display only: not signed
    return record


def verify(record: Mapping[str, Any]) -> None:
    """Raise AttachmentError unless the record is one this server signed,
    unaltered, for the current scope."""
    signature = record.get("sig")
    if not isinstance(signature, str) or not hmac.compare_digest(
        signature,
        _signature(record, _scope()),
    ):
        raise AttachmentError(
            f"attachment {record.get('name')!r} isn't one this server issued",
        )


def attachment_bytes(record: Mapping[str, Any]) -> bytes:
    """A record's file, once its signature is checked. AttachmentError for a
    record that isn't genuine, or a file no longer stored (expired, or
    removed)."""
    verify(record)
    try:
        return current_store().get(str(record["id"]))
    except KeyError:
        raise AttachmentError(
            f"attachment {record.get('name')!r} is no longer stored",
        ) from None


def mark_sent(records: Iterable[Mapping[str, Any]]) -> None:
    """Keep these files: a sent message refers to them, so removing them
    from a tray later doesn't delete them (they still expire)."""
    store = current_store()
    for record in records:
        verify(record)
        store.keep(str(record["id"]))


def discard(record: Mapping[str, Any]) -> None:
    """Delete a record's file, unless a sent message refers to it. Records
    that don't verify are ignored: nothing to delete on their say-so."""
    try:
        verify(record)
    except AttachmentError:
        return
    store = current_store()
    attachment_id = str(record["id"])
    if not store.kept(attachment_id):
        store.delete(attachment_id)


def from_data_url(content: str) -> tuple[bytes, str | None]:
    """dcc.Upload's content (a base64 data URL) as bytes and media type."""
    header, _, encoded = content.partition(",")
    kind = header[5:].split(";")[0] if header.startswith("data:") else None
    try:
        return base64.b64decode(encoded, validate=False), kind or None
    except (binascii.Error, ValueError) as error:
        raise AttachmentError("an upload that isn't base64 data") from error


# ------------------------------------------------------------- display


def format_size(size: int) -> str:
    """A size for people: 48 KB, 1.2 MB."""
    from .i18n import format_number

    for unit, scale in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if size >= scale:
            value = size / scale
            shown = round(value, 1) if value < 10 else round(value)
            return f"{format_number(shown)} {unit}"
    return f"{format_number(size)} B"


def image_preview(data: bytes) -> str | None:
    """A small preview of an image, as a data URL (Pillow; None without it,
    or for anything it can't read)."""
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.thumbnail((PREVIEW_PIXELS, PREVIEW_PIXELS))
            clear = image.mode in ("RGBA", "LA", "P")  # keep transparency
            converted = image.convert("RGBA" if clear else "RGB")
            out = io.BytesIO()
            converted.save(out, format="PNG", optimize=True)
    except Exception:  # noqa: BLE001  (a preview is never worth failing over)
        return None
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")
