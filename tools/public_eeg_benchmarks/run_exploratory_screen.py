"""Run a bounded rendered-audio model screen with frozen prior artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time

import numpy as np

from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import exploratory_screen as screen
from tools.public_eeg_benchmarks import run_assr2_qc as frozen

ROOT = Path(__file__).resolve().parents[2]
PROTECTED = [ROOT/"benchmarks/p12"/s for s in ("assr2_pilot","assr2_qc_v1","assr2_validation_design_v1")]
CODE = ["src/bin/p12_exploratory_bridge.rs", "tools/public_eeg_benchmarks/exploratory_screen.py",
        "tools/public_eeg_benchmarks/run_exploratory_screen.py", "tests/public_eeg_benchmarks/test_exploratory_screen.py",
        "P12_EXPLORATORY_SCREEN_PLAN.md", "benchmarks/p12/EXPLORATORY_DATASET_REVIEW_2026-09-22.md"]
DEPENDENCIES = ["src/neural/candidate_dynamics.rs", "src/auditory/mod.rs", "src/auditory/decimation.rs",
                "src/level_calibration.rs", "src/reproducibility.rs", "Cargo.lock",
                "tools/public_eeg_benchmarks/assr2_pilot.py", "tools/public_eeg_benchmarks/assr2_identifiability.py",
                "tools/public_eeg_benchmarks/run_assr2_qc.py", "tools/public_eeg_benchmarks/requirements-assr2.txt",
                "tools/public_eeg_benchmarks/requirements-p12.txt"]


def fresh(path, others=()):
    path = Path(path).resolve()
    for p in (*PROTECTED,*others):
        p = Path(p).resolve()
        if path==p or path.is_relative_to(p) or p.is_relative_to(path):
            raise ValueError("Output overlaps protected or other working directory")
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError("New empty output directory required")
    return path


def plot(output, result):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,axes = plt.subplots(1,2,figsize=(12,6),constrained_layout=True)
    for ax,(panel,body) in zip(axes,result["panels"].items()):
        rows = body["recovery"]["rows"]
        sources = list(dict.fromkeys(r["source"] for r in rows))
        noises = list(dict.fromkeys(r["noise_sd_in_signal_sd"] for r in rows))
        matrix = np.asarray([[next(r["correct_recovery_fraction"] for r in rows if r["source"]==s
                                   and r["noise_sd_in_signal_sd"]==n) for n in noises] for s in sources])
        im=ax.imshow(matrix,vmin=0,vmax=1,cmap="YlGnBu",aspect="auto")
        ax.set_xticks(range(len(noises)),labels=[str(n) for n in noises])
        ax.set_yticks(range(len(sources)),labels=sources)
        for i in range(len(sources)):
            for j in range(len(noises)):
                ax.text(j,i,f"{matrix[i,j]:.0%}",ha="center",va="center",color="white" if matrix[i,j]>.55 else "black")
        ax.set_xlabel("Szum pomiaru / SD krzywej sygnału")
        ax.set_title(panel)
    fig.colorbar(im,ax=axes,label="Poprawnie rozpoznana rodzina modelu",shrink=.6)
    fig.suptitle("Odzyskiwanie modeli na danych sztucznych\n100 prób na komórkę · remisy nie są trafieniami · to nie wynik na EEG")
    fig.savefig(output/"model_recovery.png",dpi=150)
    fig.savefig(output/"model_recovery.svg")
    plt.close(fig)


def report(output, result, features, elapsed):
    lines = ["# P-12 — mały komputerowy test projektu", "",
             "Sprawdzono 12 modulowanych dźwięków i jedną kontrolę bez modulacji.",
             "NMM porównano ze stałą średnią, obwiednią akustyczną oraz rodziną 10 filtrów liniowych.",
             "Wszystkie przebiegi zmierzono tym samym estymatorem. Nie analizowano nowych osób.", "",
             "## Wynik", "",
             (f"Roboczy próg odzyskiwania modeli spełnia panel **{result['selected_panel']}**."
              if result["selected_panel"] else
              "**Żaden panel nie spełnia roboczego progu rozróżnialności przy założonym szumie.**"), "",
             "Próg oznacza co najmniej 80 poprawnych wskazań rodziny na 100 sztucznych eksperymentów",
             "dla każdego niestałego źródła, przy szumie 0,3 SD krzywej. To założenie inżynierskie;",
             "nie oznacza 80% pewności modelu ani 80% skuteczności na ludziach.", "",
             "| Panel | Warunki | Najbliższy prosty filtr | Różnica kształtu (względny RMSE) | Najsłabsze odzyskiwanie przy szumie 0,3 |",
             "| --- | ---: | --- | ---: | ---: |"]
    for name,panel in result["panels"].items():
        nearest=panel["closest_baseline_full_panel_diagnostic"]
        lines.append(f"| {name} | {len(panel['conditions'])} | {nearest['baseline']} | {nearest['relative_RMSE']:.3%} | {panel['recovery']['worst_source_recovery_at_target_noise']:.0%} |")
    lines += ["", "Odległość kształtu jest opisowym dopasowaniem na całym panelu, nie błędem testowym.",
              "Odzyskiwanie testuje jednocześnie nową osobę i tempo pominięte w dopasowaniu.",
              "Pierwszy poziom szumu (0) nadal zawiera zróżnicowane skale i przesunięcia osób.",
              "Kontrola stałej średniej może dawać remis: wszystkie rodziny potrafią przewidzieć stałą.",
              "", "![Wyniki odzyskiwania](model_recovery.png)", "", "## Zestaw bodźców", "",
              "| Tempo pulsowania [Hz] | Głębokości modulacji | Nośna [Hz] | Poziom RMS [dBFS] |",
              "| ---: | --- | ---: | ---: |"]
    for rate in screen.protocol()["simulation"]["rates_hz"]:
        lines.append(f"| {rate:g} | 25%, 100% | 500 | −30,2 |")
    lines += ["", "Dodatkowa kontrola to ton 500 Hz bez pulsowania, o tym samym poziomie RMS.",
              "Wyrównano energię sygnałów, nie zmierzono subiektywnej głośności ani rzeczywistego SPL.",
              "", "## Zakres dowodu i dalsza decyzja", "",
              "To test projektu przy założonym szumie. Nie jest rankingiem modeli na EEG,",
              "doborem liczby uczestników ani walidacją skuteczności presetów.",
              "Parametry NMM, progi QC i holdout pozostają bez zmian.", "",
              "Pełne macierze pomyłek, wyniki kontroli i wszystkie poziomy szumu: [results.json](results.json).",
              "Moce mierzone wspólnym estymatorem i kontrola: [features.json](features.json).",
              "[Protokół i testy](../../../P12_EXPLORATORY_SCREEN_PLAN.md).",
              "[Kwalifikacja istniejących danych EEG](../EXPLORATORY_DATASET_REVIEW_2026-09-22.md).", "",
              f"Obliczenia i raport: {elapsed:.1f} s (bez kompilacji). 13 odpowiedzi bez szumu i 104 z szumem.",
              "Surowe przebiegi modelu są w lokalnym cache wskazanym przez input_manifest.json; ich hashe",
              "zawiera model_manifest.json. Przegląd niezależnych ekspertów EEG nadal oczekuje.", ""]
    (output/"README.md").write_text("\n".join(lines))


def run(bridge, cache, output):
    started=time.monotonic()
    output=fresh(output)
    cache=fresh(cache,others=(output,))
    output=fresh(output,others=(cache,))
    bridge=Path(bridge).resolve()
    if not bridge.is_file():
        raise ValueError("Build the release bridge first")
    # Validate existing signed artifacts before snapshotting them.
    for directory,seal_name in ((PROTECTED[2],"verification.json"),(PROTECTED[2],"design_seal.json")):
        seal=frozen.read_json(directory/seal_name)
        frozen.validate_hashes(directory,seal["artifacts_sha256"])
        if "code_sha256" in seal:
            frozen.validate_hashes(ROOT,seal["code_sha256"])
            frozen.validate_hashes(ROOT,seal["protected_sha256"])
    protected={str(p.relative_to(ROOT)):pilot.sha256(p) for d in PROTECTED for p in d.rglob("*") if p.is_file()}
    output.mkdir(parents=True,exist_ok=True)
    pilot.write_json(output/"protocol.json",screen.protocol())
    pilot.write_json(output/"input_manifest.json",{
        "created_at_utc":frozen.now(),"protected_sha256":protected,
        "code_sha256":{p:pilot.sha256(ROOT/p) for p in CODE+DEPENDENCIES},
        "bridge_binary_sha256":pilot.sha256(bridge),"trace_cache":str(cache),"versions":frozen.versions()})
    command=[str(bridge),"--protocol",str(output/"protocol.json"),"--output-dir",str(cache)]
    with (output/"bridge.log").open("w") as log:
        process=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,text=True)
    if process.returncode:
        raise ValueError("Bridge failed; inspect bridge.log. Preserve this failed attempt.")
    shutil.copyfile(cache/"manifest.json",output/"model_manifest.json")
    model=frozen.read_json(output/"model_manifest.json")
    source_map={"bridge":"src/bin/p12_exploratory_bridge.rs","candidate":"src/neural/candidate_dynamics.rs",
                "auditory":"src/auditory/mod.rs","decimation":"src/auditory/decimation.rs","cargo_lock":"Cargo.lock"}
    for key,path in source_map.items():
        if model["source_sha256"][key]!=pilot.sha256(ROOT/path):
            raise ValueError("Stale bridge binary/source mismatch")
    features=screen.extract_features(cache,screen.protocol(),pilot.sha256(output/"protocol.json"))
    pilot.write_json(output/"features.json",features)
    results=screen.analyze(features,screen.protocol())
    pilot.write_json(output/"results.json",results)
    plot(output,results)
    report(output,results,features,time.monotonic()-started)
    frozen.validate_hashes(ROOT,protected)
    pilot.write_json(output/"run_seal.json",{
        "completed_at_utc":frozen.now(),"execution":frozen.execution(started),
        "protected_sha256":protected,
        "code_sha256":frozen.read_json(output/"input_manifest.json")["code_sha256"],
        "artifacts_sha256":{p.name:pilot.sha256(p) for p in output.iterdir() if p.is_file()},
        "scope":"exploratory_simulated_design_no_human_validation"})
    print(json.dumps({"selected_panel":results["selected_panel"],"decision":results["decision"],
                      "seconds":time.monotonic()-started},indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge",required=True,type=Path)
    parser.add_argument("--cache",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    run(args.bridge,args.cache,args.output)


if __name__=="__main__":
    main()
