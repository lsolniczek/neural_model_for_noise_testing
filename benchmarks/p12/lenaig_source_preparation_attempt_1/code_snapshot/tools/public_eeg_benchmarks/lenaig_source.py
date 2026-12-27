"""Bounded, auditable source inspection. Never decode individual EEG samples."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import time
import urllib.request

RECORD_URL = "https://zenodo.org/api/records/21156618"
ARCHIVE_URL = RECORD_URL + "/files/EEG_24Chan_AudioStim.rar/content"
ARCHIVE_BYTES = 2273362229
ARCHIVE_MD5 = "8c32112b3f22b5da10600d0461e6098a"


class SourceError(ValueError):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


class RangeReader(io.RawIOBase):
    """Seekable immutable HTTP object, cached in small hashed ranges, no bulk read."""
    def __init__(self, url, size, cache, *, page_size=4096, max_bytes=8*2**20,
                 max_requests=512, allow_missing_etag=False, request_interval=0., opener=urllib.request.urlopen):
        super().__init__()
        if size <= 0 or page_size <= 0 or max_bytes < page_size or max_requests <= 0:
            raise SourceError("Invalid source bounds")
        self.url, self.size, self.cache = url, size, Path(cache)
        self.page_size, self.max_bytes, self.max_requests = page_size, max_bytes, max_requests
        self.opener, self.position, self.fetched, self.etag = opener, 0, 0, None
        self.allow_missing_etag = allow_missing_etag
        self.request_interval, self.last_request = request_interval, -1e30
        self.ranges = {}
        self.cache.mkdir(parents=True, exist_ok=False)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        if whence not in (0, 1, 2):
            raise SourceError("Invalid seek mode")
        pos = (0 if whence == 0 else self.position if whence == 1 else self.size) + offset
        if not 0 <= pos <= self.size:
            raise SourceError("Seek outside pinned object")
        self.position = pos
        return pos

    def _page(self, start):
        if start in self.ranges:
            item = self.ranges[start]
            data = (self.cache / item["file"]).read_bytes()
            if len(data) != item["bytes"] or sha(data) != item["sha256"]:
                raise SourceError("Cached range changed")
            return data
        end = min(self.size, start + self.page_size) - 1
        expected_bytes = end-start+1
        if len(self.ranges) >= self.max_requests or self.fetched+expected_bytes > self.max_bytes:
            raise SourceError("Source inspection budget exhausted")
        headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
        if self.etag:
            headers["If-Match"] = self.etag
        request = urllib.request.Request(self.url, headers=headers)
        time.sleep(max(0., self.request_interval-(time.monotonic()-self.last_request)))
        self.last_request = time.monotonic()
        with self.opener(request, timeout=20) as response:
            if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{self.size}":
                raise SourceError("Server ignored or altered byte range")
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise SourceError("Encoded HTTP payload is not an archive byte range")
            tag = response.headers.get("ETag")
            if (not tag and not self.allow_missing_etag or tag and tag.startswith("W/")
                    or self.ranges and tag != self.etag):
                raise SourceError("Missing, weak or changed source ETag")
            if response.headers.get("Content-Length") not in (None, str(expected_bytes)):
                raise SourceError("Range Content-Length mismatch")
            data = response.read(expected_bytes+1)
            if len(data) != expected_bytes:
                raise SourceError("Truncated or oversized range body")
            self.etag = tag
        name = f"range_{start}_{end}.bin"
        with (self.cache / name).open("xb") as stream:
            stream.write(data)
        self.ranges[start] = {"file": name, "start": start, "end": end,
            "bytes": len(data), "sha256": sha(data)}
        self.fetched += len(data)
        return data

    def read(self, n=-1):
        if self.closed:
            raise ValueError("Reader is closed")
        n = self.size-self.position if n < 0 else min(n, self.size-self.position)
        if n > self.max_bytes:
            raise SourceError("Bulk read exceeds source inspection budget")
        output = bytearray()
        while n:
            start = self.position // self.page_size * self.page_size
            page = self._page(start)
            offset = self.position-start
            part = page[offset:offset+n]
            if not part:
                raise SourceError("Incomplete cached page")
            output.extend(part)
            self.position += len(part)
            n -= len(part)
        return bytes(output)

    def receipt(self):
        return {"url": self.url, "object_bytes": self.size, "etag": self.etag,
                "downloaded_bytes": self.fetched, "requests": len(self.ranges),
                "range_sha256": list(self.ranges.values()), "full_archive_checksum_verified": False,
                "object_ETag_verified": self.etag is not None,
                "integrity_scope": "range_snapshot_and_header_CRC_not_full_archive_integrity",
                "EEG_samples_decoded": False}


def inspect_rar(reader):
    import rarfile
    with rarfile.RarFile(reader, errors="strict", crc_check=True) as archive:
        if archive.needs_password() or len(archive.volumelist()) != 1:
            raise SourceError("Encrypted or multipart RAR is not qualified")
        entries = [{"path": item.filename, "size": item.file_size, "compressed_size": item.compress_size,
                    "directory": item.isdir(), "symlink": item.is_symlink(), "crc32": item.CRC,
                    "compression": item.compress_type} for item in archive.infolist()]
        inventory = classify_entries(entries)
        inventory["solid_archive"] = archive.is_solid()
        inventory["parser"] = f"rarfile {rarfile.__version__}, strict, header CRC checks"
        return inventory


def classify_entries(entries):
    paths, result = set(), []
    for item in entries:
        raw = item["path"]
        path = PurePosixPath(raw)
        if (path.is_absolute() or ".." in path.parts or "\\" in raw or ":" in raw
                or not path.parts or item.get("symlink") or item["size"] < 0):
            raise SourceError("Unsafe archive entry")
        if str(path) in paths:
            raise SourceError("Duplicate archive entry")
        paths.add(str(path))
        suffix = path.suffix.lower()
        category = ("directory" if item["directory"] else
                    "audio" if suffix in (".wav", ".flac", ".aiff", ".aif", ".mp3", ".ogg") else
                    "EEG" if suffix in (".gdf", ".edf", ".bdf", ".eeg", ".fdt", ".xdf") else
                    "code" if suffix in (".py", ".m", ".r", ".sce", ".sci", ".xml") else
                    "documentation" if suffix in (".md", ".txt", ".pdf", ".json", ".tsv", ".csv") or path.name.lower().startswith("readme") else
                    "unknown_requires_inspection")
        result.append({**item, "path": str(path), "category": category})
    expected = {f"EEG_24Chan_AudioStim/EXP{1 if p <= 24 else 2}/S1/R{r}/{p:02}_R{r}.gdf"
                for p in range(1, 49) for r in (1, 2)}
    actual = {r["path"] for r in result if r["category"] == "EEG"}
    return {"entries": result, "entry_count": len(result),
            "category_counts": {c: sum(x["category"] == c for x in result) for c in sorted({x["category"] for x in result})},
            "expected_EEG_files": 96, "EEG_paths_complete": actual == expected,
            "missing_EEG_paths": sorted(expected-actual), "unexpected_EEG_paths": sorted(actual-expected),
            "archive_name_is_not_evidence_of_audio": True}


def qualify(evidence):
    """Fail closed. Access, reconstruction, model screen and human QC are separate."""
    required = ("EEG_paths_complete", "exact_audio_available", "stimulus_condition_mapping_verified",
                "presentation_levels_reconstructable", "measurement_protocol_defined")
    if any(k not in evidence or not isinstance(evidence[k], bool) for k in required):
        raise SourceError("Explicit boolean evidence required for every qualification gate")
    missing = [k for k in required if not evidence[k]]
    return {"status": "qualified_for_exact_stimulus_screen" if not missing else "not_qualified",
            "failed_gates": missing, "exact_stimulus_simulation_allowed": not missing,
            "new_human_EEG_analysis_allowed": False, "promotion_allowed": False,
            "reason": "A passing source gate still requires frozen model recovery and a separate human QC protocol"}


def pinned_record(body):
    record = json.loads(body)
    files = record.get("files", [])
    if record.get("id") != 21156618 or len(files) != 1:
        raise SourceError("Unexpected source record or file inventory")
    file = files[0]
    if (file["key"] != "EEG_24Chan_AudioStim.rar" or file["size"] != ARCHIVE_BYTES
            or file["checksum"] != "md5:"+ARCHIVE_MD5 or file["links"]["self"] != ARCHIVE_URL):
        raise SourceError("Published source identity changed")
    return {"id": record["id"], "doi": record["doi"], "license": record["metadata"].get("license"),
            "description": record["metadata"]["description"], "files": files,
            "related_identifiers": record["metadata"].get("related_identifiers", [])}
