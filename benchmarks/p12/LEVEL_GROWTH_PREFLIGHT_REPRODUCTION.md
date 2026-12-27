# Odtworzenie kontroli krzywej poziomu P-12

Projekt: [plan wykonania](../../P12_LEVEL_GROWTH_PREFLIGHT_IMPLEMENTATION.md).
Wyniki: [level_growth_preflight_v1](level_growth_preflight_v1/INTERPRETATION.md).
Nowy kod jest wyłącznie narzędziem offline. Cargo wykrywa nowy plik binarny
automatycznie; Cargo.toml, Cargo.lock i kod produkcyjny pozostają zachowane.

## Weryfikacja zapisanych wyników bez nowych symulacji

Z katalogu repozytorium, w istniejącym środowisku Python z numpy, scipy
i matplotlib:

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_level_growth verify
```

Domyślny cache:
`~/Library/Caches/nmm/p12_level_growth_preflight_v1`.
Polecenie sprawdza stare i nowe pieczęcie, pliki audio, każdą próbkę
zapisanych powtórzeń, zarezerwowany koszt, zgodność produkcyjną oraz odtwarza
cechy i decyzje z przebiegów. Nie otwiera EEG, nie wykonuje nowych trajektorii.
Usunięcie cache zachowa raport, ale uniemożliwi pełną weryfikację próbek.

## Testy narzędzi

```sh
cargo check --offline --locked --bin p12_level_growth_bridge
cargo build --offline --locked --release --bin p12_level_growth_bridge
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests/public_eeg_benchmarks -p test_level_growth.py -v
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests/public_eeg_benchmarks -p test_input_drive_contract.py -v
```

Test binarnego bridge używa wyłącznie odrzuconych żądań przed obliczeniami:
przekroczonego budżetu, złego protokołu i brakującego/powtórzonego biletu.
Nie wykonuje trajektorii i nie zmienia zarejestrowanego budżetu badania.

## Nowe pełne wykonanie

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_level_growth run
```

To polecenie ma działać tylko przed utworzeniem domyślnych katalogów.
Po wykonaniu celowo odmawia nadpisania. Osobne wykonanie wymaga nowych,
rozłącznych `--output` i `--cache` i tworzy nowy rejestr kosztu; nie jest
bezpłatną weryfikacją istniejącego wyniku. Bieżący eksperyment już zawiera
pełny replay wszystkich warunków siatki.

Kod, testy i plan są zamrożone przed wykonaniem. W razie przerwania należy
zachować `FAILURE.json`, rezerwacje i dotychczasowe pliki. Nie kasować
kosztu nieudanego wywołania ani nie rozszerzać siatki pod istniejącą pieczęcią.

Pierwsza decyzja następuje po 162 trajektoriach siatki i 2 kontrolnych.
Wariant pełny to 866, łącznie z replay i kontrolą obu uszu w produkcji.
Maksymalny budżet rezerwacji 1000; limit wywołań symulacji 900 s bez
kompilacji; limit cache 2 GiB. Przejście progu kształtu nie jest walidacją
EEG ani uzasadnieniem zmiany parametrów aplikacji.
