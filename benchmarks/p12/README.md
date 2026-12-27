# P-12 / P-05C — empiryczny sprawdzian komponentu

Wdrożono infrastrukturę i wykonano ograniczony audyt ds005048. Pełne P-12
pozostaje otwarte: końcowy holdout i szersza walidacja mają własne warunki odbioru.
Plan: [P12_P05C_EMPIRICAL_VALIDATION_PLAN.md](../../P12_P05C_EMPIRICAL_VALIDATION_PLAN.md).

## Wynik

- Zweryfikowano pełne pliki 35 uczestników z wersji 1.0.1, commit
  `165a4d407983e5d7d42441ecc007caf6c98d3fad`: SHA-256 i rozmiary annex,
  metadane z Git, semantykę SET, kolejność kanałów, FDT i znaczenie markerów.
- 2 osoby wykluczono na podstawie brakujących metadanych grupy. Protokół
  przed analizą wyników przydzielił 26 osób do development i 7 do holdoutu.
- Przeanalizowano 446 odcinków Fz i tyle samo Cz. Ostatnia próba ciszy
  w każdym nagraniu jest za krótka dla ustalonego okna; 52 odcinki
  (26 osób × 2 kanały) wykluczono, bez dopełniania próbek zerami.
- Różnica Fz bodziec–cisza: **0,849 dB SNR**, 95% CI **[0,374; 1,353]**,
  na 210 kompletnych parach u 26 osób. To moc odpowiedzi w tym protokole,
  nie korzyść poznawcza ani przyczynowe oddzielenie modulacji od słyszenia tonu.
- Po kalibracji na treningu Candidate, model akustyczny i filtr liniowy
  mają taki sam MAE: **1,194 dB**, 95% CI **[1,081; 1,318]**. Model stałej
  średniej: 1,212 dB. Sparowany CI poprawy Candidate względem stałej średniej
  obejmuje zero. Przy dwóch warunkach i liniowej kalibracji trzy rodziny
  opisują ten sam kontrast; te dane **nie identyfikują przewagi mechanizmu WC**.
- Wszystkie źródła mają rozbieżność SET/TSV do 1 próbki = 4 ms. Pomiary fazy
  są `null` ze statusem `marker_disagreement`. Nie estymujemy opóźnienia z EEG.
- W modelowej rekonstrukcji aktywny P-05 ASSR ma status `low_snr`, cisza
  `no_reference`. Surowa moc 40 Hz nadal może być cechą kalibracji; nie oznacza
  dostępności wiarygodnego pomiaru fazy. Poziom fizyczny badania jest nieznany.
- **Brak promocji. Holdout pozostaje zamknięty.** Protokół jest retrospektywny,
  zamrożony dla tego przebiegu, nie jest prospektywną prerejestracją ani
  zapewnieniem, że nikt wcześniej nie oglądał opublikowanego zbioru.

Pełny [raport](results/development.md), [wyniki i predykcje](results/development.json),
[pomiary](results/development_measurements.json), [podziały](results/splits.json),
[audyt metadanych](results/source_audit.json), [hash źródeł](results/source_inventory.json),
[model i ASSR](results/model_features.json).

## Uruchomienie od początku

Wymagany lokalny checkout ds005048 z pobranymi obiektami annex `.set` i `.fdt`.
Kod nie pobiera danych ani nie zmienia checkoutu. Użyj nowego katalogu wyników;
`prepare` odmawia nadpisania istniejącego podziału.

```bash
python3 -m venv /tmp/nmm-p12-venv
/tmp/nmm-p12-venv/bin/python -m pip install -r tools/public_eeg_benchmarks/requirements-p12.txt

/tmp/nmm-p12-venv/bin/python tools/public_eeg_benchmarks/run_p12_validation.py prepare \
  --source-root ds005048-download --work-dir /tmp/nmm-p12-results

cargo run --locked --release --bin p12_assr_bridge -- \
  --protocol benchmarks/p12/protocol.json \
  --output /tmp/nmm-p12-results/model_features.json

/tmp/nmm-p12-venv/bin/python tools/public_eeg_benchmarks/run_p12_validation.py development \
  --source-root ds005048-download --work-dir /tmp/nmm-p12-results \
  --model-features /tmp/nmm-p12-results/model_features.json
```

