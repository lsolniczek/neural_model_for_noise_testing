"""Run and replay one sealed, bounded screen; never download or open human EEG."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import time

from tools.public_eeg_benchmarks import rich_stimulus_screen as screen
from tools.public_eeg_benchmarks import run_kv2tm_marker_repair as repair
from tools.public_eeg_benchmarks import run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity
from tools.public_eeg_benchmarks.kv2tm_source import sha256, ROOT

load, write = previous.load, screen.write_json
OLD = ROOT / "benchmarks/p12/kv2tm_marker_repair_v1"
CODE = ["src/bin/p12_rich_stimulus_bridge.rs", "tools/public_eeg_benchmarks/rich_stimulus_screen.py",
        "tools/public_eeg_benchmarks/run_rich_stimulus_screen.py", "tests/public_eeg_benchmarks/test_rich_stimulus_screen.py",
        "P12_RICH_STIMULUS_SCREEN_PLAN.md", "benchmarks/p12/RICH_STIMULUS_DATASET_REVIEW_2026-09-22.md", "Cargo.toml"]
SOURCE_MAP = {"bridge": CODE[0], "candidate": "src/neural/candidate_dynamics.rs",
    "auditory": "src/auditory/mod.rs", "gammatone": "src/auditory/gammatone.rs",
    "decimation": "src/auditory/decimation.rs", "calibration": "src/level_calibration.rs",
    "reproducibility": "src/reproducibility.rs", "brain_type": "src/brain_type.rs", "cargo_lock": "Cargo.lock"}


def fresh_paths(output, cache):
    output, cache = previous.paths(output, cache)
    for p in (output, cache):
        for old in (OLD, repair.BASE, repair.ATTEMPT):
            if p == old or p.is_relative_to(old) or old.is_relative_to(p):
                raise ValueError("Cannot overlap a frozen experiment")
        if p.exists():
            raise ValueError("New nonexistent paths required; no overwrite or silent resume")
    return output, cache


def protected():
    repair.check_previous()
    for seal in ("qualification_seal.json", "pilot_seal.json", "report_seal.json"):
        previous.check_seal(OLD, seal)
    integrity.validate_hashes(OLD, load(OLD / "verification.json")["artifacts_sha256"])
    frozen = dict(load(OLD / "qualification_seal.json")["protected_sha256"])
    frozen.update({str(p.relative_to(ROOT)): sha256(p) for p in OLD.rglob("*") if p.is_file()})
    return frozen


def check_binary_manifest(manifest, protocol_hash):
    if manifest["source_sha256"] != {k: sha256(ROOT / p) for k, p in SOURCE_MAP.items()}:
        raise ValueError("Stale bridge executable")
    if manifest["protocol_sha256"] != protocol_hash or manifest["simulation"] != screen.protocol()["simulation"]:
        raise ValueError("Bridge protocol mismatch")
    if manifest["ear_simulations"] != 650:
        raise ValueError("Unexpected computation count")


def bridge_run(bridge, output, cache, directory):
    with (output / (directory + ".log")).open("x") as log:
        subprocess.run([str(bridge), "--protocol", str(output / "protocol.json"),
            "--audio", str(cache / "audio"), "--output-dir", str(cache / directory)],
            stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
    manifest = load(cache / directory / "manifest.json")
    check_binary_manifest(manifest, sha256(output / "protocol.json"))
    shutil.copyfile(cache / directory / "manifest.json", output / (directory + "_manifest.json"))
    return manifest


def descriptors(manifest):
    for row in manifest["conditions"]:
        yield row["input"]
        yield row["candidate_zero_noise"]
        yield from (r["trace"] for r in row["candidate_noisy"])


def check_replay(original, replay, cache):
    a, b = dict(original), dict(replay)
    a.pop("execution_seconds")
    b.pop("execution_seconds")
    if a != b:
        raise ValueError("Replay metadata or traces changed")
    count = 0
    for descriptor in descriptors(original):
        screen.load_trace(cache / "model", descriptor)
        screen.load_trace(cache / "replay", descriptor)
        count += 1
    return count


def summary_rows(result):
    rows = []
    for name, body in result["panels"].items():
        for phase in screen.PHASES:
            target = [r for r in body["rows"] if r["noise_sd"] == .3 and r["phase"] == phase]
            nmm = next(r for r in target if r["source"] == "candidate")
            worst = max((r for r in target if r["source"] != "candidate"), key=lambda r: r["NMM_fraction"])
            rows.append({"panel": name, "phase": phase, "NMM_correct": nmm["selection_counts"]["candidate"],
                "worst_false_NMM": worst["selection_counts"]["candidate"], "worst_source": worst["source"],
                "passed": body["engineering_discrimination_passed"]})
    return rows


def report(output, result):
    rows = summary_rows(result)
    write(output / "summary.json", {"rows": rows, "selected_engineering_panel": result["selected_engineering_panel"],
        "next_step": result["next_step"], "EEG_dataset_qualified": False})
    table = "\n".join(f"| {r['panel']} | {r['phase']} | {r['NMM_correct']}/100 | {r['worst_false_NMM']}/100 ({r['worst_source']}) | {'TAK' if r['passed'] else 'NIE'} |" for r in rows)
    selected = result["selected_engineering_panel"]
    decision = (f"Panel `{selected}` spełnił robocze kryteria komputerowe. Następny krok to kwalifikacja dokładnego źródła EEG."
                if selected else "Żaden panel nie spełnił obu kryteriów. Ten ograniczony test zamykamy; przed dalszym szukaniem bodźców potrzebny jest audyt dynamiki i sposobu pomiaru.")
    text = f"""# P-12 — wynik testu tonów i szumów v1

{decision}

