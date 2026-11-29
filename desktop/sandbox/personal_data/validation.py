"""B02.4 storage formats, integrity envelopes and managed path checks."""

import hashlib
import json
import math
import os
import re
import stat
import tempfile
from pathlib import Path

VERSION = 1
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")
SYMBOL = re.compile(r"(?:[0-9]{4}|00[0-9]{2,4}[A-Z]?|[A-Z][A-Z0-9.-]{0,7})")
ID_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.I)
CREDENTIAL_FIELDS = {
    "apikey", "apikeys", "authorization", "accesstoken", "refreshtoken", "githubtoken",
    "token", "secrets", "secret", "clientsecret", "password", "passphrase", "keys",
}


class DataError(ValueError):
    """The requested operation cannot safely use the persisted data."""


class IntegrityError(DataError):
    pass


class CompatibilityError(DataError):
    pass


class ConflictError(DataError):
    pass


def checked_path(path, *, directory=False):
    """Reject links, junctions and shared hardlinks anywhere in a managed path."""
    path = Path(os.path.abspath(path))
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            if component != path:
                raise
            return False
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise IntegrityError("managed path contains a link or reparse point")
        if component != path or directory:
            if not stat.S_ISDIR(info.st_mode):
                raise IntegrityError("managed directory is not a directory")
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise IntegrityError("managed file is not a private regular file")
    return True


def checked_directory(path, create=False):
    if not checked_path(path, directory=True):
        if not create:
            raise FileNotFoundError(path)
        path.mkdir(mode=0o700, exist_ok=True)
        checked_path(path, directory=True)


