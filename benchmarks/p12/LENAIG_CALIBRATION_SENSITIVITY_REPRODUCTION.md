# Odtworzenie testu wrażliwości Lenaig2026

[Plan](../../P12_LENAIG_CALIBRATION_SENSITIVITY_PLAN.md),
[wynik](lenaig_calibration_sensitivity_v1/README.md).
To test dziewięciu wirtualnych profili, bez dekodowania ludzkiego EEG,
bez pobierania nowych danych i bez deklaracji fizycznego SPL.

## Wymagania

- Kanoniczne środowisko macOS ARM64 i lokalnie dostępny DSP przypięty
  w Cargo.lock. Nowa binarka jest wykrywana automatycznie przez Cargo;
  Cargo.toml i wersja DSP pozostają takie jak we wcześniejszych wynikach.
- Python z `requirements-assr2.txt` oraz `requirements-source-inspection.txt`.
- Zachowane pliki i cache [kwalifikacji źródła](LENAIG_QUALIFICATION_REPRODUCTION.md):
  oryginalne WAV, zakresy nagłówków archiwum oraz kopie źródeł naukowych.
  Runner weryfikuje je offline i sprawdza łańcuch wcześniejszych wyników.

## Testy i kompilacja

```sh
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests
cargo test --offline --locked --bin p12_lenaig_sensitivity_bridge
cargo build --offline --locked --release --bin p12_lenaig_sensitivity_bridge
```

Nowe testy sprawdzają m.in. dokładne zachowanie PCM/stereo, brak normalizacji,
budżet, profile, seedy wspólne między scenariuszami, pomiar 40 Hz, trening
bez testowanej osoby/nośnej, stałe przewidywania w trybie głównym i brak
zgody na analizę ludzi po samym powodzeniu syntetycznego testu.

## Nowe wykonanie, bez nadpisania istniejących wyników

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_lenaig_sensitivity run \
  --output /tmp/lenaig_sensitivity_repeat \
  --cache /tmp/lenaig_sensitivity_repeat_cache
```

Oba katalogi muszą jeszcze nie istnieć. `run` zapisuje protokół i hashe
przed symulacjami, przygotowuje osiem oryginalnych kanałów audio, wykonuje
648 odpowiedzi neuronalnych, oba tryby porównania i pełne powtórzenie
kolejnych 648 odpowiedzi. Łącznie 1296, bez dalszego rozszerzania siatki.
Przebiegi i audio zajmują około 130 MB lokalnego cache; raport pozostaje
w osobnym katalogu. Nie zmieniaj zamrożonego kodu ani istniejących hashów
przed odtworzeniem; dalsze zmiany wymagają nowej rewizji i zachowania snapshotu.

Opcjonalne argumenty `--source-cache` i `--header-cache` wskazują odpowiednio
cache oryginalnych WAV i nagłówków archiwum. Domyślne lokalizacje:
`~/Library/Caches/nmm/p12_lenaig_audio_v1` oraz
`~/Library/Caches/nmm/p12_lenaig_source_v1`.

## Weryfikacja obecnego wyniku

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_lenaig_sensitivity verify \
  --output benchmarks/p12/lenaig_calibration_sensitivity_v1 \
  --cache /Users/lukasz/Library/Caches/nmm/p12_lenaig_calibration_sensitivity_v1
```

Weryfikacja nie uruchamia kolejnych symulacji neuronalnych. Ponownie
sprawdza oryginalne WAV i ich dokładną reprezentację float32, odczytuje
720 par przebiegów, przelicza cechy, wszystkie syntetyczne porównania
i decyzję. Sprawdza poprzednie artefakty, kod oraz hashe raportu.

`fixed_reference` zawsze zakłada profil 60/flat; `matched_profile` zna
profil użyty do generacji. Każdy ma tylko cztery warunki dźwiękowe.
Dziewięć profili to dziewięć scenariuszy niepewnego toru, a nie 36 bodźców
podanych tej samej osobie. Żadna komenda nie wybiera najlepszego profilu.

Wynik może uzasadnić dalszy audyt miary lub potrzebę lepszej kalibracji;
nie zastępuje fizycznych pomiarów odtwarzania. Oryginalna kwalifikacja
Lenaig2026 nadal ma status `not_qualified` dla wiernego porównania z EEG.
