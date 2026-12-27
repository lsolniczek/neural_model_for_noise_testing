"""Qualify pinned author WAVs and distinguish source layout from missing EEG."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import urllib.request

import numpy as np
from scipy import signal
from scipy.io import wavfile

from tools.public_eeg_benchmarks import lenaig_source as source
from tools.public_eeg_benchmarks import run_lenaig_qualification as qualification
from tools.public_eeg_benchmarks import run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity
from tools.public_eeg_benchmarks.kv2tm_source import ROOT, sha256

REPOSITORY = "lenaiggueho/Supplementary-material-BIOSIGNALS"
COMMIT = "017d44e63bab649d66768fdd145123328cb8b940"
TREE_SHA = "f1a7dc5de70b5fe975b403225cbd03691c420410"
WAVS = ("stimulus_brownnoise.wav", "stimulus_catspurring.wav", "stimulus_cicadas.wav", "stimulus_sinusoid.wav")
BASE = ROOT / "benchmarks/p12/lenaig_source_qualification_v1"
ATTEMPT = ROOT / "benchmarks/p12/lenaig_audio_preparation_attempt_1"
CODE = ["tools/public_eeg_benchmarks/lenaig_stimuli.py", "tests/public_eeg_benchmarks/test_lenaig_stimuli.py",
        "P12_LENAIG_AUDIO_QUALIFICATION_ADDENDUM.md"]
write, load = previous.analysis.write_json, previous.load


def source_inventory(inventory):
    """Recognize only two explicit layouts; retain physical paths for future extraction."""
    observed, paths = {}, []
    for item in inventory["entries"]:
        if item["category"] != "EEG":
            continue
        path = item["path"]
        match = re.fullmatch(r"(?:EEG_24Chan_AudioStim/)?EXP([12])/S1/R([12])/(\d{2})_R([12])\.gdf", path)
        if not match or match[2] != match[4]:
            raise source.SourceError("Unexpected experiment/run source mapping")
        exp, run, participant = map(int, (match[1], match[2], match[3]))
        key = (exp, run, participant)
        if key in observed or exp != (1 if participant <= 24 else 2) or not 1 <= participant <= 48:
            raise source.SourceError("Duplicate or contradictory participant mapping")
        observed[key] = path
        paths.append({"experiment": exp, "run": run, "source_participant_id": participant, "path": path})
    expected = {(1 if p <= 24 else 2, r, p) for p in range(1, 49) for r in (1, 2)}
    return {"complete_48_ids_two_runs": set(observed) == expected, "files": paths,
            "adapter_expected_root_present": all(p["path"].startswith("EEG_24Chan_AudioStim/") for p in paths),
            "unique_human_count_verified": False,
            "note": "Logical coverage is separate from MOABB's extra extraction-root convention; 48 IDs do not prove 48 unique people"}


def file_list(tree):
    if tree.get("sha") != TREE_SHA or tree.get("truncated") is not False:
        raise source.SourceError("Need complete pinned Git tree")
    files = {}
    for row in tree["tree"]:
        path = row["path"]
        if PurePosixPath(path).name != path or path in ("", ".", "..") or "\\" in path:
            raise source.SourceError("Unexpected supplementary path")
        if path in files:
            raise source.SourceError("Duplicate supplementary filename")
        files[path] = row
    required = ["README.md", *WAVS]
    if any(p not in files for p in required):
        raise source.SourceError("Missing author WAV or documentation")
    chosen = [files[p] for p in required]
    if any(x["type"] != "blob" or x.get("mode") != "100644" or not 0 < x["size"] <= 2**21 for x in chosen):
        raise source.SourceError("Unsupported supplementary member")
    if sum(x["size"] for x in chosen) >= 8*2**20:
        raise source.SourceError("Audio download budget exceeded")
    return chosen


def check_blob(body, item):
    if len(body) != item["size"]:
        raise source.SourceError("Supplementary file size mismatch")
    actual = hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()
    if actual != item["sha"]:
        raise source.SourceError("Git blob hash mismatch")
    return source.sha(body)


def audit_wav(body):
    fs, raw = wavfile.read(io.BytesIO(body))
    if raw.ndim not in (1, 2) or raw.size == 0 or fs < 20000 or not np.isfinite(raw).all():
        raise source.SourceError("Unsupported WAV geometry or values")
    if raw.dtype.kind == 'i':
        x = raw.astype(float) / (2. ** (8*raw.dtype.itemsize-1))
    elif raw.dtype == np.uint8:
        x = (raw.astype(float)-128)/128
    elif raw.dtype.kind == 'f':
        x = raw.astype(float)
    else:
        raise source.SourceError("Unsupported WAV encoding")
    x = x[:, None] if x.ndim == 1 else x
    if len(x) != 10*fs or x.shape[1] not in (1, 2):
        raise source.SourceError("Expected exactly ten seconds, mono or stereo")
    rows = []
    for channel in x.T:
        rms = float(np.sqrt(np.mean(channel*channel)))
        part = channel[fs:9*fs]
        spectrum = abs(np.fft.rfft(part))**2
        spectrum[1:-1] *= 2
        f = np.fft.rfftfreq(len(part), 1/fs)
        total = spectrum.sum()
        envelope = abs(signal.hilbert(channel))[fs:9*fs]
        dc = float(envelope.mean())
        coefficient = 2*np.fft.rfft(envelope-dc)[320]/len(envelope)
        rows.append({"rms_dbfs": float(20*np.log10(rms)) if rms else None,
            "peak": float(np.max(abs(channel))), "samples_at_or_above_full_scale": int(np.sum(abs(channel) >= 1)),
            "energy_fraction_50_8000_hz": float(spectrum[(f >= 50)&(f <= 8000)].sum()/total) if total else None,
            "energy_fraction_above_8000_hz": float(spectrum[f > 8000].sum()/total) if total else None,
            "hilbert_envelope_40hz_amplitude_over_dc": float(abs(coefficient)/dc) if dc else None})
    return {"sample_rate_hz": int(fs), "samples_per_channel": len(x), "channels": x.shape[1],
            "duration_seconds": len(x)/fs, "source_dtype": str(raw.dtype),
            "stereo_channels_identical": bool(np.array_equal(x[:, 0], x[:, 1])) if x.shape[1] == 2 else None,
            "channel_diagnostics": rows, "waveform_modified": False,
            "physical_SPL_inferred": False, "EEG_or_NMM_result": False}


def fetch(url, limit):
    with urllib.request.urlopen(url, timeout=30) as response:
        if response.status != 200:
            raise source.SourceError("Unexpected supplementary HTTP status")
        data = response.read(limit+1)
    if len(data) > limit:
        raise source.SourceError("Supplementary download exceeds pinned size")
    return data


def run(output, cache, source_cache):
    output, cache = qualification.rich.fresh_paths(output, cache)
    qualification.check_inspection(BASE, source_cache)
    old = qualification.protected()
    old.update({str(p.relative_to(ROOT)): sha256(p) for p in BASE.iterdir() if p.is_file()})
    if ATTEMPT.exists():
        failed = load(ATTEMPT / "preparation_seal.json")
        integrity.validate_hashes(ATTEMPT, failed["artifacts_sha256"])
        for name, expected in failed["code_sha256"].items():
            archived = ATTEMPT / "code_snapshot" / name
            if sha256(archived if archived.exists() else ROOT / name) != expected:
                raise source.SourceError("Failed audio preparation source changed")
        old.update({str(p.relative_to(ROOT)): sha256(p) for p in ATTEMPT.rglob("*") if p.is_file()})
    code = dict(load(BASE / "preparation_seal.json")["code_sha256"])
    code.update({p: sha256(ROOT/p) for p in CODE})
    output.mkdir(parents=True)
    cache.mkdir(parents=True)
    write(output / "protocol.json", {"repository": REPOSITORY, "commit": COMMIT, "files": list(WAVS),
        "maximum_audio_bytes": 8*2**20, "NMM_simulations": 0, "new_EEG_samples": 0})
    previous.seal(output, "preparation_seal.json", ["protocol.json"], code_sha256=code, protected_sha256=old)
    commit = json.loads(fetch(f"https://api.github.com/repos/{REPOSITORY}/git/commits/{COMMIT}", 2**20))
    if commit["sha"] != COMMIT or commit["tree"]["sha"] != TREE_SHA:
        raise source.SourceError("Commit no longer resolves to the pinned tree")
    write(output / "git_commit.json", commit)
    tree = json.loads(fetch(f"https://api.github.com/repos/{REPOSITORY}/git/trees/{TREE_SHA}?recursive=1", 2**20))
    write(output / "git_tree.json", tree)
    receipts, audits = [], {}
    for item in file_list(tree):
        url = f"https://raw.githubusercontent.com/{REPOSITORY}/{COMMIT}/{item['path']}"
        body = fetch(url, item["size"])
        digest = check_blob(body, item)
        (cache/item["path"]).write_bytes(body)
        receipts.append({"file": item["path"], "url": url, "bytes": len(body), "git_blob": item["sha"], "sha256": digest})
        if item["path"] in WAVS:
            audits[item["path"]] = audit_wav(body)
    inventory = source_inventory(load(BASE / "archive_inventory.json"))
    write(output / "logical_EEG_inventory.json", inventory)
    write(output / "source_receipts.json", receipts)
    write(output / "audio_audit.json", audits)
    previous.check_seal(output, "preparation_seal.json")
    previous.seal(output, "audio_seal.json", ["preparation_seal.json", "git_commit.json", "git_tree.json", "logical_EEG_inventory.json",
        "source_receipts.json", "audio_audit.json"])
    print(json.dumps({"files_verified": len(receipts), "audio_files": len(audits),
        "complete_48_ids_two_runs": inventory["complete_48_ids_two_runs"], "audits": audits}, indent=2))


def verify(output, cache, source_cache):
    qualification.check_inspection(BASE, source_cache)
    previous.check_seal(output, "preparation_seal.json")
    previous.check_seal(output, "audio_seal.json")
    tree = load(output / "git_tree.json")
    commit = load(output / "git_commit.json")
    if commit["sha"] != COMMIT or commit["tree"]["sha"] != TREE_SHA:
        raise source.SourceError("Commit/tree linkage changed")
    receipts = {r["file"]: r for r in load(output / "source_receipts.json")}
    audits = {}
    for item in file_list(tree):
        body = (cache/item["path"]).read_bytes()
        digest = check_blob(body, item)
        if digest != receipts[item["path"]]["sha256"]:
            raise source.SourceError("Audio snapshot SHA-256 changed")
        if item["path"] in WAVS:
            audits[item["path"]] = audit_wav(body)
    if audits != load(output / "audio_audit.json") or source_inventory(load(BASE / "archive_inventory.json")) != load(output / "logical_EEG_inventory.json"):
        raise source.SourceError("Source qualification replay changed")
    result = {"audio_audit_replay_identical": True, "logical_inventory_replay_identical": True,
            "WAVs_verified": len(audits), "archive_headers_replayed": True, "new_EEG_samples": 0,
            "NMM_simulations": 0, "protected_files_unchanged": len(load(output / "preparation_seal.json")["protected_sha256"])}
    if (output / "report_seal.json").exists():
        previous.check_seal(output, "report_seal.json")
        evidence = load(output / "qualification_evidence.json")
        check_references(evidence)
        replay = evaluate_evidence(evidence, load(output / "logical_EEG_inventory.json"), audits)
        if replay != load(output / "qualification.json"):
            raise source.SourceError("Qualification replay changed")
        result["qualification_replay_identical"] = True
        result["status"] = replay["status"]
    if (output / "verification.json").exists():
        integrity.validate_hashes(output, load(output / "verification.json")["artifacts_sha256"])
    return result


def evaluate_evidence(evidence, inventory, audits):
    gates = evidence["gates"]
    result = source.qualify(gates)
    available = set(audits) == set(WAVS)
    if (gates["EEG_paths_complete"] != inventory["complete_48_ids_two_runs"] or
            gates["exact_audio_available"] != available):
        raise source.SourceError("Qualification contradicts inspected files")
    if any(not isinstance(evidence["reasons"].get(k), str) or not evidence["reasons"][k].strip() for k in gates):
        raise source.SourceError("Every gate requires a documented reason")
    return {**result, "source_inventory_stage_complete": True,
            "unique_human_count_verified": inventory["unique_human_count_verified"],
            "full_EEG_archive_checksum_verified": False}


def check_references(evidence):
    for receipt in evidence["reference_receipts"]:
        path = Path(receipt["cache_file"])
        if path.stat().st_size != receipt["bytes"] or sha256(path) != receipt["sha256"]:
            raise source.SourceError("Research reference snapshot changed")


def report(output, cache, source_cache, evidence_path):
    verify(output, cache, source_cache)
    if (output / "report_seal.json").exists():
        raise source.SourceError("Report already frozen")
    evidence = load(evidence_path)
    check_references(evidence)
    audits = load(output / "audio_audit.json")
    inventory = load(output / "logical_EEG_inventory.json")
    result = evaluate_evidence(evidence, inventory, audits)
    write(output / "qualification_evidence.json", evidence)
    write(output / "qualification.json", result)
    gates = "\n".join(f"| {k} | {'TAK' if v else 'NIE'} | {evidence['reasons'][k]} |"
                      for k, v in evidence["gates"].items())
    audio_rows = []
    for name, audit in audits.items():
        row = audit["channel_diagnostics"][0]
        audio_rows.append(f"| {name} | {audit['sample_rate_hz']} | {audit['channels']} | "
            f"{row['rms_dbfs']:.3f} | {100*row['energy_fraction_above_8000_hz']:.4f}% | "
            f"{row['hilbert_envelope_40hz_amplitude_over_dc']:.4f} |")
    range_receipt = load(BASE / "range_receipt.json")
    audio_bytes = sum(r["bytes"] for r in load(output / "source_receipts.json"))
    readme = f"""# Lenaig2026 — kwalifikacja źródła i oryginalnego audio

