"""Read public GitHub samples and estimate Windows x64 ZIP additions."""

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
from ssl import get_default_verify_paths
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import getproxies
from zipfile import ZIP_DEFLATED, ZipFile

import duckdb

from benchmark import connect, file_hash, rss_mib, sql_path, timed
from sources import LIMIT, request

ASSETS = {
    "raw_parquet": ("https://raw.githubusercontent.com/uwdata/mosaic/012c168f2caadf38fd84ae551ebfe1c1666a5b78/data/bls-metro-unemployment.parquet",
                    "e08f22c2d20361a7fabe0d0c35223d3771cca7cf5a87a10d9b590cdc898b29f6", 17528),
    "release_checksum": ("https://github.com/jqlang/jq/releases/download/jq-1.8.1/sha256sum.txt",
                         "43580cdaf04c3ac63b9baa7fe68f28c79c5e30c3cc4fc594f87daf520626bbfa", 2129),
    "tdcc_csv": ("https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026/2026-04-30.csv",
                 "e2b69495d5b85cdd65ecf76bd6b0ff24367a2fd3e66232a801c6b776429189cb", 2313365),
}
LINUX_HTTPFS_SHA = "ff726450b5374caaf9ffd9ef8fd9ec40df19b514117f079de3611326432a6646"
WINDOWS_HTTPFS_SHA = "704f0a5389a7b604095dc306cb78abbd16255d2d3ff75f42c2d9c9b8cab55adc"
WINDOWS_WHEEL_SHA = "6fb1225a9ea5877421481d59a6c556a9532c32c16c7ae6ca8d127e2b878c9389"
PARQUET_QUERY = "SELECT count(*), sum(length(division)), min(unemployment) FROM read_parquet(?)"


def fetch_verified(url, digest, expected, destination):
    with request(url) as response:
        data = response.read(LIMIT + 1)
        if response.status != 200 or len(data) != expected or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("incomplete response or SHA-256 mismatch")
        destination.write_bytes(data)
        return {"host": urlsplit(response.url).hostname, "bytes": len(data), "sha256": digest}


def sample_transport(connection, root):
    reports = {}
    for name, (url, digest, size) in ASSETS.items():
        try:
            with request(url, range_bytes="bytes=0-63") as response:
                sent = response.read(65)
                report = {"status": response.status, "content_range": response.headers.get("Content-Range"),
                          "final_host": urlsplit(response.url).hostname}
                report["range_verified"] = (
                    response.status == 206 and len(sent) == 64
                    and report["content_range"] == f"bytes 0-63/{size}"
                )
            downloaded, timing = timed(lambda: fetch_verified(url, digest, size, root / name), 7)
            if report["range_verified"] and (root / name).read_bytes()[:64] != sent:
                raise ValueError("Range bytes disagree with the verified full asset")
            reports[name] = report | {"full_verified": downloaded, "download": timing}
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            reports[name] = {"error": str(error)}
    if "full_verified" not in reports["raw_parquet"]:
        raise RuntimeError(f"verified Parquet download unavailable: {reports['raw_parquet']}")
    local, timing = timed(lambda: connection.execute(PARQUET_QUERY, [str(root / "raw_parquet")]).fetchone(), 15)
    if local[0] <= 0:
        raise ValueError("empty Parquet")
    return reports | {"local_parquet": {"rows": local[0], "query": timing}}


