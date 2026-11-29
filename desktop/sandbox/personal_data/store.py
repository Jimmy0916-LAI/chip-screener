"""Standalone B02.4 storage. All private data lives under the supplied install root."""

from contextlib import closing, contextmanager
import hashlib
from pathlib import Path
import os
import re
import shutil
import sqlite3
import tempfile

from . import legacy
from . import validation as v

APP_ID = 0x43535044  # CSPD
CORE_DIRS = ("settings", "strategies", "imports", "research")
SCHEMA = """
CREATE TABLE watch_config (id INTEGER PRIMARY KEY CHECK (id=1), auto_enabled INTEGER NOT NULL CHECK(auto_enabled IN (0,1)));
CREATE TABLE watch_folders (id TEXT PRIMARY KEY NOT NULL, ordinal INTEGER NOT NULL UNIQUE, name TEXT NOT NULL);
CREATE TABLE watch_items (
    folder TEXT NOT NULL REFERENCES watch_folders(id) ON DELETE CASCADE,
    code TEXT NOT NULL, ordinal INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(folder, code), UNIQUE(folder, ordinal)
);
CREATE TABLE watch_auto (code TEXT PRIMARY KEY NOT NULL, ordinal INTEGER NOT NULL UNIQUE);
CREATE TABLE paper_index (id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT NOT NULL);
CREATE TABLE paper_slots (id TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL);
CREATE TABLE paper_trades (
    slot TEXT NOT NULL REFERENCES paper_slots(id) ON DELETE CASCADE,
    id TEXT NOT NULL, ordinal INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(slot, id), UNIQUE(slot, ordinal)
);
"""
EXPECTED_SCHEMA = {
    ("table", statement.split()[2], " ".join(statement.split()))
    for statement in SCHEMA.split(";") if statement.strip()
}
EMPTY_WATCHLIST = {"version": 1, "autoEnabled": True, "folders": [
    {"id": "wl_default", "name": "我的自選股", "items": []},
], "autoStocks": []}
EMPTY_PAPER = {"index": {"version": 1, "activeSlotId": "", "slots": []}, "slots": {}}


def as_text(value):
    return v.json_bytes(value).decode("utf-8")


def watch_write(db, value):
    db.execute("DELETE FROM watch_folders")
    db.execute("DELETE FROM watch_auto")
    db.execute("INSERT OR REPLACE INTO watch_config VALUES (1, ?)", (value["autoEnabled"],))
    for order, folder in enumerate(value["folders"]):
        db.execute("INSERT INTO watch_folders VALUES (?, ?, ?)", (folder["id"], order, folder["name"]))
        db.executemany("INSERT INTO watch_items VALUES (?, ?, ?, ?)", (
            (folder["id"], item["code"], i, as_text(item)) for i, item in enumerate(folder["items"])
        ))
    db.executemany("INSERT INTO watch_auto VALUES (?, ?)", ((code, i) for i, code in enumerate(value["autoStocks"])))


def watch_read(db):
    config = db.execute("SELECT auto_enabled FROM watch_config WHERE id=1").fetchone()
    if config not in ((0,), (1,)):
        raise v.IntegrityError("missing watchlist configuration")
    items = {}
    for folder, code, raw in db.execute("SELECT folder, code, payload FROM watch_items ORDER BY ordinal"):
        item = v.parse_json(raw)
        if not isinstance(item, dict) or item.get("code") != code:
            raise v.IntegrityError("watchlist item does not match its SQLite key")
        items.setdefault(folder, []).append(item)
    folders = db.execute("SELECT id, name FROM watch_folders ORDER BY ordinal").fetchall()
    if set(items) - {key for key, _ in folders}:
        raise v.IntegrityError("watchlist item has no parent folder")
    value = {
        "version": 1,
        "autoEnabled": bool(config[0]),
        "folders": [{"id": key, "name": name, "items": items.get(key, [])}
                    for key, name in folders],
        "autoStocks": [row[0] for row in db.execute("SELECT code FROM watch_auto ORDER BY ordinal")],
    }
    v.watchlist(value)
    return value