def sync_directory(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def replace_file(source, target):
    checked_path(source)
    checked_path(target)
    os.replace(source, target)
    sync_directory(target.parent)


def atomic_bytes(path, data):
    checked_path(path)
    fd, name = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    stage = Path(name)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        replace_file(stage, path)
    finally:
        stage.unlink(missing_ok=True)


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise IntegrityError("JSON contains a duplicate field")
        result[key] = value
    return result


def json_bytes(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as error:
        raise IntegrityError("invalid JSON value") from error


def reject_constant(_):
    raise IntegrityError("JSON contains a nonfinite value")


def parse_json(raw):
    try:
        return json.loads(raw, object_pairs_hook=strict_pairs, parse_constant=reject_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise IntegrityError("invalid JSON document") from error


def read_json(path):
    checked_path(path)
    return parse_json(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version(value):
    if type(value) is not int:
        raise IntegrityError("invalid data version")
    if value != VERSION:
        raise CompatibilityError("unsupported personal data format version")


def unpack(path, kind):
    doc = read_json(path)
    if not isinstance(doc, dict) or set(doc) != {"version", "kind", "sha256", "value"} or doc["kind"] != kind:
        raise IntegrityError("incorrect personal data document type")
    version(doc["version"])
    if doc["sha256"] != digest(json_bytes(doc["value"])):
        raise IntegrityError("personal data checksum mismatch")
    return doc["value"]


def pack(kind, value):
    return json_bytes({"version": VERSION, "kind": kind, "sha256": digest(json_bytes(value)), "value": value})


def reject_credentials(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise IntegrityError("JSON object keys must be text")
            normalized = re.sub("[^a-z0-9]", "", key.lower())
            if normalized in CREDENTIAL_FIELDS or normalized.endswith(("apikey", "secret", "token")):
                raise IntegrityError("credential fields must use a separate credential provider")
            reject_credentials(child)
    elif isinstance(value, list):
        for child in value:
            reject_credentials(child)


def payload(value, shape=dict):
    if not isinstance(value, shape):
        raise IntegrityError("invalid personal data payload")
    reject_credentials(value)
    json_bytes(value)
    return value


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None and not WINDOWS_DEVICE.fullmatch(value)


def symbol(value):
    return isinstance(value, str) and SYMBOL.fullmatch(value) is not None


def amount(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and (
        isinstance(value, int) or math.isfinite(value)
    )


def ui_settings(value):
    payload(value)
    if not set(value) <= {"marketMode", "featuredCase"}:
        raise IntegrityError("unknown UI setting")
    if ("marketMode" in value and value["marketMode"] not in ("TW", "US")) or (
        "featuredCase" in value and not symbol(value["featuredCase"])
    ):
        raise IntegrityError("invalid UI setting")


def settings(name, value):
    fields = {
        "ai": {"provider": str, "enabled": bool, "models": dict, "features": dict},
        "briefing": {"enabled": bool, "watchlist": list, "topics": list},
        "channels": {"version": int, "autoDailyEnabled": bool, "cooldownMinutes": int,
                     "maxVideoMinutes": int, "channels": list},
        "software": {"version": int, "channel": str, "repo": str, "allowRuntimeInDev": bool,
                     "liveQuoteEnabled": bool, "liveQuoteIntervalSec": int},
    }
    if name == "ui":
        ui_settings(value)
        return
    payload(value)
    if name not in fields or any(type(item) is not fields[name].get(key) for key, item in value.items()):
        raise IntegrityError("invalid personal settings fields")
    if "version" in value:
        version(value["version"])


def strategies(value):
    payload(value)
    if value.get("format") != "chip-screener-config-v1":
        raise CompatibilityError("unsupported legacy strategy format")
    if not set(value) <= {"format", "applied", "draft", "presets"}:
        raise IntegrityError("unknown strategy field")
    if any(not isinstance(value[key], dict) for key in ("applied", "draft") if key in value):
        raise IntegrityError("invalid strategy settings")
    if "presets" in value and (not isinstance(value["presets"], list) or any(
        not isinstance(entry, dict) or not nonempty(entry.get("name")) or not isinstance(entry.get("settings"), dict)
        for entry in value["presets"]
    )):
        raise IntegrityError("invalid named strategies")


def watchlist(value):
    payload(value)
    version(value.get("version"))
    if set(value) != {"version", "autoEnabled", "folders", "autoStocks"} or type(value["autoEnabled"]) is not bool:
        raise IntegrityError("invalid watchlist")
    folders, automatic = value["folders"], value["autoStocks"]
    if not isinstance(folders, list) or not isinstance(automatic, list) or not all(map(symbol, automatic)):
        raise IntegrityError("invalid watchlist collections")
    if len(set(automatic)) != len(automatic):
        raise IntegrityError("duplicate automatic watchlist symbol")
    seen = set()
    for folder in folders:
        if not isinstance(folder, dict) or set(folder) != {"id", "name", "items"} or (
            not identifier(folder["id"]) or folder["id"] in seen or not nonempty(folder["name"])
            or not isinstance(folder["items"], list)
        ):
            raise IntegrityError("invalid or duplicate watchlist folder")
        seen.add(folder["id"])
        codes = set()
        for item in folder["items"]:
            if not isinstance(item, dict) or set(item) != {"code", "shares", "costPrice", "showValuation", "addedAt"}:
                raise IntegrityError("invalid watchlist item")
            code, shares, cost = item["code"], item["shares"], item["costPrice"]
            if not symbol(code) or code in codes or not amount(shares) or shares < 0 or (
                cost is not None and (not amount(cost) or cost <= 0)
            ) or type(item["showValuation"]) is not bool or not isinstance(item["addedAt"], str):
                raise IntegrityError("invalid or duplicate watchlist item")
            codes.add(code)


def paper(value):
    payload(value)
    if set(value) != {"index", "slots"} or not isinstance(value["index"], dict) or not isinstance(value["slots"], dict):
        raise IntegrityError("invalid paper trading collection")
    index, slots = value["index"], value["slots"]
    version(index.get("version"))
    if set(index) != {"version", "activeSlotId", "slots"} or not isinstance(index["slots"], list):
        raise IntegrityError("invalid paper trading index")
    ids = []
    for entry in index["slots"]:
        if not isinstance(entry, dict) or not identifier(entry.get("id")):
            raise IntegrityError("invalid paper trading index entry")
        ids.append(entry["id"])
    active = index["activeSlotId"]
    if len(set(ids)) != len(ids) or set(ids) != set(slots) or (
        active not in ids if ids else active != ""
    ):
        raise IntegrityError("paper index and slot files do not match")
    for key, slot in slots.items():
        if not isinstance(slot, dict) or slot.get("id") != key or not isinstance(slot.get("trades"), list):
            raise IntegrityError("invalid paper trading slot or its trade list")
        for field in ("orders", "equityHistory", "aiProposals", "aiLogs"):
            if field in slot and (not isinstance(slot[field], list) or any(
                not isinstance(record, dict) for record in slot[field]
            )):
                raise IntegrityError("invalid paper trading history")
        for field in ("cash", "initialCapital"):
            if field in slot and not amount(slot[field]):
                raise IntegrityError("invalid paper trading balance")
        if "positions" in slot and not isinstance(slot["positions"], dict):
            raise IntegrityError("invalid paper trading positions")
        trades = set()
        for trade in slot["trades"]:
            if not isinstance(trade, dict) or not identifier(trade.get("id")) or trade["id"] in trades or (
                not symbol(trade.get("code")) or trade.get("side") not in ("BUY", "SELL")
                or not amount(trade.get("shares")) or trade["shares"] <= 0
                or not amount(trade.get("price")) or trade["price"] <= 0
            ):
                raise IntegrityError("invalid or duplicate trade")
            trades.add(trade["id"])
    for entry in index["slots"]:
        slot = slots[entry["id"]]
        fields = {"name", "market", "currency", "mode", "createdAt", "updatedAt"}
        if any(entry[field] != slot[field] for field in fields & entry.keys() & slot.keys()):
            raise IntegrityError("paper index and slot metadata do not match")
