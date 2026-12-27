"""Pinned KV2TM downloads and streaming source reader; no outcome-based selection."""
from __future__ import annotations

import csv
import gzip
import zlib
import hashlib
import io
import itertools
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import time
import urllib.error
import urllib.request

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "benchmarks/p12/exploratory_screen_v1/dataset_inventory.json"
PARTICIPANTS = ("S1", "S2", "S3")
ROI = ("Fz", "Cz", "F1", "F2", "C1", "C2", "FCz", "FC1", "FC2")


class SourceError(ValueError):
    pass


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def record(name):
    data = json.loads(INVENTORY.read_text())
    allowed = {f"{p}.tar" for p in PARTICIPANTS} | {"headerfile.csv", "d_EEGheader.m", "d_EEG2CSV.m", "Fig45analyseEEG.R"}
    if name not in allowed:
        raise SourceError("Only development people and source code/metadata may be fetched")
    return next(x for x in data["raw_file_inventory"] + data["analysis_file_inventory"] if x["name"] == name)


def verify_file(path, item):
    path = Path(path)
    if not path.is_file() or path.stat().st_size != item["bytes"] or sha256(path) != item["hashes"]["sha256"]:
        raise SourceError(f"Source size/SHA-256 mismatch: {item['name']}")
    return {"file": item["name"], "bytes": item["bytes"], "sha256": item["hashes"]["sha256"], "verified": True}