Status: **{result['status']}** dla wiernego testu modeli. Kwalifikacja dostępności
plików i audyt audio zakończone; nie jest to walidacja NMM na EEG.

## Bramki

| Warunek | Spełniony | Dowód / brak |
| --- | --- | --- |
{gates}

## Diagnostyka oryginalnych WAV

Wszystkie mają 10 s. Wartości poniżej dotyczą pierwszego kanału; pełne dane
są w `audio_audit.json`. dBFS opisuje plik cyfrowy, nie fizyczne dB SPL.
Udział energii i obwiednia dotyczą okna [1,9) s. Iloraz Hilberta jest
diagnostyką gotowego dźwięku, nie estymatorem indeksu AM dla dowolnej nośnej.

| Plik | Hz próbkowania | Kanały | RMS dBFS | Energia >8 kHz | Obwiednia 40 Hz / DC |
| --- | --- | --- | --- | --- | --- |
{chr(10).join(audio_rows)}

## Wynik i dalsze kroki

{evidence['interpretation_markdown']}

## Pochodzenie i granice kontroli

Z archiwum {source.ARCHIVE_BYTES:,} B pobrano {range_receipt['downloaded_bytes']:,} B
w {range_receipt['requests']} zakresach HTTP. Sprawdzono CRC nagłówków,
SHA-256 zakresów i niezmienność opublikowanego rekordu przed/po odczycie.
Serwer nie podaje ETag. **Nie sprawdzono MD5 całego archiwum ani jakości EEG.**
WAV i README: {audio_bytes:,} B, przypięty commit `{COMMIT}`, Git blob SHA-1
i SHA-256 każdego pliku. Drzewo zawiera cztery WAV, README i dwa dokumenty
kwestionariuszy; brak w nim tabeli kalibracji lub kodu odtwarzania.

