# Odtworzenie audytu skali wejścia Lenaig2026

[Plan](../../P12_LENAIG_INPUT_SCALE_AUDIT_PLAN.md),
[wynik](lenaig_input_scale_audit_v1/README.md),
[prosta interpretacja](LENAIG_INPUT_SCALE_INTERPRETATION.md).

Audyt rekonstruuje frontend słuchowy niezależnie od pętli Rust i porównuje
go z zapisanymi wejściami neuronów. Nie uruchamia symulatora NMM ani nie
otwiera EEG. Nie zmienia jednostek lub parametrów obecnego modelu.

## Środowisko i pliki

Python z poprzednich etapów (`requirements-assr2.txt` i
`requirements-source-inspection.txt`). W zapisanym wykonaniu użyto
`/tmp/nmm-p12-venv/bin/python`. Wersje bibliotek są w `design_seal.json`.
Dokładne powtórzenie liczb jest sprawdzane w tym samym środowisku macOS
ARM64; na innych platformach ostatnie bity mogą się różnić.

Potrzebne są zachowane wyniki wcześniejszych etapów i trzy cache:

- `~/Library/Caches/nmm/p12_lenaig_calibration_sensitivity_v1`: przygotowane
  kanały audio, wejścia i odpowiedzi NMM oraz zapisany replay.
- `~/Library/Caches/nmm/p12_lenaig_audio_v1`: oryginalne pliki źródłowe.
- `~/Library/Caches/nmm/p12_lenaig_source_v1`: nagłówki archiwum.

Weryfikator sprawdza także wcześniejszą kwalifikację i wskazane przez nią
zachowane źródła. Szczegóły: [odtworzenie poprzedniego audytu](LENAIG_READOUT_AUDIT_REPRODUCTION.md).
Weryfikacja jest offline, bez automatycznego pobierania brakujących danych.

## Testy

```sh
/tmp/nmm-p12-venv/bin/python -m unittest tests.public_eeg_benchmarks.test_lenaig_input_scale
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests
```

20 nowych testów: ciśnienie RMS i peak, czynnik sqrt(2), +10 dB,
interpolacja profilu w log-częstotliwości, kontrolny ton i energia poza
pasmem, gammatone względem bezpośredniej rekurencji i amplitudy tonu,
FIR względem pełnego splotu, długość i czas, średnia po kanałach,
znoszenie faz, obcięcia FIR, kompresja, okno, niezgodne wejścia,
kompletność panelu i ochrona artefaktów. Cały zestaw: 306 testów Python.
Brak zmian w kodzie produkcyjnym Rust i zależnościach.

## Weryfikacja wyniku

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_lenaig_input_scale verify \
  --output benchmarks/p12/lenaig_input_scale_audit_v1
```

Odtwarzany jest audyt wcześniejszy, a potem frontend dla ośmiu kanałów
audio. Współdzielenie jednostkowych obwiedni między dodatnimi profilami
wzmocnień jest możliwe dzięki zachowaniu skali; sprawdzają to porównania
z 72 zapisanymi przebiegami. Każdy wynik musi być zgodny z Rust z ustaloną
przed obliczeniami tolerancją `rtol=1e-9, atol=1e-12`. Wirtualne poziomy
Welcha mają tolerancję 1e-8 dB. Odtworzenie całego audytu w Pythonie musi
dawać identyczne zapisane cechy i podsumowanie.

## Nowy wynik w osobnym katalogu

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_lenaig_input_scale run \
  --output /tmp/lenaig_input_scale_repeat
```

Katalog nie może już istnieć ani nakładać się na źródła, cache lub stare
wyniki. Opcjonalne argumenty `--model-cache`, `--source-cache` i
`--header-cache` wskazują inne lokalizacje trzech cache. Nowy cache ani
binarka Rust nie są potrzebne. Po obliczeniach runner sam odtwarza wszystko.

Artefakty:

- `unit_contract.json`: jawne jednostki i równania obecnej ścieżki;
  dokumentacja diagnostyczna, bez zmiany produkcyjnego kontraktu modelu.
- `input_scale_features.json`: wszystkie warunki i 2304 zestawy statystyk
  kanałowych, porównanie z Rust, poziomy, kompresja, fazy i 48 kontroli skali.
- `summary.json`, `README.md`: wnioski i warunki dalszej pracy.
- `design_seal.json`, `result_seal.json`, `verification.json`: hashe kodu,
  protokołu, wcześniejszych artefaktów, czas i kontrola odtworzenia.

Nie zmieniaj zamrożonych plików ani hashów w celu uzyskania innego wyniku.
Nowe założenia wymagają osobnej rewizji. Zgodność numeryczna nie zatwierdza
skali pobudzenia neuronów u ludzi i nie zastępuje kalibracji odtwarzania.