def direct(connection, extension, expected):
    if extension.name != "httpfs.duckdb_extension" or file_hash(extension) != LINUX_HTTPFS_SHA:
        raise ValueError("expected fixed v1.4.4 Linux amd64 httpfs extension")
    connection.execute(f"LOAD {sql_path(extension)}")
    connection.execute("SET enable_server_cert_verification=true")
    connection.execute("SET enable_curl_server_cert_verification=true")
    cafile = get_default_verify_paths().cafile
    if cafile:
        connection.execute("SET ca_cert_file=?", [cafile])
    proxy = getproxies().get("https")
    if proxy:
        connection.execute("SET http_proxy=?", [proxy])
    connection.execute("SET http_timeout=8")
    connection.execute("SET http_retries=0")
    url = ASSETS["raw_parquet"][0]
    # SUM of string lengths forces a projected column read.
    result, timing = timed(lambda: connection.execute(PARQUET_QUERY, [url]).fetchone(), 7)
    local = connection.execute(PARQUET_QUERY, [str(expected)]).fetchone()
    if result != local:
        raise ValueError("remote projection disagrees with verified local asset")
    return {"rows": result[0], "query": timing, "matches_verified_local": True}


def zip_bytes(entries):
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED, compresslevel=9) as artifact:
        for name, content in entries:
            artifact.writestr(name, content)
    return len(data.getvalue())


def packaging(wheel, extension):
    wheel_data = wheel.read_bytes()
    digest = hashlib.sha256(wheel_data).hexdigest()
    if digest != WINDOWS_WHEEL_SHA:
        raise ValueError("expected fixed DuckDB 1.4.4 Windows x64 CPython 3.13 wheel")
    with ZipFile(io.BytesIO(wheel_data)) as archive:
        if not any("Tag: cp313-cp313-win_amd64" in archive.read(name).decode()
                   for name in archive.namelist() if name.endswith(".dist-info/WHEEL")):
            raise ValueError("expected Windows x64 CPython 3.13 wheel")
        entries = [("resources/runtime-python/" + item.filename, archive.read(item))
                   for item in archive.infolist() if not item.is_dir()]
        requires = [line for item in archive.infolist() if item.filename.endswith(".dist-info/METADATA")
                    for line in archive.read(item).decode().splitlines()
                    if line.startswith("Requires-Dist:") and "extra ==" not in line]
    if requires:
        raise ValueError(f"unexpected mandatory dependencies: {requires}")
    baseline = zip_bytes([])
    result = {
        "wheel_sha256": digest,
        "wheel_bytes": len(wheel_data),
        "unpacked_bytes": sum(len(content) for _, content in entries),
        "zip_added_bytes": zip_bytes(entries) - baseline,
        "mandatory_dependencies": requires,
        "windows_runtime_tested": False,
    }
    if extension is not None:
        compressed = extension.read_bytes()
        if hashlib.sha256(compressed).hexdigest() != WINDOWS_HTTPFS_SHA:
            raise ValueError("unexpected Windows httpfs extension")
        payload = gzip.decompress(compressed)
        entries.append(("resources/runtime-python/extensions/httpfs.duckdb_extension", payload))
        result["with_httpfs"] = {
            "extension_unpacked_bytes": len(payload), "extension_gzip_bytes": len(compressed),
            "zip_added_bytes": zip_bytes(entries) - baseline,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    remote = commands.add_parser("remote")
    remote.add_argument("--httpfs", type=Path)
    package = commands.add_parser("package")
    package.add_argument("wheel", type=Path)
    package.add_argument("--httpfs-gzip", type=Path)
    args = parser.parse_args()
    if args.command == "package":
        result = packaging(args.wheel, args.httpfs_gzip)
    else:
        with TemporaryDirectory(prefix="b030-github-") as folder:
            root = Path(folder)
            with connect(root / "spill") as connection:
                result = sample_transport(connection, root)
                if args.httpfs:
                    try:
                        result["direct"] = direct(connection, args.httpfs, root / "raw_parquet")
                    except duckdb.Error as error:
                        result["direct"] = {"blocked": str(error)}
                else:
                    result["direct"] = {"skipped": "no pinned httpfs extension supplied"}
                result["peak_rss_mib"] = rss_mib()
                result["local_temp_bytes"] = sum(p.stat().st_size for p in root.iterdir() if p.is_file())
        result["temporary_directory_removed"] = not root.exists()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
