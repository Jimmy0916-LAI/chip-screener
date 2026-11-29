"""B03.0 local benchmark and synthetic recovery checks, outside the application."""

import argparse
import csv
import errno
import gzip
import hashlib
import json
import os
import resource
import sqlite3
import statistics
import subprocess
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter_ns

import duckdb

SCHEMAS = {
    "tdcc": "day DATE, code VARCHAR, level SMALLINT, shares BIGINT, holders BIGINT",
    "daily": ("day DATE, market VARCHAR, code VARCHAR, shares BIGINT, open DECIMAL(18,4), "
              "high DECIMAL(18,4), low DECIMAL(18,4), close DECIMAL(18,4), volume_scope VARCHAR"),
}
CONFIGS = [
    (1, 65536, "month", "code, day"),
    (3, 65536, "month", "code, day"),
    (6, 65536, "month", "code, day"),
    (3, 131072, "month", "code, day"),
    (3, 262144, "month", "code, day"),
    (3, 65536, "quarter", "code, day"),
    (3, 65536, "single", "code, day"),
    (3, 65536, "month", "day, code"),
]


def connect(spill):
    return duckdb.connect(config={
        "threads": 1, "memory_limit": "128MiB",
        "temp_directory": str(spill), "max_temp_directory_size": "64MiB",
        "autoload_known_extensions": False, "autoinstall_known_extensions": False,
    })


def sql_path(path):
    return "'" + str(path).replace("'", "''") + "'"


def elapsed(start):
    return (perf_counter_ns() - start) / 1_000_000


def timed(call, repeat):
    samples = []
    for _ in range(repeat):
        start = perf_counter_ns()
        result = call()
        samples.append(elapsed(start))
    return result, {
        "median_ms": round(statistics.median(samples), 3),
        "p95_ms": round(statistics.quantiles(samples, n=20, method="inclusive")[-1], 3),
    }


def source_table(connection, dataset, path):
    connection.execute(f"CREATE TABLE sample ({SCHEMAS[dataset]})")
    connection.execute(f"COPY sample FROM {sql_path(path)} (HEADER, NULL '')")


def copy_part(connection, select, target, level=3, group=65536, params=None):
    connection.execute(
        f"COPY ({select}) TO {sql_path(target)} "
        f"(FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL {level}, ROW_GROUP_SIZE {group})",
        params or [],
    )


def shard(connection, directory, config):
    level, group, partition, order = config
    key = {
        "month": "strftime(day, '%Y-%m')",
        "quarter": "concat(year(day), '-Q', quarter(day))",
        "single": "'all'",
    }[partition]
    markets = "market" if "market" in [row[0] for row in connection.execute("DESCRIBE sample").fetchall()] else "'TDCC'"
    ranges = connection.execute(
        f"SELECT {markets} AS venue, {key} AS bucket, min(day), max(day) "
        "FROM sample GROUP BY ALL ORDER BY venue, bucket"
    ).fetchall()
    entries = []
    for venue, bucket, first, last in ranges:
        if venue not in {"TWSE", "TPEX", "TDCC"}:
            raise ValueError(f"unrecognized market: {venue!r}")
        path = directory / f"{venue}-{bucket}.parquet"
        copy_part(connection, f"SELECT * FROM sample WHERE {markets} = ? AND {key} = ? ORDER BY {order}",
                  path, level, group, [venue, bucket])
        entries.append((str(path), venue, first.isoformat(), last.isoformat()))
    return entries


def make_index(path, version, entries):
    with sqlite3.connect(path) as index:
        index.executescript(
            "CREATE TABLE IF NOT EXISTS part(path TEXT PRIMARY KEY, market TEXT, first TEXT, last TEXT);"
            "CREATE INDEX IF NOT EXISTS part_dates ON part(market, last, first);"
        )
        index.execute("DELETE FROM part")
        index.executemany("INSERT INTO part VALUES (?, ?, ?, ?)", entries)
        index.execute(f"PRAGMA user_version = {int(version)}")