`development` wczytuje sygnały wyłącznie z części rozwojowej. Integralność
całego źródła jest ponownie sprawdzana. Wszystkie rodziny dostają te same
obserwacje, a dobór kary ridge odbywa się w wewnętrznym CV po uczestnikach.
Skalowanie, intercept i współczynniki pochodzą wyłącznie z treningu.
CI resamplują uczestników i są warunkowe względem dopasowanych modeli;
nie obejmują niepewności ponownego dopasowania całej procedury nested CV.

Artefakty zawierają dane pochodne, nie próbki EEG. Jednostki źródłowe pozostają
nieokreślone, więc główną miarą jest bezwymiarowy stosunek SNR w dB. Filtr
liniowy i Candidate otrzymują to samo wejście słuchowe P-03/P-15. Rekonstrukcja
nie udaje oryginalnego pliku WAV ani kalibracji SPL uczestników.

## Końcowy holdout — dopiero faza D

Narzędzie obsługuje kolejne akcje `freeze`, potem `holdout`, z tymi samymi
argumentami co `development`. Nie wykonano ich na rzeczywistych odłożonych
osobach w tym odbiorze. `freeze` zapisuje parametry readoutu, hash danych,
modelu, protokołu, podziałów i kodu oceny. `holdout` używa zapisanych
współczynników bez strojenia i tworzy znacznik zużycia **przed** analizą EEG.
Powtórzenie jest blokowane także po nieudanym przebiegu. Testy tej ścieżki
korzystają z danych syntetycznych i katalogów tymczasowych.

Ochrona jest lokalnym kontraktem odtwarzalności, nie kryptograficznym sejfem:
osoba z prawem edycji wszystkich artefaktów może ją obejść. Wyniki development
nie promują runtime, a nawet dodatni holdout ds005048 nie uzupełni brakujących
temp, poziomów, niemodulowanej kontroli i synchronizacji z oryginalnym audio.

## Testy

```bash
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests
cargo test --locked --test p12_bridge
cargo test --locked --all-targets
```

CI instaluje przypięte zależności czytnika i uruchamia testy syntetycznych
plików źródłowych. Bez nich pomijane są wyłącznie testy czytnika wymagające
numpy/scipy/h5py; statystyki i obsługa artefaktów używają biblioteki standardowej.

Odbiór: 1403 testy pełnej regresji Rust oraz 1 nowy test mostu, 89 testów
Python bez pominięć; po końcowej zmianie raportu ponowiono 15 testów kalibracji.
11 historycznie ignorowanych testów Rust pozostaje ignorowanych.
[Protokół weryfikacji](results/verification.json) zapisuje polecenia,
wersje bibliotek i hashe artefaktów.

## Dalsze dane

[Przegląd zbiorów z 2026-09-21](DATASET_SEARCH_2026-09-21.md) wskazuje ASSR2
do pierwszego pilotażu oraz opisuje ograniczenia i alternatywy. Żaden ze
sprawdzonych kandydatów nie został jeszcze zakwalifikowany do pełnego odbioru.

[Pilotaż ASSR2 na trzech osobach](assr2_pilot/README.md) został wykonany:
54 bloki ze zgodnymi logami i znacznikami audio, opisowa odpowiedź najwyraźniejsza
przy 40,96 Hz. Przed większą walidacją pozostają kontrola artefaktów, brakujące
poziomy indywidualne, ograniczenia synchronizacji oraz zakres modelu do 80 Hz.
fp05–fp07 mają wyłącznie rolę development; nie mogą wejść do przyszłego holdoutu.

Potrzebny jest zbiór z wieloma tempami, poziomami i głębokościami modulacji,
niemodulowaną nośną o dopasowanym poziomie, wiarygodnym timingiem audio–EEG
i niezależnymi uczestnikami. Dopiero taki sprawdzian może rozstrzygnąć, czy
dynamika WC wnosi coś ponad prostą akustykę i filtr. Nie dodajemy parametrów
modelu w celu sztucznego poprawienia tego nierozstrzygającego wyniku.