def download(item, directory, attempts=4, opener=urllib.request.urlopen, sleeper=time.sleep):
    """Resume exact byte ranges; never append a server's full-file response."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    name = item["name"]
    if PurePosixPath(name).name != name or name in ("", ".", ".."):
        raise SourceError("Unsafe download filename")
    target = directory / name
    if target.exists():
        return verify_file(target, item)
    partial = directory / (name + ".part")
    for attempt in range(attempts):
        offset = partial.stat().st_size if partial.exists() else 0
        if offset > item["bytes"]:
            raise SourceError("Partial source exceeds expected size")
        if offset == item["bytes"]:
            verify_file(partial, item)
            partial.replace(target)
            return verify_file(target, item)
        headers = {"Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-{item['bytes']-1}"
        try:
            request = urllib.request.Request(item["download"], headers=headers)
            with opener(request, timeout=45) as response:
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise SourceError("Unexpected HTTP encoding")
                expected = f"bytes {offset}-{item['bytes']-1}/{item['bytes']}"
                if offset and (response.status != 206 or response.headers.get("Content-Range") != expected):
                    raise SourceError("Server did not honor resume range; partial file preserved")
                if not offset and response.status != 200:
                    raise SourceError("Unexpected initial HTTP response")
                print(f"Downloading {name} from {offset}/{item['bytes']} bytes", flush=True)
                last = time.monotonic()
                with partial.open("ab" if offset else "wb") as stream:
                    while True:
                        chunk = response.read(min(4 * 2**20, item["bytes"] - offset + 1))
                        if not chunk:
                            break
                        if offset + len(chunk) > item["bytes"]:
                            raise SourceError("HTTP source exceeds pinned size")
                        stream.write(chunk)
                        offset += len(chunk)
                        if time.monotonic() - last > 20:
                            print(f"{name}: {offset/item['bytes']:.1%}", flush=True)
                            last = time.monotonic()
            if offset != item["bytes"]:
                raise OSError("Truncated HTTP body")
            verify_file(partial, item)
            partial.replace(target)
            print(f"Verified {name}", flush=True)
            return verify_file(target, item)
        except (OSError, urllib.error.URLError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504):
                raise SourceError(f"HTTP {exc.code}: {name}") from exc
            if attempt + 1 == attempts:
                raise SourceError(f"Source unavailable after {attempts} attempts: {name}: {exc}") from exc
            header = getattr(exc, "headers", {}) or {}
            retry = header.get("Retry-After", "")
            delay = min(300, max(15 * 2**attempt, int(retry) if retry.isdigit() else 0))
            print(f"Retry {name} after {delay}s: {exc}", flush=True)
            while delay:
                wait = min(30, delay)
                sleeper(wait)
                delay -= wait
    raise AssertionError("Unreachable")


def members(archive, participant):
    if participant not in PARTICIPANTS:
        raise SourceError("Participant outside frozen development set")
    result = {}
    for member in archive.getmembers():
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != participant:
            raise SourceError("Unsafe or unexpected TAR path")
        if member.name in result or not (member.isfile() or member.isdir()):
            raise SourceError("Duplicate, link or unsupported TAR member")
        if member.size < 0 or member.size > 2 * 2**30:
            raise SourceError("Unsupported TAR member size")
        result[member.name] = member
    return result


def metadata(path, participant):
    """Read only the trial table and archive directory, never EEG samples."""
    with tarfile.open(path, "r:") as archive:
        entries = members(archive, participant)
        blocks = sorted(name for name, item in entries.items() if item.isfile() and re.fullmatch(rf"{participant}/\d{{8}}_\d{{4}}\.csv\.gz", name))
        table = f"{participant}/{participant}triggertimes.csv"
        if len(blocks) != 5 or table not in entries or entries[table].size > 100000:
            raise SourceError("Expected five timestamped EEG blocks and one trial mapping table")
        payload = archive.extractfile(entries[table]).read()
    rows = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), skipinitialspace=True))
    if len(rows) != 315 or not {"Block", "Trigger", "Time", "Condition", "Level", "TargetSide"}.issubset(rows[0]):
        raise SourceError("Expected 300 trials plus 15 synchronization markers with complete mapping")
    converted = []
    for row in rows:
        values = [float(row[k]) for k in ("Block", "Condition", "Level", "Trigger", "TargetSide")]
        if not all(np.isfinite(v) and v == int(v) for v in values):
            raise SourceError("Noninteger trial mapping")
        b, c, level, trigger, side = map(int, values)
        t = float(row["Time"])
        if not (1 <= b <= 5 and 0 <= c <= 6 and 0 <= level <= 5 and side in (0, 1)) or (c == 0) != (level == 0):
            raise SourceError("Trial mapping outside published design")
        if not np.isfinite(t) or t < 0 or trigger != len(converted) + 1:
            raise SourceError("Invalid mapping timestamp or global trigger ordinal")
        converted.append({"block": b, "condition": c, "level": level, "trigger_ordinal": trigger,
                          "log_time_seconds": t, "target_side_code": side, "synchronization": c == 0})
    for block in range(1, 6):
        group = [r for r in converted if r["block"] == block]
        if len(group) != 63 or [r["synchronization"] for r in group] != [True] * 3 + [False] * 60 or np.any(np.diff([r["log_time_seconds"] for r in group]) <= 0):
            raise SourceError("Expected three leading sync markers then 60 ordered stimuli per block")
    if any(
        sum(r["condition"] == c and r["level"] == d for r in converted) != 10
        for c in range(1, 7) for d in range(1, 6)
    ):
        raise SourceError("Incomplete or duplicated condition counts")
    return {"participant": participant, "blocks": blocks, "trials": converted,
            "stimulus_trials": 300, "synchronization_markers": 15,
            "trial_table_sha256": hashlib.sha256(payload).hexdigest(),
            "trial_table_columns": list(rows[0]), "archive_members": [{"name": n, "bytes": m.size} for n, m in entries.items()],
            "block_order": "lexical_timestamp_order_as_R_dir", "source_reference": "published_whole_head_average_not_referenced_again",
            "amplitude_unit": "source_native_units_not_verified_microvolts",
            "ear_assignment": "source_0_1_codes_preserved_physical_side_unverified_symmetric_model_swap_invariant"}


def read_block(stream, destination, chunk_rows=10000):
    try:
        return _read_block(stream, destination, chunk_rows)
    except (gzip.BadGzipFile, EOFError, UnicodeDecodeError, zlib.error) as exc:
        raise SourceError(f"Corrupt EEG gzip/text source: {exc}") from exc


def _read_block(stream, destination, chunk_rows):
    """Parse all numeric columns, retaining only time, trigger and the fixed ROI."""
    destination = Path(destination)
    sample_count = 0
    with gzip.GzipFile(fileobj=stream, mode="rb") as zipped, io.TextIOWrapper(zipped, encoding="utf-8-sig") as text:
        header = [x.strip() for x in next(csv.reader([text.readline()]))]
        if len(header) not in (66, 68) or header[:2] != ["Time", "Trigger"] or len(set(header)) != len(header) or any(c not in header[:66] for c in ROI) or (len(header) == 68 and header[66:] != ["HEOG", "VEOG"]):
            raise SourceError("Expected Time, Trigger, 64 EEG channels and optional HEOG/VEOG")
        indices = [0, 1] + [header.index(c) for c in ROI]
        with destination.open("xb") as output:
            while True:
                lines = list(itertools.islice(text, chunk_rows))
                if not lines:
                    break
                if any(line.count(",") != len(header) - 1 for line in lines):
                    raise SourceError("Wrong CSV row width")
                values = np.fromstring(",".join(line.strip() for line in lines), sep=",")
                if values.size != len(lines) * len(header):
                    raise SourceError("Invalid numeric CSV cell")
                values = values.reshape(-1, len(header))[:, indices]
                if not np.isfinite(values[:, :2]).all() or (sample_count and values[0, 0] != previous_time + 1) or np.any(np.diff(values[:, 0]) != 1):
                    raise SourceError("Missing, repeated or non-1ms sample times")
                if np.any(values[:, 1] != np.floor(values[:, 1])):
                    raise SourceError("Noninteger trigger")
                if sample_count == 0:
                    first_time = float(values[0, 0])
                previous_time = float(values[-1, 0])
                values.astype("<f8").tofile(output)
                sample_count += len(values)
                if sample_count > 2_000_000:
                    raise SourceError("Block longer than supported bound")
    if not sample_count:
        raise SourceError("Empty EEG block")
    return {"samples": sample_count, "channels": list(ROI), "first_time_ms": first_time,
            "last_time_ms": previous_time, "sample_rate_hz": 1000, "sha256": sha256(destination),
            "source_auxiliary_channels_not_used_for_QC": header[66:]}


def trigger_samples(data, expected):
    values = np.asarray(data[:, 1])
    if not np.isin(values, [0, 1]).all():
        raise SourceError("Unexplained digital trigger code")
    found = np.flatnonzero(values == 1)
    if len(found) != expected or np.any(np.diff(found) <= 1):
        raise SourceError("Trigger count, width or spacing disagrees with trial table")
    return found


def align_triggers(data, mapping):
    found = trigger_samples(data, len(mapping))
    logged = np.asarray([r["log_time_seconds"] for r in mapping])
    observed = (found - found[0]) / 1000.
    stimulus = np.asarray([not r["synchronization"] for r in mapping])
    if len(mapping) != 63 or stimulus[:3].any() or not stimulus[3:].all():
        raise SourceError("Unexpected sync/stimulus ordering")
    # These are two clocks, and software trial timestamps have a fixed offset.
    # The event correspondence is fixed by all 63 ordered markers, never searched.
    slope, offset = np.polyfit(logged[stimulus], observed[stimulus], 1)
    residual_ms = 1000 * (observed[stimulus] - (slope * logged[stimulus] + offset))
    if abs(slope - 1) > .001 or abs(offset) > .250 or np.max(abs(residual_ms)) > 5 or np.max(abs(observed[:3] - logged[:3])) > .002:
        raise SourceError("EEG/log clock audit fails: 1000ppm,250ms offset,5ms residual or2ms sync bound")
    stimulus_samples = found[stimulus]
    if len(stimulus_samples) != 60 or np.any(np.diff(stimulus_samples) < 11000):
        raise SourceError("Overlapping or missing stimulus trials")
    return found, {"clock_scale": float(slope), "clock_drift_ppm": float((slope - 1) * 1e6),
                   "software_timestamp_offset_ms": float(offset * 1000),
                   "max_affine_clock_residual_ms": float(np.max(abs(residual_ms))),
                   "sample_boundaries": "stored_EEG_marker_plus_1000_to_plus_11000_zero_based",
                   "alignment_search_performed": False, "EEG_time_or_samples_modified": False}


def qc_intervals(eeg, window=1000, stride=500, multiplier=8.):
    """Label-blind per-block PTP thresholds in source-native units."""
    starts = np.arange(0, len(eeg) - window + 1, stride, dtype=int)
    if not len(starts):
        raise SourceError("EEG block too short for QC")
    ptp = np.asarray([np.ptp(eeg[s:s + window], axis=0) for s in starts])
    med = np.nanmedian(np.where(np.isfinite(ptp), ptp, np.nan), axis=0)
    mad = 1.4826 * np.nanmedian(np.abs(np.where(np.isfinite(ptp), ptp, np.nan) - med), axis=0)
    threshold = med + multiplier * mad
    technical = ~np.isfinite(ptp).all(axis=1) | np.any(ptp == 0, axis=1)
    high = np.any(ptp > threshold, axis=1)
    # A flat interval need not align with the half-second detector grid.
    flat_intervals = []
    for channel in np.asarray(eeg).T:
        boundaries = np.r_[0, np.flatnonzero(np.diff(channel) != 0) + 1, len(channel)]
        flat_intervals.extend((int(a), int(b)) for a, b in zip(boundaries[:-1], boundaries[1:]) if b - a >= window)
    extra_start = np.asarray([a for a, b in flat_intervals], dtype=int)
    extra_stop = np.asarray([b for a, b in flat_intervals], dtype=int)
    return {"starts": np.r_[starts, extra_start], "stops": np.r_[starts + window, extra_stop],
            "technical": np.r_[technical, np.ones(len(extra_start), dtype=bool)],
            "amplitude": np.r_[high, np.zeros(len(extra_start), dtype=bool)],
            "threshold": threshold, "median": med, "scaled_mad": mad}


def overlaps(start, stop, qc, key):
    return bool(np.any(qc[key] & (qc["starts"] < stop) & (qc["stops"] > start)))
