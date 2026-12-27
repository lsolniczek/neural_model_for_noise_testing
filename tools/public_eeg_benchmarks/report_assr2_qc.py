"""Blinded diagnostic plots, retention tables and descriptive ASSR2 QC report."""
from __future__ import annotations

import collections
import csv
import hashlib

import numpy as np

from tools.public_eeg_benchmarks import assr2_qc as qc


def select_examples(rows, config):
    """Select without outcomes; IDs on plots do not expose stimulus/block labels."""
    selected = []
    for person in config["participants"]:
        rng = np.random.default_rng(np.random.SeedSequence([config["review_seed"], int(person[2:])]))
        groups = collections.defaultdict(list)
        for row in rows:
            if row["participant_id"] != person or row["start_sample"] is None:
                continue
            d = row["variants"]["primary"]
            reasons = {r["reason"] for r in d["reasons"]}
            if d["qc_unavailable"]:
                continue
            group = ("EOG" if "eog_ptp" in reasons else "EEG_without_EOG" if "eeg_ptp" in reasons
                     else "slow_only" if d["slow_variation_flag_channels"] else "unflagged")
            groups[group].append(row)
        for group in ("EOG", "EEG_without_EOG", "slow_only", "unflagged"):
            candidates = sorted(groups[group], key=lambda r: r["window_id"])
            indices = sorted(rng.choice(len(candidates), min(len(candidates), config["review_examples_per_group"]), replace=False).tolist())
            for index in indices:
                row = candidates[index]
                opaque = hashlib.sha256((str(config["review_seed"]) + row["window_id"]).encode()).hexdigest()[:10]
                selected.append({"example_id": opaque, "participant_id": person, "group": group,
                                 "window_id": row["window_id"], "start_sample": row["start_sample"],
                                 "stop_sample": row["stop_sample"]})
    return selected


def pyplot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "svg.hashsalt": "assr2_qc_v1"})
    return plt


def diagnostic_plots(output, person, channels, fs, detected, examples):
    """Show unchanged samples and detector envelopes; no rate/load/SNR labels."""
    plt = pyplot()
    records = []
    for group in ("EOG", "EEG_without_EOG", "slow_only", "unflagged"):
        chosen = [e for e in examples if e["participant_id"] == person and e["group"] == group]
        if not chosen:
            continue
        fig, axes = plt.subplots(len(chosen), 2, figsize=(14, 2.3 * len(chosen)), squeeze=False)
        for example, (raw_ax, qc_ax) in zip(chosen, axes):
            a, b = example["start_sample"], example["stop_sample"]
            # Plot every source sample: simple subsampling can hide brief spikes.
            step = 1
            time = np.arange(a, b, step) / fs - a / fs
            for label, first, second in (("Fz−Nz", "Fz", "Nz"), ("FCz−Nz", "FCz", "Nz"),
                                          ("Fpz−Cheek", "Fpz", "Cheek")):
                values = channels[first][a:b] - channels[second][a:b]
                raw_ax.plot(time, (values[::step] - np.median(values)) * 1e6,
                            lw=.55, alpha=.75, label=label)
            raw_ax.plot(time, (channels["Nz"][a:b:step] - np.median(channels["Nz"][a:b])) * 1e6,
                        lw=.5, alpha=.6, label="Nz (median removed for display)")
            raw_ax.set_title("Example " + example["example_id"] + " · " + group)
            raw_ax.set_ylabel("Original − median [µV]\n(display only)")
            starts = detected["detection_starts"]
            take = (starts >= a) & (starts < b)
            for name, values in detected["qc_ptp_uv"].items():
                qc_ax.plot((starts[take] - a) / fs, values[take], label=name, lw=.9)
            qc_ax.axhline(150, color="black", ls="--", lw=.7, label="EEG threshold")
            qc_ax.axhline(200, color="purple", ls=":", lw=.7, label="EOG threshold")
            for e in qc.intersections(detected["intervals"]["primary"], a, b):
                qc_ax.axvspan(max(e["start"] - a, 0) / fs, min(e["stop"] - a, b - a) / fs,
                              color="red", alpha=.08)
            qc_ax.set_ylabel("QC peak-to-peak [µV]")
            for ax in (raw_ax, qc_ax):
                ax.set_xlabel("Seconds within example")
                ax.grid(alpha=.2)
            if example is chosen[0]:
                raw_ax.legend(fontsize=7, ncol=2)
                qc_ax.legend(fontsize=7, ncol=2)
        fig.suptitle(person + " · stimulus labels and ASSR outcomes withheld", fontsize=12)
        fig.tight_layout(rect=(0, 0, 1, .98))
        name = f"diagnostics_{person}_{group}.png"
        fig.savefig(output / name, dpi=110)
        plt.close(fig)
        records.append({"file": name, "participant_id": person, "group": group,
                        "example_ids": [e["example_id"] for e in chosen]})
    return records


