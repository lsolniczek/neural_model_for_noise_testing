"""Audit, qualify, complete and verify S3 without modifying the sealed KV2TM v1."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

import numpy as np

from tools.public_eeg_benchmarks import kv2tm as analysis, kv2tm_source as source
from tools.public_eeg_benchmarks import kv2tm_eeg as eeg, kv2tm_eeg_repaired as repaired
from tools.public_eeg_benchmarks import kv2tm_markers as markers, run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity

ROOT = source.ROOT
BASE = ROOT / "benchmarks/p12/kv2tm_pilot_v1"
ATTEMPT = ROOT / "benchmarks/p12/kv2tm_preparation_attempt_1"
CODE = ["tools/public_eeg_benchmarks/kv2tm_markers.py",
        "tools/public_eeg_benchmarks/kv2tm_eeg_repaired.py",
        "tools/public_eeg_benchmarks/run_kv2tm_marker_repair.py",
        "tests/public_eeg_benchmarks/test_kv2tm_markers.py",
        "P12_KV2TM_MARKER_REPAIR_PLAN.md"]
load, write = previous.load, analysis.write_json


def paths(output, cache, source_cache):
    output, cache = previous.paths(output, cache)
    source_cache = Path(source_cache).resolve()
    for existing in (BASE, ATTEMPT, source_cache):
        for p in (output, cache):
            if p == existing or p.is_relative_to(existing) or existing.is_relative_to(p):
                raise ValueError("New output/cache must not overlap preserved data or source cache")
    return output, cache, source_cache


def check_previous():
    for name in ("preparation_seal.json", "prediction_seal.json", "pilot_seal.json", "report_seal.json"):
        previous.check_seal(BASE, name)
    integrity.validate_hashes(BASE, load(BASE / "verification.json")["artifacts_sha256"])


def protected_hashes():
    check_previous()
    hashes = dict(load(BASE / "prediction_seal.json")["protected_sha256"])
    for directory in (BASE, ATTEMPT):
        hashes.update({str(p.relative_to(ROOT)): source.sha256(p) for p in directory.rglob("*") if p.is_file()})
    return hashes


def audit(output, cache, source_cache):
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new output directory; do not overwrite a qualification")
    protected = protected_hashes()
    code = {p: source.sha256(ROOT / p) for p in CODE}
    code.update(load(BASE / "prediction_seal.json")["code_sha256"])
    archive = source_cache / "source/S3.tar"
    verified = source.verify_file(archive, source.record("S3.tar"))
    meta = source.metadata(archive, "S3")
    earlier = load(BASE / "S3_source_failure_audit.json")
    if earlier["source_archive_integrity"] != verified:
        raise source.SourceError("Source differs from previously audited archive")
    blocks = [{"block": b["block"], "markers": b["marker_samples"],
               "mapping": [r for r in meta["trials"] if r["block"] == b["block"]]}
              for b in earlier["blocks"] if b["block"] != 3]
    ref = markers.reference(blocks)
    target = next(b for b in earlier["blocks"] if b["block"] == 3)
    mapping = [r for r in meta["trials"] if r["block"] == 3]
    q = markers.qualify(target["marker_samples"], mapping, ref)
    # Qualification precedes positive/negative validation, then EEG extraction.
    checks = markers.corruption_checks(blocks)
    output.mkdir(parents=True, exist_ok=True)
    write(output / "qualification.json", {"participant": "S3", "block": 3,
        "source_file": target["file"], "trial_table_sha256": meta["trial_table_sha256"],
        "source_integrity": verified, "observed_markers": target["observed_markers"],
        "marker_samples": target["marker_samples"], "reference": ref, "qualification": q,
        "source_marker_audit_sha256": source.sha256(BASE / "S3_source_failure_audit.json"),
        "loss_cause": "unknown_in_published_record_or_export_no_claim_about_original_CNT",
        "criteria_depend_on_EEG_amplitudes": False})
    write(output / "source_injection_tests.json", checks)
    write(output / "S3_metadata.json", meta)
    write(output / "amendment.json", {"revision": "kv2tm_marker_repair_v1", "created_at_utc": integrity.now(),
        "base_result": str(BASE.relative_to(ROOT)), "base_prediction_seal_sha256": source.sha256(BASE / "prediction_seal.json"),
        "post_source_failure_amendment": True,
        "previous_exposure": "S1/S2 outcomes and partial S3 processing in v1; no claim of a newly blind experiment",
        "repair_scope": "S3 block 3 missing synchronization only; all 60 stimulus markers required",
        "independent_clock_reference_blocks": [b["block"] for b in blocks],
        "max_reference_range_ms": 5., "max_reference_difference_ms": 5.,
        "QC_measurement_models_splits_thresholds_unchanged": True,
        "new_EEG_features_computed_before_qualification": False,
        "new_NMM_simulations": 0, "neural_parameter_fitting": False,
        "confirmatory_holdout_opened": False, "promotion_allowed": False,
        "source_cache": str(source_cache), "new_cache": str(cache), "versions": integrity.versions()})
    for name in ("protocol.json", "model_features.json", "model_design.json"):
        shutil.copyfile(BASE / name, output / name)
    integrity.validate_hashes(ROOT, code)
    previous.seal(output, "qualification_seal.json", ["qualification.json", "source_injection_tests.json",
        "S3_metadata.json", "amendment.json", "protocol.json", "model_features.json", "model_design.json"],
        code_sha256=code, protected_sha256=protected)
    print(json.dumps({"qualified_missing_sync_indices": q["missing_sync_indices"],
        "timing_residual_ms": q["max_affine_clock_residual_ms"],
        "reference_difference_ms": q["reference_offset_difference_ms"],
        "positive_injections": checks["positive_cases"], "negative_injections": checks["negative_cases"]}, indent=2))


def check_qualification(output, cache, source_cache):
    check_previous()
    previous.check_seal(output, "qualification_seal.json")
    a = load(output / "amendment.json")
    if a["source_cache"] != str(source_cache) or a["new_cache"] != str(cache):
        raise ValueError("Cache paths differ from qualification")
    return load(output / "qualification.json")


def pilot(output, cache, source_cache):
    q = check_qualification(output, cache, source_cache)
    if (output / "pilot_seal.json").exists() or cache.exists():
        raise ValueError("Preserve prior run; pilot needs a new cache")
    source.verify_file(source_cache / "source/S3.tar", source.record("S3.tar"))
    cache.mkdir(parents=True)
    people, failures = [], []
    for person in ("S1", "S2"):
        source.verify_file(source_cache / "source" / f"{person}.tar", source.record(f"{person}.tar"))
        record = load(BASE / f"{person}_EEG.json")
        stored = source_cache / "EEG" / f"{person}_coefficients.npz"
        if source.sha256(stored) != record["coefficients_sha256"]:
            raise ValueError("Original EEG coefficients changed")
        shutil.copyfile(BASE / f"{person}_EEG.json", output / f"{person}_EEG.json")
        (cache / "EEG").mkdir(exist_ok=True)
        shutil.copyfile(stored, cache / "EEG" / stored.name)
        people.append(record)
    try:
        record = repaired.analyze_person(source_cache / "source/S3.tar", "S3", cache / "EEG", q)
        write(output / "S3_EEG.json", record)
        people.append(record)
    except source.SourceError as exc:
        failures.append({"participant": "S3", "reason": str(exc), "replacement_selected": False})
    result = eeg.compare(people, load(output / "model_features.json"), load(output / "model_design.json"))
    result.update(source_failures=failures, EEG_people_analyzed=[p["participant"] for p in people],
                  marker_amendment="kv2tm_missing_sync_v1", new_neural_simulations=0)
    write(output / "results.json", result)
    check_qualification(output, cache, source_cache)
    previous.seal(output, "pilot_seal.json", ["qualification_seal.json", "results.json"] + [f"{p['participant']}_EEG.json" for p in people])
    print(result["status"], result["EEG_people_analyzed"], flush=True)


def report(output, cache, source_cache):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    q = check_qualification(output, cache, source_cache)
    previous.check_seal(output, "pilot_seal.json")
    if (output / "report_seal.json").exists():
        raise ValueError("Report already sealed")
    result = load(output / "results.json")
    people = [load(output / f"{p}_EEG.json") for p in result["EEG_people_analyzed"]]
    names = {"constant_mean": "Stała odpowiedź", "acoustic_envelope": "Obwiednia dźwięku", "linear_filter": "Filtr liniowy", "candidate": "NMM"}
    fig, axes = plt.subplots(len(people), 2, figsize=(12, 3.5*len(people)), squeeze=False, constrained_layout=True)
    for pi, person in enumerate(people):
        for fi, rate in enumerate((35., 40.)):
            ax = axes[pi, fi]
            for variant, style, label in (("primary", "o-", "EEG po QC"), ("technical_only", "x--", "EEG: kontrola techniczna")):
                rows = sorted([r for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == variant and r["rate_hz"] == rate], key=lambda r: r["depth"])
                ax.plot([r["depth"]*100 for r in rows], [r["measurement"]["target_log_power"] if r["complete"] else np.nan for r in rows], style, label=label, linewidth=2)
            if "80" in result["levels"]:
                body = result["levels"]["80"]
                ids = [i for i,c in enumerate(body["conditions"]) if c["rate_hz"] == rate]
                for name, values in body["held_out_predictions"].items():
                    ax.plot([body["conditions"][i]["depth"]*100 for i in ids], [values[pi][i] for i in ids], label=names[name], alpha=.8)
            ax.set_xscale("log", base=2)
            ax.set_xticks([6.25,12.5,25,50,100], labels=["6.25","12.5","25","50","100"])
            ax.set_title(f"{person['participant']} · {rate:g} Hz")
            ax.set_xlabel("Głębokość modulacji [%]")
            ax.set_ylabel("Moc odpowiedzi [dB, jednostki źródła]")
            ax.grid(alpha=.2)
    axes[0,0].legend(fontsize=7)
    caption = "Opisowe przewidywania dla pominiętej osoby i głębokości · 80 dB" if "80" in result["levels"] else "Opisowe pomiary EEG · brak kompletnego panelu"
    fig.suptitle("KV2TM · po kwalifikacji znaczników S3\n" + caption)
    for extension in ("png", "svg"):
        fig.savefig(output / f"EEG_comparison.{extension}", dpi=150)
    plt.close(fig)
    fit = q["qualification"]
    lines = ["# KV2TM — po wyjaśnieniu znaczników S3", "", f"Status: **{result['status']}**.", "",
        "## Co było problemem", "",
        "Trzeci blok S3 zawiera jeden impuls synchronizacji i 60 znaczników bodźców. W tabeli są trzy impulsy synchronizacji i te same 60 bodźców.",
        "Cztery poprawne bloki tej osoby pozwalają jednoznacznie przypisać zachowany impuls do trzeciego w tabeli. Dwa pierwsze są nieobecne w udostępnionym zapisie.",
        "Przyczyna utraty impulsów w rejestracji lub eksporcie pozostaje nieznana. Nie tworzymy nowych znaczników, próbek ani odpowiedzi EEG.", "",
        "| Hipoteza: zachowany impuls | Offset zegara [ms] | Różnica od odniesienia [ms] | Dopuszczalna |", "| --- | ---: | ---: | --- |"]
    for c in fit["candidate_assignments"]:
        lines.append(f"| {c['retained_sync_indices'][0]+1} | {c['software_timestamp_offset_ms']:.3f} | {c['reference_offset_difference_ms']:.3f} | {'tak' if c['admissible'] else 'nie'} |")
    lines += ["", f"Mediana odniesienia: {q['reference']['offset_median_ms']:.3f} ms. Tolerancja różnicy: 5 ms. Największa reszta zgodności czasów wszystkich 60 bodźców: {fit['max_affine_clock_residual_ms']:.3f} ms.",
        "", "24 celowe usunięcia impulsów synchronizacji z poprawnych bloków zachowały wszystkie granice pomiarów. 480 usunięć obejmujących bodziec zostało odrzuconych. Odniesienie każdorazowo pomijało testowany blok.",
        "", "## Dane EEG", "", "| Osoba | Technicznie poprawne próby | Po QC | Pełne główne warunki |", "| --- | ---: | ---: | ---: |"]
    for person in people:
        primary = [r for r in person["measurements"] if r["primary_stimulus"] and r["variant"] == "primary"]
        lines.append(f"| {person['participant']} | {sum(t['technical_valid'] for t in person['trials'])}/300 | {sum(t['primary_valid'] for t in person['trials'])}/300 | {sum(r['complete'] for r in primary)}/10 |")
    lines += ["", "![EEG i opisowe przewidywania](EEG_comparison.png)", "", "## Porównanie modeli", "",
        "Mniejszy błąd oznacza bliższe przewidywanie wybranej cechy EEG. Dopasowanie przesunięcia i nieujemnej skali oraz wybór filtra korzystały wyłącznie z treningu: pomijaliśmy jednocześnie osobę i głębokość modulacji przy obu częstotliwościach.",
        "Parametry neuronów NMM pozostały bez zmian. Każda osoba i każdy warunek mają równą wagę."]
    if result["levels"]:
        lines += ["", "| Model | MAE 77 dB | MAE 80 dB — główny | MAE 83 dB |", "| --- | ---: | ---: | ---: |"]
        for name, label in names.items():
            values = [result["levels"][str(level)]["MAE"][name] for level in (77,80,83)]
            lines.append(f"| {label} | {values[0]:.4f} | {values[1]:.4f} | {values[2]:.4f} |")
    else:
        lines += ["", "Brak kompletnego panelu trzech osób; nie obliczono błędów porównania."]
    lines += ["", "**Wynik pozostaje opisowy.** Sprawdzian rozróżnialności z v1 nadal nie przechodzi: przy 80 dB NMM odzyskuje się w 39–45/100 prób, a najgorsze błędne wskazanie NMM dla prostego źródła wynosi 46/100. Naprawa znaczników nie rozwiązuje tego ograniczenia. Nie ogłaszamy zwycięzcy ani promocji.",
        "", "## Zakres i odtworzenie", "",
        "S1–S2, ich współczynniki EEG i przewidywania modeli skopiowano z v1 bez zmiany. Ponownie obliczono wyłącznie S3. To jawna poprawka po wcześniejszej ekspozycji danych development, nie nowe badanie ślepe.",
        "Zachowano ROI, okno [1,11) s, koherentny estymator, progi QC, minimum 6/10 prób i wymóg trzech pełnych osób. Nominalne 77/80/83 dB są założeniami wirtualnymi; nie wybieramy poziomu według wyników EEG.",
        "QC nie ma niezależnego potwierdzenia eksperckiego; jednostki pozostają źródłowe, a faza akustyczna nie jest kwalifikowana. S4–S12 i wcześniejsze holdouty pozostają nieanalizowane.",
        "", "[Audyt przypisania](qualification.json) · [celowe uszkodzenia danych](source_injection_tests.json) · [wyniki](results.json) · [weryfikacja](verification.json)",
        "", "[Plan](../../../P12_KV2TM_MARKER_REPAIR_PLAN.md) · [poprzedni raport](../kv2tm_pilot_v1/INTERPRETATION.md) · [instrukcja](../KV2TM_REPRODUCTION.md)", ""]
    if result["source_failures"]:
        lines += ["## Pozostałe przeszkody", ""] + [f"- {r['participant']}: {r['reason']}" for r in result["source_failures"]]
    (output / "README.md").write_text("\n".join(lines))
    previous.seal(output, "report_seal.json", ["pilot_seal.json", "README.md", "EEG_comparison.png", "EEG_comparison.svg"])


def verify(output, cache, source_cache, replay=False):
    q = check_qualification(output, cache, source_cache)
    for name in ("pilot_seal.json", "report_seal.json"):
        previous.check_seal(output, name)
    result = load(output / "results.json")
    people = []
    for person in source.PARTICIPANTS:
        source.verify_file(source_cache / "source" / f"{person}.tar", source.record(f"{person}.tar"))
        if person not in result["EEG_people_analyzed"]:
            continue
        record = load(output / f"{person}_EEG.json")
        stored = cache / "EEG" / f"{person}_coefficients.npz"
        if source.sha256(stored) != record["coefficients_sha256"]:
            raise ValueError("EEG coefficients changed")
        with np.load(stored, allow_pickle=False) as data:
            if eeg.aggregate(record["trials"], data["coefficients"]) != record["measurements"]:
                raise ValueError("EEG measurements do not reproduce")
        if person in ("S1", "S2") and source.sha256(output / f"{person}_EEG.json") != source.sha256(BASE / f"{person}_EEG.json"):
            raise ValueError("Previously completed person changed")
        people.append(record)
    compared = eeg.compare(people, load(output / "model_features.json"), load(output / "model_design.json"))
    if any(result[k] != v for k,v in compared.items()):
        raise ValueError("Held-out predictions or errors do not reproduce")
    for name in ("protocol.json", "model_features.json", "model_design.json"):
        if source.sha256(output / name) != source.sha256(BASE / name):
            raise ValueError("Frozen scientific comparison changed")
    if replay and "S3" in result["EEG_people_analyzed"]:
        if (cache / "replay").exists():
            raise ValueError("Replay cache already exists; preserve previous evidence")
        fresh = repaired.analyze_person(source_cache / "source/S3.tar", "S3", cache / "replay", q)
        record = load(output / "S3_EEG.json")
        # NPZ container timestamps need not agree; numerical coefficients must.
        a, b = dict(fresh), dict(record)
        a.pop("coefficients_sha256"); b.pop("coefficients_sha256")
        if a != b:
            raise ValueError("Full S3 raw-source replay differs")
        with np.load(cache / "replay/S3_coefficients.npz") as x, np.load(cache / "EEG/S3_coefficients.npz") as y:
            if not np.array_equal(x["coefficients"], y["coefficients"], equal_nan=True):
                raise ValueError("Replayed S3 coefficients differ")
        write(output / "raw_replay.json", {"full_S3_source_reprocessed": True,
            "all_trials_QC_measurements_and_block_audits_identical": True,
            "coefficients_identical": True, "replayed_coefficients_sha256": fresh["coefficients_sha256"]})
    replay_path = output / "raw_replay.json"
    if replay_path.exists():
        r = load(replay_path)
        if source.sha256(cache / "replay/S3_coefficients.npz") != r["replayed_coefficients_sha256"]:
            raise ValueError("Raw replay cache changed")
    check_qualification(output, cache, source_cache)
    verification = {"completed_at_utc": integrity.now(), "stages_valid": True,
        "EEG_measurements_reproduced_exactly": True, "held_out_comparison_reproduced_exactly": True,
        "S1_S2_and_model_predictions_unchanged": True, "raw_S3_replay": replay_path.exists(),
        "protected_files_unchanged": len(load(output / "qualification_seal.json")["protected_sha256"]),
        "confirmatory_holdout_opened": False, "promotion_allowed": False,
        "artifacts_sha256": {p.name: source.sha256(p) for p in output.iterdir() if p.is_file() and p.name != "verification.json"}}
    write(output / "verification.json", verification)
    print(json.dumps({k:v for k,v in verification.items() if k != "artifacts_sha256"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("audit", "pilot", "report", "verify"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--source-cache", type=Path, default=Path(load(BASE / "input_manifest.json")["trace_cache"]))
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    output, cache, source_cache = paths(args.output, args.cache, args.source_cache)
    if args.replay and args.stage != "verify":
        parser.error("--replay applies only to verify")
    if args.stage == "verify":
        verify(output, cache, source_cache, args.replay)
    else:
        globals()[args.stage](output, cache, source_cache)


if __name__ == "__main__":
    main()
