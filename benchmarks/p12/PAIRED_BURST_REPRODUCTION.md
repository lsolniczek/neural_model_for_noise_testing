# Odtworzenie sprawdzianu par krótkich szumów

[Plan](../../P12_PAIRED_BURST_IMPLEMENTATION_PLAN.md) opisuje całą siatkę,
pomiar i kryteria. Wynik będzie zapisany w
`benchmarks/p12/paired_burst_v1/INTERPRETATION.md`.

Z katalogu głównego repo, z NumPy/SciPy/Matplotlib i przypiętym Rust:

```sh
cargo check --offline --locked --bin p12_paired_burst_bridge
cargo build --offline --locked --release --bin p12_paired_burst_bridge
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests/public_eeg_benchmarks -p test_paired_burst.py -v
```

Bridge należy zbudować przed testami jego odmów. Ich przypadki mają wykonać
zero trajektorii; właściwe kontrole produkcyjne są w budżecie eksperymentu.
Nie są potrzebne MNE, EEG, sieć ani kontakt z autorami.

Pierwsze wykonanie, wyłącznie do nowych katalogów:

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_paired_burst run
```

Domyślny cache: `~/Library/Caches/nmm/p12_paired_burst_v1`. Można wskazać
inne, nieistniejące `--output` i `--cache`. Wszystkie bodźce, także drugiej
realizacji, są generowane i zamrażane przed pierwszą trajektorią.
Development/kontrole/replay kosztują 80 trajektorii. Confirmation dokłada
72 tylko po przejściu bramki; maks. planowany koszt 152, cap 200 wraz
z nieudanymi rezerwacjami. Limit obliczeń bez kompilacji 300 s; cache 512 MiB.
Runner nie ponawia nieudanego wykonania ani nie nadpisuje dawnych wyników.

Ponowna weryfikacja istniejącego wyniku bez nowych symulacji:

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_paired_burst verify
```

Wymaga zachowanego cache. Sprawdza hashe, dokładny replay frontendu/stanu,
zgodność z produkcją, rozbieg, kompletność rezerwacji i odtwarza wszystkie
foldy, pomiary i decyzję. Osobna weryfikacja jest zapisywana w dokumentacji
walidacji; czas eksperymentu w `resource_usage.json` obejmuje tworzenie audio,
wywołania bridge, analizy i raport, z wyłączeniem kompilacji i późniejszego
osobnego procesu `verify`.

Wynik negatywny jest ukończonym eksperymentem. Dodatni kwalifikuje jedynie
projekt do osobnego testu z zakłóceniami. Gain produkcyjny pozostaje 4;
nie otwieramy EEG ani holdoutów i nie utożsamiamy E−I z P50/N100.