Początkowy katalog `lenaig_source_qualification_v1/archive_inventory.json`
ma `EEG_paths_complete=false`, ponieważ porównywał ścieżki z dodatkowym
korzeniem `EEG_24Chan_AudioStim/` oczekiwanym przez adapter. W rzeczywistym
archiwum ścieżki zaczynają się od `EXP1/` lub `EXP2/`. To różnica układu
katalogów, nie brak zapisów. Nowa ścisła normalizacja potwierdza komplet
96 GDF (48 identyfikatorów × 2 runy); oryginalny wynik pozostaje zachowany.

Ponowne odczytanie lokalnych nagłówków i WAV odtwarza katalog, diagnostykę
i decyzję. `verification.json` zapisuje wynik oraz hashe artefaktów.
Nie dekodowano EEG, nie wykonano symulacji NMM ani strojenia. Wcześniejsze
wyniki, modele i holdouty pozostają zachowane. Ocena nie jest w pełni ślepa:
przeczytano opublikowane wyniki zbiorcze autorów.

Plan: [kwalifikacja](../../../P12_LENAIG_SOURCE_QUALIFICATION_PLAN.md),
[uzupełnienie](../../../P12_LENAIG_AUDIO_QUALIFICATION_ADDENDUM.md).
Źródła i ich lokalne hashe: `qualification_evidence.json` oraz
`source_receipts.json`. Przygotowano [projekt pytań do autorów](AUTHOR_REQUEST_DRAFT.md);
wiadomość nie została wysłana.
"""
    (output / "README.md").write_text(readme)
    (output / "AUTHOR_REQUEST_DRAFT.md").write_text(evidence["author_request_markdown"])
    previous.seal(output, "report_seal.json", ["audio_seal.json", "qualification_evidence.json",
        "qualification.json", "README.md", "AUTHOR_REQUEST_DRAFT.md"])
    validation = verify(output, cache, source_cache)
    validation["verified_at_utc"] = integrity.now()
    validation["artifacts_sha256"] = {p.name: sha256(p) for p in output.iterdir() if p.is_file()}
    write(output / "verification.json", validation)
    print(json.dumps({k: v for k, v in validation.items() if k != "artifacts_sha256"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "report", "verify"])
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--source-cache", required=True, type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    output, cache, source_cache = args.output.resolve(), args.cache.resolve(), args.source_cache.resolve()
    if args.command == "run":
        run(output, cache, source_cache)
    elif args.command == "report":
        if args.evidence is None:
            parser.error("report requires --evidence")
        report(output, cache, source_cache, args.evidence)
    else:
        print(verify(output, cache, source_cache))


if __name__ == "__main__":
    main()
