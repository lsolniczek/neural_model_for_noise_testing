"""Inspect a specific public source, then report explicit qualification gates."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.request

from tools.public_eeg_benchmarks import lenaig_source as source
from tools.public_eeg_benchmarks import run_rich_stimulus_screen as rich
from tools.public_eeg_benchmarks import run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity
from tools.public_eeg_benchmarks.kv2tm_source import ROOT, sha256

BASE = ROOT / "benchmarks/p12/rich_stimulus_screen_v1"
ATTEMPT = ROOT / "benchmarks/p12/lenaig_source_preparation_attempt_1"
CODE = ["tools/public_eeg_benchmarks/lenaig_source.py", "tools/public_eeg_benchmarks/run_lenaig_qualification.py",
        "tests/public_eeg_benchmarks/test_lenaig_source.py", "P12_LENAIG_SOURCE_QUALIFICATION_PLAN.md",
        "tools/public_eeg_benchmarks/requirements-source-inspection.txt"]
load, write = previous.load, previous.analysis.write_json


def snapshot(url, path, limit):
    request = urllib.request.Request(url, headers={"Accept-Encoding": "identity"})
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise source.SourceError("Unexpected metadata HTTP response")
        body = response.read(limit+1)
        if len(body) > limit:
            raise source.SourceError("Metadata byte budget exceeded")
        content_type = response.headers.get("Content-Type", "")
    with path.open("xb") as stream:
        stream.write(body)
    return {"url": url, "file": path.name, "bytes": len(body), "sha256": source.sha(body),
            "content_type": content_type}, body


def protected():
    for name in ("design_seal.json", "result_seal.json"):
        previous.check_seal(BASE, name)
    integrity.validate_hashes(BASE, load(BASE / "verification.json")["artifacts_sha256"])
    old = dict(load(BASE / "design_seal.json")["protected_sha256"])
    old.update({str(p.relative_to(ROOT)): sha256(p) for p in BASE.iterdir() if p.is_file()})
    if ATTEMPT.exists():
        failed = load(ATTEMPT / "preparation_seal.json")
        integrity.validate_hashes(ATTEMPT, failed["artifacts_sha256"])
        for path, expected in failed["code_sha256"].items():
            archived = ATTEMPT / "code_snapshot" / path
            if sha256(archived if archived.exists() else ROOT / path) != expected:
                raise source.SourceError("Failed preparation source snapshot changed")
        old.update({str(p.relative_to(ROOT)): sha256(p) for p in ATTEMPT.rglob("*") if p.is_file()})
    return old


def inspect(output, cache):
    output, cache = rich.fresh_paths(output, cache)
    if output == BASE or output.is_relative_to(BASE) or BASE.is_relative_to(output):
        raise source.SourceError("Cannot overlap the frozen rich-stimulus experiment")
    old = protected()
    output.mkdir(parents=True)
    cache.mkdir(parents=True)
    code = dict(load(BASE / "design_seal.json")["code_sha256"])
    code.update({p: sha256(ROOT / p) for p in CODE})
    protocol = {"revision": "p12_lenaig_source_qualification_v1", "record": source.RECORD_URL,
        "archive_bytes": source.ARCHIVE_BYTES, "published_md5": source.ARCHIVE_MD5,
        "max_range_bytes": 8*2**20, "max_range_requests": 512, "source_cache": str(cache),
        "EEG_samples_to_decode": 0, "new_neural_simulations_at_source_stage": 0,
        "holdout_release_allowed": False, "promotion_allowed": False}
    write(output / "protocol.json", protocol)
    previous.seal(output, "preparation_seal.json", ["protocol.json"], code_sha256=code, protected_sha256=old)
    record_receipt, body = snapshot(source.RECORD_URL, cache / "zenodo_before.json", 2**20)
    record = source.pinned_record(body)
    write(output / "source_record.json", record)
    print("Pinned record; inspecting archive headers without extracting EEG", flush=True)
    reader = source.RangeReader(source.ARCHIVE_URL, source.ARCHIVE_BYTES, cache / "ranges",
                                allow_missing_etag=True, request_interval=.55)
    try:
        inventory = source.inspect_rar(reader)
        write(output / "archive_inventory.json", inventory)
    finally:
        write(output / "range_receipt.json", reader.receipt())
        reader.close()
    after_receipt, after_body = snapshot(source.RECORD_URL, cache / "zenodo_after.json", 2**20)
    after = source.pinned_record(after_body)
    if record["files"] != after["files"]:
        raise source.SourceError("Published object changed during range inspection")
    write(output / "metadata_receipts.json", {"before": record_receipt, "after": after_receipt,
        "published_file_identity_unchanged": True})
    previous.check_seal(output, "preparation_seal.json")
    previous.seal(output, "inspection_seal.json", ["preparation_seal.json", "source_record.json",
        "archive_inventory.json", "range_receipt.json", "metadata_receipts.json"])
    print(json.dumps({"entries": inventory["entry_count"], "categories": inventory["category_counts"],
        "EEG_paths_complete": inventory["EEG_paths_complete"], "bytes_fetched": reader.fetched}, indent=2), flush=True)


def check_inspection(output, cache):
    previous.check_seal(output, "preparation_seal.json")
    previous.check_seal(output, "inspection_seal.json")
    receipt = load(output / "range_receipt.json")
    for item in receipt["range_sha256"]:
        path = cache / "ranges" / item["file"]
        if path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
            raise source.SourceError("Cached range changed")
    for item in load(output / "metadata_receipts.json").values():
        if isinstance(item, dict) and "file" in item:
            path = cache / item["file"]
            if path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
                raise source.SourceError("Metadata snapshot changed")
    # An offline second parse checks the entire saved header chain, not only its JSON summary.
    class Replay(source.RangeReader):
        def __init__(self):
            super().__init__(source.ARCHIVE_URL, source.ARCHIVE_BYTES, cache / "unused_replay_directory")
            self.cache.rmdir()
            self.cache = cache / "ranges"
            self.ranges = {r["start"]: r for r in receipt["range_sha256"]}
        def _page(self, start):
            if start not in self.ranges:
                raise source.SourceError("Offline replay needs an unrecorded range")
            return super()._page(start)
    with Replay() as replay:
        if source.inspect_rar(replay) != load(output / "archive_inventory.json"):
            raise source.SourceError("Archive directory replay changed")
    return receipt


def report(output, cache, evidence_path):
    receipt = check_inspection(output, cache)
    if (output / "report_seal.json").exists():
        raise source.SourceError("Report already frozen")
    evidence = load(evidence_path)
    inventory = load(output / "archive_inventory.json")
    if evidence["gates"]["EEG_paths_complete"] != inventory["EEG_paths_complete"]:
        raise source.SourceError("EEG inventory evidence contradicts source")
    result = source.qualify(evidence["gates"])
    write(output / "qualification_evidence.json", evidence)
    write(output / "qualification.json", result)
    rows = "\n".join(f"| {k} | {'TAK' if v else 'NIE'} | {evidence['reasons'][k]} |" for k, v in evidence["gates"].items())
    text = f"""# P-12 — kwalifikacja Lenaig2026

