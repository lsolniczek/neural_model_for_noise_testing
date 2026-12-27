"""Independent, blinded human QC review of the frozen development pilot.

Sampling is stratified by person and automatic decision. Evaluation therefore
uses inverse inclusion probabilities, and reports unassessed mass explicitly.
This module never computes ASSR outcomes or adjusts the frozen QC thresholds.
"""
from __future__ import annotations

import collections
import json
from pathlib import Path
import zipfile

import numpy as np

from tools.public_eeg_benchmarks import assr2_pilot as pilot
from tools.public_eeg_benchmarks import assr2_qc as qc

LABELS = ("usable", "unusable", "uncertain")
REVISION = "assr2_independent_review_v1"


def select_windows(rows, participants, per_stratum=12, seed=20260922):
    if not isinstance(per_stratum, int) or per_stratum < 1:
        raise ValueError("Positive integer sample size required")
    if not participants or len(set(participants)) != len(participants):
        raise ValueError("Unique participant list required")
    if len({r["window_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate source window")
    if set(r["participant_id"] for r in rows) != set(participants):
        raise ValueError("Participant coverage differs from sampling frame")
    rng = np.random.default_rng(seed)
    selected = []
    for person in sorted(participants):
        for keep in (False, True):
            pool = sorted([r for r in rows if r["participant_id"] == person
                           and r["variants"]["primary"]["keep"] == keep], key=lambda r: r["window_id"])
            # Missing data cannot silently disappear from the sampling frame.
            if not pool or any(r["start_sample"] is None or r["stop_sample"] is None for r in pool):
                raise ValueError("Both strata require available raw windows")
            count = min(per_stratum, len(pool))
            for index in rng.choice(len(pool), count, replace=False):
                r = pool[index]
                selected.append({k: r[k] for k in ("window_id", "participant_id", "start_sample", "stop_sample")})
                selected[-1].update(automatic_keep=keep, population_in_stratum=len(pool),
                                    sampled_in_stratum=count, inverse_inclusion_weight=len(pool) / count)
    # Opaque IDs and shuffled presentation carry no labels or chronological order.
    rng.shuffle(selected)
    for r in selected:
        r["example_id"] = rng.bytes(8).hex()
    if len({r["example_id"] for r in selected}) != len(selected):
        raise ValueError("Opaque ID collision")
    return {"revision": REVISION, "seed": seed, "per_person_per_decision": per_stratum,
            "population_windows": len(rows), "participants": sorted(participants), "examples": selected}


def blind_manifest(selection):
    return {"revision": REVISION, "window_seconds": 6.25, "context_seconds": 1.,
            "examples": [{"example_id": r["example_id"], "image": f"images/{r['example_id']}.png"}
                         for r in selection["examples"]]}


def blank_ratings(manifest):
    return {"revision": REVISION, "reviewer_id": "", "independent_blind_review": False,
            "ratings": [{"example_id": r["example_id"], "label": "", "comment": ""}
                        for r in manifest["examples"]]}


def plot_window(channels, fs, row, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    start, stop = row["start_sample"], row["stop_sample"]
    size = len(channels["Nz"])
    if not (0 <= start < stop <= size) or abs((stop - start) / fs - 6.25) > 1e-9:
        raise ValueError("Review window outside data or unexpected duration")
    a, b = max(0, start - round(fs)), min(size, stop + round(fs))
    x = {k: channels[k][a:b] * 1e6 for k in qc.RAW_CHANNELS}
    traces = [("Fz − Nz", x["Fz"] - x["Nz"]), ("FCz − Nz", x["FCz"] - x["Nz"]),
              ("Nz", x["Nz"]), ("Fpz", x["Fpz"]), ("Cheek", x["Cheek"]),
              ("Fpz − Cheek", x["Fpz"] - x["Cheek"])]
    t = (np.arange(a, b) - start) / fs
    # Preserve short transients; no line simplification, decimation or clipping.
    with plt.rc_context({"path.simplify": False}):
        fig, axes = plt.subplots(6, 1, figsize=(14, 10), sharex=True)
        for ax, (name, signal) in zip(axes, traces):
            finite = signal[np.isfinite(signal)]
            center = float(np.median(finite)) if len(finite) else 0.
            ax.plot(t, signal - center, color="#163d59", linewidth=.55)
            ax.axvline(0, color="0.5", linestyle="--", linewidth=.7)
            ax.axvline(6.25, color="0.5", linestyle="--", linewidth=.7)
            ax.set_ylabel(name + "\nµV")
            ax.grid(alpha=.18)
            ax.set_xlim(t[0], t[-1])
        axes[-1].set_xlabel("Sekundy względem początku ocenianego fragmentu")
        fig.suptitle(f"Przykład {row['example_id']} · oceniaj 0–6,25 s\n"
                     "Surowe próbki; odjęta mediana do prezentacji; osobne skale amplitudy")
        fig.tight_layout(rect=(0, 0, 1, .95))
        fig.savefig(path, dpi=130, metadata={"Software": "ASSR2 independent review"})
        plt.close(fig)


def write_reviewer_files(output, selection):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    manifest = blind_manifest(selection)
    pilot.write_json(output / "manifest.json", manifest)
    pilot.write_json(output / "ratings_blank.json", blank_ratings(manifest))
    template = Path(__file__).with_name("assr2_review_template.html").read_text()
    # Only the public manifest and empty ratings enter the browser package.
    (output / "index.html").write_text(template.replace("__REVIEW_DATA__", json.dumps(blank_ratings(manifest))))
    (output / "README.md").write_text("""# Niezależna ocena jakości EEG

Rozpakuj całą paczkę i otwórz `index.html` w przeglądarce. Działa bez internetu.
Ocena wymaga doświadczenia w rozpoznawaniu artefaktów EEG. Nie sprawdzaj
raportów tego repozytorium, progów automatu ani odpowiedzi innego recenzenta.
Każdy recenzent pracuje na osobnej kopii paczki i wpisuje własny identyfikator.

Oceniaj środkowe 6,25 s między pionowymi liniami; po bokach jest kontekst.
Przebiegi są surowe, bez filtrowania. Odjęto tylko medianę do wyświetlenia.
Każdy wykres ma własną, opisaną skalę µV. Fpz−Cheek to przybliżenie EOG,
pomocne w rozpoznawaniu mrugnięć; nie jest niezależnym pomiarem czystego EOG.

- **Użyteczny:** nie widać artefaktu uzasadniającego odrzucenie całego okna
  z analizy widmowej EEG Fz−Nz / FCz−Nz.
- **Zakłócony:** widoczny artefakt (np. mrugnięcie przeniesione do EEG,
  ruch, skok elektrody, spłaszczenie lub nasycenie) uzasadnia odrzucenie okna.
- **Niepewny:** na podstawie wykresu nie potrafisz tego rozstrzygnąć.

Samo wolne przesunięcie linii bazowej ani aktywność widoczna wyłącznie w
kanałach pomocniczych nie przesądzają o odrzuceniu EEG. Nie oceniaj siły
odpowiedzi na dźwięk. Przy wątpliwości wybierz „Niepewny” i opisz powód.

Wpisz identyfikator, oceniaj obrazy i dodawaj krótkie uzasadnienia. Możesz
pobrać częściowy plik JSON i później wczytać go przyciskiem „Wczytaj oceny”.
Przeglądarka nie zapisuje automatycznie postępu: pobierz JSON przed zamknięciem.
Po zakończeniu zaznacz oświadczenie o niezależnej ocenie i pobierz JSON.
Przekaż koordynatorowi plik, nie konsultując wcześniej ocen z drugą osobą.
Format `ratings_blank.json` służy również do ręcznej edycji poza przeglądarką.

Przykłady są próbką audytową. Ich proporcji nie należy interpretować jako
częstości zakłóceń w całym badaniu. Ta ocena nie jest diagnozą medyczną.
""")
    return manifest


def zip_reviewer(reviewer, archive):
    reviewer = Path(reviewer)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(reviewer.rglob("*")):
            if p.is_symlink():
                raise ValueError("Symlinks are not allowed in the blind package")
            if p.is_file():
                name = p.relative_to(reviewer).as_posix()
                if name not in ("README.md", "index.html", "manifest.json", "ratings_blank.json") and not (
                    p.parent == reviewer / "images" and p.suffix == ".png"
                ):
                    raise ValueError("Unexpected file in blind package")
                z.write(p, arcname="reviewer/" + name)


def build_packet(data, output, selection):
    output = Path(output)
    reviewer = output / "reviewer"
    (reviewer / "images").mkdir(parents=True)
    write_reviewer_files(reviewer, selection)
    for person in selection["participants"]:
        print(f"Preparing independent QC review: {person}", flush=True)
        channels, fs, _, _ = qc.read_source(Path(data) / f"assr2_{person}.bdf")
        for row in selection["examples"]:
            if row["participant_id"] == person:
                plot_window(channels, fs, row, reviewer / "images" / f"{row['example_id']}.png")
        del channels
    zip_reviewer(reviewer, output / "independent_review.zip")


def validate_ratings(document, ids):
    if document.get("revision") != REVISION:
        raise ValueError("Rating revision mismatch")
    rows = document.get("ratings", [])
    if len(rows) != len(ids) or {r["example_id"] for r in rows} != set(ids):
        raise ValueError("Ratings must include every expected ID exactly once")
    if any(r.get("label") not in ("", *LABELS) for r in rows):
        raise ValueError("Invalid review label")
    if not isinstance(document.get("reviewer_id"), str):
        raise ValueError("Reviewer ID must be text")
    if not isinstance(document.get("independent_blind_review"), bool):
        raise ValueError("Independent review declaration must be boolean")
    return {r["example_id"]: r["label"] for r in rows}


def evaluate(selection, first, second):
    ids = [r["example_id"] for r in selection["examples"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate coordinator ID")
    a, b = validate_ratings(first, ids), validate_ratings(second, ids)
    raters = [d["reviewer_id"].strip() for d in (first, second)]
    if raters[0] and raters[0] == raters[1]:
        raise ValueError("Two distinct reviewers required")
    pending = any(not r for r in raters) or any(not d["independent_blind_review"] for d in (first, second))
    pending |= any(not x for x in [*a.values(), *b.values()])
    base = {"revision": REVISION, "reviewer_ids": raters, "reviewed_sample_size": len(ids),
            "independent_qc_validated": False, "promotion_allowed": False,
            "population_inference": "development_pilot_only_no_window_based_confidence_intervals"}
    if pending:
        return {**base, "status": "awaiting_independent_review", "weighted_agreement": None,
                "per_person": None, "pooled_equal_person": None}
    strata = collections.defaultdict(list)
    for r in selection["examples"]:
        strata[(r["participant_id"], r["automatic_keep"])].append(r)
    for records in strata.values():
        n = len(records)
        populations = {r["population_in_stratum"] for r in records}
        if len(populations) != 1 or next(iter(populations)) < n:
            raise ValueError("Invalid stratum population")
        for r in records:
            if r["sampled_in_stratum"] != n or not np.isclose(r["inverse_inclusion_weight"], r["population_in_stratum"] / n):
                raise ValueError("Invalid inclusion weights")
    if set(strata) != {(p, k) for p in selection["participants"] for k in (False, True)}:
        raise ValueError("Incomplete person/decision strata")
    persons = {}
    for person in selection["participants"]:
        matrix = {"keep_usable": 0., "keep_unusable": 0., "reject_usable": 0., "reject_unusable": 0.}
        total = agreement = unresolved = 0.
        sample_consensus = 0
        for r in selection["examples"]:
            if r["participant_id"] != person:
                continue
            w = r["inverse_inclusion_weight"]
            total += w
            agreement += w * (a[r["example_id"]] == b[r["example_id"]])
            label = a[r["example_id"]]
            if label != b[r["example_id"]] or label == "uncertain":
                unresolved += w
            else:
                sample_consensus += 1
                matrix[("keep_" if r["automatic_keep"] else "reject_") + label] += w
        persons[person] = {"population_windows": round(total), "sample_definite_consensus": sample_consensus,
                           "weighted_label_agreement": agreement / total,
                           "unresolved_population_fraction": unresolved / total,
                           "confusion_population_fractions": {k: v / total for k, v in matrix.items()}}
    if sum(p["population_windows"] for p in persons.values()) != selection["population_windows"]:
        raise ValueError("Population totals do not match selection")
    pooled = {k: float(np.mean([p["confusion_population_fractions"][k] for p in persons.values()]))
              for k in next(iter(persons.values()))["confusion_population_fractions"]}
    def ratio(num, den):
        return num / den if den else None
    return {**base, "status": "reviews_complete_requires_scientific_interpretation", "per_person": persons,
            "weighted_agreement": float(np.mean([p["weighted_label_agreement"] for p in persons.values()])),
            "pooled_equal_person": {
                "confusion_population_fractions": pooled,
                "unresolved_population_fraction": float(np.mean([p["unresolved_population_fraction"] for p in persons.values()])),
                "unusable_fraction_among_definite_kept": ratio(pooled["keep_unusable"], pooled["keep_usable"] + pooled["keep_unusable"]),
                "usable_fraction_among_definite_rejected": ratio(pooled["reject_usable"], pooled["reject_usable"] + pooled["reject_unusable"])},
            "reference": "only_two_rater_definite_consensus_uncertain_and_disagreements_unresolved",
            "limitation": "conditional_error_fractions_do_not_describe_unresolved_examples_or_prove_QC_validity"}
