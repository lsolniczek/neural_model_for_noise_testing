"""Audit ASSR2 identifiability and prepare an independent QC review offline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

from tools.public_eeg_benchmarks import assr2_identifiability as ident
from tools.public_eeg_benchmarks import assr2_external_review as review
from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import run_assr2_qc as frozen_qc

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "benchmarks/p12/assr2_pilot"
QC = ROOT / "benchmarks/p12/assr2_qc_v1"
CODE = ["tools/public_eeg_benchmarks/assr2_identifiability.py",
        "tools/public_eeg_benchmarks/assr2_external_review.py",
        "tools/public_eeg_benchmarks/assr2_review_template.html",
        "tools/public_eeg_benchmarks/run_assr2_validation_design.py",
        "tests/public_eeg_benchmarks/test_assr2_validation_design.py",
        "tests/public_eeg_benchmarks/check_assr2_review_ui.cjs",
        "P12_ASSR2_VALIDATION_PROTOCOL.md"]


def fresh_output(output, extra_protected=()):
    output = Path(output).resolve()
    for directory in (PILOT, QC, *extra_protected):
        directory = Path(directory).resolve()
        if output == directory or output.is_relative_to(directory) or directory.is_relative_to(output):
            raise ValueError("Output overlaps protected artifacts")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("A new empty output directory is required")
    return output


def protocol():
    return {
        "revision": "assr2_validation_design_v1", "scope": "development_design_audit_not_confirmatory_validation",
        "participants": ["fp05", "fp06", "fp07"], "additional_human_subjects_to_open": [],
        "participant_role": "permanent_development_exclude_from_future_confirmatory_holdout",
        "model_families": ["constant_mean", "acoustic_envelope", "linear", "candidate"],
        "observation_model": "shared_intercept_and_gain_per_family_fitted_on_training_people_only",
        "identifiability": {"supported_rates_hz": [20.48, 40.96], "projection_tolerance": 1e-10,
                            "check_raw_and_log_power": True, "repeat_count_for_design_check": 18,
                            "synthetic_recovery_seed": 20260923, "runs_per_family": 100,
                            "ties_are_not_winners": True},
        "review": {"seed": 20260922, "per_person_per_automatic_decision": 12,
                   "required_independent_human_raters": 2, "variant": "primary",
                   "sampling_frame": "all_972_original_windows_including_failed_retention_blocks",
                   "selection": "uniform_without_replacement_within_person_and_keep_reject_stratum",
                   "labels": list(review.LABELS), "inference": "inverse_probability_weights_then_equal_people",
                   "uncertainty": "report_unresolved_mass_no_independence_assumption_for_windows",
                   "threshold_tuning_allowed": False},
        "future_measurement_contract": {
            "primary_EEG": "Fz_minus_Nz_target_SNR_dB", "secondary_EEG": "FCz_minus_Nz_descriptive",
            "estimator": "6.25s_linear_detrend_periodic_Hann_one_sided_PSD",
            "noise_bin_offsets": [-10, -9, -8, -7, -6, -5, -4, -3, 3, 4, 5, 6, 7, 8, 9, 10],
            "aggregation": "mean_window_PSD_equal_blocks_then_ratio_equal_person_scoring",
            "mask": "frozen_primary_QC_at_least_9_of_18_windows_both_blocks",
            "model_predictor": "log_target_PSD_after_common_window_estimator_requires_new_timeseries_export",
            "direct_comparison_of_current_model_SNR_to_EEG_SNR": False,
            "individual_SPL_known": False, "absolute_acoustic_phase_available": False,
            "proposed_error_metric": "MAE_dB_with_equal_person_weight",
            "practical_improvement_margin_dB": None, "confirmatory_sample_size": None,
            "readiness": "incomplete_until_identifiable_design_and_reliability_analysis"},
        "gates_before_new_confirmatory_protocol": [
            "distinguishable_predictions_after_allowed_calibration",
            "successful_synthetic_model_recovery_with_realistic_noise_and_strong_baselines",
            "independent_QC_review_interpreted_and_ambiguities_resolved",
            "aligned_measurement_estimator_and_supported_stimulus_domain",
            "prespecified_practical_effect_and_participant_level_sample_size",
            "participant_level_split_freeze_before_new_holdout_access"],
        "model_ranking_allowed": False, "confirmatory_holdout_release_allowed": False,
        "promotion_allowed": False,
    }


def audit(data, output):
    started = time.monotonic()
    output = fresh_output(output)
    frozen = frozen_qc.verify_freeze(Path(data), QC)
    frozen_qc.validate_hashes(QC, frozen_qc.read_json(QC / "report_review.json")["artifacts_sha256"])
    protected = {str(p.relative_to(ROOT)): pilot.sha256(p)
                 for directory in (PILOT, QC) for p in sorted(directory.rglob("*")) if p.is_file()}
    manifest = {"created_at_utc": frozen_qc.now(), "protected_sha256": protected,
                "source_sha256": frozen["source_sha256"], "versions": frozen_qc.versions(),
                "code_sha256": {name: pilot.sha256(ROOT / name) for name in CODE}}
    output.mkdir(parents=True, exist_ok=True)
    # Fixed procedure is serialized before the new audit and sampling run.
    pilot.write_json(output / "protocol.json", protocol())
    pilot.write_json(output / "input_manifest.json", manifest)
    result = ident.audit_model(frozen_qc.read_json(PILOT / "model_descriptors.json"))
    pilot.write_json(output / "identifiability.json", result)
    rows = [json.loads(line) for line in (QC / "qc_windows.jsonl").read_text().splitlines()]
    if len(rows) != 972:
        raise ValueError("Unexpected frozen review sampling frame")
    config = protocol()["review"]
    selection = review.select_windows(rows, protocol()["participants"],
                                      config["per_person_per_automatic_decision"], config["seed"])
    (output / "coordinator").mkdir()
    pilot.write_json(output / "coordinator/selection.json", selection)
    review.build_packet(data, output, selection)
    pilot.write_json(output / "review_status.json", {
        "status": "awaiting_independent_review", "sampled_windows": len(selection["examples"]),
        "required_independent_human_raters": 2, "completed_independent_raters": 0,
        "independent_qc_validated": False, "model_ranking_allowed": False})
    write_report(output, result, selection)
    frozen_qc.validate_hashes(ROOT, protected)
    pilot.write_json(output / "design_seal.json", {
        "completed_at_utc": frozen_qc.now(), "execution": frozen_qc.execution(started),
        "scope": "development_design_and_review_packet_not_confirmation_or_human_review",
        "artifacts_sha256": {str(p.relative_to(output)): pilot.sha256(p)
                             for p in sorted(output.rglob("*")) if p.is_file()},
        "code_sha256": manifest["code_sha256"], "protected_sha256": protected})
    print(json.dumps({"status": result["status"], "review_windows": len(selection["examples"]),
                      "output": str(output)}, indent=2), flush=True)


def write_report(output, result, selection):
    maximum = max(r["max_mae_gap"] for r in result["recovery"]["rows"])
    (output / "README.md").write_text(f"""# ASSR2: audyt projektu walidacji i niezależna ocena QC