def selected(index, markets, first, last):
    markers = ", ".join("?" for _ in markets)
    return [row[0] for row in index.execute(
        f"SELECT path FROM part WHERE market IN ({markers}) AND last >= ? AND first <= ? ORDER BY path",
        [*markets, first, last],
    )]


def aggregate(connection, paths, first, last, code, markets, dataset):
    venue = " AND market IN (SELECT unnest(?))" if dataset == "daily" else ""
    params = [paths, first, last, code, code]
    if venue:
        params.append(markets)
    return connection.execute(
        "SELECT count(*), sum(shares) FROM read_parquet(?) WHERE day BETWEEN ? AND ? "
        f"AND (? IS NULL OR code = ?){venue}", params
    ).fetchone()


def rss_mib():
    # Linux reports KiB, macOS bytes. This program measures Linux; Windows uses the wheel inspection.
    divisor = 1048576 if sys.platform == "darwin" else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor, 2)


def incremental_sample(connection, dataset, directory):
    venue = "AND market = 'TWSE'" if dataset == "daily" else ""
    day = connection.execute(f"SELECT max(day) FROM sample WHERE true {venue}").fetchone()[0]
    predicate = f"month(day) = month(?::DATE) AND year(day) = year(?::DATE) {venue}"
    previous = connection.execute(f"SELECT count(*) FROM sample WHERE {predicate} AND day < ?", [day] * 3).fetchone()[0]
    if previous == 0:
        return {"skipped": "latest month has only one sampled date"}
    base, delta, merged = (directory / name for name in ("base.parquet", "delta.parquet", "merged.parquet"))
    copy_part(connection, f"SELECT * FROM sample WHERE {predicate} AND day < ? ORDER BY code, day",
              base, params=[day] * 3)
    start = perf_counter_ns()
    copy_part(connection, f"SELECT * FROM sample WHERE day = ? {venue} ORDER BY code, day", delta, params=[day])
    append_ms = elapsed(start)
    start = perf_counter_ns()
    copy_part(connection, "SELECT * FROM read_parquet(?) ORDER BY code, day", merged, params=[[str(base), str(delta)]])
    compact_ms = elapsed(start)
    missing = connection.execute(
        f"SELECT count(*) FROM (SELECT * FROM sample WHERE {predicate} "
        "EXCEPT ALL SELECT * FROM read_parquet(?))", [day, day, str(merged)],
    ).fetchone()[0]
    before, after = connection.execute(
        "SELECT (SELECT count(*) FROM read_parquet(?)), (SELECT count(*) FROM read_parquet(?))",
        [[str(base), str(delta)], str(merged)],
    ).fetchone()
    assert missing == 0 and before == after
    return {"day": day.isoformat(), "base_rows": previous, "append_rows": before - previous,
            "append_ms": round(append_ms, 3), "compact_ms": round(compact_ms, 3),
            "before_bytes": base.stat().st_size + delta.stat().st_size, "after_bytes": merged.stat().st_size}


