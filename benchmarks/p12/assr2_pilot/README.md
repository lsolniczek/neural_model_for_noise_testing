# ASSR2 — wynik pilotażu P-12/P-05C

**Pilotaż techniczny zakończony. Zbiór nadaje się do dalszych prac nad pomiarem mocy ASSR; nie jest jeszcze zakwalifikowany do końcowej walidacji modelu.**

Wybrano fp05, fp06 i fp07 według kolejności identyfikatorów, przed analizą EEG. Te osoby mają rolę development i są wyłączone z przyszłego testu końcowego. Nie zastępowano osób po obejrzeniu sygnału.

## Najważniejsze ustalenia

- Wszystkie 54 bloki mają zgodną sekwencję temp i zdarzeń w BDF oraz logach. Są kompletne dane Fz i FCz względem Nz, z próbkowaniem 2048 Hz.
- We wszystkich dziewięciu kombinacjach osoba × zadanie wzrokowe największy stosunek sygnału do sąsiedniego tła występuje przy 40,96 Hz (Fz). To opis tej próby, nie test istotności ani dowód korzyści dla użytkownika.
- Początek sygnału audio w kanale Status jest opóźniony względem znacznika programu o **138.67–148.44 ms**. Analiza używa zarejestrowanego zbocza audio. Różnica między detektorami lewym i prawym dochodzi do 1.95 ms.
- Każdy detektor daje jedno zbocze początku na blok. Nie ma tutaj pomiaru faz poszczególnych cykli ani akustycznego sygnału przy uchu. Absolutna faza/opóźnienie akustyczne pozostają nieznane.
- **636/1944 okien kanałowych (32.7%)** przekracza opisowy próg 150 µV peak-to-peak. Nie odrzucano ich po obejrzeniu wyniku. Brak odrzuceń za płaski sygnał, clipping lub niepełność. To 108 pomiarów blok × kanał, a nie 108 niezależnych eksperymentów.
- Indywidualne ustawienia gain/próg słuchu nie występują w sprawdzonych plikach źródłowych. Kształt bodźca odtworzono z kodu autorów, ale poziom modelowy −30,2 dB RMS jest umowny. Nie odpowiada zweryfikowanemu SPL danej osoby.

## EEG — wszystkie warunki, bez wybierania najlepszego wyniku

Wartości to SNR w dB, Fz względem Nz. Dwa bloki na osobę i warunek; najpierw uśredniono moce sygnału i tła, potem obliczono ich stosunek. FCz i wszystkie pomiary blokowe znajdują się w `results.json`.

| Zadanie wzrokowe | Tempo [Hz] | fp05 | fp06 | fp07 |
| --- | ---: | ---: | ---: | ---: |
| Bez zadania wzrokowego | 20.48 | 0.66 | 2.06 | 0.29 |
| Bez zadania wzrokowego | 40.96 | 7.82 | 4.74 | 4.49 |
| Bez zadania wzrokowego | 81.92 | 3.77 | 1.00 | 1.51 |
| Łatwe zadanie wzrokowe | 20.48 | 2.15 | 0.51 | -0.11 |
| Łatwe zadanie wzrokowe | 40.96 | 7.33 | 3.11 | 4.13 |
| Łatwe zadanie wzrokowe | 81.92 | 2.86 | 1.72 | 3.48 |
| Trudne zadanie wzrokowe | 20.48 | 1.21 | -0.14 | 0.69 |
| Trudne zadanie wzrokowe | 40.96 | 7.62 | 3.71 | 3.25 |
| Trudne zadanie wzrokowe | 81.92 | 1.64 | 0.46 | 1.97 |

![Opisowe wyniki EEG](eeg_snr.png)

## Test modelu

Rekonstrukcja nośnej 500 Hz i pełnej modulacji amplitudy pochodzi z publicznego kodu autorów: 140 s przy 44,1 kHz, fade 10 ms, normalizacja RMS całego bodźca. Następnie resampling 160/147 i pierwsze 20 s do modelu. Wszystkie trzy tempa zachowano dokładnie. Polaryzacja nośnej z logów jest zapisana; inwersja nie zmienia obwiedni, więc test inżynierski używa jednej polaryzacji.

Dwa obsługiwane tempa przeszły rzeczywisty frontend P-03/P-15 i dynamikę P-04. Dodano akustyczny i liniowy punkt odniesienia. Parametry i seed nie były dopasowywane do EEG. P-05 zwraca `available` dla obu temp. Dwie repliki modelowe nie wystarczają do statystyk między próbami: ITPC pozostaje `null`, status `insufficient_independent_trials`.

81,92 Hz oceniono wyłącznie w surowym EEG. Nie poszerzano zakresu modelu ani filtra. Dwa dostępne warunki akustyczne oraz nieznana skala fizyczna nie pozwalają obecnie rozstrzygnąć przewagi swobodnie kalibrowanych modeli. Nie zestawiamy liczbowo SNR P-05 z EEG: używają różnych okien i estymatorów.

