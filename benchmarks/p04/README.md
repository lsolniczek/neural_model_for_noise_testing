# P-04 / P-05B: techniczny odbiór dynamicznego Candidate

Uruchomienie z katalogu repozytorium:

```sh
cargo run --locked --release --bin p04_dynamic_benchmark
cargo test --locked --test p04_dynamic
```

Manifest zawiera progi przyjęte przed pierwszym przebiegiem. Po pierwszym
udanym przebiegu odzyskiwania dodano osobne panele dźwięków kontrolnych
oraz niezależnych realizacji modelu; progów odzyskiwania nie zmieniano.
`results/summary.json` zapisuje wynik, czas i hashe manifestu oraz źródeł.
`results/raw.json` zawiera pełne siatki błędu, ASSR, kontrole i hashe prób.

Co sprawdzamy:

- Trzy wirtualne przypadki: znane tau_I i gain, pozostałe parametry stałe.
  Każdy dopasowywany do 6 warunków (7, 19, 43 Hz; poziomy 0.1 i 0.4).
  Prawdziwe parametry leżą między punktami siatki. Dane odniesienia liczone
  z 8 podkrokami i dodanym niezależnym szumem pomiarowym; dopasowanie z 4.
  Osobny warunek 29 Hz / poziom 0.25 / inna faza sprawdza przewidywanie.
- 5 tempów 5–80 Hz: własny przebieg E/I trafia do analizatora P-05A.
- 4 pary rzeczywistego audio AM i kontroli niemodulowanej: nośne 250/4000 Hz,
  rytmy 10/40 Hz, dopasowany RMS; gammatone, FIR P-15, stałe uśrednianie
  kanałów, model WC i analiza kanału najbliższego zadanej nośnej. Wybór
  kanału nie zależy od odpowiedzi modelu. Szum modelu wyłączony w tym panelu.
- Osobno 16 niezależnych realizacji szumu nowego modelu na każde z 5 tempów,
  przy tym samym bodźcu i parametrach: ITPC, PPC i kołowe odchylenie fazy
  przeliczone na czas. Są to próby modelu, nie uczestnicy ani ludzkie EEG.
  Rodzina testów obejmuje 5 tempów. Nie wyciągamy wniosków biologicznych
  z ich istotności statystycznej.

Wynik pierwszego panelu: największy błąd tau_I około 2.44%, gain około
1.49%, błąd RMS przewidywania na odłożonym bodźcu poniżej 3.8%.
Względny RMS różnicy 4 vs 8 podkroków: `9.90e-8`.
Dokładne wyniki i czas wszystkich paneli: [summary.json](results/summary.json).

To ograniczony test identyfikowalności **dwóch parametrów przy znanych
pozostałych**. Pełne profile błędu są dostępne, ale nie są rozkładem
posterior. Nie dowodzi to identyfikowalności całego modelu ani poprawności
predykcji dla ludzi. Porównanie z prostszym filtrem i ludzkim EEG należy do
P-12/P-05C. Dobór wag i celów scoringu należy do P-08.

Testy integracyjne sprawdzają własny przebieg i wynik Candidate, brak
wpływu dawnych przełączników ASSR/CET/gate, zgodność ucha w analizie,
eksport/replay i odrzucanie zmienionych parametrów lub brakujących danych.
Testy rdzenia obejmują impuls, poziom, stan, profile, seedy, izolację uszu,
40 kombinacji profilu/seedu i zbieżność integratora.

Stare eksporty schema 6 i 7 odtworzyły się z wynikami odpowiednio
`0.816572250205` (2874 sprawdzane pola) i `0.421697984323` (9562 pola).
Ich fixture'y znajdują się w `baselines/compatibility/`.
