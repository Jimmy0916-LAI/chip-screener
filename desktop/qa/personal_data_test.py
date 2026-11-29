"""Standalone personal-data regression. Only fixture data is written."""

import copy
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from desktop.sandbox.personal_data import store
from desktop.sandbox.personal_data import validation as v

REPO = Path(__file__).resolve().parents[2]
MARKER = "fixture-credential-never-copied"
STRATEGY = {
    "format": "chip-screener-config-v1",
    "applied": {"weeks": 2}, "draft": {"weeks": 3},
    "presets": [{"name": "台股 觀察", "settings": {"weeks": 4}}],
}
WATCH = {
    "version": 1, "autoEnabled": False, "autoStocks": ["NVDA", "0050"],
    "folders": [
        {"id": "wl_second", "name": "研究清單", "items": [
            {"code": "2330", "shares": 1, "costPrice": None, "showValuation": True, "addedAt": "2026-11-28"},
            {"code": "0050", "shares": 2.125, "costPrice": 56.78, "showValuation": False, "addedAt": ""},
        ]},
        {"id": "wl_default", "name": "美股", "items": []},
    ],
}
PAPER = {
    "index": {"version": 1, "activeSlotId": "slot_us", "slots": [
        {"id": "slot_tw", "name": "台股"}, {"id": "slot_us", "name": "美股"},
    ]},
    "slots": {
        "slot_tw": {"id": "slot_tw", "name": "台股", "cash": 1000, "positions": {"2330": {"shares": 1}},
                    "orders": [{"id": "pending"}], "trades": [
                        {"id": "trd_new", "code": "2330", "side": "SELL", "shares": 1, "price": 610},
                        {"id": "trd_old", "code": "2330", "side": "BUY", "shares": 2, "price": 600},
                    ]},
        "slot_us": {"id": "slot_us", "name": "美股", "cash": 789.32, "trades": [
            {"id": "trd_us", "code": "BRK-B", "side": "BUY", "shares": 0.125, "price": 123.45},
        ]},
    },
}
WEEK = {"rows": {"2330": [5000, 12, 90]}, "observed": None, "quality": {"raw_source": "手動匯入 測試.csv"}}
BROWSER = {
    "chipscr_settings": json.dumps(STRATEGY),
    "chipscr_applied": '{"weeks":4}',
    "chipscr_market_mode": "US",
    "chipscr_featured_case": '"2404"',
    "chipscr_snapshot": json.dumps({"2026-11-20": WEEK}),
    "unrelated": MARKER,
}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def files_under(root):
    return {path.relative_to(root).as_posix(): v.digest(path.read_bytes())
            for path in root.rglob("*") if path.is_file()}


def directory_link(link, target):
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