def paper_write(db, value):
    db.execute("DELETE FROM paper_slots")
    db.execute("INSERT OR REPLACE INTO paper_index VALUES (1, ?)", (as_text(value["index"]),))
    for slot_id, slot in value["slots"].items():
        db.execute("INSERT INTO paper_slots VALUES (?, ?)",
                   (slot_id, as_text({key: item for key, item in slot.items() if key != "trades"})))
        db.executemany("INSERT INTO paper_trades VALUES (?, ?, ?, ?)", (
            (slot_id, trade["id"], i, as_text(trade)) for i, trade in enumerate(slot["trades"])
        ))


def paper_read(db):
    index = db.execute("SELECT payload FROM paper_index WHERE id=1").fetchone()
    if index is None:
        raise v.IntegrityError("missing paper trading index")
    slots = {}
    for slot_id, raw in db.execute("SELECT id, payload FROM paper_slots"):
        value = v.parse_json(raw)
        if not isinstance(value, dict) or "trades" in value:
            raise v.IntegrityError("invalid SQLite paper slot")
        slots[slot_id] = {**value, "trades": []}
    for slot_id, trade_id, raw in db.execute("SELECT slot, id, payload FROM paper_trades ORDER BY ordinal"):
        trade = v.parse_json(raw)
        if not isinstance(trade, dict) or trade.get("id") != trade_id or slot_id not in slots:
            raise v.IntegrityError("trade record does not match its SQLite key")
        slots[slot_id]["trades"].append(trade)
    result = {"index": v.parse_json(index[0]), "slots": slots}
    v.paper(result)
    return result


@contextmanager
def connection(path, *, create=False, read_only=False):
    database_header(path, allow_empty=create)
    mode = "rwc" if create else "ro" if read_only else "rw"
    with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        if not read_only:
            db.execute("PRAGMA synchronous=FULL")
        yield db


class DatabaseDamage(v.IntegrityError):
    """Positive evidence of damage in a database already identified as compatible."""


class DatabaseUncertain(v.DataError):
    """The available evidence is insufficient for a safe replacement."""


def database_header(path, *, allow_empty=False):
    for suffix in ("-wal", "-shm"):
        if v.checked_path(path.with_name(path.name + suffix)):
            raise v.CompatibilityError("unexpected SQLite WAL sidecar")
    v.checked_path(path.with_suffix(".sqlite-journal"))
    if not v.checked_path(path):
        return None
    with path.open("rb") as source:
        header = source.read(100)
    if allow_empty and not header:
        return None
    if len(header) != 100 or not header.startswith(b"SQLite format 3\0"):
        raise v.CompatibilityError("unrecognized SQLite file format")
    # SQLite file format offsets 18/19 are the write/read versions. WAL
    # persists as version 2 after checkpoint and deletion of both sidecars.
    if header[18:20] != b"\x01\x01":
        raise v.CompatibilityError("SQLite file does not use rollback journaling")
    return header


