# Odtworzenie sprawdzianu gain na bodźcach KV2TM

Plan: [P12_KV2TM_GAIN_SCREEN_PLAN.md](../../P12_KV2TM_GAIN_SCREEN_PLAN.md).
Wyniki: [kv2tm_gain_screen_v1/INTERPRETATION.md](kv2tm_gain_screen_v1/INTERPRETATION.md).

Eksperyment używa wyłącznie wcześniej zapisanych wejść modelu i czystych
odpowiedzi referencyjnych. Nie czyta EEG i nie wymaga kontaktu z autorami.
594 trajektorie obejmują pełny replay; limit wynosi 1000, 15 minut wywołań
symulacji bez kompilacji oraz 512 MiB nowego cache.

## Środowisko i testy

Uruchamiać z katalogu głównego repozytorium. Użyty lokalnie interpreter:
`/tmp/nmm-p12-venv/bin/python`. Potrzebne NumPy, SciPy i Matplotlib
(pozostałe zależności EEG nie są wykorzystywane).

```sh
cargo check --offline --locked --bin p12_kv2tm_gain_bridge
cargo build --offline --locked --release --bin p12_kv2tm_gain_bridge
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests/public_eeg_benchmarks -p test_kv2tm_gain_screen.py -v
```

Bridge należy skompilować przed testami, aby kontrola jego zabezpieczeń
nie została pominięta. Testy odrzucania żądań nie uruchamiają trajektorii.

## Weryfikacja istniejącego wyniku — bez nowych symulacji

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_kv2tm_gain_screen verify
```

Polecenie sprawdza pieczęcie kodu, planu, wejść, wyników i wcześniejszych
eksperymentów, porównuje E/I/E−I z replay, odtwarza 33 historyczne odpowiedzi
gain=4 i ponownie wylicza cechy, walidację pominiętych głębokości oraz decyzję.
Wymaga zachowanego nowego cache:
`~/Library/Caches/nmm/p12_kv2tm_gain_screen_v1`.
Do tej weryfikacji nie potrzeba już starego cache ani plików EEG.

## Nowy eksperyment

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_kv2tm_gain_screen run
```

Domyślne wyniki trafiają do `benchmarks/p12/kv2tm_gain_screen_v1`.
Polecenie odmawia nadpisania istniejących katalogów. Pierwsze uruchomienie
wymaga starego cache `~/Library/Caches/nmm/p12_kv2tm_v1` (podkatalogi
`audio` i `model`); sprawdza jego zgodność z manifestami zapisanymi w repo.
Alternatywne ścieżki: `--output`, `--cache`, `--source-cache`.
Każde nowe wykonanie należy traktować jako dodatkowy koszt eksperymentu,
a nie jako część bezkosztowej weryfikacji istniejących plików.

Współdzielenie odpowiedzi niemodulowanego ucha jest poprawne wyłącznie
dla tego deterministycznego eksperymentu z `noise_std=0`. Gain i ustawienia
produkcyjne pozostają bez zmian. Proste modele dopasowują się do odpowiedzi
symulowanego NMM; wynik nie jest porównaniem z mózgiem człowieka.
