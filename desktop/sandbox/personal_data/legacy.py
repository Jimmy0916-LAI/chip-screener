"""Read-only adapters for the legacy browser and AppData layouts."""

import copy
from dataclasses import dataclass, field
from datetime import date
import os
from pathlib import Path

from . import validation as v

BROWSER_KEYS = {
    "chipscr_settings", "chipscr_applied", "chipscr_draft", "chipscr_presets",
    "chipscr_featured_case", "chipscr_market_mode", "chipscr_snapshot",
}
SETTINGS = {
    "ai": "ai-settings.json",
    "briefing": "briefing-config.json",
    "channels": "channels-config.json",
    "software": "updater-config.json",
}


@dataclass(frozen=True)
class LegacyPreview:
    sha256: str
    documents: int
    watchlist_folders: int
    paper_slots: int
    trades: int
    imported_weeks: int
    research_documents: int


@dataclass
class LegacyData:
    documents: dict = field(default_factory=dict, repr=False)
    watchlist: dict | None = field(default=None, repr=False)
    paper: dict | None = field(default=None, repr=False)

    def preview(self):
        if not self.documents and self.watchlist is None and self.paper is None:
            return None
        slots = self.paper["slots"] if self.paper else {}
        return LegacyPreview(
            v.digest(v.json_bytes({"documents": self.documents, "watchlist": self.watchlist, "paper": self.paper})),
            sum(len(section) for section in self.documents.values()),
            len(self.watchlist["folders"]) if self.watchlist else 0,
            len(slots),
            sum(len(slot["trades"]) for slot in slots.values()),
            len(self.documents.get("imports", {})),
            len(self.documents.get("research", {})),
        )


def present(path, *, directory=False):
    try:
        return v.checked_path(path, directory=directory)
    except FileNotFoundError:
        return False


def browser_documents(browser):
    if browser is None:
        return {}
    if not isinstance(browser, dict):
        raise v.IntegrityError("browser export must be an object")
    values = {}
    for key in BROWSER_KEYS & browser.keys():
        raw = browser[key]
        if not isinstance(raw, str):
            raise v.IntegrityError("browser entries must be original localStorage strings")
        values[key] = raw if key == "chipscr_market_mode" else v.parse_json(raw)
    sections = {}
    ui = {}
    for key, target in (("chipscr_market_mode", "marketMode"), ("chipscr_featured_case", "featuredCase")):
        if key in values:
            ui[target] = values[key]
    if ui:
        v.ui_settings(ui)
        sections["settings"] = {"ui": ui}

    config = values.get("chipscr_settings")
    if config is not None or "chipscr_settings" in values:
        v.strategies(config)
        config = copy.deepcopy(config)
    else:
        config = {"format": "chip-screener-config-v1"}
    for field in ("applied", "draft", "presets"):
        key = f"chipscr_{field}"
        if field not in config and key in values:
            config[field] = values[key]
    if "chipscr_settings" in values or len(config) > 1:
        v.strategies(config)
        sections["strategies"] = {"config": config}

    if "chipscr_snapshot" in values:
        snapshot = v.payload(values["chipscr_snapshot"])
        if snapshot:
            weeks = {}
            for day, week in snapshot.items():
                if not v.ID_DATE.fullmatch(day):
                    raise v.IntegrityError("invalid legacy snapshot date")
                try:
                    date.fromisoformat(day)
                except ValueError as error:
                    raise v.IntegrityError("invalid legacy snapshot date") from error
                if not isinstance(week, dict) or not isinstance(week.get("rows"), dict) or (
                    not isinstance(week.get("quality"), dict)
                ):
                    raise v.IntegrityError("invalid legacy snapshot")
                weeks[day] = week
            sections["imports"] = weeks
    return sections


def legacy_file(path):
    return v.read_json(path) if present(path) else None


def research_documents(root):
    documents = {}
    for folder, prefix in (("briefings-v1", "briefing"), ("channels-v1", "channel"),
                           ("watchlist-analysis-v1", "watchlist")):
        directory = root / folder
        if not present(directory, directory=True):
            continue
        for path in directory.glob("*.json"):
            if not v.identifier(path.stem):
                raise v.IntegrityError("invalid legacy research document ID")
            if prefix == "watchlist" and path.stem == "quotes":
                continue  # Market cache, not a personal research result.
            documents[f"{prefix}_{path.stem}"] = v.payload(v.read_json(path))
    return documents


def read_appdata(root):
    result = LegacyData()
    if root is None:
        return result
    root = Path(root)
    if not present(root, directory=True):
        return result

    user = root / "user-v1"
    for name, filename in SETTINGS.items():
        path = user / filename
        if present(path):
            value = v.read_json(path)
            v.settings(name, value)
            result.documents.setdefault("settings", {})[name] = value
    watch_path = user / "watchlists.json"
    if present(watch_path):
        result.watchlist = v.read_json(watch_path)
        v.watchlist(result.watchlist)

    paper_path = root / "paper-trading-v1"
    index_path = paper_path / "index.json"
    slots_path = paper_path / "slots"
    slots = {}
    if present(slots_path, directory=True):
        for path in slots_path.glob("*.json"):
            if not v.identifier(path.stem):
                raise v.IntegrityError("invalid legacy paper slot filename")
            slots[path.stem] = v.read_json(path)
    if present(index_path) or slots:
        result.paper = {"index": legacy_file(index_path), "slots": slots}
        v.paper(result.paper)

    research = research_documents(root)
    if research:
        result.documents["research"] = research
    return result


def inventory(resources, appdata, browser):
    alternate = resources / "Personal Data"
    old_named_root = present(alternate, directory=True)
    selected_appdata = Path(os.path.abspath(appdata)) if appdata is not None else None
    if old_named_root and selected_appdata is not None and selected_appdata != alternate:
        if read_appdata(selected_appdata).preview() is not None:
            raise v.ConflictError("both legacy personal folder and AppData contain data")
    embedded = browser_documents(browser)
    if old_named_root and embedded:
        raise v.ConflictError("both legacy personal folder and browser contain data")
    data = read_appdata(alternate if old_named_root else selected_appdata)
    if old_named_root:
        supported = {"user-v1", "paper-trading-v1", "briefings-v1", "channels-v1", "watchlist-analysis-v1"}
        if data.preview() is None or any(child.name not in supported for child in alternate.iterdir()):
            raise v.ConflictError("legacy named folder needs explicit reconciliation")
    for section, values in embedded.items():
        data.documents.setdefault(section, {}).update(values)
    return data
