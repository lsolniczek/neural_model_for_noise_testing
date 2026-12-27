"""Staged KV2TM pilot: prepare, simulate, pilot, report, verify."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import time

import numpy as np

from tools.public_eeg_benchmarks import kv2tm as analysis, kv2tm_eeg as eeg, kv2tm_source as source
from tools.public_eeg_benchmarks import run_assr2_qc as integrity

ROOT = source.ROOT
PROTECTED = [ROOT / "benchmarks/p12" / s for s in ("assr2_pilot", "assr2_qc_v1", "assr2_validation_design_v1", "exploratory_screen_v1")]
CODE = ["tools/public_eeg_benchmarks/kv2tm.py", "tools/public_eeg_benchmarks/kv2tm_source.py",
        "tools/public_eeg_benchmarks/kv2tm_eeg.py", "tools/public_eeg_benchmarks/run_kv2tm_pilot.py",
        "src/bin/p12_kv2tm_bridge.rs", "tests/public_eeg_benchmarks/test_kv2tm.py",
        "P12_KV2TM_PILOT_IMPLEMENTATION_PLAN.md"]
DEPENDENCIES = ["src/neural/candidate_dynamics.rs", "src/auditory/gammatone.rs", "src/auditory/decimation.rs",
                "src/level_calibration.rs", "src/reproducibility.rs", "src/brain_type.rs", "Cargo.lock",
                "tools/public_eeg_benchmarks/exploratory_screen.py", "tools/public_eeg_benchmarks/assr2_identifiability.py",
                "tools/public_eeg_benchmarks/assr2_pilot.py", "tools/public_eeg_benchmarks/run_assr2_qc.py",
                "tools/public_eeg_benchmarks/requirements-assr2.txt", "tools/public_eeg_benchmarks/requirements-p12.txt"]


def load(path):
    return json.loads(Path(path).read_text())


def paths(output, cache):
    output, cache = Path(output).resolve(), Path(cache).resolve()
    for p in PROTECTED:
        if any(x == p or x.is_relative_to(p) or p.is_relative_to(x) for x in (output, cache)):
            raise ValueError("Cannot write into a protected experiment or its ancestors")
    if output == cache or output.is_relative_to(cache) or cache.is_relative_to(output):
        raise ValueError("Separate output and cache directories required")
    if cache.is_relative_to(ROOT):
        raise ValueError("Human EEG cache must be outside the repository")
    return output, cache


def code_hashes():
    return {p: source.sha256(ROOT / p) for p in CODE + DEPENDENCIES}


def protected_hashes():
    old = load(PROTECTED[-1] / "verification.json")
    integrity.validate_hashes(ROOT, old["code_sha256"])
    integrity.validate_hashes(ROOT, old["protected_sha256"])
    integrity.validate_hashes(PROTECTED[-1], old["artifacts_sha256"])
    return {str(p.relative_to(ROOT)): source.sha256(p) for d in PROTECTED for p in d.rglob("*") if p.is_file()}


def seal(output, name, artifacts, **extra):
    target = output / name
    if target.exists():
        raise ValueError(f"Preserve completed stage: {name}")
    analysis.write_json(target, {"created_at_utc": integrity.now(),
        "artifacts_sha256": {p: source.sha256(output / p) for p in artifacts}, **extra})


def check_seal(output, name):
    s = load(output / name)
    integrity.validate_hashes(output, s["artifacts_sha256"])
    if "code_sha256" in s:
        integrity.validate_hashes(ROOT, s["code_sha256"])
    if "protected_sha256" in s:
        integrity.validate_hashes(ROOT, s["protected_sha256"])
    return s


def prepare(output, cache):
    if (output / "preparation_seal.json").exists():
        check_seal(output, "preparation_seal.json")
        print("Preparation already verified", flush=True)
        return
    p = analysis.protocol()
    if output.exists() and any(output.iterdir()):
        if not (output / "protocol.json").exists() or load(output / "protocol.json") != p:
            raise ValueError("New output or matching incomplete preparation required")
    else:
        output.mkdir(parents=True, exist_ok=True)
        analysis.write_json(output / "protocol.json", p)
        analysis.write_json(output / "input_manifest.json", {"created_at_utc": integrity.now(),
            "protected_sha256": protected_hashes(), "trace_cache": str(cache),
            "source_inventory_sha256": source.sha256(source.INVENTORY), "versions": integrity.versions(),
            "participants_selected_before_outcomes": p["participants"], "neural_parameter_fitting": False})
    source_dir = cache / "source"
    manifest = []
    for name in ("S1.tar", "headerfile.csv", "d_EEGheader.m", "d_EEG2CSV.m", "Fig45analyseEEG.R"):
        manifest.append(source.download(source.record(name), source_dir))
    meta = source.metadata(source_dir / "S1.tar", "S1")
    header = (source_dir / "headerfile.csv").read_text()
    if "1000Hz" not in header or "Binary triggers require additional files" not in header:
        raise source.SourceError("Source header contradicts expected acquisition contract")
    analysis.write_json(output / "S1_metadata.json", meta)
    analysis.write_json(output / "source_preparation.json", {"files": manifest,
        "EEG_samples_analyzed": False, "source_archive_fully_verified": True,
        "condition_mapping_source": "Fig45analyseEEG.R colnames: mon,bin,dich,cross-mon,cross-bin,cross-dich",
        "amplitude_units": "source_native_not_verified_microvolts", "nominal_acoustic_level_is_assumption": True})
    seal(output, "preparation_seal.json", ["protocol.json", "input_manifest.json", "S1_metadata.json", "source_preparation.json"],
         protected_sha256=load(output / "input_manifest.json")["protected_sha256"])


def simulate(output, cache, bridge):
    check_seal(output, "preparation_seal.json")
    if (output / "prediction_seal.json").exists():
        raise ValueError("Predictions already frozen; use verify or a new revision")
    bridge = Path(bridge).resolve()
    if not bridge.is_file():
        raise ValueError("Build p12_kv2tm_bridge in release mode first")
    started = time.monotonic()
    code = code_hashes()
    protocol_hash = source.sha256(output / "protocol.json")
    audio = analysis.make_audio(cache / "audio", protocol_hash)
    analysis.write_json(output / "audio_manifest.json", audio)
    command = [str(bridge), "--protocol", str(output / "protocol.json"), "--audio", str(cache / "audio"), "--output-dir", str(cache / "model")]
    with (output / "bridge.log").open("x") as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    model = load(cache / "model/manifest.json")
    source_map = {"bridge": CODE[4], "candidate": DEPENDENCIES[0], "gammatone": DEPENDENCIES[1],
                  "decimation": DEPENDENCIES[2], "calibration": DEPENDENCIES[3], "cargo_lock": "Cargo.lock"}
    for k, path in source_map.items():
        if model["source_sha256"][k] != source.sha256(ROOT / path):
            raise ValueError("Stale bridge binary")
    shutil.copyfile(cache / "model/manifest.json", output / "model_manifest.json")
    features = analysis.extract_model(cache / "model", protocol_hash)
    analysis.write_json(output / "model_features.json", features)
    analysis.write_json(output / "model_design.json", analysis.model_design(features))
    integrity.validate_hashes(ROOT, code)
    protected = load(output / "input_manifest.json")["protected_sha256"]
    integrity.validate_hashes(ROOT, protected)
    audit = ["source_structural_audit.json"] if (output / "source_structural_audit.json").exists() else []
    seal(output, "prediction_seal.json", ["preparation_seal.json", "protocol.json", "audio_manifest.json",
         "model_manifest.json", "model_features.json", "model_design.json", "bridge.log", *audit],
         code_sha256=code, protected_sha256=protected, bridge_binary_sha256=source.sha256(bridge),
         execution=integrity.execution(started), EEG_response_features_analyzed=False,
         structural_sample_audit_before_predictions=bool(audit))
    print("Predictions frozen before EEG; neural parameters unchanged", flush=True)


def pilot(output, cache):
    check_seal(output, "preparation_seal.json")
    check_seal(output, "prediction_seal.json")
    if (output / "pilot_seal.json").exists():
        raise ValueError("Pilot already completed; use report or verify")
    source_dir = cache / "source"
    people, failures, downloads = [], [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {p: pool.submit(source.download, source.record(f"{p}.tar"), source_dir) for p in ("S2", "S3")}
        for person in source.PARTICIPANTS:
            try:
                downloads.append(pending[person].result() if person in pending else source.verify_file(source_dir / f"{person}.tar", source.record(f"{person}.tar")))
                result = eeg.analyze_person(source_dir / f"{person}.tar", person, cache / "EEG")
                analysis.write_json(output / f"{person}_EEG.json", result)
                people.append(result)
            except source.SourceError as exc:
                failures.append({"participant": person, "reason": str(exc), "replacement_selected": False})
                print(f"Unavailable {person}: {exc}", flush=True)
    features, design = load(output / "model_features.json"), load(output / "model_design.json")
    result = eeg.compare(people, features, design)
    result["source_failures"] = failures
    result["EEG_people_analyzed"] = [p["participant"] for p in people]
    result["downloads"] = downloads
    analysis.write_json(output / "results.json", result)
    check_seal(output, "prediction_seal.json")
    seal(output, "pilot_seal.json", ["prediction_seal.json", "results.json"] + [f"{p['participant']}_EEG.json" for p in people])


def report(output, cache):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    check_seal(output, "pilot_seal.json")
    if (output / "report_seal.json").exists():
        raise ValueError("Report already completed")
    result, design, model = load(output / "results.json"), load(output / "model_design.json"), load(output / "model_features.json")
    people = [load(output / f"{p}_EEG.json") for p in result["EEG_people_analyzed"]]
    figures = []
    if people:
        fig, axes = plt.subplots(len(people), 2, figsize=(11, 3.3 * len(people)), squeeze=False, constrained_layout=True)
        for pi, person in enumerate(people):
            for fi, rate in enumerate(analysis.FREQUENCIES):
                ax = axes[pi, fi]
                for variant, style in (("primary", "o-"), ("technical_only", "x--")):
                    rows = sorted([r for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == variant and r["rate_hz"] == rate], key=lambda r: r["depth"])
                    ax.plot([r["depth"] * 100 for r in rows], [r["measurement"]["target_log_power"] if r["complete"] else np.nan for r in rows], style, label=f"EEG {variant}", linewidth=2)
                if "80" in result["levels"]:
                    body = result["levels"]["80"]
                    ids = [i for i, c in enumerate(body["conditions"]) if c["rate_hz"] == rate]
                    for name, values in body["held_out_predictions"].items():
                        ax.plot([body["conditions"][i]["depth"] * 100 for i in ids], [values[pi][i] for i in ids], label=name, alpha=.75)
                ax.set_xscale("log", base=2)
                ax.set_xticks([6.25, 12.5, 25, 50, 100], labels=["6.25", "12.5", "25", "50", "100"])
                ax.set_title(f"{person['participant']} · {rate:g} Hz")
                ax.set_xlabel("Głębokość modulacji [%]")
                ax.set_ylabel("Moc odpowiedzi [dB, jednostki źródła]")
                ax.grid(alpha=.2)
        axes[0, 0].legend(fontsize=7)
        fig.suptitle("KV2TM · pilotaż development\nPredykcje dla pominiętej osoby i głębokości · poziom nominalny 80 dB")
        for extension in ("png", "svg"):
            fig.savefig(output / f"EEG_comparison.{extension}", dpi=150)
            figures.append(f"EEG_comparison.{extension}")
        plt.close(fig)
    rec = design["levels"]["80"]["rows"]
    sources = list(dict.fromkeys(r["source"] for r in rec))
    noises = [0., .1, .3, .6]
    matrix = np.array([[next(r["NMM_fraction"] for r in rec if r["source"] == s and r["noise_sd"] == n) for n in noises] for s in sources])
    fig, ax = plt.subplots(figsize=(9, 7), constrained_layout=True)
    im = ax.imshow(matrix, vmin=0, vmax=1, cmap="YlGnBu", aspect="auto")
    ax.set_yticks(range(len(sources)), labels=sources)
    ax.set_xticks(range(4), labels=[str(n) for n in noises])
    for i in range(len(sources)):
        for j in range(4):
            ax.text(j, i, f"{matrix[i,j]:.0%}", ha="center", va="center", color="white" if matrix[i,j] > .55 else "black")
    ax.set_xlabel("Sztuczny szum / SD krzywej")
    ax.set_title("Jak często wybrano NMM? · dane sztuczne\nDla źródeł prostych wysoki wynik oznacza pomyłkę")
    fig.colorbar(im, ax=ax, label="Częstość wskazania NMM")
    fig.savefig(output / "model_recovery.png", dpi=150)
    figures.append("model_recovery.png")
    plt.close(fig)
    lines = ["# KV2TM — pierwszy pilotaż development", "", f"Status: **{result['status']}**.", "",
        "Parametry neuronów NMM nie były dostrajane. To pilotaż, nie końcowa walidacja ani ocena skuteczności presetów.", "",
        f"Przeanalizowane osoby: {', '.join(result['EEG_people_analyzed']) or 'brak'}. Pełny panel: {', '.join(result['people_with_complete_primary_panel']) or 'brak'}.", "",
        "## Rozróżnialność i poziom nominalny", "",
        "| Założony poziom nośnej na ucho | Roboczy sprawdzian rozróżniania |", "| --- | --- |"]
    for level, body in design["levels"].items():
        lines.append(f"| {level} dB | {'spełniony' if body['engineering_discrimination_passed'] else 'niespełniony — wynik opisowy'} |")
    lines += ["", "Próg 80/100 opisuje sztuczny eksperyment, nie pewność modelu ani trafność na ludziach.",
              "Poziomy 77/80/83 dB są założeniami profilu wirtualnego; nie dobieramy ich według EEG.", "", "![Odzyskiwanie](model_recovery.png)", "",
              "## EEG i jakość", "", "| Osoba | Próby technicznie poprawne | Po dodatkowym QC | Pełne główne warunki |", "| --- | ---: | ---: | ---: |"]
    for person in people:
        primary = [r for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == "primary"]
        lines.append(f"| {person['participant']} | {sum(t['technical_valid'] for t in person['trials'])}/300 | {sum(t['primary_valid'] for t in person['trials'])}/300 | {sum(r['complete'] for r in primary)}/10 |")
    if people:
        lines += ["", "![EEG i przewidywania](EEG_comparison.png)"]
    if "80" in result["levels"]:
        lines += ["", "## Błędy na pominiętych danych", "", "| Model | MAE przy 80 dB [dB cechy] |", "| --- | ---: |"]
        for name, error in result["levels"]["80"]["MAE"].items():
            lines.append(f"| {name} | {error:.4f} |")
        lines += ["", "Błędy są opisowe, jeśli sprawdzian rozróżnialności nie przeszedł. Nie wskazujemy zwycięzcy."]
    if result["source_failures"]:
        lines += ["", "## Przeszkody źródłowe", ""] + [f"- {r['participant']}: {r['reason']}" for r in result["source_failures"]]
    lines += ["", "## Ograniczenia i odtworzenie", "",
        "Pomiar: [1,11) s, średnia zespolona po próbach, następnie moc i średnia po ROI. Amplitudowy SNR autorów jest osobną diagnostyką.",
        "Jednostki amplitudy pozostają jednostkami źródła; nie zakładamy µV. Referencja według publikacji: średnia całej głowy.",
        "QC jest automatyczną kontrolą pilotażu, bez eksperckiego potwierdzenia. Nie oceniamy absolutnej fazy akustycznej.",
        "Źródło zawiera HEOG/VEOG, lecz zamrożony detektor używa dziewięciu elektrod ROI; nie jest osobnym detektorem ruchów oczu.",
        "S1–S3 są development; S4–S12 oraz wcześniejsze holdouty pozostają nieanalizowane. Brak strojenia i promocji.", "",
        "[Protokół](protocol.json) · [wyniki](results.json) · [sprawdzian projektu](model_design.json) · [plan](../../../P12_KV2TM_PILOT_IMPLEMENTATION_PLAN.md)",
        "", "Źródło: [Baker i in.](https://www.nature.com/articles/s41598-020-60602-5), [OSF KV2TM](https://osf.io/kv2tm/).", ""]
    (output / "README.md").write_text("\n".join(lines))
    seal(output, "report_seal.json", ["pilot_seal.json", "README.md", *figures])


def verify(output, cache):
    for name in ("preparation_seal.json", "prediction_seal.json", "pilot_seal.json", "report_seal.json"):
        check_seal(output, name)
    protocol_hash = source.sha256(output / "protocol.json")
    if load(cache / "model/manifest.json") != load(output / "model_manifest.json"):
        raise ValueError("Cached model manifest changed")
    for item in load(output / "audio_manifest.json")["conditions"]:
        if source.sha256(cache / "audio" / item["file"]) != item["sha256"]:
            raise ValueError("Cached rendered audio changed")
    reproduced = analysis.extract_model(cache / "model", protocol_hash)
    if reproduced != load(output / "model_features.json") or analysis.model_design(reproduced) != load(output / "model_design.json"):
        raise ValueError("Model features or synthetic results do not reproduce")
    result = load(output / "results.json")
    people = []
    for person in result["EEG_people_analyzed"]:
        source.verify_file(cache / "source" / f"{person}.tar", source.record(f"{person}.tar"))
        record = load(output / f"{person}_EEG.json")
        if source.sha256(cache / "EEG" / f"{person}_coefficients.npz") != record["coefficients_sha256"]:
            raise ValueError("Cached EEG coefficients changed")
        with np.load(cache / "EEG" / f"{person}_coefficients.npz", allow_pickle=False) as stored:
            if eeg.aggregate(record["trials"], stored["coefficients"]) != record["measurements"]:
                raise ValueError("EEG measurements do not reproduce")
        people.append(record)
    comparison = eeg.compare(people, reproduced, load(output / "model_design.json"))
    if any(result[k] != v for k, v in comparison.items()):
        raise ValueError("Held-out EEG comparison does not reproduce")
    verification = {"completed_at_utc": integrity.now(), "stages_valid": True,
        "model_features_reproduced_exactly": True, "model_recovery_reproduced_exactly": True,
        "EEG_measurements_reproduced_exactly": True, "EEG_comparison_reproduced_exactly": True,
        "protected_files_unchanged": len(load(output / "input_manifest.json")["protected_sha256"]),
        "versions": integrity.versions(), "confirmatory_holdout_opened": False, "promotion_allowed": False,
        "artifacts_sha256": {p.name: source.sha256(p) for p in output.iterdir() if p.is_file() and p.name != "verification.json"}}
    analysis.write_json(output / "verification.json", verification)
    print(json.dumps({k: v for k, v in verification.items() if k != "artifacts_sha256"}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "simulate", "pilot", "report", "verify"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--bridge", type=Path, default=ROOT / "target/release/p12_kv2tm_bridge")
    args = parser.parse_args()
    output, cache = paths(args.output, args.cache)
    if args.stage == "simulate":
        simulate(output, cache, args.bridge)
    else:
        globals()[args.stage](output, cache)


if __name__ == "__main__":
    main()
