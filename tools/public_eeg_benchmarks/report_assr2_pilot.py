"""Render the descriptive ASSR2 pilot report without fitting or selecting data."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    root = args.results.parent
    result = json.loads(args.results.read_text())
    protocol = json.loads((root / "protocol.json").read_text())
    model = json.loads((root / "model_descriptors.json").read_text())
    model_run = json.loads((root / "model_run_verification.json").read_text())
    rows = result["condition_summary"]
    people = protocol["participants"]
    rates = protocol["rates_hz"]
    labels = {"no": "Bez zadania wzrokowego", "low": "Łatwe zadanie wzrokowe", "high": "Trudne zadanie wzrokowe"}
    colors = ["#1765ad", "#b44d15", "#258050"]
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 4.4), sharey=True)
    fig.suptitle("ASSR2: pilotaż EEG na trzech osobach", fontsize=16, y=0.98)
    for ax, (load, label) in zip(axes, labels.items()):
        for person, color in zip(people, colors):
            selected = [next(r for r in rows if r["participant_id"] == person and r["channel"] == "Fz"
                             and r["load"] == load and r["rate_hz"] == rate) for rate in rates]
            ax.plot(rates, [r["snr_db"] for r in selected], marker="o", color=color, label=person)
        ax.set_title(label, fontsize=10)
        ax.axhline(0, color="#888888", linewidth=0.8, linestyle="--")
        ax.set_xticks(rates, ["20,48", "40,96", "81,92*"])
        ax.set_xlabel("Tempo modulacji [Hz]")
        ax.grid(axis="y", alpha=0.2)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Sygnał względem sąsiedniego tła [dB]")
    axes[-1].legend(frameon=False)
    fig.text(0.05, 0.04, "Fz względem Nz. Każdy punkt: dwa bloki jednej osoby. Wynik opisowy; bez wnioskowania o populacji.\n"
             "*81,92 Hz zmierzono w EEG; obecny model nie został oceniony przy tym tempie.", fontsize=9)
    fig.tight_layout(rect=[0, 0.16, 1, 0.94])
    fig.savefig(root / "eeg_snr.png", dpi=180)
    fig.savefig(root / "eeg_snr.svg")
    plt.close(fig)

    lines = ["# ASSR2 — wynik pilotażu P-12/P-05C", "",
             "**Pilotaż techniczny zakończony. Zbiór nadaje się do dalszych prac nad pomiarem mocy ASSR; "
             "nie jest jeszcze zakwalifikowany do końcowej walidacji modelu.**", "",
             "Wybrano fp05, fp06 i fp07 według kolejności identyfikatorów, przed analizą EEG. "
             "Te osoby mają rolę development i są wyłączone z przyszłego testu końcowego. "
             "Nie zastępowano osób po obejrzeniu sygnału.", "",
             "## Najważniejsze ustalenia", "",
             "- Wszystkie 54 bloki mają zgodną sekwencję temp i zdarzeń w BDF oraz logach. "
             "Są kompletne dane Fz i FCz względem Nz, z próbkowaniem 2048 Hz.",
             "- We wszystkich dziewięciu kombinacjach osoba × zadanie wzrokowe największy "
             "stosunek sygnału do sąsiedniego tła występuje przy 40,96 Hz (Fz). "
             "To opis tej próby, nie test istotności ani dowód korzyści dla użytkownika."]
    delays = [b["audio_delay_ms"] for s in result["subjects"] for b in s["blocks"]]
    skew = max(abs(b["audio_left_sample"] - b["audio_right_sample"]) / s["sample_rate_hz"] * 1000
               for s in result["subjects"] for b in s["blocks"])
    flagged = sum(r.get("large_amplitude_flag_windows", 0) for r in result["measurements"])
    windows = sum(r.get("valid_windows", 0) for r in result["measurements"])
    lines += [f"- Początek sygnału audio w kanale Status jest opóźniony względem znacznika programu "
              f"o **{min(delays):.2f}–{max(delays):.2f} ms**. Analiza używa zarejestrowanego zbocza audio. "
              f"Różnica między detektorami lewym i prawym dochodzi do {skew:.2f} ms.",
              "- Każdy detektor daje jedno zbocze początku na blok. Nie ma tutaj pomiaru "
              "faz poszczególnych cykli ani akustycznego sygnału przy uchu. "
              "Absolutna faza/opóźnienie akustyczne pozostają nieznane.",
              f"- **{flagged}/{windows} okien kanałowych ({100 * flagged / windows:.1f}%)** "
              "przekracza opisowy próg 150 µV peak-to-peak. Nie odrzucano ich po obejrzeniu "
              "wyniku. Brak odrzuceń za płaski sygnał, clipping lub niepełność. "
              "To 108 pomiarów blok × kanał, a nie 108 niezależnych eksperymentów.",
              "- Indywidualne ustawienia gain/próg słuchu nie występują w sprawdzonych "
              "plikach źródłowych. Kształt bodźca odtworzono z kodu autorów, ale poziom "
              "modelowy −30,2 dB RMS jest umowny. Nie odpowiada zweryfikowanemu SPL danej osoby.", "",
              "## EEG — wszystkie warunki, bez wybierania najlepszego wyniku", "",
              "Wartości to SNR w dB, Fz względem Nz. Dwa bloki na osobę i warunek; "
              "najpierw uśredniono moce sygnału i tła, potem obliczono ich stosunek. "
              "FCz i wszystkie pomiary blokowe znajdują się w `results.json`.", "",
              "| Zadanie wzrokowe | Tempo [Hz] | fp05 | fp06 | fp07 |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for load, label in labels.items():
        for rate in rates:
            values = [next(r["snr_db"] for r in rows if r["participant_id"] == person and r["channel"] == "Fz"
                           and r["load"] == load and r["rate_hz"] == rate) for person in people]
            lines.append(f"| {label} | {rate:.2f} | " + " | ".join(f"{v:.2f}" for v in values) + " |")
    lines += ["", "![Opisowe wyniki EEG](eeg_snr.png)", "", "## Test modelu", "",
              "Rekonstrukcja nośnej 500 Hz i pełnej modulacji amplitudy pochodzi z publicznego "
              "kodu autorów: 140 s przy 44,1 kHz, fade 10 ms, normalizacja RMS całego bodźca. "
              "Następnie resampling 160/147 i pierwsze 20 s do modelu. Wszystkie trzy tempa "
              "zachowano dokładnie. Polaryzacja nośnej z logów jest zapisana; inwersja "
              "nie zmienia obwiedni, więc test inżynierski używa jednej polaryzacji.", "",
              "Dwa obsługiwane tempa przeszły rzeczywisty frontend P-03/P-15 i dynamikę P-04. "
              "Dodano akustyczny i liniowy punkt odniesienia. Parametry i seed nie były "
              "dopasowywane do EEG. P-05 zwraca `available` dla obu temp. Dwie repliki "
              "modelowe nie wystarczają do statystyk między próbami: ITPC pozostaje `null`, "
              "status `insufficient_independent_trials`.", "",
              "81,92 Hz oceniono wyłącznie w surowym EEG. Nie poszerzano zakresu modelu "
              "ani filtra. Dwa dostępne warunki akustyczne oraz nieznana skala fizyczna "
              "nie pozwalają obecnie rozstrzygnąć przewagi swobodnie kalibrowanych modeli. "
              "Nie zestawiamy liczbowo SNR P-05 z EEG: używają różnych okien i estymatorów.", "",
              "## Metoda i granice wnioskowania", "",
              "- Analiza od 2 do 114,5 s po zboczu audio: 18 niepokrywających się okien "
              "po 6,25 s. Okno Hann, detrend liniowy, dokładne koszyki 20,48/40,96/81,92 Hz; "
              "tło: 16 koszyków oddalonych o 3–10 koszyków po obu stronach celu.",
              "- Jest to podstawowy pomiar surowych danych, bez ICA, ręcznej selekcji "
              "epok czy dopasowywania progów do odpowiedzi. Nie jest replikacją pełnego "
              "preprocessingu autorów. Duże amplitudy wymagają osobnego, zamrożonego "
              "protokołu kontroli artefaktów przed większą analizą.",
              "- Krótkie okna są fragmentami tych samych bloków. Nie liczono populacyjnych "
              "CI, p-values ani ITPC z okien udających niezależne próby. Stabilność fazy "
              "wewnątrz bloku jest wyłącznie opisowa i dostępna przy SNR ≥ 6 dB.",
              "- Protokół zapisano przed nową analizą EEG. Brak gain wykryty w metadanych "
              "odnotowano przed odczytem wyników w osobnym aneksie, zachowując oryginalny "
              "hash protokołu. To retrospektywny pilotaż, nie prospektywna prerejestracja.", "",
              "## Koszt i weryfikacja", "",
              f"- Transfer wybranych członków archiwum: {result['source_integrity']['http_range_bytes_this_run'] / 1e6:.1f} MB. "
              "Wybrane pliki zweryfikowano przez CRC32 z katalogu ZIP i zapisano lokalne SHA256. "
              "Nie pobierano całego archiwum, więc jego globalnego MD5 nie zweryfikowano.",
              f"- Analiza EEG: {result['analysis_seconds']:.1f} s; test modelu w release: "
              f"{model_run['first_run_seconds']:.2f} s. To czas obliczeń w tym środowisku, "
              "bez pobierania, instalacji i przygotowania narzędzi.",
              "- 103 testy Python, w tym 14 nowych testów pilotażu; test integracyjny "
              "istniejącego mostu P-12; identyczny wynik dwóch uruchomień nowego mostu; "
              "odrzucenie błędnego hasha audio i nieobsługiwanego tempa. "
              "Szczegóły i hashe: `verification.json` oraz `model_run_verification.json`.", "",
              "## Co jest potrzebne dalej", "",
              "1. Zamrozić i sprawdzić kontrolę artefaktów na tych danych development; "
              "nie zmieniać tej procedury na przyszłym holdoucie.",
              "2. Uzupełnić metadane poziomu i ustalić, do jakich pomiarów wystarczają "
              "zbocza audio. Bez tego ograniczyć twierdzenia do względnej mocy, bez absolutnej fazy/SPL.",
              "3. Uzasadnić biologicznie i technicznie ewentualne 81,92 Hz albo wybrać "
              "dodatkowy zbiór z większą liczbą warunków w obecnym zakresie. "
              "Sprawdzić rozróżnialność modeli przed kolejną analizą EEG.",
              "4. Dopiero potem zaplanować większy zbiór development i oddzielny, "
              "zamknięty test. Sam ten pilotaż nie zamyka P-12/P-05C.", "",
              "Holdout ds005048 pozostaje zamknięty. Runtime, scoring, P-10 i warunki promocji bez zmian.", "",
              "## Pliki i odtworzenie", "",
              "Źródło: [ASSR2 v1, CC BY 4.0](https://doi.org/10.17045/sthlmuni.12582002.v1), "
              "Wiens i Szychowska. [Przegląd danych](../DATASET_SEARCH_2026-09-21.md).", "",
              "`protocol.json`, `protocol_freeze.json`, `metadata_amendment.json` zapisują "
              "ustalenia. `results.json` zawiera pełny audyt i pomiary; `audio_manifest.json` "
              "oraz `model_descriptors.json` dokumentują rekonstrukcję i model. "
              "Pliki BDF znajdują się poza repozytorium w lokalnym cache.", "",
              "Z katalogu repozytorium, w środowisku Python z `requirements-assr2.txt`:", "", "```bash",
              "python -m pip install -r tools/public_eeg_benchmarks/requirements-assr2.txt",
              "ASSR2_DATA=/Users/lukasz/Library/Caches/nmm/assr2_pilot_v1",
              "ASSR2_OUTPUT=/tmp/nmm-assr2-reproduction",
              "python tools/public_eeg_benchmarks/fetch_assr2_pilot.py --protocol benchmarks/p12/assr2_pilot/protocol.json --output \"$ASSR2_DATA\"",
              "python tools/public_eeg_benchmarks/assr2_pilot.py prepare-audio --protocol benchmarks/p12/assr2_pilot/protocol.json --data \"$ASSR2_DATA\" --output \"$ASSR2_OUTPUT\"",
              "cargo run --locked --release --bin p12_assr2_pilot_bridge -- --protocol benchmarks/p12/assr2_pilot/protocol.json --audio-manifest \"$ASSR2_DATA/audio_manifest.json\" --output \"$ASSR2_OUTPUT/model_descriptors.json\"",
              "python tools/public_eeg_benchmarks/assr2_pilot.py analyze --protocol benchmarks/p12/assr2_pilot/protocol.json --data \"$ASSR2_DATA\" --output \"$ASSR2_OUTPUT\"",
              "python tools/public_eeg_benchmarks/report_assr2_pilot.py --results benchmarks/p12/assr2_pilot/results.json", "```", ""]
    (root / "README.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
