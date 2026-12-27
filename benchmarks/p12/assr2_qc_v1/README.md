# ASSR2 — kontrola jakości trzech osób

Rewizja `assr2_qc_v1`, 2026-09-22. Wynik opisowy development, bez testowania przewagi modelu i bez otwierania holdoutu.

## Wynik procedury

Sprawdzono 54 fizyczne bloki: 972 różne okna czasu, mierzone w dwóch kanałach (1944 pomiary kanałowe). Odrzucenia obejmują Fz i FCz razem. Filtry służą detekcji; pomiar korzysta z zachowanych oryginalnych próbek.

| Wariant | Okna zachowane / 972 | Pełne warunki / 27 | Komplet trzech temp (osoba × zadanie) / 9 |
| --- | ---: | ---: | ---: |
| strict | 690 (71.0%) | 18 | 3 |
| primary | 774 (79.6%) | 23 | 6 |
| lenient | 857 (88.2%) | 25 | 7 |

Pełny warunek wymaga obu bloków, każdy z minimum 9/18 okien. Brak wyniku oznacza `insufficient_clean_data`, nie zerową odpowiedź. Wszystkie trzy warianty ustalono przed ponownym pomiarem; podstawowy to `primary`.

## Pokrycie wariantu podstawowego

W komórce: zachowane okna / 36 i liczba dostępnych bloków / 2.

| Osoba | Zadanie | 20,48 Hz | 40,96 Hz | 81,92 Hz |
| --- | --- | --- | --- | --- |
| fp05 | no | 21/36; 2/2 | 31/36; 2/2 | 30/36; 2/2 |
| fp05 | low | 35/36; 2/2 | 34/36; 2/2 | 22/36; 1/2 |
| fp05 | high | 29/36; 2/2 | 36/36; 2/2 | 30/36; 2/2 |
| fp06 | no | 18/36; 1/2 | 36/36; 2/2 | 36/36; 2/2 |
| fp06 | low | 36/36; 2/2 | 36/36; 2/2 | 36/36; 2/2 |
| fp06 | high | 36/36; 2/2 | 36/36; 2/2 | 36/36; 2/2 |
| fp07 | no | 22/36; 2/2 | 19/36; 1/2 | 11/36; 1/2 |
| fp07 | low | 21/36; 2/2 | 24/36; 2/2 | 28/36; 2/2 |
| fp07 | high | 29/36; 2/2 | 22/36; 2/2 | 24/36; 2/2 |

## Odpowiedź EEG i porównywalność

![Wszystkie warianty](snr_all_variants.png)

Brakujące punkty nie są interpolowane. Linie przedstawiają kompletne pojedyncze warunki; porównanie wszystkich temp wymaga wspólnego zestawu osób i warunków.

| Wariant | Zadanie | Wspólne osoby | SNR przed → po, kolejno 20,48 / 40,96 / 81,92 Hz |
| --- | --- | --- | --- |
| strict | no | brak | brak / brak / brak |
| strict | low | fp06 | 0.51 → 0.64 / 3.11 → 3.33 / 1.72 → 1.72 |
| strict | high | fp05, fp06 | 0.53 → 0.35 / 5.67 → 5.67 / 1.05 → 1.38 |
| primary | no | fp05 | 0.66 → 0.40 / 7.82 → 8.23 / 3.77 → 2.85 |
| primary | low | fp06, fp07 | 0.20 → -0.05 / 3.62 → 3.58 / 2.60 → 2.49 |
| primary | high | fp05, fp06, fp07 | 0.59 → 0.33 / 4.86 → 5.28 / 1.36 → 0.76 |
| lenient | no | fp05, fp07 | 0.47 → 0.65 / 6.15 → 5.77 / 2.64 → 2.35 |
| lenient | low | fp06, fp07 | 0.20 → 0.27 / 3.62 → 3.52 / 2.60 → 2.35 |
| lenient | high | fp05, fp06, fp07 | 0.59 → 0.55 / 4.86 → 5.26 / 1.36 → 1.35 |

Moce są uśredniane najpierw w bloku, potem między dwoma blokami z równą wagą. Powyższa średnia opisowa SNR daje każdej osobie równą wagę. FCz, wszystkie braki oraz wartości blokowe i warunkowe zapisano w `results.json`.

Sam wzrost SNR nie potwierdza poprawy jakości. Różnice dostępności między progami pokazują wrażliwość na procedurę. Przegląd nie daje niezależnych etykiet artefaktów.

## Weryfikacja i granice

Odtworzono 108 pomiarów blok × kanał z pilotażu. Maksymalna różnica SNR: 3.11e-15 dB. Testy pokrywają zachowanie próbek, fazy, wag, progów, błędów źródła i zamrożenia. Szczegóły: `verification.json`, `test_verification.json`, `visual_review.json`.

Analiza: 2.5 s, szczytowa pamięć procesu 947 MiB; audyt: 11.7 s i 1496 MiB. Czas przeglądu i testów jest osobny.

Poprawność narzędzia: testy i kontrola odtworzenia zaliczone. Dostępność danych: osobno w tabelach; nie obniżamy wymaganego pokrycia, gdy warunek odpada. Ograniczenia: trzy obejrzane już osoby development, progi inżynierskie, brak walidacji etykiet zakłóceń, brak gwarancji wykrycia zakłóceń mięśniowych/sieciowych, nieznany indywidualny SPL i faza akustyczna. 81,92 Hz pozostaje wyłącznie pomiarem EEG. Nie ma wniosków populacyjnych, promocji modelu ani zamknięcia P-12/P-05C.

Następny krok: osobno ustalić, czy pokrycie wystarcza do protokołu porównania modeli; zmiana długości okien, progów lub doboru osób wymaga nowej rewizji.

## Odtworzenie

Wymagany istniejący cache fp05–fp07; brak pobierania w runnerze. Nowe wykonanie kierować do nowego pustego katalogu, nigdy do zamrożonego raportu.

```sh
python -m pip install -r tools/public_eeg_benchmarks/requirements-assr2.txt
python -m tools.public_eeg_benchmarks.run_assr2_qc audit --data /path/to/cache --output /path/to/new-run
# Obejrzyj QC_AUDIT.md i wypełnij visual_review.json (status reviewed, reviewed_files, notes).
python -m tools.public_eeg_benchmarks.run_assr2_qc freeze --data /path/to/cache --output /path/to/new-run
python -m tools.public_eeg_benchmarks.run_assr2_qc analyze --data /path/to/cache --output /path/to/new-run
```

`freeze` uruchamia komplet testów Python i odmawia przy błędach/pominięciach. `analyze` weryfikuje konfigurację, kod, źródła i maski. Zmiana wymaga nowej rewizji.

[Audyt bez wyników ASSR](QC_AUDIT.md) · [pierwotny pilotaż](../assr2_pilot/README.md) · [plan implementacji](../../../P12_ASSR2_QC_IMPLEMENTATION_PLAN.md)