def benchmark(dataset, input_path, directory):
    with connect(directory / "spill") as writer:
        source_table(writer, dataset, input_path)
        rows, first, last = writer.execute("SELECT count(*), min(day), max(day) FROM sample").fetchone()
        if not rows:
            raise ValueError("empty benchmark input")
        by_day = defaultdict(list)
        with input_path.open(newline="", encoding="utf-8") as source:
            for row in csv.DictReader(source):
                by_day[row["day"]].append((row.get("market", "TDCC"), row["code"], int(row["shares"])))
        with gzip.GzipFile(directory / "baseline.csv.gz", "wb", compresslevel=6, mtime=0) as compressed:
            compressed.write(input_path.read_bytes())
        venues = ["TWSE", "TPEX"] if dataset == "daily" else ["TDCC"]
        comparison_days = [day for day, records in by_day.items() if {row[0] for row in records} == set(venues)]
        if not comparison_days:
            raise ValueError("no common venue day for market-day benchmark")
        market_day = max(comparison_days)
        ranges = {
            "stock_1m": (last.replace(day=1).isoformat(), last.isoformat(), "2330", venues[:1]),
            "stock_6m": (writer.execute("SELECT (?::DATE - INTERVAL '6 months')::DATE", [last]).fetchone()[0].isoformat(),
                         last.isoformat(), "2330", venues[:1]),
            "stock_12m": (writer.execute("SELECT (?::DATE - INTERVAL '12 months')::DATE", [last]).fetchone()[0].isoformat(),
                          last.isoformat(), "2330", venues[:1]),
            "market_day": (market_day, market_day, None, venues),
            "cross_month": (first.isoformat(), last.isoformat(), None, venues),
        }
        result = {
            "rows": rows, "dates": len(by_day), "market_day": market_day, "csv_bytes": input_path.stat().st_size,
            "csv_gzip_bytes": (directory / "baseline.csv.gz").stat().st_size, "configs": [],
        }
        for number, config in enumerate(CONFIGS):
            folder = directory / str(number)
            folder.mkdir()
            start = perf_counter_ns()
            entries = shard(writer, folder, config)
            write_ms = elapsed(start)
            paths = [entry[0] for entry in entries]
            diff = writer.execute(
                "SELECT count(*) FROM ((SELECT * FROM sample EXCEPT ALL SELECT * FROM read_parquet(?)) "
                "UNION ALL (SELECT * FROM read_parquet(?) EXCEPT ALL SELECT * FROM sample))",
                [paths, paths],
            ).fetchone()[0]
            if diff:
                raise AssertionError(f"{diff} rows mismatched for {config}")
            row_groups = writer.execute(
                "SELECT count(DISTINCT (file_name, row_group_id)) FROM parquet_metadata(?)", [paths]
            ).fetchone()[0]
            make_index(folder / "index.sqlite", 1, entries)
            outcome = {
                "config": config, "parts": len(paths), "row_groups": row_groups,
                "bytes": sum(Path(path).stat().st_size for path in paths),
                "write_ms": round(write_ms, 3), "index_bytes": (folder / "index.sqlite").stat().st_size,
                "queries": {},
            }
            for name, (begin, end, code, markets) in ranges.items():
                values = [shares for day, records in by_day.items() if begin <= day <= end
                          for venue, symbol, shares in records if venue in markets and (code is None or symbol == code)]
                expected = (len(values), sum(values) if values else None)
                def fresh():
                    with connect(directory / "spill") as reader:
                        return aggregate(reader, paths, begin, end, code, markets, dataset)

                with connect(directory / "spill") as reader, closing(sqlite3.connect(folder / "index.sqlite")) as index:
                    keys = selected(index, markets, begin, end)
                    obtained, fresh_times = timed(fresh, 7)
                    direct, warm_times = timed(
                        lambda: aggregate(reader, paths, begin, end, code, markets, dataset), 15)
                    def indexed():
                        shards = selected(index, markets, begin, end)
                        return aggregate(reader, shards, begin, end, code, markets, dataset) if shards else (0, None)
                    via_index, index_times = timed(indexed, 15)
                if not (obtained == direct == via_index == expected):
                    raise AssertionError(f"{name} result differs from independent CSV aggregate")
                outcome["queries"][name] = {
                    "parts_after_index": len(keys), "fresh_connection": fresh_times,
                    "warm_direct": warm_times, "warm_indexed": index_times,
                }
            result["configs"].append(outcome)
        result["incremental"] = incremental_sample(writer, dataset, directory)
        return result | {
            "peak_rss_mib": rss_mib(),
        }


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def durable_json(path, value):
    staging = path.with_suffix(".stage")
    with staging.open("w", encoding="utf-8") as output:
        json.dump(value, output)
        output.flush()
        os.fsync(output.fileno())
    os.replace(staging, path)
    # This recovery model is exercised on Linux, including directory metadata durability.
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def commit_snapshot(root, connection, version, days, *, compact=False, interrupt=None, legacy_duplicate=False):
    current_path = root / "manifest.json"
    previous = json.loads(current_path.read_bytes())["parts"] if current_path.exists() else []
    inputs = [str(root / part["path"]) for part in previous]
    delta = "SELECT * FROM sample WHERE day IN (SELECT unnest(?::DATE[]))"
    params = [days]
    if inputs and not compact and not legacy_duplicate:
        conflict = connection.execute(
            f"SELECT count(*) FROM ({delta}) incoming JOIN read_parquet(?) stored USING(day) "
            "WHERE incoming.shares IS DISTINCT FROM stored.shares", [days, inputs],
        ).fetchone()[0]
        if conflict:
            raise ValueError("conflicting duplicate day")
        delta += " AND day NOT IN (SELECT day FROM read_parquet(?))"
        params.append(inputs)
    if not compact and not connection.execute(f"SELECT count(*) FROM ({delta})", params).fetchone()[0]:
        return False
    path = root / f"part-{version}.parquet"
    journal = root / "journal.json"
    durable_json(journal, {"target": path.name, "version": version})
    if interrupt == "disk_full":
        path.with_suffix(".stage").write_bytes(b"partial")
        raise OSError(errno.ENOSPC, "simulated staging exhaustion")
    if compact:
        copy_part(connection, "SELECT DISTINCT * FROM read_parquet(?) ORDER BY day", path, params=[inputs])
    else:
        copy_part(connection, f"{delta} ORDER BY day", path, params=params)
    with path.open("rb") as raw:
        os.fsync(raw.fileno())
    if interrupt == "after_part":
        os._exit(73)
    part = {"path": path.name, "sha256": file_hash(path)}
    durable_json(current_path, {"version": version, "parts": [part] if compact else [*previous, part]})
    if interrupt == "after_manifest":
        os._exit(74)
    recover(root, connection)
    return True