**Wynik: obecny zestaw nie pozwala wiarygodnie uszeregować trzech modeli
po dopasowaniu przesunięcia i skali.** Niezależna ocena jakości EEG oczekuje
na dwie osoby z doświadczeniem w EEG. Nie jest zakończoną walidacją biologiczną.

Model obsługuje tu dwa bodźce: 20,48 i 40,96 Hz. Dwa swobodne parametry
kalibracji pozwalają każdemu z trzech modeli odtworzyć te same dwie średnie.
Dodatkowi ludzie, bloki i zadania wzrokowe powtarzają te same wejścia akustyczne.
Ograniczenie dodatniej skali również nie rozdziela tych zamrożonych przewidywań.

| Rodzina | Rząd modelu obserwacji | Liczba odrębnych bodźców | Niewykorzystane wymiary warunków |
| --- | ---: | ---: | ---: |
| Stała średnia | 1 | 2 | 1 |
| Obwiednia akustyczna | 2 | 2 | 0 |
| Model liniowy | 2 | 2 | 0 |
| Candidate NMM | 2 | 2 | 0 |

W 100 symulacjach dla każdej z trzech rodzin test opuszczania jednej osoby
dawał remis wszystkich modeli; maksymalna różnica MAE wyniosła {maximum:.3g}.
To test matematycznego ograniczenia projektu, nie estymacja mocy badania.
Pokonanie stałej średniej wykazałoby jedynie zależność od bodźca.
Szczegóły i wszystkie wyniki: [identifiability.json](identifiability.json).