class PersonalDataTests(unittest.TestCase):
    def setUp(self):
        base = os.environ.get("B024_TEST_TEMP")
        temp = tempfile.TemporaryDirectory(prefix="籌碼雷達 測試 ", dir=base)
        self.addCleanup(temp.cleanup)
        self.work = Path(os.path.abspath(temp.name))
        self.install = self.work / "獨立 安裝"
        self.install.mkdir()
        self.appdata = self.work / "舊 AppData" / "ChipScreener"
        self.store = store.PersonalStore(self.install)
        self.core = self.store.root / "store"

    def legacy_files(self, root=None):
        root = root or self.appdata
        save(root / "user-v1/watchlists.json", WATCH)
        save(root / "user-v1/ai-settings.json", {"provider": "openai", "enabled": True, "models": {}, "features": {}})
        save(root / "user-v1/briefing-config.json", {"enabled": False, "watchlist": ["2330"], "topics": ["ai_semi"]})
        save(root / "user-v1/ai-secrets.json", {"gemini": MARKER})
        save(root / "user-v1/briefing-secrets.json", {"geminiApiKey": MARKER})
        save(root / "user-v1/updater-secrets.json", {"githubToken": MARKER})
        save(root / "paper-trading-v1/index.json", PAPER["index"])
        for slot_id, slot in PAPER["slots"].items():
            save(root / f"paper-trading-v1/slots/{slot_id}.json", slot)
        save(root / "briefings-v1/2026-11-20.json", {"summary": "研究成果"})
        save(root / "watchlist-analysis-v1/quotes.json", {"cache": MARKER})

    def child(self, code, exit_code, *args):
        result = subprocess.run([sys.executable, "-B", "-c", code, str(self.install), *map(str, args)],
                                cwd=REPO, capture_output=True, text=True)
        self.assertEqual(result.returncode, exit_code, result.stderr)

    def test_fresh_use_uses_install_path_never_appdata_or_cwd(self):
        cwd = Path.cwd()
        other = self.work / "其他 工作目錄"
        other.mkdir()
        try:
            os.chdir(other)
            with patch.dict(os.environ, {"LOCALAPPDATA": str(self.appdata)}):
                self.assertEqual(self.store.initialize(), "created")
                self.store.write_document("settings", "ui", {"marketMode": "TW"})
                self.store.check()
        finally:
            os.chdir(cwd)
        self.assertFalse(self.appdata.exists())
        self.assertEqual(list(other.iterdir()), [])
        self.assertEqual(self.store.read_watchlist(), store.EMPTY_WATCHLIST)
        self.assertEqual(self.store.read_paper(), store.EMPTY_PAPER)
        self.assertIsNone(self.store.read_document("strategies", "config"))
        self.assertEqual(self.store.initialize(), "existing")
        for directory in ("store/imports", "store/research", "broker-history"):
            self.assertTrue((self.store.root / directory).is_dir())
        if os.name == "nt" and os.environ.get("B024_TEST_TEMP"):
            self.assertNotEqual(self.store.root.drive.upper(), "C:")

    def test_appdata_and_browser_migrate_with_preview_and_source_retention(self):
        self.legacy_files()
        before = files_under(self.appdata)
        preview = self.store.preview_legacy(appdata=self.appdata, browser=BROWSER)
        self.assertEqual((preview.watchlist_folders, preview.paper_slots, preview.trades, preview.imported_weeks),
                         (2, 2, 3, 1))
        with self.assertRaises(v.ConflictError):
            self.store.initialize(appdata=self.appdata, browser=BROWSER)
        self.assertFalse(self.core.exists())
        self.assertEqual(self.store.initialize(appdata=self.appdata, browser=BROWSER, expected_sha256=preview.sha256),
                         "migrated")
        self.assertEqual(self.store.read_watchlist(), WATCH)
        self.assertEqual(self.store.read_paper(), PAPER)
        self.assertEqual(self.store.read_document("strategies", "config"), STRATEGY)
        self.assertEqual(self.store.read_document("settings", "ui"), {"featuredCase": "2404", "marketMode": "US"})
        self.assertEqual(self.store.read_document("imports", "2026-11-20"), WEEK)
        self.assertEqual(self.store.read_document("research", "briefing_2026-11-20"), {"summary": "研究成果"})
        self.assertEqual(self.store.read_document("settings", "ai")["provider"], "openai")
        self.assertIsNone(self.store.read_document("research", "watchlist_quotes"))
        self.assertEqual(self.store.initialize(appdata=self.appdata, browser=BROWSER), "already_migrated")
        self.store.backup_database()
        self.assertEqual(before, files_under(self.appdata))
        for path in self.store.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(MARKER.encode(), path.read_bytes())

    def test_old_named_folder_and_legacy_split_strategy(self):
        alternate = self.install / "resources/Personal Data"
        self.legacy_files(alternate)
        self.legacy_files()
        with self.assertRaises(v.ConflictError):
            self.store.preview_legacy(appdata=self.appdata)
        with self.assertRaises(v.ConflictError):
            self.store.initialize(browser=BROWSER)
        preview = self.store.preview_legacy()
        self.assertEqual(self.store.initialize(expected_sha256=preview.sha256), "migrated")
        self.assertTrue(alternate.is_dir())
        self.assertEqual(self.store.read_paper(), PAPER)
        another = self.work / "瀏覽器 遷移"
        another.mkdir()
        old = store.PersonalStore(another)
        data = {"chipscr_applied": '{"weeks":1}', "chipscr_presets": json.dumps(STRATEGY["presets"])}
        old.initialize(browser=data, expected_sha256=old.preview_legacy(browser=data).sha256)
        self.assertEqual(old.read_document("strategies", "config"), {
            "format": STRATEGY["format"], "applied": {"weeks": 1}, "presets": STRATEGY["presets"],
        })

    def test_conflicts_and_invalid_or_changed_source_leave_old_data_untouched(self):
        self.legacy_files()
        preview = self.store.preview_legacy(appdata=self.appdata)
        changed = copy.deepcopy(WATCH)
        changed["autoEnabled"] = True
        save(self.appdata / "user-v1/watchlists.json", changed)
        before = files_under(self.appdata)
        with self.assertRaises(v.ConflictError):
            self.store.initialize(appdata=self.appdata, expected_sha256=preview.sha256)
        with self.assertRaises(v.IntegrityError):
            self.store.preview_legacy(browser={"chipscr_settings": '{"draft":{},"draft":{}}'})
        self.assertEqual(before, files_under(self.appdata))
        self.assertFalse(self.core.exists())
        self.store.initialize()
        snapshot = files_under(self.store.root)
        with self.assertRaises(v.ConflictError):
            self.store.initialize(appdata=self.appdata, expected_sha256=self.store.preview_legacy(appdata=self.appdata).sha256)
        self.assertEqual(snapshot, files_under(self.store.root))
        self.assertEqual(before, files_under(self.appdata))

    def test_malformed_slot_or_orphan_detected_before_migration(self):
        self.legacy_files()
        save(self.appdata / "paper-trading-v1/slots/slot_orphan.json", {"id": "slot_orphan", "trades": []})
        before = files_under(self.appdata)
        with self.assertRaises(v.IntegrityError):
            self.store.initialize(appdata=self.appdata)
        self.assertEqual(before, files_under(self.appdata))
        self.assertFalse(self.core.exists())

    def test_migration_process_exit_before_publish_and_safe_retry(self):
        self.legacy_files()
        preview = self.store.preview_legacy(appdata=self.appdata)
        before = files_under(self.appdata)
        self.child("""
import os, sys
from desktop.sandbox.personal_data.store import PersonalStore
os.rename = lambda *_: os._exit(77)
PersonalStore(sys.argv[1]).initialize(appdata=sys.argv[2], expected_sha256=sys.argv[3])
""", 77, self.appdata, preview.sha256)
        self.assertTrue((self.store.root / ".pending").is_dir())
        self.assertFalse(self.core.exists())
        self.assertEqual(before, files_under(self.appdata))
        with self.assertRaises(v.ConflictError):
            self.store.initialize()
        self.assertEqual(self.store.initialize(appdata=self.appdata, expected_sha256=preview.sha256), "migrated")
        self.assertFalse((self.store.root / ".pending").exists())
        self.assertEqual(self.store.read_paper(), PAPER)
        self.assertEqual(before, files_under(self.appdata))

    def test_sqlite_consistency_backup_and_restore_corrupt_database(self):
        self.store.initialize()
        self.store.write_watchlist(WATCH)
        self.store.write_paper(PAPER)
        db_path = self.core / "personal.sqlite"
        with store.connection(db_path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM paper_trades").fetchone(), (3,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.store.backup_database()
        self.store.write_watchlist(store.EMPTY_WATCHLIST)
        damaged = bytearray(db_path.read_bytes())
        damaged[100] = 0xFF  # Invalid schema B-tree page type, with the database identity intact.
        db_path.write_bytes(damaged)
        journal = db_path.with_suffix(".sqlite-journal")
        journal.write_bytes(bytes(512))  # Inactive rollback journal retained by a prior connection.
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.read_watchlist()
        self.store.restore_database()
        self.assertEqual(self.store.read_watchlist(), WATCH)
        self.assertEqual(self.store.read_paper(), PAPER)
        archive, = (self.store.root / "backups").glob("recovery-*")
        self.assertEqual((archive / db_path.name).read_bytes(), damaged)
        self.assertEqual((archive / journal.name).read_bytes(), bytes(512))
        self.assertFalse(journal.exists())
        self.assertEqual(v.unpack(archive / "manifest.json", "recovery"), {
            "status": "damaged", "files": {
                db_path.name: {"sha256": v.digest(damaged), "bytes": len(damaged)},
                journal.name: {"sha256": v.digest(bytes(512)), "bytes": 512},
            },
        })
        self.store.check()

    def test_transaction_process_exit_rolls_back_uncommitted_rows(self):
        self.store.initialize()
        self.store.write_watchlist(WATCH)
        self.child("""
import os, sys
from desktop.sandbox.personal_data import store
target = store.PersonalStore(sys.argv[1])
with target._operation(), store.connection(target._database) as db:
    store.watch_write(db, store.EMPTY_WATCHLIST)
    os._exit(78)
""", 78)
        self.assertEqual(self.store.read_watchlist(), WATCH)
        self.store.check()

    def test_f01_foreign_database_with_personal_records_survives_restore(self):
        self.store.initialize()
        self.store.backup_database()
        path = self.core / "personal.sqlite"
        with store.connection(path) as db, db:
            db.execute("PRAGMA application_id=12345")
            db.execute("PRAGMA user_version=42")
            db.execute("CREATE TABLE personal_records (name TEXT)")
            db.execute("INSERT INTO personal_records VALUES ('保留的個人紀錄')")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
        digest = v.digest(path.read_bytes())
        with self.assertRaises(v.CompatibilityError):
            self.store.restore_database()
        self.assertEqual(v.digest(path.read_bytes()), digest)
        with store.connection(path, read_only=True) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("SELECT name FROM personal_records").fetchall(), [("保留的個人紀錄",)])
            self.assertEqual(db.execute("PRAGMA application_id").fetchone(), (12345,))
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (42,))

    def test_f01_unknown_format_access_failure_and_ambiguous_journal_stay_untouched(self):
        self.store.initialize()
        self.store.backup_database()
        path = self.core / "personal.sqlite"
        valid = path.read_bytes()
        journal = path.with_suffix(".sqlite-journal")
        path.write_bytes(b"not an identified SQLite database")
        with self.assertRaises(v.CompatibilityError):
            self.store.restore_database()
        self.assertEqual(path.read_bytes(), b"not an identified SQLite database")

        path.write_bytes(valid)
        with store.connection(path) as db:
            db.execute("PRAGMA application_id=0")
        unknown_identity = path.read_bytes()
        with self.assertRaises(v.CompatibilityError):
            self.store.restore_database()
        self.assertEqual(path.read_bytes(), unknown_identity)

        path.write_bytes(valid)
        with store.connection(path) as db, db:
            db.execute("ALTER TABLE watch_config ADD COLUMN private_note TEXT")
            db.execute("UPDATE watch_config SET private_note='保留的附加欄位'")
        unknown_schema = path.read_bytes()
        with self.assertRaises(v.CompatibilityError):
            self.store.restore_database()
        self.assertEqual(path.read_bytes(), unknown_schema)
        with store.connection(path, read_only=True) as db:
            self.assertEqual(db.execute("SELECT private_note FROM watch_config").fetchone(), ("保留的附加欄位",))

        path.write_bytes(valid)
        journal.write_bytes(b"unidentified rollback journal")
        with self.assertRaises(store.DatabaseUncertain):
            self.store.restore_database()
        self.assertEqual(path.read_bytes(), valid)
        self.assertEqual(journal.read_bytes(), b"unidentified rollback journal")
        journal.unlink()

        original = Path.open
        def deny_target(file, *args, **kwargs):
            if file == path:
                raise PermissionError("fixture denied")
            return original(file, *args, **kwargs)

        with patch.object(Path, "open", deny_target), self.assertRaises(PermissionError):
            self.store.restore_database()
        with patch.object(sqlite3, "connect", side_effect=sqlite3.OperationalError("fixture read error")), (
            self.assertRaises(store.DatabaseUncertain)
        ):
            self.store.restore_database()
        self.assertEqual(path.read_bytes(), valid)
        self.assertEqual(list((self.store.root / "backups").glob("recovery-*")), [])

    def test_f01_missing_target_requires_a_valid_backup_and_no_orphan_journal(self):
        self.store.initialize()
        self.store.write_watchlist(WATCH)
        self.store.backup_database()
        path = self.core / "personal.sqlite"
        path.unlink()
        journal = path.with_suffix(".sqlite-journal")
        journal.write_bytes(bytes(512))
        with self.assertRaises(store.DatabaseUncertain):
            self.store.restore_database()
        self.assertFalse(path.exists())
        self.assertEqual(journal.read_bytes(), bytes(512))
        journal.unlink()
        self.store.restore_database()
        self.assertEqual(self.store.read_watchlist(), WATCH)

    def test_f02_exit_after_pending_manifest_is_written_before_replace(self):
        self.legacy_files()
        before = files_under(self.appdata)
        preview = self.store.preview_legacy(appdata=self.appdata)
        self.child("""
import os, sys
from desktop.sandbox.personal_data import store, validation
original = validation.replace_file
def interrupt(source, target):
    if target.parent.name == ".pending" and target.name == "manifest.json":
        os._exit(81)
    return original(source, target)
validation.replace_file = interrupt
store.PersonalStore(sys.argv[1]).initialize(appdata=sys.argv[2], expected_sha256=sys.argv[3])
""", 81, self.appdata, preview.sha256)
        pending = self.store.root / ".pending"
        self.assertFalse((pending / "manifest.json").exists())
        self.assertEqual(len(list(pending.glob(".write-*"))), 1)
        self.assertEqual(before, files_under(self.appdata))
        pending_files = files_under(pending)
        changed_browser = {"chipscr_market_mode": "US"}
        new_preview = self.store.preview_legacy(appdata=self.appdata, browser=changed_browser)
        for approved in (preview.sha256, new_preview.sha256):
            with self.assertRaises(v.ConflictError):
                self.store.initialize(appdata=self.appdata, browser=changed_browser, expected_sha256=approved)
            self.assertEqual(files_under(pending), pending_files)
        self.assertEqual(self.store.initialize(appdata=self.appdata, expected_sha256=preview.sha256), "migrated")
        self.assertFalse(pending.exists())
        self.assertEqual(self.store.initialize(appdata=self.appdata, expected_sha256=preview.sha256), "already_migrated")
        self.assertEqual(self.store.read_paper(), PAPER)
        self.assertEqual(before, files_under(self.appdata))

    def test_f02_unknown_or_out_of_bounds_pending_is_never_deleted(self):
        self.legacy_files()
        preview = self.store.preview_legacy(appdata=self.appdata)
        pending = self.store.root / ".pending"
        pending.mkdir(parents=True)
        def attempt(error):
            with self.assertRaises(error):
                self.store.initialize(appdata=self.appdata, expected_sha256=preview.sha256)
            self.assertTrue(pending.is_dir())
            self.assertFalse(self.core.exists())

        attempt(v.ConflictError)
        file = pending / ".write-userdata"
        file.write_bytes(b"unrelated user data")
        attempt(v.ConflictError)
        self.assertEqual(file.read_bytes(), b"unrelated user data")
        file.unlink()
        (pending / "manifest.json").write_bytes(v.pack("manifest", {"legacy_sha256": preview.sha256}))
        outside = self.work / "outside"
        outside.mkdir()
        link = pending / "settings"
        directory_link(link, outside)
        attempt(v.IntegrityError)
        self.assertEqual(list(outside.iterdir()), [])
        if os.name == "nt":
            link.rmdir()
        else:
            link.unlink()
        link.mkdir()
        document = link / "ui.json"
        document.write_bytes(b"unrelated owner data")
        attempt(v.ConflictError)
        self.assertEqual(document.read_bytes(), b"unrelated owner data")
        document.unlink()
        unrelated_db = pending / "personal.sqlite"
        unrelated_db.write_bytes(b"unidentified SQLite staging bytes")
        attempt(v.CompatibilityError)
        self.assertEqual(unrelated_db.read_bytes(), b"unidentified SQLite staging bytes")

    def test_f03_checkpointed_wal_is_rejected_without_sidecars(self):
        self.store.initialize()
        self.store.backup_database()
        path = self.core / "personal.sqlite"
        with store.connection(path) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            self.assertEqual(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone(), (0, 0, 0))
        self.assertFalse(path.with_suffix(".sqlite-wal").exists())
        self.assertFalse(path.with_suffix(".sqlite-shm").exists())
        digest = v.digest(path.read_bytes())
        for operation in (self.store.check, self.store.initialize, self.store.backup_database, self.store.restore_database):
            with self.subTest(operation=operation.__name__), self.assertRaises(v.CompatibilityError):
                operation()
            self.assertEqual(v.digest(path.read_bytes()), digest)
            self.assertFalse(path.with_suffix(".sqlite-wal").exists())
            self.assertFalse(path.with_suffix(".sqlite-shm").exists())

    def test_f03_checkpointed_wal_backup_is_neither_restored_nor_overwritten(self):
        self.store.initialize()
        self.store.backup_database()
        path = self.core / "personal.sqlite"
        backup = self.store.root / "backups/personal.sqlite"
        with store.connection(backup) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        before = files_under(self.store.root)
        for operation in (self.store.restore_database, self.store.backup_database):
            with self.subTest(operation=operation.__name__), self.assertRaises(v.CompatibilityError):
                operation()
            self.assertEqual(files_under(self.store.root), before)
        self.assertTrue(path.exists())

    def test_json_checksum_damage_and_previous_generation_recovery(self):
        self.store.initialize()
        self.store.write_document("settings", "ui", {"marketMode": "TW"})
        self.store.write_document("settings", "ui", {"marketMode": "US"})
        path = self.core / "settings/ui.json"
        raw = json.loads(path.read_bytes())
        raw["value"]["marketMode"] = "TW"
        save(path, raw)
        with self.assertRaises(v.IntegrityError):
            self.store.read_document("settings", "ui")
        with self.assertRaises(v.IntegrityError):
            self.store.write_document("settings", "ui", {"marketMode": "US"})
        self.store.restore_document("settings", "ui")
        self.assertEqual(self.store.read_document("settings", "ui"), {"marketMode": "TW"})
        self.store.check()

    def test_denied_replacement_and_process_exit_keep_previous_json(self):
        self.store.initialize()
        path = self.core / "settings/ui.json"
        self.store.write_document("settings", "ui", {"marketMode": "TW"})
        original = v.replace_file

        def fail_current(source, target):
            if target == path:
                raise PermissionError("fixture denied")
            return original(source, target)

        with patch.object(v, "replace_file", fail_current), self.assertRaises(PermissionError):
            self.store.write_document("settings", "ui", {"marketMode": "US"})
        self.child("""
import os, sys
from desktop.sandbox.personal_data import store, validation
target = store.PersonalStore(sys.argv[1])
original = validation.replace_file
def interrupt(source, target):
    if target.name == "ui.json":
        os._exit(79)
    return original(source, target)
validation.replace_file = interrupt
target.write_document("settings", "ui", {"marketMode":"US"})
""", 79)
        self.assertEqual(self.store.read_document("settings", "ui"), {"marketMode": "TW"})
        self.assertEqual(self.store.initialize(), "existing")
        self.assertFalse(list(path.parent.glob(".write-*")))

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "POSIX permission check requires an unprivileged process")
    def test_permission_denied_install_directory_has_no_external_fallback(self):
        self.install.chmod(0o500)
        try:
            with patch.dict(os.environ, {"LOCALAPPDATA": str(self.appdata)}), self.assertRaises(PermissionError):
                self.store.initialize()
        finally:
            self.install.chmod(0o700)
        self.assertFalse(self.appdata.exists())
        self.assertFalse(self.store.root.exists())

    def test_incompatible_manifest_database_and_json_are_refused(self):
        self.store.initialize()
        self.store.backup_database()
        self.store.write_document("settings", "ui", {"marketMode": "TW"})
        self.store.write_document("settings", "ui", {"marketMode": "US"})
        manifest = self.core / "manifest.json"
        valid = manifest.read_bytes()
        data = json.loads(valid)
        data["version"] = 42
        save(manifest, data)
        before = files_under(self.store.root)
        with self.assertRaises(v.CompatibilityError):
            self.store.initialize()
        self.assertEqual(before, files_under(self.store.root))
        manifest.write_bytes(valid)
        db_path = self.core / "personal.sqlite"
        with store.connection(db_path) as db:
            db.execute("PRAGMA user_version=42")
        before = files_under(self.store.root)
        with self.assertRaises(v.CompatibilityError):
            self.store.restore_database()
        self.assertEqual(before, files_under(self.store.root))
        settings = self.core / "settings/ui.json"
        data = json.loads(settings.read_bytes())
        data["version"] = 42
        save(settings, data)
        with self.assertRaises(v.CompatibilityError):
            self.store.restore_document("settings", "ui")
        self.assertEqual(json.loads(settings.read_bytes())["version"], 42)

    def test_root_and_managed_links_are_refused(self):
        outside = self.work / "外部 檔案"
        outside.mkdir()
        (self.install / "resources").mkdir()
        directory_link(self.store.root, outside)
        with self.assertRaises(v.IntegrityError):
            self.store.initialize()
        if os.name == "nt":
            self.store.root.rmdir()
        else:
            self.store.root.unlink()
        self.assertEqual(list(outside.iterdir()), [])
        self.store.initialize()
        other = outside / "origin.json"
        other.write_bytes(b"outside")
        path = self.core / "settings/ui.json"
        os.link(other, path)
        with self.assertRaises(v.IntegrityError):
            self.store.write_document("settings", "ui", {"marketMode": "TW"})
        self.assertEqual(other.read_bytes(), b"outside")

    def test_credential_and_unsafe_document_paths_rejected(self):
        self.store.initialize()
        with self.assertRaises(v.IntegrityError):
            self.store.write_document("settings", "ai", {"models": {"api_key": MARKER}})
        with self.assertRaises(v.IntegrityError):
            self.store.write_document("research", "report", {"authorization": MARKER})
        for name in ("../research", "nested/name", "NUL"):
            with self.subTest(name=name), self.assertRaises(v.DataError):
                self.store.write_document("imports", name, WEEK)
        self.assertFalse(any(MARKER.encode() in path.read_bytes() for path in self.store.root.rglob("*") if path.is_file()))

    def test_another_process_cannot_open_a_write_operation_during_lock(self):
        self.store.initialize()
        with self.store._operation():
            self.child("""
import sys
from desktop.sandbox.personal_data import store, validation
try:
    store.PersonalStore(sys.argv[1]).write_watchlist(store.EMPTY_WATCHLIST)
except validation.ConflictError:
    sys.exit(80)
""", 80)
        self.store.write_watchlist(WATCH)
        self.assertEqual(self.store.read_watchlist(), WATCH)

    def test_manual_move_and_mock_program_slot_rollback_do_not_copy_history(self):
        self.store.initialize()
        self.store.write_watchlist(WATCH)
        self.store.write_paper(PAPER)
        self.store.write_document("settings", "ui", {"marketMode": "US"})
        self.store.write_document("strategies", "config", STRATEGY)
        self.store.write_document("imports", "2026-11-20", WEEK)
        self.store.write_document("research", "report", {"summary": "研究"})
        marker = self.store.root / "broker-history/大型 歷史.stub"
        with marker.open("wb") as file:
            file.write(b"opaque broker history")
            file.truncate(64 * 1024 * 1024)  # No production Parquet or financial data.
        info = marker.stat()
        with patch.object(shutil, "copyfile", side_effect=AssertionError("history must not be copied")):
            self.store.backup_database()
            codes = self.install / "versions"
            (codes / "new").mkdir(parents=True)
            (codes / "old").mkdir()
            (codes / "new").rename(codes / "failed")  # Model program rollback only.
            (codes / "old").rename(codes / "active")
            self.store.restore_database()
            new_install = self.work / "新版 程式"
            (new_install / "resources").mkdir(parents=True)
            new_store = store.PersonalStore(new_install)
            self.store.root.rename(new_store.root)
            self.assertEqual(new_store.initialize(), "existing")
        self.assertFalse(self.store.root.exists())
        self.assertEqual(new_store.read_watchlist(), WATCH)
        self.assertEqual(new_store.read_paper(), PAPER)
        self.assertEqual(new_store.read_document("settings", "ui"), {"marketMode": "US"})
        self.assertEqual(new_store.read_document("strategies", "config"), STRATEGY)
        self.assertEqual(new_store.read_document("imports", "2026-11-20"), WEEK)
        self.assertEqual(new_store.read_document("research", "report"), {"summary": "研究"})
        new_marker = new_store.root / "broker-history" / marker.name
        after = new_marker.stat()
        self.assertEqual((after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
                         (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
        with new_marker.open("rb") as file:
            self.assertEqual(file.read(21), b"opaque broker history")
        self.assertEqual([p for p in new_store.root.rglob("*.stub")], [new_marker])