## Metoda i granice wnioskowania

- Analiza od 2 do 114,5 s po zboczu audio: 18 niepokrywających się okien po 6,25 s. Okno Hann, detrend liniowy, dokładne koszyki 20,48/40,96/81,92 Hz; tło: 16 koszyków oddalonych o 3–10 koszyków po obu stronach celu.
- Jest to podstawowy pomiar surowych danych, bez ICA, ręcznej selekcji epok czy dopasowywania progów do odpowiedzi. Nie jest replikacją pełnego preprocessingu autorów. Duże amplitudy wymagają osobnego, zamrożonego protokołu kontroli artefaktów przed większą analizą.
- Krótkie okna są fragmentami tych samych bloków. Nie liczono populacyjnych CI, p-values ani ITPC z okien udających niezależne próby. Stabilność fazy wewnątrz bloku jest wyłącznie opisowa i dostępna przy SNR ≥ 6 dB.
- Protokół zapisano przed nową analizą EEG. Brak gain wykryty w metadanych odnotowano przed odczytem wyników w osobnym aneksie, zachowując oryginalny hash protokołu. To retrospektywny pilotaż, nie prospektywna prerejestracja.

## Koszt i weryfikacja

- Transfer wybranych członków archiwum: 282.2 MB. Wybrane pliki zweryfikowano przez CRC32 z katalogu ZIP i zapisano lokalne SHA256. Nie pobierano całego archiwum, więc jego globalnego MD5 nie zweryfikowano.
- Analiza EEG: 21.2 s; test modelu w release: 1.22 s. To czas obliczeń w tym środowisku, bez pobierania, instalacji i przygotowania narzędzi.
- 103 testy Python, w tym 14 nowych testów pilotażu; test integracyjny istniejącego mostu P-12; identyczny wynik dwóch uruchomień nowego mostu; odrzucenie błędnego hasha audio i nieobsługiwanego tempa. Szczegóły i hashe: `verification.json` oraz `model_run_verification.json`.

## Co jest potrzebne dalej

1. Zamrozić i sprawdzić kontrolę artefaktów na tych danych development; nie zmieniać tej procedury na przyszłym holdoucie.
2. Uzupełnić metadane poziomu i ustalić, do jakich pomiarów wystarczają zbocza audio. Bez tego ograniczyć twierdzenia do względnej mocy, bez absolutnej fazy/SPL.
3. Uzasadnić biologicznie i technicznie ewentualne 81,92 Hz albo wybrać dodatkowy zbiór z większą liczbą warunków w obecnym zakresie. Sprawdzić rozróżnialność modeli przed kolejną analizą EEG.
4. Dopiero potem zaplanować większy zbiór development i oddzielny, zamknięty test. Sam ten pilotaż nie zamyka P-12/P-05C.

Holdout ds005048 pozostaje zamknięty. Runtime, scoring, P-10 i warunki promocji bez zmian.

## Pliki i odtworzenie

Źródło: [ASSR2 v1, CC BY 4.0](https://doi.org/10.17045/sthlmuni.12582002.v1), Wiens i Szychowska. [Przegląd danych](../DATASET_SEARCH_2026-09-21.md).

`protocol.json`, `protocol_freeze.json`, `metadata_amendment.json` zapisują ustalenia. `results.json` zawiera pełny audyt i pomiary; `audio_manifest.json` oraz `model_descriptors.json` dokumentują rekonstrukcję i model. Pliki BDF znajdują się poza repozytorium w lokalnym cache.

Z katalogu repozytorium, w środowisku Python z `requirements-assr2.txt`:

```bash
python -m pip install -r tools/public_eeg_benchmarks/requirements-assr2.txt
ASSR2_DATA=/Users/lukasz/Library/Caches/nmm/assr2_pilot_v1
ASSR2_OUTPUT=/tmp/nmm-assr2-reproduction
python tools/public_eeg_benchmarks/fetch_assr2_pilot.py --protocol benchmarks/p12/assr2_pilot/protocol.json --output "$ASSR2_DATA"
python tools/public_eeg_benchmarks/assr2_pilot.py prepare-audio --protocol benchmarks/p12/assr2_pilot/protocol.json --data "$ASSR2_DATA" --output "$ASSR2_OUTPUT"
cargo run --locked --release --bin p12_assr2_pilot_bridge -- --protocol benchmarks/p12/assr2_pilot/protocol.json --audio-manifest "$ASSR2_DATA/audio_manifest.json" --output "$ASSR2_OUTPUT/model_descriptors.json"
python tools/public_eeg_benchmarks/assr2_pilot.py analyze --protocol benchmarks/p12/assr2_pilot/protocol.json --data "$ASSR2_DATA" --output "$ASSR2_OUTPUT"
python tools/public_eeg_benchmarks/report_assr2_pilot.py --results benchmarks/p12/assr2_pilot/results.json
```
