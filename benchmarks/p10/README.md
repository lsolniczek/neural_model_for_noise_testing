# P-10 — benchmark wiarygodności i optymalizatora

> **Stan od 2026-09-17: zamrożony bez promocji.** `mixed-v2` pozostaje
> eksperymentalny, a `legacy-v1` domyślny. Nie uruchamiamy drugiego etapu ani
> nie stroimy teraz jego budżetu, ponieważ P-02, P-03, P-04, P-08 i P-15
> zmienią model lub rozkład score. Do benchmarku wracamy na ustabilizowanej
> wersji, po ustaleniu kontraktu P-11. Decyzję i kolejność zapisuje
> [`NMM_DEVELOPMENT_REGISTER.md`](../../NMM_DEVELOPMENT_REGISTER.md).

Zamrożony protokół P-10 miał dwa kolejne etapy. Pierwszy wybierał najkrótszy
czas oceny i najmniejszy panel seedów, które zachowują wynik 60 s/64 realizacji.
Drugi miał użyć wybranego budżetu do porównania `legacy-v1` z wariantami
`mixed-v2`. Wynik rozwojowy miał służyć do wyboru jednego kandydata, a osobna
domena seedów potwierdzająca do decyzji o promocji.

## Wynik etapu wiarygodności — 2026-09-17

Pełny panel 24 192 obserwacji wybrał 60 s i N=32. Żaden krótszy czas nie
przeszedł wszystkich trzech bramek. Dla 30 s Spearman wyniósł 0,974, ale p95
błędu wyniósł 0,131, a zgodność top-1 tylko 55,6%. N=32 jako pierwszy panel
przeszedł komplet kryteriów: p95 0,00605, Spearman 0,99977 i top-1 100%.
Surowe dane, podsumowanie i hashe są w [`reliability/`](reliability/).

Taki wynik czyni zamrożony drugi etap niewykonalnym na lokalnej maszynie.
Konserwatywne oszacowanie na podstawie zmierzonego czasu N=32 daje 51,3 mln
replik dla development i 19,0–23,9 mln dla confirmation. To około 406–434 dni
przy ośmiu równoległych pracownikach. Szczegóły i założenia zapisuje
[`reliability/cost_estimate.json`](reliability/cost_estimate.json). Pełnego
etapu optymalizatora nie należy uruchamiać przed zmianą protokołu budżetowania;
nie ma wyniku pozwalającego promować `mixed-v2`.

## Uruchomienie

Z katalogu głównego repozytorium:

```bash
cargo build --release --locked --bins

target/release/p10_reliability_benchmark \
  --output-dir benchmarks/p10/reliability \
  --replicates 64 \
  --durations 3,6,10,12,20,30,60 \
  --jobs 8

python3 tools/run_p10_optimizer_benchmark.py \
  --binary target/release/neural_preset_optimizer \
  --reliability-manifest benchmarks/p10/reliability/manifest.json \
  --output-dir benchmarks/p10/optimizer \
  --jobs 8
```

Drugi etap wykonuje domyślnie 1620 przebiegów rozwojowych i 720 przebiegów
potwierdzających. Każdy przebieg używa populacji 32, 31 generacji, ograniczeń
akustycznych, pięciu finalistów po 64 realizacje oraz niezależnej bezpośredniej
oceny 64-realizacyjnej. To kosztowny benchmark przeznaczony do długiego zadania
na maszynie benchmarkowej. Przy aktualnie wybranym budżecie 60 s/N=32 jest
praktycznie niewykonalny także lokalnie równolegle. Przerwany przebieg można
wznowić przez `--resume`.
Opcja `--jobs` uruchamia niezależne oceny równolegle; nie zmienia seedów,
kolejności w końcowym CSV ani kryteriów decyzji. Etapy optymalizatora można też
wykonać osobno przez `--phase development` i `--phase confirmation`.

Samą analizę już zebranych wierszy uruchamia:

```bash
python3 tools/run_p10_optimizer_benchmark.py \
  --output-dir benchmarks/p10/optimizer \
  --analyze-only
```

## Artefakty

Etap wiarygodności zapisuje `raw_scores.csv`, `summary.csv` i `manifest.json`
z SHA-256 plików wejściowych do decyzji. Etap optymalizatora zapisuje każdy
eksport i log procesu w `runs/`, wszystkie obserwacje w `raw_runs.csv` oraz
końcową decyzję w `manifest.json`.

Najkrótszy czas i panel przechodzą tylko przy p95 błędu bezwzględnego `<= 0.01`,
Spearmanie `>= 0.90` i zgodności top-1 `>= 95%`. Promocja wariantu wymaga na
niezależnym potwierdzeniu:

- dolnej jednostronnej granicy bootstrap różnicy score większej niż `-0.01`;
- średniej różnicy dla każdego celu co najmniej `-0.01`;
- częstości ścisłej wykonalności nie gorszej od legacy o więcej niż 5 pp.;
- redukcji duplikatów o co najmniej 50%;
- zera prób zmieniających wyłącznie martwe pola.

Repozytorium nie zawiera zmyślonych wyników. Dopóki pełne artefakty nie istnieją
i bramki nie przejdą, `legacy-v1` pozostaje domyślną ścieżką.
