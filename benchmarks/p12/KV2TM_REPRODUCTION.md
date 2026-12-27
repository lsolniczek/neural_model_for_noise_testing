# Odtworzenie pilotażu KV2TM

[Plan i kontrakt](../../P12_KV2TM_PILOT_IMPLEMENTATION_PLAN.md) ·
[raport wykonania](kv2tm_pilot_v1/README.md).

Osobna kontynuacja wyjaśnia brakujące impulsy synchronizacji S3:
[plan poprawki](../../P12_KV2TM_MARKER_REPAIR_PLAN.md) i
[nowy raport](kv2tm_marker_repair_v1/README.md). Poprzednie wyniki i kod
pozostają zamrożone.

Źródła EEG pozostają w lokalnym cache poza repozytorium. Pobierane są tylko
S1, S2 i S3, łącznie około 4,35 GB, ze sprawdzeniem pełnego SHA-256 z zamrożonego
katalogu OSF. Nie pobieramy wyników zbiorczych obejmujących pozostałe osoby.
Pierwsze pobranie zależy od szybkości OSF; obliczenia obejmują 1386 symulacji
ucha, a nie miliony replik. Etap `simulate` nie wymaga EEG poza przygotowaniem
metadanych źródłowych. Etap `pilot` działa również przy słabej rozróżnialności,
ale wtedy raport pozostaje opisowy i nie wskazuje zwycięzcy.

## Środowisko i testy

```sh
python3 -m venv /tmp/nmm-p12-venv
/tmp/nmm-p12-venv/bin/python -m pip install -r tools/public_eeg_benchmarks/requirements-assr2.txt
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
cargo test --locked --bin p12_kv2tm_bridge
cargo build --locked --release --bin p12_kv2tm_bridge
```

Wykonanie z 2026-09-22 używało istniejącego środowiska Python 3.9.6 i macOS
ARM64; wersje zależności zapisano w manifeście. Bitową powtarzalność sprawdzamy
w tym samym środowisku. Rust używa przypiętej wersji DSP z Cargo.lock.

## Nowe wykonanie

Polecenia uruchamiamy z katalogu repozytorium. `OUT` i `KV2TM_CACHE` muszą
wskazywać nowe katalogi; nie używaj zamrożonych wyników jako miejsca zapisu.
Źródłowe archiwa można skopiować z istniejącego cache do nowego podkatalogu
`source/`; runner ponownie zweryfikuje ich rozmiary i sumy kontrolne.

```sh
OUT=benchmarks/p12/kv2tm_replay_v1
KV2TM_CACHE="$HOME/Library/Caches/nmm/p12_kv2tm_replay_v1"
PY=/tmp/nmm-p12-venv/bin/python

"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_pilot prepare --output "$OUT" --cache "$KV2TM_CACHE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_pilot simulate --output "$OUT" --cache "$KV2TM_CACHE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_pilot pilot --output "$OUT" --cache "$KV2TM_CACHE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_pilot report --output "$OUT" --cache "$KV2TM_CACHE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_pilot verify --output "$OUT" --cache "$KV2TM_CACHE"
```

Każdy zakończony etap ma plik `*_seal.json`. Po zamrożeniu przewidywań runner
odmawia użycia zmienionego kodu lub protokołu. Nie kasuj pieczęci, żeby ominąć
błąd: poprawka naukowa lub implementacyjna wymaga osobnej rewizji wyników.
Wznowienie pobrania korzysta z `.part`, żądania HTTP Range i pełnego SHA-256.
Nie uruchamiaj dwóch downloaderów na tym samym cache jednocześnie.

## Sprawdzenie istniejącego wyniku

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_kv2tm_pilot verify --output benchmarks/p12/kv2tm_pilot_v1 --cache "$HOME/Library/Caches/nmm/p12_kv2tm_v1"
```

Weryfikacja sprawdza pieczęcie, kod, wcześniejsze eksperymenty, surowe archiwa,
audio i cache; ponownie oblicza cechy modeli, odzyskiwanie na danych sztucznych,
pomiary EEG z zapisanych współczynników oraz porównanie na pominiętych danych.
Osobny test odtworzenia z Rust sprawdza również hashe wszystkich 759 przebiegów.
Nie zastępuje to eksperckiej oceny artefaktów EEG ani zamkniętego holdoutu.

## Kontynuacja po kwalifikacji znaczników S3

Nowy runner korzysta z zamrożonego v1 i jego zweryfikowanych źródeł.
Nie symuluje ponownie NMM. S1–S2 i przewidywania modeli kopiuje bez zmiany,
a S3 przetwarza z jedną jawną poprawką przypisania synchronizacji.
Katalogi nowego wyniku i cache muszą być nowe i rozłączne z v1.

```sh
PY=/tmp/nmm-p12-venv/bin/python
OUT=benchmarks/p12/kv2tm_marker_repair_replay_v1
KV2TM_SOURCE="$HOME/Library/Caches/nmm/p12_kv2tm_v1"
KV2TM_REPAIR_CACHE="$HOME/Library/Caches/nmm/p12_kv2tm_marker_repair_replay_v1"

"$PY" -m unittest tests.public_eeg_benchmarks.test_kv2tm_markers -v
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_marker_repair audit --output "$OUT" --cache "$KV2TM_REPAIR_CACHE" --source-cache "$KV2TM_SOURCE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_marker_repair pilot --output "$OUT" --cache "$KV2TM_REPAIR_CACHE" --source-cache "$KV2TM_SOURCE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_marker_repair report --output "$OUT" --cache "$KV2TM_REPAIR_CACHE" --source-cache "$KV2TM_SOURCE"
"$PY" -m tools.public_eeg_benchmarks.run_kv2tm_marker_repair verify --replay --output "$OUT" --cache "$KV2TM_REPAIR_CACHE" --source-cache "$KV2TM_SOURCE"
```

`audit` kwalifikuje przypisanie wyłącznie z czasów, uruchamia celowe uszkodzenia
znaczników poprawnych bloków i zamraża nowy kod przed obliczaniem EEG S3.
`verify --replay` dodatkowo ponownie czyta całe źródłowe S3 i porównuje wszystkie
próby, flagi QC, współczynniki oraz pomiary. W tej samej rewizji późniejsze
sprawdzenia wykonujemy bez `--replay`, aby zachować dowody poprzedniego odtworzenia.

Sprawdzenie zapisanego wyniku:

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.run_kv2tm_marker_repair verify --output benchmarks/p12/kv2tm_marker_repair_v1 --cache "$HOME/Library/Caches/nmm/p12_kv2tm_marker_repair_v1"
```
