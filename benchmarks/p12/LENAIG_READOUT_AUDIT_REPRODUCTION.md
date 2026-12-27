# Odtworzenie audytu odczytu Lenaig2026

[Plan](../../P12_LENAIG_READOUT_AUDIT_PLAN.md),
[wynik](lenaig_readout_audit_v1/README.md),
[prosta interpretacja](LENAIG_READOUT_AUDIT_INTERPRETATION.md).

Ten etap przelicza zapisane odpowiedzi, ich liniowe przybliżenia i testy
rozpoznawania modeli. Nie uruchamia binarki NMM ani nie otwiera ludzkiego EEG.
Nie zmienia fizycznej kwalifikacji źródła lub parametrów neuronów.

## Wymagania

Python ze środowiska poprzedniego etapu (`requirements-assr2.txt` oraz
`requirements-source-inspection.txt`), zachowane repozytorium z zamrożonym
kodem i wynikami oraz trzy lokalne cache:

- `~/Library/Caches/nmm/p12_lenaig_calibration_sensitivity_v1`: wejścia,
  czyste i zaszumione odpowiedzi NMM, pełny replay i przygotowane audio.
- `~/Library/Caches/nmm/p12_lenaig_audio_v1`: oryginalne pliki autorów.
- `~/Library/Caches/nmm/p12_lenaig_source_v1`: zachowane nagłówki archiwum.

Potrzebne są też zachowane źródła kwalifikacji wskazane w
[instrukcji poprzedniego etapu](LENAIG_CALIBRATION_SENSITIVITY_REPRODUCTION.md).
Weryfikacja jest offline. Nie pobiera brakujących danych automatycznie.
Dokładna zgodność liczb jest sprawdzana w zapisanym środowisku macOS ARM64;
inne wersje bibliotek/platformy mogą zmienić ostatnie bity liczb.

## Testy

```sh
/tmp/nmm-p12-venv/bin/python -m unittest tests.public_eeg_benchmarks.test_lenaig_readout_audit
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests
```

22 nowe testy: Jacobian względem różnic skończonych; dyskretyzacja względem
niezależnego ZOH; poprzedni stan i rekurencja; superpozycja i kompresja;
amplituda/faza 40/80; signed noise correction względem niezależnego wzoru
z iloczynów replik; zachowanie ujemnych oszacowań; wykluczenie osoby i obu
częstotliwości nośnej; wspólne losowania; korelacja szumu; remisy, pełność
bramek, ochrona plików i brak promocji po samym teście syntetycznym.
Pełny zestaw: 286 testów Python. Nie zmieniano Rust ani zależności.

## Weryfikacja zapisanego wyniku

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_lenaig_readout_audit verify \
  --output benchmarks/p12/lenaig_readout_audit_v1
```

Weryfikator sprawdza poprzedni etap, pliki źródłowe i 720 par wcześniej
zapisanych przebiegów, następnie od nowa wyprowadza przybliżenie liniowe,
przelicza 72 porównania przebiegów, 36 par cech i 144 diagnozy szumu.
Odtwarza wszystkie 18 paneli porównania (2 miary × 9 profili), każdy z 29
źródłami i 4 poziomami szumu. Wyniki muszą być identyczne z zapisanymi.

## Nowe wykonanie w osobnym katalogu

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_lenaig_readout_audit run \
  --output /tmp/lenaig_readout_audit_repeat
```

Katalog wyniku nie może wcześniej istnieć ani pokrywać się z katalogami
cache/źródeł. Skrypt zapisuje protokół, hashe kodu/planu i wcześniejszych
wyników przed obliczeniami. Po obliczeniach sam odtwarza i sprawdza całość.
Opcjonalne `--model-cache`, `--source-cache` i `--header-cache` zmieniają
odpowiednie lokalizacje podane wyżej. Nie jest potrzebny nowy cache.

`audit_features.json` zawiera wyprowadzenie liniowe, miary przebiegów,
cechy i diagnostykę szumu. `model_design.json` zawiera wszystkie macierze
pomyłek, MAE, remisy oraz przedziały Wilsona. `summary.json` i `README.md`
przedstawiają bramki, a `design_seal.json`, `result_seal.json` i
`verification.json` zapisują pochodzenie i odtwarzalność wyniku.

Nie zmieniaj zamrożonego kodu ani hashów, aby uzyskać inny wynik. Dalsze
badania wymagają osobnej rewizji z zachowaniem obecnych artefaktów. Wynik
diagnostyczny nie otwiera holdoutu i nie zastępuje pomiarów słuchawek.
