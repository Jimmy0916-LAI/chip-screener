"""Fetch pinned B03.0 inputs and normalize them in a caller-owned scratch directory."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "sources.json"
LIMIT = 12 * 1024 * 1024
STOCK_LIKE = re.compile(r"(?:[1-9][0-9]{3}|00[0-9A-Z]{2,4})")
PRICE = re.compile(r"[0-9]+(?:\.[0-9]{1,4})?")


def request(url, *, range_bytes=None):
    headers = {"User-Agent": "ChipScreener-B03.0-pilot", "Accept-Encoding": "identity"}
    if range_bytes:
        headers["Range"] = range_bytes
    return urlopen(Request(url, headers=headers), timeout=30)


def checked_bytes(entry, cache, offline=False):
    path = cache / entry["file"]
    if path.is_file():
        data = path.read_bytes()
    elif offline:
        raise FileNotFoundError(path)
    else:
        with request(entry["url"]) as response:
            data = response.read(LIMIT + 1)
    if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError(f"{path.name}: SHA-256 or size mismatch. Keep the original snapshot or rerun with new provenance.")
    if not path.is_file():
        path.write_bytes(data)
    return path


def tdcc_rows(path, expected_day, frozen):
    groups = defaultdict(dict)
    day = date.fromisoformat(expected_day).isoformat()
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            code = row["證券代號"].strip()
            level, shares, holders = (int(row[key]) for key in ("持股分級", "股數", "人數"))
            if (row["資料日期"] != day.replace("-", "") or not code or level in groups[code]
                    or not 1 <= level <= 17 or min(shares, holders) < 0):
                raise ValueError(f"{path.name}: invalid date, level, count or duplicate key")
            groups[code][level] = (shares, holders)
    complete = {
        code: levels for code, levels in groups.items()
        if levels.keys() == set(range(1, 18))
        and levels[17][0] > 0
        and sum(levels[i][0] for i in range(1, 16)) - levels[16][0] == levels[17][0]
        and sum(levels[i][1] for i in range(1, 16)) == levels[17][1]
    }
    fixed = None
    if frozen is not None:
        if frozen["day"] != day:
            raise ValueError("frozen TDCC day mismatch")
        levels = complete["2330"]
        counts = tuple(sum(levels[i][column] for i in range(start, 16))
                       for column in (0, 1) for start in (11, 12, 13, 15))
        fixed = list((*levels[17], *counts)) == frozen["rows"]["2330"]
        if not fixed:
            raise ValueError("2330 disagrees with the application's frozen official week")
    rows = [(day, code, level, shares, holders) for code, levels in sorted(complete.items())
            for level, (shares, holders) in sorted(levels.items())]
    return rows, {"day": day, "source_codes": len(groups), "validated_codes": len(complete),
                  "quarantined_codes": len(groups) - len(complete), "official_2330_matches": fixed,
                  "available_at": None}


def roc_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{7}", value):
        raise ValueError(f"invalid ROC date: {value!r}")
    return date(int(value[:3]) + 1911, int(value[3:5]), int(value[5:])).isoformat()


def quote(shares, prices):
    volume = Decimal(str(shares).replace(",", ""))
    if not volume.is_finite() or volume != volume.to_integral_value():
        raise ValueError("volume must be an integer")
    shares = int(volume)
    raw = [str(value).replace(",", "").strip() for value in prices]
    if shares < 0:
        raise ValueError("negative volume")
    if all(value in ("", "--", "---", "None") for value in raw):
        return shares, (None,) * 4
    if not all(PRICE.fullmatch(value) for value in raw):
        raise ValueError("missing or invalid OHLC")
    opened, high, low, closed = values = tuple(map(Decimal, raw))
    if not 0 < low <= min(opened, closed) <= max(opened, closed) <= high:
        raise ValueError("inconsistent OHLC")
    return shares, values


def daily_rows(path, entry):
    day, market = entry["day"], entry["market"]
    data = json.loads(path.read_bytes(), parse_float=Decimal)
    if entry.get("format") == "archive":
        label = "TPEx" if market == "TPEX" else market
        summary = data["markets"][label]
        if summary["tradeDate"] != day or summary["status"] != "success" or summary["dataStatus"] != "fresh":
            raise ValueError("archive does not match pinned trading date")
        symbols = [row for row in data["symbols"].values() if row["market"] == label]
        if any(row["tradeDate"] != day or row["status"] != "fresh" or row["source"] != label for row in symbols):
            raise ValueError("archive contains mixed dates, sources or stale records")
        records = [(row["symbol"], row["volume"], [row[key] for key in ("open", "high", "low", "close")])
                   for row in symbols]
    else:
        if {roc_day(row["Date"]) for row in data} != {day}:
            raise ValueError(f"{path.name}: endpoint rolled to a different trading day")
        if market == "TWSE":
            records = [(row["Code"], row["TradeVolume"],
                        [row[key] for key in ("OpeningPrice", "HighestPrice", "LowestPrice", "ClosingPrice")])
                       for row in data]
        else:
            records = [(row["SecuritiesCompanyCode"], row["TradingShares"],
                        [row[key] for key in ("Open", "High", "Low", "Close")]) for row in data]
    seen = set()
    counts = Counter(source_rows=len(records))
    if entry.get("format") == "archive":
        counts["reported_rows"] = summary["recordCount"]
    output = []
    for code, shares, prices in records:
        if not STOCK_LIKE.fullmatch(code):
            counts["out_of_sample"] += 1
            continue
        if code in seen:
            raise ValueError(f"{path.name}: duplicate {market} {day} {code}")
        seen.add(code)
        try:
            shares, values = quote(shares, prices)
        except (ValueError, InvalidOperation):
            counts["quarantined"] += 1
            continue
        counts["missing_ohlc"] += values[0] is None
        counts["zero_volume"] += shares == 0
        counts["validated"] += 1
        scope = "tpex_archive_unverified" if market == "TPEX" and entry.get("format") == "archive" else "openapi"
        output.append((day, market, code, shares, *values, scope))
    if not output:
        raise ValueError(f"{path.name}: no validated {market} data")
    return output, {"day": day, "market": market, **counts, "available_at": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=["tdcc", "daily", "reconcile"])
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(MANIFEST.read_bytes())
    if args.dataset == "reconcile":
        official = {}
        reports = {}
        for entry in catalog["official_snapshots"]:
            rows, report = daily_rows(checked_bytes(entry, args.scratch, args.offline), entry)
            official[(entry["day"], entry["market"])] = rows
            reports[entry["market"]] = report
        matches = []
        for entry in catalog["daily"]:
            key = entry["day"], entry["market"]
            if key not in official:
                continue
            rows, _ = daily_rows(checked_bytes(entry, args.scratch, args.offline), entry)
            archived = {row[2]: row[3:8] for row in rows}
            current = {row[2]: row[3:8] for row in official[key]}
            common = archived.keys() & current.keys()
            matches.append({
                "day": key[0], "market": key[1], "common": len(common),
                "ohlc_match": sum(archived[code][1:] == current[code][1:] for code in common),
                "shares_match": sum(archived[code][0] == current[code][0] for code in common),
                "archive_only": len(archived.keys() - current.keys()),
                "official_only": len(current.keys() - archived.keys()),
                "archive_shares_multiple_of_1000": sum(archived[code][0] % 1000 == 0 for code in common),
            })
        print(json.dumps({"official": reports, "comparisons": matches}, indent=2))
        return
    inputs = catalog[args.dataset]
    entries = []
    reports = []
    seen_files = set()
    frozen_path = HERE.parents[1] / "data/verified-tdcc-2026-11-20.json"
    for entry in inputs:
        path = checked_bytes(entry, args.scratch, args.offline)
        if args.dataset == "tdcc":
            frozen = json.loads(frozen_path.read_bytes())["week"] if entry["day"] == "2026-11-20" else None
            rows, report = tdcc_rows(path, entry["day"], frozen)
        else:
            key = (entry["market"], entry["day"])
            if key in seen_files:
                raise ValueError(f"duplicate source date and market: {key}")
            seen_files.add(key)
            rows, report = daily_rows(path, entry)
        entries.extend(rows)
        reports.append(report)
    fields = {
        "tdcc": ["day", "code", "level", "shares", "holders"],
        "daily": ["day", "market", "code", "shares", "open", "high", "low", "close", "volume_scope"],
    }
    with (args.scratch / f"{args.dataset}.csv").open("w", newline="", encoding="utf-8") as result:
        writer = csv.writer(result, lineterminator="\n")
        writer.writerow(fields[args.dataset])
        writer.writerows(sorted(entries))
    print(json.dumps({"rows": len(entries), "sources": reports}, indent=2))


if __name__ == "__main__":
    main()