def recover(root, connection):
    manifest = json.loads((root / "manifest.json").read_bytes())
    journal = root / "journal.json"
    entries = []
    for part in manifest["parts"]:
        path = root / part["path"]
        if file_hash(path) != part["sha256"]:
            raise ValueError("committed part SHA-256 mismatch")
        first, last = connection.execute("SELECT min(day), max(day) FROM read_parquet(?)", [str(path)]).fetchone()
        entries.append((str(path), "TEST", first.isoformat(), last.isoformat()))
    if journal.exists():
        orphan = root / json.loads(journal.read_bytes())["target"]
        if all(orphan.name != part["path"] for part in manifest["parts"]):
            orphan.unlink(missing_ok=True)
        orphan.with_suffix(".stage").unlink(missing_ok=True)
    index_path = root / "index.sqlite"
    try:
        with sqlite3.connect(index_path) as index:
            indexed_version = index.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.DatabaseError:
        index_path.unlink()
        indexed_version = -1
    if indexed_version != manifest["version"]:
        make_index(index_path, manifest["version"], entries)
    journal.unlink(missing_ok=True)
    return manifest


def recovery(root):
    with connect(root / "spill") as connection:
        connection.execute("CREATE TABLE sample(day DATE, shares BIGINT)")
        connection.execute("INSERT INTO sample VALUES ('2026-04-30', 1), ('2026-05-04', 2), ('2026-05-05', 3)")
        start = perf_counter_ns()
        commit_snapshot(root, connection, 1, ["2026-04-30"])
        append_ms = elapsed(start)
        for phase, code, expected in [("after_part", 73, 1), ("after_manifest", 74, 2)]:
            worker = subprocess.run([sys.executable, __file__, "_interrupt", "--root", str(root), "--phase", phase],
                                    check=False)
            assert worker.returncode == code
            manifest = recover(root, connection)
            assert manifest["version"] == expected
            paths = [str(root / part["path"]) for part in manifest["parts"]]
            assert connection.execute("SELECT count(*) FROM read_parquet(?)", [paths]).fetchone() == (expected,)
        paths = [str(root / part["path"]) for part in manifest["parts"]]
        existing = {day: shares for day, shares in connection.execute("SELECT * FROM read_parquet(?)", [paths]).fetchall()}
        assert len(existing) == 2 and connection.execute("SELECT count(*) FROM sample").fetchone() == (3,)
        assert connection.execute("SELECT count(*) FROM sample WHERE day NOT IN (SELECT day FROM read_parquet(?))",
                                  [paths]).fetchone() == (1,)
        before = manifest
        try:
            commit_snapshot(root, connection, 3, ["2026-05-05"], interrupt="disk_full")
            raise AssertionError("expected simulated ENOSPC")
        except OSError as error:
            assert error.errno == errno.ENOSPC
        assert recover(root, connection) == before
        assert not (root / "part-3.stage").exists()
        # A retry of an already committed day is a no-op. Exercise duplicate cleanup with a legacy part.
        assert not commit_snapshot(root, connection, 3, ["2026-05-04"])
        connection.execute("UPDATE sample SET shares = 99 WHERE day = '2026-05-04'")
        try:
            commit_snapshot(root, connection, 3, ["2026-05-04"])
        except ValueError as error:
            assert str(error) == "conflicting duplicate day"
        else:
            raise AssertionError("conflicting duplicate accepted")
        connection.execute("UPDATE sample SET shares = 2 WHERE day = '2026-05-04'")
        assert commit_snapshot(root, connection, 3, ["2026-05-04"], legacy_duplicate=True)
        start = perf_counter_ns()
        commit_snapshot(root, connection, 4, [], compact=True)
        compact_ms = elapsed(start)
        assert all(Path(path).is_file() for path in paths)  # old readers retain their snapshot
        assert connection.execute("SELECT * FROM read_parquet(?) ORDER BY day", [str(root / "part-4.parquet")]).fetchall() == sorted(existing.items())
        index_path = root / "index.sqlite"
        for corrupt in (False, True):
            index_path.unlink()
            if corrupt:
                index_path.write_bytes(b"malformed SQLite")
            assert recover(root, connection)["version"] == 4
            with sqlite3.connect(index_path) as index:
                assert selected(index, ["TEST"], "2026-05-04", "2026-05-04") == [str(root / "part-4.parquet")]
        committed = root / "part-4.parquet"
        with committed.open("ab") as damaged:
            damaged.write(b"damage")
        try:
            recover(root, connection)
        except ValueError as error:
            assert str(error) == "committed part SHA-256 mismatch"
        else:
            raise AssertionError("corrupt committed shard accepted")
    return {"synthetic_only": True, "first_append_ms": round(append_ms, 3),
            "compaction_ms": round(compact_ms, 3), "interrupted_before_manifest": True,
            "interrupted_after_manifest": True, "simulated_enospc": True, "missing_day_detected": True,
            "duplicate_retry_noop_and_conflict_rejected": True, "legacy_duplicates_compacted": True,
            "missing_and_corrupt_index_rebuilt": True,
            "corrupt_part_rejected": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=[*SCHEMAS, "recovery", "_interrupt"])
    parser.add_argument("--input", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--phase", choices=["after_part", "after_manifest"])
    args = parser.parse_args()
    if args.mode == "_interrupt":
        with connect(args.root / "spill") as connection:
            connection.execute("CREATE TABLE sample(day DATE, shares BIGINT)")
            connection.execute("INSERT INTO sample VALUES ('2026-05-04', 2)")
            commit_snapshot(args.root, connection, 2, ["2026-05-04"], interrupt=args.phase)
        return
    with TemporaryDirectory(prefix="b030-", dir=args.root) as directory:
        root = Path(directory)
        if args.mode == "recovery":
            result = recovery(root)
        else:
            if args.input is None:
                parser.error("--input is required for a data benchmark")
            stop = Event()
            spill_samples = [0]

            def sample_spill():
                while not stop.wait(0.01):
                    size = 0
                    for path in (root / "spill").glob("*"):
                        try:
                            size += path.stat().st_size
                        except FileNotFoundError:
                            continue
                    spill_samples.append(size)

            sampler = Thread(target=sample_spill)
            sampler.start()
            try:
                result = benchmark(args.mode, args.input, root)
            finally:
                stop.set()
                sampler.join()
            result["sampled_peak_spill_bytes"] = max(spill_samples)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