Status: **{result['status']}**. Katalog archiwum odczytano bez dekodowania EEG.

| Bramka | Spełniona | Dowód / brak |
| --- | --- | --- |
{rows}

{evidence['conclusion']}

Źródło: [Zenodo 21156618](https://zenodo.org/records/21156618).
Pełna lista plików: `archive_inventory.json`. Odczytano {receipt['downloaded_bytes']:,}
bajtów w {receipt['requests']} zakresach HTTP z archiwum {source.ARCHIVE_BYTES:,}
bajtów. Zakresy mają własne SHA-256, parser sprawdza CRC nagłówków;
rekord pliku przed i po odczycie zachował tę samą tożsamość.
Serwer nie zapewnił ETag; nie zweryfikowano MD5 całego archiwum. To jawnie
ograniczona kwalifikacja katalogu plików, nie kontrola jakości próbek EEG.
Zapisane zakresy pozwalają odtworzyć cały katalog offline.

Nie wykonano nowych symulacji NMM ani analizy kolejnych osób. Nie zmieniano
poprzedniego panelu, modeli, progów, parametrów lub holdoutów. Pozytywna
kwalifikacja źródła również wymagałaby osobnego zamrożenia dokładnego testu
modeli, a później protokołu QC przed odczytem nowych sygnałów EEG.

Plan: [P12_LENAIG_SOURCE_QUALIFICATION_PLAN](../../../P12_LENAIG_SOURCE_QUALIFICATION_PLAN.md).
"""
    (output / "README.md").write_text(text)
    artifacts = ["inspection_seal.json", "qualification_evidence.json", "qualification.json", "README.md"]
    previous.seal(output, "report_seal.json", artifacts)
    verification = verify(output, cache)
    verification["artifacts_sha256"] = {p.name: sha256(p) for p in output.iterdir() if p.is_file()}
    write(output / "verification.json", verification)
    print(json.dumps({k: v for k, v in verification.items() if k != "artifacts_sha256"}, indent=2))


def verify(output, cache):
    receipt = check_inspection(output, cache)
    previous.check_seal(output, "report_seal.json")
    result = source.qualify(load(output / "qualification_evidence.json")["gates"])
    if result != load(output / "qualification.json"):
        raise source.SourceError("Qualification replay changed")
    return {"verified_at_utc": integrity.now(), "archive_directory_replay_identical": True,
        "qualification_replay_identical": True, "protected_files_unchanged": len(protected()),
        "new_EEG_samples_decoded": 0, "new_NMM_simulations": 0,
        "source_bytes_fetched": receipt["downloaded_bytes"], "full_archive_checksum_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "report", "verify"])
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    output, cache = args.output.resolve(), args.cache.resolve()
    if args.command == "inspect":
        inspect(output, cache)
    elif args.command == "report":
        if args.evidence is None:
            parser.error("report requires --evidence")
        report(output, cache, args.evidence)
    else:
        integrity.validate_hashes(output, load(output / "verification.json")["artifacts_sha256"])
        print(verify(output, cache))


if __name__ == "__main__":
    main()
