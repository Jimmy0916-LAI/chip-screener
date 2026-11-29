"""Standalone B02.4 storage. All private data lives under the supplied install root."""

from contextlib import closing, contextmanager
import hashlib
from pathlib import Path
import os
import re
import shutil
import sqlite3
import tempfile
import uuid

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
BACKUP_SCHEMA = "CREATE TABLE backup_owner (id INTEGER PRIMARY KEY CHECK (id=1), owner TEXT NOT NULL)"
BACKUP_TABLE = ("table", "backup_owner", BACKUP_SCHEMA)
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
    for slot_id, slot in sorted(value["slots"].items()):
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


def verify_db(db, *, full=False, backup_owner=None):
    if db.execute("PRAGMA application_id").fetchone() != (APP_ID,):
        raise v.CompatibilityError("incorrect SQLite application ID")
    v.version(db.execute("PRAGMA user_version").fetchone()[0])
    catalog = {(kind, name, " ".join((ddl or "").split())) for kind, name, ddl in db.execute(
        "SELECT type, name, sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    )}
    schema = EXPECTED_SCHEMA if backup_owner is None else EXPECTED_SCHEMA | {BACKUP_TABLE}
    if catalog != schema:
        raise v.CompatibilityError("unexpected SQLite schema")
    if backup_owner is not None and db.execute("SELECT id, owner FROM backup_owner").fetchall() != [(1, backup_owner)]:
        raise DatabaseUncertain("backup belongs to a different personal store")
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
            intent, stage, approved = self._migration_intent()
            legacy_stage = self.root / ".pending"
            allowed = {".lock", "store", "backups", "broker-history", legacy_stage.name}
            if intent is not None:
                allowed.update((intent.name, stage.name))
            if any(child.name not in allowed for child in self.root.iterdir()):
                raise v.ConflictError("personal data root contains an unrecognized layout")
            if v.checked_path(self._store, directory=True):
                manifest = self._manifest()
                if fingerprint is not None and manifest["legacy_sha256"] != fingerprint:
                    raise v.ConflictError("portable and legacy data both exist and differ")
                if v.checked_path(legacy_stage, directory=True) or (
                    intent is not None and (v.checked_path(stage, directory=True) or approved != manifest["legacy_sha256"])
                ):
                    raise v.ConflictError("undetermined migration leftovers beside the published store")
                self._check()
                if intent is not None:
                    self._finish_migration(intent)
                self._clean_stages()
                return "already_migrated" if fingerprint is not None else "existing"
            if fingerprint != expected_sha256 or (intent is not None and fingerprint != approved):
                raise v.ConflictError("legacy data needs an unchanged, approved migration preview")
            backups = self.root / "backups"
            if v.checked_path(backups, directory=True) and any(backups.iterdir()):
                raise v.ConflictError("backup exists without a published personal store")

            expected = self._migration_files(data, fingerprint)
            if v.checked_path(legacy_stage, directory=True):
                self._verify_legacy_stage(legacy_stage, expected, data)
                if stage is not None and v.checked_path(stage, directory=True):
                    raise v.ConflictError("multiple migration staging directories")
            else:
                legacy_stage = None
            if intent is None:
                intent, stage = self._begin_migration(fingerprint)
            if legacy_stage is not None:
                os.rename(legacy_stage, stage)
                v.sync_directory(self.root)
            self._publish(stage, expected, data)
            self._finish_migration(intent)
            return "migrated" if fingerprint is not None else "created"

    def _migration_intent(self):
        claims = list(self.root.glob(".migration-*"))
        if not claims:
            return None, None, None
        if len(claims) != 1:
            raise v.ConflictError("multiple migration intents")
        intent = claims[0]
        match = re.fullmatch(r"\.migration-([0-9a-f]{32})-(fresh|[0-9a-f]{64})", intent.name)
        v.checked_path(intent)
        if not match or intent.stat().st_size:
            raise v.ConflictError("unidentified migration intent")
        token, fingerprint = match.groups()
        return intent, self.root / f".pending-{token}", None if fingerprint == "fresh" else fingerprint

    def _begin_migration(self, fingerprint):
        # The exclusive creation itself publishes the entire intent. There is
        # no partial intent payload to infer after a crash.
        token = uuid.uuid4().hex
        intent = self.root / f".migration-{token}-{fingerprint or 'fresh'}"
        fd = os.open(intent, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        v.sync_directory(self.root)
        return intent, self.root / f".pending-{token}"

    @staticmethod
    def _finish_migration(intent):
        intent.unlink()
        v.sync_directory(intent.parent)

    def _migration_files(self, data, fingerprint):
        files = {Path("manifest.json"): v.pack("manifest", {"legacy_sha256": fingerprint})}
        for section, documents in data.documents.items():
            for name, value in documents.items():
                path = self._document_path(Path(), section, name)
                validate_document(section, name, value)
                files[path] = v.pack(f"{section}/{name}", value)
        # Build and commit in memory before writing the single staged SQLite
        # image so an interrupted migration cannot leave an ambiguous journal.
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("PRAGMA page_size=4096")
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(SCHEMA)
            with db:
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute(f"PRAGMA user_version={v.VERSION}")
                watch_write(db, data.watchlist or EMPTY_WATCHLIST)
                paper_write(db, data.paper or EMPTY_PAPER)
            verify_db(db, full=True)
            files[Path("personal.sqlite")] = db.serialize()
        return files

    @staticmethod
    def _draft_name(path):
        return path.with_name(".write-" + path.name)

    def _verify_stage(self, stage, expected, data, *, allow_old_draft=False, allow_partial=True):
        directories = {Path(name) for name in CORE_DIRS}
        drafts = {self._draft_name(path): content for path, content in expected.items()}
        old_draft = None
        entries = list(stage.iterdir())
        if v.checked_path(stage / "manifest.json"):
            has_manifest = True
        else:
            has_manifest = False
            if len(entries) > 1:
                raise v.ConflictError("multiple staging entries before the manifest")
        for directory in entries.copy():
            if directory.relative_to(stage) in directories:
                v.checked_directory(directory)
                entries.extend(directory.iterdir())
        for path in entries:
            relative = path.relative_to(stage)
            if relative in directories:
                if not has_manifest:
                    raise v.ConflictError("staging documents precede the manifest")
                continue
            v.checked_path(path)
            if relative in expected:
                if not has_manifest:
                    raise v.ConflictError("staging documents precede the manifest")
                if relative == Path("personal.sqlite"):
                    self._verify_migrated_database(path, data)
                elif self._stage_prefix(path, expected[relative]) != len(expected[relative]):
                    raise v.ConflictError("published staging file is incomplete")
            elif relative in drafts and allow_partial:
                name = relative.with_name(relative.name.removeprefix(".write-"))
                if not has_manifest and name != Path("manifest.json"):
                    raise v.ConflictError("staging documents precede the manifest")
                if v.checked_path(stage / name):
                    raise v.ConflictError("duplicate staged file")
                self._stage_prefix(path, drafts[relative])
            elif (allow_old_draft and len(entries) == 1 and
                  re.fullmatch(r"\.write-[a-z0-9_]{8}", str(relative)) and
                  self._stage_prefix(path, expected[Path("manifest.json")]) == len(expected[Path("manifest.json")])):
                old_draft = path
            else:
                raise v.ConflictError("unidentified staging file")
        return old_draft

    def _verify_legacy_stage(self, stage, expected, data):
        old_draft = self._verify_stage(stage, expected, data, allow_old_draft=True, allow_partial=False)
        if old_draft is None and not v.checked_path(stage / "manifest.json"):
            raise v.ConflictError("legacy staging has no verified manifest")

    @staticmethod
    def _stage_prefix(path, expected):
        length = path.stat().st_size
        if length > len(expected) or path.read_bytes() != expected[:length]:
            raise v.ConflictError("staging bytes differ from the approved source")
        return length

    def _write_migration_file(self, path, expected):
        if v.checked_path(path):
            return  # All existing staged files were validated before any writes.
        draft = self._draft_name(path)
        exists = v.checked_path(draft)
        offset = self._stage_prefix(draft, expected) if exists else 0
        with draft.open("ab" if exists else "xb") as output:
            output.write(expected[offset:])
            output.flush()
            os.fsync(output.fileno())
        v.replace_file(draft, path)

    def _publish(self, stage, expected, data):
        v.checked_directory(stage, create=True)
        v.sync_directory(self.root)
        old_draft = self._verify_stage(stage, expected, data, allow_old_draft=True)
        if old_draft is not None:
            v.replace_file(old_draft, stage / "manifest.json")
        self._write_migration_file(stage / "manifest.json", expected[Path("manifest.json")])
        for section in CORE_DIRS:
            v.checked_directory(stage / section, create=True)
        for relative, content in expected.items():
            if relative != Path("manifest.json"):
                self._write_migration_file(stage / relative, content)
        self._verify_migrated_database(stage / "personal.sqlite", data)
        self._check_documents(stage)
        for directory in [*(stage / section for section in CORE_DIRS), stage]:
            v.sync_directory(directory)
        for name in ("backups", "broker-history"):
            v.checked_directory(self.root / name, create=True)
        os.rename(stage, self._store)
        v.sync_directory(self.root)

    @staticmethod
    def _verify_migrated_database(path, data):
        with connection(path, read_only=True) as db:
            verify_db(db, full=True)
            if watch_read(db) != (data.watchlist or EMPTY_WATCHLIST) or paper_read(db) != (data.paper or EMPTY_PAPER):
                raise v.ConflictError("pending SQLite records differ from the approved source")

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
        for directory in (self._store / name for name in CORE_DIRS):
            for path in directory.glob(".write-*"):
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
            journal = target.with_suffix(".sqlite-journal")
            if v.checked_path(journal):
                raise DatabaseUncertain("backup destination has a rollback journal")
            before = self._file_identity(target)
            source_journal = self._database.with_suffix(".sqlite-journal")
            source_status = self._database_status(self._database, source_journal if v.checked_path(source_journal) else None)
            if source_status != "compatible":
                raise DatabaseUncertain("backup source is missing or damaged")
            owner = self._backup_owner(create=before is None)
            self._verify_backup_destination(target, before, owner)
            with self._stage_database(self._database, target, target_owner=owner) as stage:
                self._verify_backup_destination(target, before, owner)
                v.replace_file(stage, target)

    @staticmethod
    def _file_identity(path):
        if not v.checked_path(path):
            return None
        info = path.stat()
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    def _verify_backup_destination(self, target, identity, owner):
        if v.checked_path(target.with_suffix(".sqlite-journal")):
            raise DatabaseUncertain("backup destination has a rollback journal")
        status = self._database_status(target, None, backup_owner=owner)
        if status == "damaged":
            raise DatabaseDamage("damaged backup destination must be preserved")
        if self._file_identity(target) != identity:
            raise DatabaseUncertain("backup destination changed before publication")

    def restore_database(self):
        with self._operation():
            target = self._database
            journal = target.with_suffix(".sqlite-journal")
            has_journal = v.checked_path(journal)
            status = self._database_status(target, journal if has_journal else None)
            owner = self._backup_owner()
            backup = self.root / "backups" / "personal.sqlite"
            if v.checked_path(backup.with_suffix(".sqlite-journal")):
                raise DatabaseUncertain("backup has a rollback journal")
            with self._stage_database(backup, target, source_owner=owner) as stage:
                if status == "damaged" or has_journal:
                    self._preserve_database([target, journal] if has_journal else [target], status)
                v.replace_file(stage, target)
                if has_journal:
                    # Only a proven inactive journal reaches this point. It is
                    # already archived and is safe to leave if cleanup stops.
                    journal.unlink()
                    v.sync_directory(target.parent)

    def _backup_owner(self, *, create=False):
        marker = self._store / "backup-owner.json"
        if not v.checked_path(marker):
            if not create:
                raise DatabaseUncertain("backup has no verified personal store owner")
            v.atomic_bytes(marker, v.pack("backup-owner", uuid.uuid4().hex))
        owner = v.unpack(marker, "backup-owner")
        if not isinstance(owner, str) or not re.fullmatch(r"[0-9a-f]{32}", owner):
            raise DatabaseUncertain("invalid backup owner marker")
        return owner

    @staticmethod
    def _database_status(target, journal, *, backup_owner=None):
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
                verify_db(db, full=True, backup_owner=backup_owner)
        except DatabaseDamage:
            return "damaged"
        except sqlite3.DatabaseError as error:
            code = getattr(error, "sqlite_errorcode", None)
            if code is not None and (code & 0xff) == sqlite3.SQLITE_CORRUPT:
                return "damaged"
            raise DatabaseUncertain("SQLite destination could not be verified read-only") from error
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
    def _stage_database(source, target, *, source_owner=None, target_owner=None):
        v.checked_path(target)
        fd, name = tempfile.mkstemp(prefix=".db-", suffix=".sqlite", dir=target.parent)
        os.close(fd)
        stage = Path(name)
        try:
            with connection(source, read_only=True) as original, connection(stage, create=True) as fresh:
                verify_db(original, full=True, backup_owner=source_owner)
                original.backup(fresh)
                with fresh:
                    if source_owner is not None:
                        fresh.execute("DROP TABLE backup_owner")
                    if target_owner is not None:
                        fresh.execute(BACKUP_SCHEMA)
                        fresh.execute("INSERT INTO backup_owner VALUES (1, ?)", (target_owner,))
                verify_db(fresh, full=True, backup_owner=target_owner)
            with stage.open("rb+") as output:
                os.fsync(output.fileno())
            yield stage
        finally:
            stage.unlink(missing_ok=True)
