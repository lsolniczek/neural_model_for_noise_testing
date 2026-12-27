"""Download only frozen pilot members of ASSR2's nested ZIP, with CRC checks.

No EEG is interpreted here. HTTP ranges must be honored exactly; extracted
files get SHA256 provenance. The complete 3 GB outer archive is not hashed.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import urllib.request
import zipfile
import zlib


class RangeSource:
    def __init__(self, url, size):
        self.url, self.size, self.transferred = url, size, 0

    def read(self, offset, length):
        if offset < 0 or length <= 0 or offset + length > self.size:
            raise ValueError("Invalid source range")
        end = offset + length - 1
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={offset}-{end}"})
        with urllib.request.urlopen(request, timeout=45) as response:
            expected = f"bytes {offset}-{end}/{self.size}"
            if response.status != 206 or response.headers.get("Content-Range") != expected:
                raise ValueError("Server did not honor exact HTTP range")
            data = response.read(length + 1)
        if len(data) != length:
            raise ValueError("Truncated or oversized range")
        self.transferred += length
        return data


def directory(source, start, length):
    tail_length = min(length, 65557)
    tail_start = start + length - tail_length
    data = source.read(tail_start, tail_length)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
    if len({e.filename for e in entries}) != len(entries):
        raise ValueError("Duplicate archive names")
    for entry in entries:
        entry.header_offset += tail_start
        if entry.header_offset < start or entry.header_offset >= start + length:
            raise ValueError("ZIP directory exceeds its container")
    return {e.filename: e for e in entries}


def payload_offset(source, entry):
    head = struct.unpack("<4s5H3I2H", source.read(entry.header_offset, 30))
    if head[0] != b"PK\x03\x04" or head[2] & 1 or head[3] != entry.compress_type:
        raise ValueError("Invalid/encrypted ZIP member")
    name = source.read(entry.header_offset + 30, head[-2]).decode(
        "utf-8" if head[2] & 0x800 else "cp437")
    if name != entry.filename:
        raise ValueError("Local and central ZIP names disagree")
    return entry.header_offset + 30 + head[-2] + head[-1]


def verify_file(path, entry):
    crc, size, digest = 0, 0, hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(2**20), b""):
            crc = zlib.crc32(chunk, crc)
            size += len(chunk)
            digest.update(chunk)
    if size != entry.file_size or crc != entry.CRC:
        raise ValueError(f"ZIP member size/CRC mismatch: {entry.filename}")
    return {"member": entry.filename, "bytes": size, "crc32": f"{crc:08x}",
            "sha256": digest.hexdigest(), "compressed_bytes": entry.compress_size}


def extract_member(source, entry, destination):
    destination = Path(destination)
    if destination.exists():
        return verify_file(destination, entry)
    if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError("Unsupported ZIP compression")
    start = payload_offset(source, entry)
    decoder = zlib.decompressobj(-15) if entry.compress_type == zipfile.ZIP_DEFLATED else None
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_suffix(destination.suffix + ".part")
    written = 0
    try:
        with part.open("wb") as output:
            for offset in range(0, entry.compress_size, 4 * 2**20):
                chunk = source.read(start + offset, min(4 * 2**20, entry.compress_size - offset))
                decoded = decoder.decompress(chunk) if decoder else chunk
                written += len(decoded)
                if written > entry.file_size:
                    raise ValueError("Decompressed member exceeds declared size")
                output.write(decoded)
            if decoder:
                output.write(decoder.flush())
                if not decoder.eof or decoder.unused_data:
                    raise ValueError("Invalid deflate stream")
        result = verify_file(part, entry)
        part.replace(destination)
        return result
    finally:
        part.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protocol_bytes = args.protocol.read_bytes()
    p = json.loads(protocol_bytes)
    if p["participants"] != ["fp05", "fp06", "fp07"] or p["revision"] != "assr2_technical_pilot_v1":
        raise ValueError("Only the frozen three-person pilot is supported")
    args.output.mkdir(parents=True, exist_ok=True)
    url = f"https://api.figshare.com/v2/articles/{p['figshare_article_id']}/versions/1"
    with urllib.request.urlopen(url, timeout=30) as response:
        metadata = json.load(response)
    raw = next(f for f in metadata["files"] if f["id"] == p["raw_file_id"])
    if raw["size"] != p["raw_archive_size"]:
        raise ValueError("Source archive size changed")
    (args.output / "source_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    source = RangeSource(raw["download_url"], raw["size"])
    outer = directory(source, 0, source.size)
    eeg = outer["data_EEG.zip"]
    if eeg.compress_type != zipfile.ZIP_STORED:
        raise ValueError("Nested EEG ZIP must be stored for selective access")
    inner = directory(source, payload_offset(source, eeg), eeg.file_size)
    manifest = {"protocol_sha256": hashlib.sha256(protocol_bytes).hexdigest(),
                "source_doi": p["dataset_doi"], "source_file_id": raw["id"],
                "source_archive_bytes": source.size, "outer_archive_md5_verified": False,
                "integrity_scope": "selected_members_zip_crc32_and_local_sha256_not_full_archive_digest",
                "files": []}
    # The small log archive is downloaded as metadata; only pilot logs will be analyzed.
    logs = extract_member(source, outer["data_log.zip"], args.output / "data_log.zip")
    manifest["files"].append(logs)
    for participant in p["participants"]:
        name = f"assr2_{participant}.bdf"
        print(f"Downloading/verifying {name}", flush=True)
        result = extract_member(source, inner[name], args.output / name)
        manifest["files"].append(result)
        print(f"Verified {name}: {result['bytes']} bytes", flush=True)
    manifest["http_range_bytes_this_run"] = source.transferred
    (args.output / "download_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
