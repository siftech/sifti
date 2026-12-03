"""sifti.attachments: content-addressed stores, signed records, limits,
expiry, keeping sent files, and the handoff to other processes."""

import base64
import io
import os

import pytest

from sifti import attachments
from sifti.attachments import AttachmentError, FolderStore


def fresh(folder, *, key="test-key", max_size=1000):
    """A store in `folder`, a known key, a small limit, and no scope."""
    attachments._settings.scope = None
    attachments.configure_attachments(
        store=FolderStore(folder),
        secret_key=key,
        max_size=max_size,
    )


def test_ids_are_sha256_digests_in_rfc_6920_form():
    # The SHA-256 of nothing, a well-known value.
    expected = "ni:///sha-256;47DEQpj8HBSa-_TImW-5JCeuQeRkm5NMpJWZG3hSuFU"
    assert attachments.digest(b"") == expected


def test_folder_stores_keep_bytes_by_digest_and_refuse_odd_ids(tmp_path):
    store = FolderStore(tmp_path)
    attachment_id = store.put(b"hello")
    assert attachment_id == attachments.digest(b"hello")
    assert store.put(b"hello") == attachment_id  # the same bytes, stored once
    assert store.get(attachment_id) == b"hello"
    assert not store.kept(attachment_id)
    store.keep(attachment_id)
    assert store.kept(attachment_id)
    store.delete(attachment_id)
    with pytest.raises(KeyError):
        store.get(attachment_id)
    for odd in ("ni:///sha-256;../../etc/passwd", "file:///etc/passwd", ""):
        with pytest.raises(KeyError):
            store.get(odd)  # never a path outside the folder


def test_files_expire_after_their_last_use(tmp_path):
    store = FolderStore(tmp_path, expire_after=60)
    old, recent = store.put(b"old"), store.put(b"recent")
    long_ago = os.path.getmtime(store._path(old)) - 120
    os.utime(store._path(old), (long_ago, long_ago))
    assert store.sweep() == 1
    with pytest.raises(KeyError):
        store.get(old)
    assert store.get(recent) == b"recent"


def test_records_are_signed_and_refused_when_altered(tmp_path):
    fresh(tmp_path)
    record = attachments.attachment_record(b"%PDF-1.7 ...", "report.pdf")
    assert record["type"] == "application/pdf" and record["size"] == 12
    assert "content" not in record and "preview" not in record  # small, no bytes
    assert attachments.attachment_bytes(record) == b"%PDF-1.7 ..."
    for altered in (
        {**record, "name": "other.pdf"},
        {**record, "id": attachments.digest(b"someone else's")},
        {key: value for key, value in record.items() if key != "sig"},
    ):
        with pytest.raises(AttachmentError, match="isn't one this server issued"):
            attachments.attachment_bytes(altered)
    fresh(tmp_path, key="another server's key")
    with pytest.raises(AttachmentError):
        attachments.attachment_bytes(record)


def test_scopes_keep_one_users_records_from_another(tmp_path):
    fresh(tmp_path)
    user = {"name": "ada"}
    attachments.configure_attachments(scope=lambda: user["name"])
    record = attachments.attachment_record(b"private", "notes.txt")
    assert attachments.attachment_bytes(record) == b"private"
    user["name"] = "grace"  # the same record, copied into another's session
    with pytest.raises(AttachmentError):
        attachments.attachment_bytes(record)
    attachments._settings.scope = None


def test_the_size_limit_is_enforced_on_the_server(tmp_path):
    fresh(tmp_path, max_size=10)
    with pytest.raises(AttachmentError, match="the limit is 10 B"):
        attachments.attachment_record(b"x" * 11, "big.bin")
    assert not list(tmp_path.iterdir())  # nothing stored


def test_sent_files_survive_removal_from_the_tray(tmp_path):
    fresh(tmp_path)
    sent = attachments.attachment_record(b"sent", "a.txt")
    unsent = attachments.attachment_record(b"unsent", "b.txt")
    attachments.mark_sent([sent])
    attachments.discard(sent)
    attachments.discard(unsent)
    assert attachments.attachment_bytes(sent) == b"sent"  # a message refers to it
    with pytest.raises(AttachmentError, match="no longer stored"):
        attachments.attachment_bytes(unsent)
    forged = {**unsent, "sig": "0" * 64}
    attachments.discard(forged)  # unverified: ignored, not acted on


def test_images_get_small_previews(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image

    fresh(tmp_path, max_size=10_000_000)
    picture = io.BytesIO()
    Image.new("RGB", (800, 400), "teal").save(picture, format="JPEG")
    record = attachments.attachment_record(picture.getvalue(), "map.jpg")
    assert record["type"] == "image/jpeg"
    preview = record["preview"]
    assert preview.startswith("data:image/png;base64,")
    with Image.open(io.BytesIO(base64.b64decode(preview.split(",", 1)[1]))) as small:
        assert max(small.size) == attachments.PREVIEW_PIXELS
    assert attachments.image_preview(b"not an image") is None


def test_other_processes_find_the_store_and_key_in_the_environment(tmp_path):
    fresh(tmp_path, key="shared")
    record = attachments.attachment_record(b"shared bytes", "s.txt")
    # As a background callback's process starts: nothing configured in memory.
    attachments._settings.store = None
    attachments._settings.key = None
    assert attachments.attachment_bytes(record) == b"shared bytes"
    assert os.environ[attachments.FOLDER_VARIABLE] == str(tmp_path)


def test_uploads_decode_and_sizes_read_well():
    data, kind = attachments.from_data_url("data:text/plain;base64,aGVsbG8=")
    assert (data, kind) == (b"hello", "text/plain")
    assert attachments.format_size(512) == "512 B"
    assert attachments.format_size(48_213) == "48 KB"
    assert attachments.format_size(1_234_567) == "1.2 MB"


def test_unconfigured_stores_live_in_the_project(tmp_path):
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname = 'x'\n")
    saved_store = attachments._settings.store
    saved_folder = os.environ.pop(attachments.FOLDER_VARIABLE, None)
    before = os.getcwd()
    try:
        attachments._settings.store = None
        os.chdir(project / "app")
        store = attachments.current_store()
        expected = project.resolve() / ".cache" / "sifti" / "attachments"
        assert store.folder == expected
    finally:
        os.chdir(before)
        attachments._settings.store = saved_store
        if saved_folder is not None:
            os.environ[attachments.FOLDER_VARIABLE] = saved_folder