def retention(rows, p, config):
    table = []
    for variant in qc.VARIANTS:
        for person in config["participants"]:
            for rate in p["rates_hz"]:
                for load in ("no", "low", "high"):
                    subset = [r for r in rows if (r["participant_id"], r["rate_hz"], r["load"]) == (person, rate, load)]
                    blocks = collections.Counter(r["block"] for r in subset if r["variants"][variant]["keep"])
                    table.append({"variant": variant, "participant_id": person, "rate_hz": rate, "load": load,
                                  "expected_windows": len(subset), "kept_windows": sum(blocks.values()),
                                  "available_blocks": sum(n >= config["minimum_clean_windows"] for n in blocks.values()),
                                  "expected_blocks": config["required_blocks_per_condition"]})
    return table


def audit_summary(rows, people, p, config):
    result = {"revision": config["revision"], "unique_time_windows": len(rows),
              "channel_windows": 2 * len(rows), "physical_blocks": len({(r["participant_id"], r["block"]) for r in rows}),
              "variants": {}, "subjects": people}
    for variant in qc.VARIANTS:
        selected = [r["variants"][variant] for r in rows]
        cause_counts = collections.Counter((cause["reason"], cause["channel"]) for row in selected for cause in row["reasons"])
        result["variants"][variant] = {
            "kept_unique_time_windows": sum(d["keep"] for d in selected),
            "rejected_unique_time_windows": sum(not d["keep"] for d in selected),
            "qc_unavailable_windows": sum(d["qc_unavailable"] for d in selected),
            "slow_variation_only_windows": sum(bool(d["slow_variation_flag_channels"]) for d in selected),
            "overlapping_cause_counts": [{"reason": r, "channel": c, "windows": n} for (r, c), n in sorted(cause_counts.items())]}
    result["retention_by_condition"] = retention(rows, p, config)
    result["reason_count_policy"] = "a_window_can_have_multiple_causes_do_not_add_as_disjoint_counts"
    return result