def verify_db(db, *, full=False):
    if db.execute("PRAGMA application_id").fetchone() != (APP_ID,):
        raise v.CompatibilityError("incorrect SQLite application ID")
    v.version(db.execute("PRAGMA user_version").fetchone()[0])
    catalog = {(kind, name, " ".join((ddl or "").split())) for kind, name, ddl in db.execute(
        "SELECT type, name, sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    )}
    if catalog != EXPECTED_SCHEMA:
        raise v.CompatibilityError("unexpected SQLite schema")
    if full:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise DatabaseDamage("SQLite integrity check found physical damage")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise v.IntegrityError("SQLite foreign key check failed")
        watch_read(db)
        paper_read(db)


@contextmanager
def locked(path):
    v.checked_path(path)
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            acquire = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            release = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            release = lambda: fcntl.flock(handle, fcntl.LOCK_UN)
        try:
            acquire()
        except OSError as error:
            raise v.ConflictError("personal data is in use by another operation") from error
        try:
            yield
        finally:
            release()


def validate_document(section, name, value):
    if section == "settings":
        v.settings(name, value)
    elif section == "strategies":
        v.strategies(value)
    else:
        v.payload(value)


class PersonalStore:
    """Use a stable install directory, not a version slot or the working directory."""

    def __init__(self, install_root):
        self.install = Path(os.path.abspath(install_root))
        self.resources = self.install / "resources"
        self.root = self.resources / "personal_data"
        self._store = self.root / "store"
        self._database = self._store / "personal.sqlite"

    def preview_legacy(self, *, appdata=None, browser=None):
        return legacy.inventory(self.resources, appdata, browser).preview()

    def initialize(self, *, appdata=None, browser=None, expected_sha256=None):
        v.checked_directory(self.install)
        v.checked_directory(self.resources, create=True)
        v.checked_directory(self.root, create=True)
        with locked(self.root / ".lock"):
            data = legacy.inventory(self.resources, appdata, browser)
            preview = data.preview()
            fingerprint = preview.sha256 if preview else None
            if v.checked_path(self._store, directory=True):
                manifest = self._manifest()
                if fingerprint is not None and manifest["legacy_sha256"] != fingerprint:
                    raise v.ConflictError("portable and legacy data both exist and differ")
                self._check()
                self._clean_stages()
                return "already_migrated" if fingerprint is not None else "existing"
            if fingerprint != expected_sha256:
                raise v.ConflictError("legacy data needs an unchanged, approved migration preview")
            if any(child.name not in {".lock", ".pending", "broker-history", "backups"}
                   for child in self.root.iterdir()):
                raise v.ConflictError("personal data root contains an unrecognized layout")
            backups = self.root / "backups"
            if v.checked_path(backups, directory=True) and any(backups.iterdir()):
                raise v.ConflictError("backup exists without a published personal store")
            self._publish(data, fingerprint)
            return "migrated" if fingerprint is not None else "created"

    def _publish(self, data, fingerprint):
        stage = self.root / ".pending"
        marker = stage / "manifest.json"
        expected = v.pack("manifest", {"legacy_sha256": fingerprint})
        interrupted_manifest = None
        if v.checked_path(stage, directory=True):
            self._check_pending(stage)
            files = list(stage.iterdir())
            if v.checked_path(marker):
                if not self._matches_bytes(marker, expected):
                    raise v.ConflictError("pending migration needs its original approved sources")
                self._check_pending_documents(stage, data.documents)
                database = stage / "personal.sqlite"
                if v.checked_path(database.with_suffix(".sqlite-journal")):
                    raise v.ConflictError("pending database has an unverified rollback journal")
                if v.checked_path(database):
                    self._verify_migrated_database(database, data)
                shutil.rmtree(stage)
            elif (len(files) == 1 and re.fullmatch(r"\.write-[a-z0-9_]{8}", files[0].name)
                  and self._matches_bytes(files[0], expected)):
                interrupted_manifest = files[0]
            else:
                raise v.ConflictError("pending migration needs its original approved sources")
        if interrupted_manifest is None:
            stage.mkdir(mode=0o700)
        else:
            v.replace_file(interrupted_manifest, marker)
        try:
            if interrupted_manifest is None:
                v.atomic_bytes(marker, expected)
            for section in CORE_DIRS:
                (stage / section).mkdir(mode=0o700)
            for section, documents in data.documents.items():
                for name, value in documents.items():
                    path = self._document_path(stage, section, name)
                    validate_document(section, name, value)
                    v.atomic_bytes(path, v.pack(f"{section}/{name}", value))
            with connection(stage / "personal.sqlite", create=True) as db, db:
                db.executescript(SCHEMA)
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute(f"PRAGMA user_version={v.VERSION}")
                watch_write(db, data.watchlist if data.watchlist is not None else EMPTY_WATCHLIST)
                paper_write(db, data.paper if data.paper is not None else EMPTY_PAPER)
            self._verify_migrated_database(stage / "personal.sqlite", data)
            self._check_documents(stage)
            for name in CORE_DIRS:
                v.sync_directory(stage / name)
            for name in ("backups", "broker-history"):
                v.checked_directory(self.root / name, create=True)
            os.rename(stage, self._store)
            v.sync_directory(self.root)
        finally:
            if stage.exists():
                self._check_pending(stage)
                shutil.rmtree(stage)

    @staticmethod
    def _check_pending(stage):
        for child in stage.iterdir():
            if child.name in CORE_DIRS:
                v.checked_directory(child)
                for file in child.iterdir():
                    if not (file.name.startswith(".write-") or re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.json", file.name)):
                        raise v.IntegrityError("unexpected file in migration staging")
                    v.checked_path(file)
            elif child.name in ("personal.sqlite", "personal.sqlite-journal", "manifest.json") or child.name.startswith(".write-"):
                v.checked_path(child)
            else:
                raise v.IntegrityError("unexpected path in migration staging")

    @staticmethod
    def _matches_bytes(path, expected):
        return path.stat().st_size == len(expected) and path.read_bytes() == expected

    @staticmethod
    def _verify_migrated_database(path, data):
        with connection(path, read_only=True) as db:
            verify_db(db, full=True)
            if watch_read(db) != (data.watchlist or EMPTY_WATCHLIST) or paper_read(db) != (data.paper or EMPTY_PAPER):
                raise v.ConflictError("pending SQLite records differ from the approved source")

    def _check_pending_documents(self, stage, documents):
        if any(path.name.startswith(".write-") for path in stage.iterdir()):
            raise v.ConflictError("unidentified pending manifest file")
        for section in CORE_DIRS:
            directory = stage / section
            if not v.checked_path(directory, directory=True):
                continue
            expected = {f"{name}.json": v.pack(f"{section}/{name}", value)
                        for name, value in documents.get(section, {}).items()}
            for path in directory.iterdir():
                candidates = expected.values() if path.name.startswith(".write-") else (expected.get(path.name),)
                if not any(data is not None and self._matches_bytes(path, data) for data in candidates):
                    raise v.ConflictError("unidentified pending personal document")

    def _manifest(self):
        data = v.unpack(self._store / "manifest.json", "manifest")
        if not isinstance(data, dict) or set(data) != {"legacy_sha256"} or (
            data["legacy_sha256"] is not None and (not isinstance(data["legacy_sha256"], str)
                                                or not re.fullmatch(r"[0-9a-f]{64}", data["legacy_sha256"]))
        ):
            raise v.IntegrityError("invalid personal data manifest")
        return data

    @contextmanager
    def _operation(self):
        v.checked_directory(self.root)
        with locked(self.root / ".lock"):
            self._manifest()
            yield

    def _check(self):
        v.checked_directory(self.root / "backups")
        v.checked_directory(self.root / "broker-history")
        with connection(self._database) as db:
            verify_db(db, full=True)
        self._check_documents(self._store)

    def _clean_stages(self):
        targets = (self._store / "personal.sqlite", self.root / "backups" / "personal.sqlite")
        for directory in (self._store / name for name in CORE_DIRS):
            for path in directory.glob(".write-*"):
                v.checked_path(path)
                path.unlink()
        for target in targets:
            for path in target.parent.glob(".db-*"):
                v.checked_path(path)
                path.unlink()

    def check(self):
        with self._operation():
            self._check()

    @staticmethod
    def _document_path(root, section, name):
        if section not in CORE_DIRS or not v.identifier(name) or (section == "strategies" and name != "config") or (
            section == "settings" and name not in {"ui", *legacy.SETTINGS}
        ):
            raise v.DataError("invalid personal document address")
        return root / section / f"{name}.json"

    def _check_documents(self, root):
        for section in CORE_DIRS:
            directory = root / section
            v.checked_directory(directory)
            for path in directory.glob("*.json"):
                file = self._document_path(root, section, path.stem)
                validate_document(section, path.stem, v.unpack(file, f"{section}/{path.stem}"))

    def read_document(self, section, name):
        path = self._document_path(self._store, section, name)
        with self._operation():
            if not v.checked_path(path):
                return None
            value = v.unpack(path, f"{section}/{name}")
            validate_document(section, name, value)
            return value

    def write_document(self, section, name, value):
        path = self._document_path(self._store, section, name)
        validate_document(section, name, value)
        kind = f"{section}/{name}"
        with self._operation():
            if v.checked_path(path):
                validate_document(section, name, v.unpack(path, kind))
                v.atomic_bytes(path.with_suffix(".bak"), path.read_bytes())
            v.atomic_bytes(path, v.pack(kind, value))

    def restore_document(self, section, name):
        path = self._document_path(self._store, section, name)
        kind = f"{section}/{name}"
        with self._operation():
            self._reject_newer_document(path, kind)
            backup = path.with_suffix(".bak")
            value = v.unpack(backup, kind)
            validate_document(section, name, value)
            v.atomic_bytes(path, backup.read_bytes())

    @staticmethod
    def _reject_newer_document(path, kind):
        if v.checked_path(path):
            try:
                v.unpack(path, kind)
            except v.IntegrityError:
                pass  # Restoring a corrupt file is explicit. Compatibility errors still propagate.

    def read_watchlist(self):
        with self._operation(), connection(self._database) as db:
            verify_db(db)
            return watch_read(db)

    def write_watchlist(self, value):
        v.watchlist(value)
        with self._operation(), connection(self._database) as db, db:
            verify_db(db)
            watch_read(db)
            watch_write(db, value)

    def read_paper(self):
        with self._operation(), connection(self._database) as db:
            verify_db(db)
            return paper_read(db)

    def write_paper(self, value):
        v.paper(value)
        with self._operation(), connection(self._database) as db, db:
            verify_db(db)
            paper_read(db)
            paper_write(db, value)

    def backup_database(self):
        with self._operation():
            target = self.root / "backups" / "personal.sqlite"
            database_header(target)
            if v.checked_path(target.with_suffix(".sqlite-journal")):
                raise DatabaseUncertain("backup destination has a rollback journal")
            with self._stage_database(self._database, target) as stage:
                v.replace_file(stage, target)

    def restore_database(self):
        with self._operation():
            target = self._database
            journal = target.with_suffix(".sqlite-journal")
            has_journal = v.checked_path(journal)
            status = self._restore_status(target, journal if has_journal else None)
            with self._stage_database(self.root / "backups" / "personal.sqlite", target) as stage:
                if status == "damaged" or has_journal:
                    self._preserve_database([target, journal] if has_journal else [target], status)
                v.replace_file(stage, target)
                if has_journal:
                    # Only a proven inactive journal reaches this point. It is
                    # already archived and is safe to leave if cleanup stops.
                    journal.unlink()
                    v.sync_directory(target.parent)

    @staticmethod
    def _restore_status(target, journal):
        header = database_header(target)
        if header is None:
            if journal is not None:
                raise DatabaseUncertain("rollback journal exists without a database")
            return "missing"
        # Read identity even when SQLite cannot open a corrupt schema page.
        if int.from_bytes(header[68:72], "big") != APP_ID:
            raise v.CompatibilityError("incorrect SQLite application ID")
        v.version(int.from_bytes(header[60:64], "big"))
        if journal is not None:
            with journal.open("rb") as source:
                if source.read(28) not in (b"", bytes(28)):
                    raise DatabaseUncertain("rollback journal state cannot be established without recovery")
        try:
            with connection(target, read_only=True) as db:
                verify_db(db, full=True)
        except DatabaseDamage:
            return "damaged"
        except sqlite3.DatabaseError as error:
            code = getattr(error, "sqlite_errorcode", None)
            if code is not None and (code & 0xff) == sqlite3.SQLITE_CORRUPT:
                return "damaged"
            raise DatabaseUncertain("SQLite restore target could not be verified read-only") from error
        return "compatible"

    def _preserve_database(self, sources, status):
        folder = Path(tempfile.mkdtemp(prefix="recovery-", dir=self.root / "backups"))
        records = {}
        for source in sources:
            v.checked_path(source)
            preserved = folder / source.name
            with source.open("rb") as original, preserved.open("xb") as output:
                shutil.copyfileobj(original, output)
                output.flush()
                os.fsync(output.fileno())
            with preserved.open("rb") as saved, source.open("rb") as original:
                fingerprint = hashlib.file_digest(saved, "sha256").hexdigest()
                if hashlib.file_digest(original, "sha256").hexdigest() != fingerprint:
                    raise DatabaseUncertain("failed to preserve the original database files")
            records[source.name] = {"sha256": fingerprint, "bytes": preserved.stat().st_size}
        v.atomic_bytes(folder / "manifest.json", v.pack("recovery", {"status": status, "files": records}))
        v.sync_directory(folder.parent)

    @staticmethod
    @contextmanager
    def _stage_database(source, target):
        v.checked_path(target)
        fd, name = tempfile.mkstemp(prefix=".db-", suffix=".sqlite", dir=target.parent)
        os.close(fd)
        stage = Path(name)
        try:
            with connection(source, read_only=True) as original, connection(stage, create=True) as fresh:
                verify_db(original, full=True)
                original.backup(fresh)
                verify_db(fresh, full=True)
            with stage.open("rb+") as output:
                os.fsync(output.fileno())
            yield stage
        finally:
            stage.unlink(missing_ok=True)