| Panel | Losowania | Poprawne NMM (wymagane ≥80) | Najwięcej fałszywych NMM (wymagane ≤20) | Oba zbiory przeszły |
| --- | --- | --- | --- | --- |
{table}

W tabeli szum pomiaru SD 0,3 względem SD krzywej. Każda komórka to 100
sztucznych eksperymentów po 3 wirtualne osoby. Pełne macierze, remisy,
pozostałe poziomy szumu i 95% przedziały Wilsona: `model_design.json`.
80/100 to częstość rozpoznania sztucznego źródła, nie 80% pewności biologicznej.

Trzy nośne, sześć temp, dwie głębokości; osobne szumy nośne i neuronalne
confirmation. Filtry: 10 dolnoprzepustowych i 12 rezonansowych, wybór i
kalibracja tylko na treningu. Przewidywania zamrożone na development.
Kontrole niemodulowane zapisano w `model_features.json`, poza rankingiem.
Wynik zależy od ustalonego pojedynczego poziomu wirtualnego i miary mocy
zsynchronizowanej z bodźcem; nie rozstrzyga wszystkich możliwych pomiarów NMM.

650 symulacji + 650 pełnego replay = 1300 (limit 1500). Bez strojenia NMM,
poszukiwania presetów, otwierania nowych EEG lub holdoutów. Żaden zbiór EEG
nie jest jeszcze zakwalifikowany dla całej siatki; nawet pozytywny wynik
nie upoważnia do wskazania zwycięzcy na danych ludzi ani promocji modelu.

Protokół i hashe źródeł zapisano przed symulacjami w `design_seal.json`.
Źródła naukowe i dostępność danych: [przegląd](../RICH_STIMULUS_DATASET_REVIEW_2026-09-22.md).
Plan: [P12_RICH_STIMULUS_SCREEN_PLAN](../../../P12_RICH_STIMULUS_SCREEN_PLAN.md).
"""
    (output / "README.md").write_text(text)


def verify(output, cache):
    design = previous.check_seal(output, "design_seal.json")
    previous.check_seal(output, "result_seal.json")
    audio = load(output / "audio_manifest.json")
    for row in audio["conditions"]:
        path = cache / "audio" / row["file"]
        if sha256(path) != row["sha256"] or path.stat().st_size != 720000*4:
            raise ValueError("Audio cache changed")
    if load(cache / "audio/manifest.json") != audio:
        raise ValueError("Audio manifest changed")
    model, replay = load(output / "model_manifest.json"), load(output / "replay_manifest.json")
    for name, manifest in (("model", model), ("replay", replay)):
        check_binary_manifest(manifest, sha256(output / "protocol.json"))
        if load(cache / name / "manifest.json") != manifest:
            raise ValueError("Model cache manifest changed")
    count = check_replay(model, replay, cache)
    return {"checked_at_utc": integrity.now(), "protected_files_unchanged": len(design["protected_sha256"]),
            "audio_files_verified": len(audio["conditions"]), "identical_replayed_traces": count,
            "total_NMM_simulations_including_replay": 1300, "new_human_EEG_opened": False,
            "promotion_allowed": False}


def run(bridge, output, cache):
    output, cache = fresh_paths(output, cache)
    bridge = Path(bridge).resolve()
    if not bridge.is_file():
        raise ValueError("Build p12_rich_stimulus_bridge first")
    old = protected()
    code = dict(load(OLD / "qualification_seal.json")["code_sha256"])
    code.update({p: sha256(ROOT / p) for p in [*CODE, *SOURCE_MAP.values()]})
    output.mkdir(parents=True)
    cache.mkdir(parents=True)
    write(output / "protocol.json", screen.protocol())
    previous.seal(output, "design_seal.json", ["protocol.json"], code_sha256=code,
        protected_sha256=old, bridge_binary_sha256=sha256(bridge), versions=integrity.versions(),
        cache=str(cache), simulation_budget_including_replay=1300, scientific_hard_limit=1500,
        previous_exposure="ASSR2 and KV2TM development; engineering revision not newly blind biological evidence")
    start = time.monotonic()
    audio = screen.make_audio(cache / "audio", sha256(output / "protocol.json"))
    write(output / "audio_manifest.json", audio)
    print("Protocol sealed; 130 audio files prepared; starting 650 simulations", flush=True)
    model = bridge_run(bridge, output, cache, "model")
    features = screen.extract_features(cache / "model", model, audio, sha256(output / "protocol.json"))
    write(output / "model_features.json", features)
    print("Predictions extracted; evaluating all prespecified recovery sources", flush=True)
    result = screen.design(features)
    write(output / "model_design.json", result)
    report(output, result)
    print("Recovery complete; replaying the same 650 simulations", flush=True)
    replay = bridge_run(bridge, output, cache, "replay")
    check_replay(model, replay, cache)
    previous.check_seal(output, "design_seal.json")
    if sha256(bridge) != load(output / "design_seal.json")["bridge_binary_sha256"]:
        raise ValueError("Executable changed during screen")
    artifacts = [p.name for p in output.iterdir() if p.is_file()]
    previous.seal(output, "result_seal.json", artifacts, execution=integrity.execution(start))
    verification = verify(output, cache)
    verification["artifacts_sha256"] = {p.name: sha256(p) for p in output.iterdir() if p.is_file()}
    write(output / "verification.json", verification)
    print({k: v for k, v in verification.items() if k != "artifacts_sha256"}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "verify"])
    parser.add_argument("--bridge", type=Path, default=ROOT / "target/release/p12_rich_stimulus_bridge")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        run(args.bridge, args.output, args.cache)
    else:
        output, cache = args.output.resolve(), args.cache.resolve()
        integrity.validate_hashes(output, load(output / "verification.json")["artifacts_sha256"])
        print(verify(output, cache))


if __name__ == "__main__":
    main()