## Paczka do niezależnej oceny

[Paczka ZIP](independent_review.zip) zawiera {len(selection['examples'])} obrazów
oraz formularz `index.html`, który działa po rozpakowaniu bez internetu.
Każda osoba z pilotażu dostarcza 12 okien pozostawionych i 12 odrzuconych przez
automat. Kolejność jest wymieszana, a identyfikatory nie ujawniają osoby,
warunku, czasu w nagraniu ani decyzji QC. Recenzenci dostają **tylko ZIP**,
pracują oddzielnie i zwracają dwa pliki JSON. Nie wysłano paczki do nikogo.

Klucz jest wyłącznie dla koordynatora: [selection.json](coordinator/selection.json).
Zrównoważona próbka nie odzwierciedla proporcji w całym zapisie, dlatego
ocenę błędów ważymy prawdopodobieństwem wylosowania, następnie równo osobami.
Zgodne, jednoznaczne oceny stanowią roboczy punkt odniesienia; rozbieżności
i „niepewne” pozostają nierozstrzygnięte i mają osobno podany udział.
Nie tworzymy przedziałów ufności, traktując okna jak niezależnych ludzi.

## Decyzje i dalsza praca

1. Zebrać dwie niezależne oceny i zinterpretować błędy oraz rozbieżności.
2. Zaprojektować bogatszy zestaw bodźców w zwalidowanym zakresie modelu,
   a następnie przeprowadzić odzyskiwanie modeli na symulowanych danych.
3. Ujednolicić okna i estymator widma EEG / eksportowanych przebiegów modelu.
   Obecne wskaźniki SNR nie są wymienne.
4. Dopiero po tych testach ustalić praktyczny próg poprawy, liczebność,
   podział ludzi i zamrozić protokół przed otwarciem kolejnego holdoutu.

81,92 Hz pozostaje wynikiem EEG poza zwalidowanym zakresem modelu.
Trzy znane osoby pozostają development. Nie otwarto danych nowych osób,
nie wykonano empirycznego rankingu i nie zmieniono masek, progów ani runtime.
Pełny protokół, badania naukowe i polecenia odtworzenia:
[P12_ASSR2_VALIDATION_PROTOCOL.md](../../../P12_ASSR2_VALIDATION_PROTOCOL.md).
""")


def evaluate_reviews(design, first, second, output):
    design = Path(design).resolve()
    output = fresh_output(output, extra_protected=(design,))
    frozen = frozen_qc.read_json(design / "design_seal.json")
    frozen_qc.validate_hashes(design, frozen["artifacts_sha256"])
    frozen_qc.validate_hashes(ROOT, frozen["code_sha256"])
    frozen_qc.validate_hashes(ROOT, frozen["protected_sha256"])
    result = review.evaluate(frozen_qc.read_json(design / "coordinator/selection.json"),
                             frozen_qc.read_json(first), frozen_qc.read_json(second))
    result["input_sha256"] = {"design_seal": pilot.sha256(design / "design_seal.json"),
                               "first_review": pilot.sha256(first), "second_review": pilot.sha256(second)}
    output.mkdir(parents=True, exist_ok=True)
    pilot.write_json(output / "review_evaluation.json", result)
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    audit_parser = sub.add_parser("audit")
    audit_parser.add_argument("--data-dir", type=Path, required=True)
    audit_parser.add_argument("--output", type=Path, required=True)
    evaluate_parser = sub.add_parser("evaluate")
    evaluate_parser.add_argument("--design", type=Path, required=True)
    evaluate_parser.add_argument("--first-review", type=Path, required=True)
    evaluate_parser.add_argument("--second-review", type=Path, required=True)
    evaluate_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "audit":
        audit(args.data_dir, args.output)
    else:
        evaluate_reviews(args.design, args.first_review, args.second_review, args.output)


if __name__ == "__main__":
    main()