def write_audit(output, summary, plots):
    table = summary["retention_by_condition"]
    with (output / "retention_by_condition.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    text = ["# ASSR2 — audyt jakości przed ponownym pomiarem", "",
            "Etap development; przegląd bez etykiet bodźca i bez nowych wyników ASSR.", "",
            f"{summary['physical_blocks']} bloków, {summary['unique_time_windows']} przedziałów czasu; "
            f"{summary['channel_windows']} pomiarów kanałowych. Maski wspólne dla Fz i FCz.", "",
            "| Wariant | Zachowane przedziały | Wyłączone | QC niedostępne | Tylko wolne zmiany |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for v, d in summary["variants"].items():
        text.append(f"| {v} | {d['kept_unique_time_windows']} | {d['rejected_unique_time_windows']} | {d['qc_unavailable_windows']} | {d['slow_variation_only_windows']} |")
    text += ["", "Wolne zmiany: surowe przekroczenie 150 µV w oknie 6,25 s bez przekroczeń "
             "w detektorze QC 0,5 s i bez innych przyczyn. To opis, nie rozpoznanie fizjologiczne.", "",
             "Przyczyny nakładają się. Pełne liczniki i czasy: `qc_summary.json` oraz `qc_intervals.json`.", "",
             "Przykłady wybrano deterministycznie; maksymalnie pięć z każdej grupy na osobę. "
             "Na wykresie każdego kanału odjęto jego medianę wyłącznie dla czytelności; dane i maski pozostają bez zmian. "
             "Czerwone pola pokazują odcinki detekcji z marginesem; odrzucane jest całe przecinające je okno. "
             "EOG proxy nie stanowi potwierdzonej etykiety mrugnięcia.", ""]
    for plot in plots:
        text += [f"![{plot['participant_id']} {plot['group']}]({plot['file']})", ""]
    (output / "QC_AUDIT.md").write_text("\n".join(text))


def final_report(output, results, summary):
    plt = pyplot()
    conditions = results["condition_summary"]
    fig, axes = plt.subplots(3, 3, figsize=(14, 10), sharex=True, sharey=True)
    rates = results["rates_hz"]
    colors = {"original_all": "#777777", "strict": "#a64828", "primary": "#19759b", "lenient": "#378b4e"}
    for person, row_axes in zip(results["participants"], axes):
        for load, ax in zip(("no", "low", "high"), row_axes):
            for variant, color in colors.items():
                values = [next(r["snr_db"] for r in conditions if r["participant_id"] == person
                               and r["channel"] == "Fz" and r["variant"] == variant and r["load"] == load
                               and r["rate_hz"] == rate) for rate in rates]
                ax.plot(rates, [np.nan if v is None else v for v in values], "o-", lw=1.1, ms=4,
                        color=color, alpha=.8, label=variant)
            ax.set_title(f"{person} · visual load: {load}")
            ax.set_xticks(rates, ["20.48", "40.96", "81.92"])
            ax.set_xlabel("Modulation [Hz]")
            ax.set_ylabel("Fz−Nz SNR [dB]")
            ax.grid(alpha=.2)
    axes[0, 0].legend(fontsize=8)
    fig.suptitle("ASSR2 · fixed QC thresholds · missing conditions remain missing", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, .97))
    fig.savefig(output / "snr_all_variants.png", dpi=140)
    fig.savefig(output / "snr_all_variants.svg", metadata={"Date": None})
    plt.close(fig)
    lines = ["# ASSR2 — kontrola jakości trzech osób", "", "Rewizja `assr2_qc_v1`, 2026-09-22. "
             "Wynik opisowy development, bez testowania przewagi modelu i bez otwierania holdoutu.", "",
             "## Wynik procedury", "",
             "Sprawdzono 54 fizyczne bloki: 972 różne okna czasu, mierzone w dwóch kanałach "
             "(1944 pomiary kanałowe). Odrzucenia obejmują Fz i FCz razem. "
             "Filtry służą detekcji; pomiar korzysta z zachowanych oryginalnych próbek.", "",
             "| Wariant | Okna zachowane / 972 | Pełne warunki / 27 | Komplet trzech temp (osoba × zadanie) / 9 |",
             "| --- | ---: | ---: | ---: |"]
    for variant in qc.VARIANTS:
        kept = summary["variants"][variant]["kept_unique_time_windows"]
        complete = sum(r["complete_condition"] for r in conditions if r["variant"] == variant and r["channel"] == "Fz")
        comparable = sum(len(r["included_participants"]) for r in results["matched_comparisons"] if r["variant"] == variant and r["channel"] == "Fz")
        lines.append(f"| {variant} | {kept} ({kept / 972:.1%}) | {complete} | {comparable} |")
    lines += ["", "Pełny warunek wymaga obu bloków, każdy z minimum 9/18 okien. Brak wyniku "
              "oznacza `insufficient_clean_data`, nie zerową odpowiedź. Wszystkie trzy warianty "
              "ustalono przed ponownym pomiarem; podstawowy to `primary`.", "",
              "## Pokrycie wariantu podstawowego", "",
              "W komórce: zachowane okna / 36 i liczba dostępnych bloków / 2.", "",
              "| Osoba | Zadanie | 20,48 Hz | 40,96 Hz | 81,92 Hz |", "| --- | --- | --- | --- | --- |"]
    for person in results["participants"]:
        for load in ("no", "low", "high"):
            cells = []
            for rate in rates:
                r = next(r for r in conditions if r["variant"] == "primary" and r["participant_id"] == person
                         and r["load"] == load and r["rate_hz"] == rate and r["channel"] == "Fz")
                cells.append(f"{r['valid_windows']}/36; {r['available_blocks']}/2")
            lines.append(f"| {person} | {load} | " + " | ".join(cells) + " |")
    lines += ["", "## Odpowiedź EEG i porównywalność", "", "![Wszystkie warianty](snr_all_variants.png)", "",
              "Brakujące punkty nie są interpolowane. Linie przedstawiają kompletne pojedyncze warunki; "
              "porównanie wszystkich temp wymaga wspólnego zestawu osób i warunków.", "",
              "| Wariant | Zadanie | Wspólne osoby | SNR przed → po, kolejno 20,48 / 40,96 / 81,92 Hz |",
              "| --- | --- | --- | --- |"]
    for item in results["matched_comparisons"]:
        if item["channel"] != "Fz":
            continue
        entries = []
        for rate in rates:
            before = next(v["equal_person_mean_snr_db"] for v in item["values"] if v["variant"] == "original_all" and v["rate_hz"] == rate)
            after = next(v["equal_person_mean_snr_db"] for v in item["values"] if v["variant"] == item["variant"] and v["rate_hz"] == rate)
            entries.append("brak" if before is None else f"{before:.2f} → {after:.2f}")
        lines.append(f"| {item['variant']} | {item['load']} | {', '.join(item['included_participants']) or 'brak'} | {' / '.join(entries)} |")
    lines += ["", "Moce są uśredniane najpierw w bloku, potem między dwoma blokami z równą wagą. "
              "Powyższa średnia opisowa SNR daje każdej osobie równą wagę. FCz, wszystkie braki "
              "oraz wartości blokowe i warunkowe zapisano w `results.json`.", "",
              "Sam wzrost SNR nie potwierdza poprawy jakości. Różnice dostępności między progami "
              "pokazują wrażliwość na procedurę. Przegląd nie daje niezależnych etykiet artefaktów.", "",
              "## Weryfikacja i granice", "",
              f"Odtworzono {results['oracle']['compared_channel_blocks']} pomiarów blok × kanał z pilotażu. "
              f"Maksymalna różnica SNR: {results['oracle']['max_abs_snr_difference_db']:.3g} dB. "
              "Testy pokrywają zachowanie próbek, fazy, wag, progów, błędów źródła i zamrożenia. "
              "Szczegóły: `verification.json`, `test_verification.json`, `visual_review.json`.", "",
              f"Analiza: {results['execution']['seconds']:.1f} s, szczytowa pamięć procesu "
              f"{results['execution']['peak_rss_mib']:.0f} MiB; audyt: {summary['execution']['seconds']:.1f} s "
              f"i {summary['execution']['peak_rss_mib']:.0f} MiB. Czas przeglądu i testów jest osobny.", "",
              "Poprawność narzędzia: testy i kontrola odtworzenia zaliczone. Dostępność danych: "
              "osobno w tabelach; nie obniżamy wymaganego pokrycia, gdy warunek odpada. "
              "Ograniczenia: trzy obejrzane już osoby development, progi inżynierskie, brak walidacji "
              "etykiet zakłóceń, brak gwarancji wykrycia zakłóceń mięśniowych/sieciowych, nieznany "
              "indywidualny SPL i faza akustyczna. 81,92 Hz pozostaje wyłącznie pomiarem EEG. "
              "Nie ma wniosków populacyjnych, promocji modelu ani zamknięcia P-12/P-05C.", "",
              "Następny krok: osobno ustalić, czy pokrycie wystarcza do protokołu porównania modeli; "
              "zmiana długości okien, progów lub doboru osób wymaga nowej rewizji.", "",
              "## Odtworzenie", "", "Wymagany istniejący cache fp05–fp07; brak pobierania w runnerze. "
              "Nowe wykonanie kierować do nowego pustego katalogu, nigdy do zamrożonego raportu.", "",
              "```sh", "python -m pip install -r tools/public_eeg_benchmarks/requirements-assr2.txt",
              "python -m tools.public_eeg_benchmarks.run_assr2_qc audit --data /path/to/cache --output /path/to/new-run",
              "# Obejrzyj QC_AUDIT.md i wypełnij visual_review.json (status reviewed, reviewed_files, notes).",
              "python -m tools.public_eeg_benchmarks.run_assr2_qc freeze --data /path/to/cache --output /path/to/new-run",
              "python -m tools.public_eeg_benchmarks.run_assr2_qc analyze --data /path/to/cache --output /path/to/new-run",
              "```", "", "`freeze` uruchamia komplet testów Python i odmawia przy błędach/pominięciach. "
              "`analyze` weryfikuje konfigurację, kod, źródła i maski. Zmiana wymaga nowej rewizji.", "",
              "[Audyt bez wyników ASSR](QC_AUDIT.md) · [pierwotny pilotaż](../assr2_pilot/README.md) · "
              "[plan implementacji](../../../P12_ASSR2_QC_IMPLEMENTATION_PLAN.md)", ""]
    (output / "README.md").write_text("\n".join(lines))
