# P-12 — ograniczony test tonów i szumów, v1

2026-09-22. Plan po opisowym domknięciu KV2TM S1–S3. Cel: sprawdzić, czy
bogatsze bodźce pozwalają rozpoznać obecny NMM i nie przypisywać mu danych
wygenerowanych przez proste modele. To projekt eksperymentu, nie strojenie
NMM, wyszukiwanie presetów ani dowód działania na ludzi.

## 1. Najpierw dostępność danych

Przegląd źródeł zapisujemy w
[rejestrze źródeł](benchmarks/p12/RICH_STIMULUS_DATASET_REVIEW_2026-09-22.md).
Nie znaleziono w przejrzanych źródłach otwartego EEG odpowiadającego całej
poniższej siatce. Nie nazywamy jej rekonstrukcją badania. Eksperymenty z
szumem modulowanym uzasadniają rodzinę bodźców; różowy szum to dodatkowy
kontrolowany bodziec inżynierski. Nowe dane osób i holdouty pozostają zamknięte.
Pozytywny wynik komputerowy pozwala dopiero kwalifikować konkretny zbiór
lub zaplanować zebranie EEG. Dostępność EEG jest osobną bramką odbioru.

## 2. Zamrożony eksperyment komputerowy

- Trzy nośne: ton 500 Hz, biały i różowy szum ograniczone do 200–6000 Hz.
  Szumy: niezależne gaussowskie próbki, FFT, ograniczenie pasma; dla różowego
  amplituda widma dodatkowo mnożona przez `1/sqrt(f)`.
- Tempa modulacji: 4, 8, 16, 24, 40, 64 Hz; głębokości 25% i 100%.
  Dla każdej nośnej także kontrola bez modulacji, poza rankingiem.
- Audio 15 s / 48 kHz, liniowe rampy 10 ms, RMS całego sygnału −30,2 dBFS.
  Ten sam RMS oznacza tę samą energię cyfrową, nie jednakową głośność.
  Obecny profil `virtual-reference-v1`; nie znamy fizycznego SPL.
- Dwa z góry ustalone zbiory losowań: development i confirmation. Dla
  każdego: jedna realizacja tonu, dwie niezależne realizacje każdej barwy
  szumu. W ramach realizacji ten sam szum nośny dla wszystkich temp/głębokości
  ogranicza przypadkowe różnice; między zbiorami nośne są niezależne.
- Dla każdego audio: odpowiedź NMM bez szumu oraz cztery odpowiedzi z
  obecnym szumem neuronalnym 0,015. Wszystkie seedy adresowane niezależnie
  przez zbiór, nośną, realizację, tempo, głębokość i replikę.
- `2 × (13 + 26 + 26) × 5 = 650` symulacji; pełny replay kolejnych 650.
  **1300 łącznie, twardy limit 1500**, bez automatycznych kolejnych paneli.
  Testy jednostkowe nie uruchamiają pełnego eksperymentu.
- Obecny gammatone/FIR, równe łączenie kanałów, WC Normal, arousal 0,5,
  parametry medianowe, jedno ucho; bez zmian produkcyjnego modelu.

## 3. Pomiar i uczciwe odniesienie

Jedna cecha warunku: moc odpowiedzi zsynchronizowanej z pulsowaniem,
`10 log10(|mean(complex Fourier coefficient)|²)`, prostokątne okno [2,14) s,
usunięcie średniej, dokładne koszyki częstotliwości. Uśredniamy współczynniki
przed mocą, po realizacjach nośnej, a dla zaszumionego NMM także po replikach.
Wszystkie modele mają identyczny pomiar. Nie mierzymy tu ERP, uwagi, komfortu,
całkowitej mocy EEG ani skuteczności szumu w zasypianiu. Zmiany w czasie
i harmoniczne odkładamy do osobnej kwalifikacji miary i źródła EEG.

Rodziny: stała; obwiednia słuchowa; filtr liniowy; obecny NMM. Filtry obejmują
dotychczasowe 10 dolnoprzepustowych (rzędy 1/2, czasy 2,5/5/10/20/40 ms)
oraz 12 rezonansowych (`scipy.signal.iirpeak`, 10/20/40/60 Hz, Q 0,5/1/2).
Rezonans sam w sobie nie dowodzi potrzeby NMM. To silniejsze, nadal niepełne
odniesienie liniowe. Każdy filtr dostaje tę samą obwiednię co NMM.

Przewidywania zawsze pochodzą z odpowiedzi bez szumu development. Dopuszczamy
jedno przesunięcie i nieujemną skalę wspólne dla wszystkich warunków;
dopasowujemy je i wybieramy wariant filtra tylko na treningu. Opuszczamy
jednocześnie jedną wirtualną osobę i całe tempo (wszystkie nośne/głębokości).
Confirmation zmienia nośną i szum NMM, ale nie bibliotekę przewidywań.

## 4. Odzyskiwanie źródła danych i kryteria

Trzy zadeklarowane panele: ton (12 warunków), szumy (24), wszystkie (36).
Dla każdego development/confirmation, dla każdej rodziny i każdego z 22
filtrów: 100 sztucznych eksperymentów po 3 osoby, szum pomiaru SD 0/0,1/0,3/0,6
w jednostkach SD krzywej. Przesunięcia osób SD 0,5, logarytm skali SD 0,15;
szum wspólny dla osób w warunku SD = 0,1 × SD szumu pomiaru. Źródłem NMM
są uśrednione odpowiedzi z szumem neuronalnym. Poziomy szumu są założeniami,
nie estymacją z EEG ani analizą potrzebnej liczby ludzi.

MAE z równymi wagami osób i warunków; remisy do 1e−10 nie są trafieniem.
Panel przechodzi tylko gdy przy szumie 0,3, w OBU zbiorach losowań:

1. NMM zostaje jednoznacznie rozpoznany w co najmniej 80/100 eksperymentów;
2. dla KAŻDEGO prostego źródła fałszywe wskazanie NMM występuje najwyżej 20/100.

Raport zawiera pełną macierz pomyłek, 95% przedziały Wilsona, wszystkie
poziomy szumu i kontrole. Progi są roboczą decyzją inżynierską. 80% nie
oznacza prawdopodobieństwa prawdziwości NMM ani skuteczności na ludziach.
Jeśli kilka paneli przejdzie, ustalona kolejność wyboru: ton, szumy, wszystkie.
To przeszukanie trzech projektów, nie formalne potwierdzenie statystyczne.
Jeśli żaden nie przejdzie, zamykamy test wynikiem negatywnym i audytujemy
założenia dynamiki/pomiaru; nie zmieniamy progów lub parametrów dla sukcesu.

## 5. Implementacja, testy, wykonanie

Nowe pliki: generator/pomiar/recovery Python, osobny most Rust, runner,
testy, osobny katalog `rich_stimulus_screen_v1`. Bez edycji zamrożonego kodu.
Runner przed obliczeniami utrwala protokół, hashe źródeł i poprzednich
artefaktów; odmawia nadpisania/kolizji katalogów. Sprawdza wersję binarki,
siatkę bodźców, kompletność replik, rozmiary i hashe audio/przebiegów.

Testy: RMS i widmo nośnych, niezależne/reprodukowane seedy, zgodność FFT
z niezależnym wzorcem, koherentne uśrednianie, analityczne odpowiedzi filtrów,
brak przecieku osób/temp/testowych wartości do treningu, wszystkie źródła
w recovery, remisy, bramki obu zbiorów, odrzucanie uszkodzonych plików,
nadmiarowych symulacji i prób nadpisania. Potem pełny suite Python oraz
testy nowego mostu Rust. Offline: 650 symulacji, raport, 650 replay,
identyczność wszystkich przebiegów i zachowanie wcześniejszych artefaktów.

Źródło zasad recovery:
[Wilson i Collins 2019](https://elifesciences.org/articles/49547).
Liczby i dokładny projekt powyżej są decyzją tej rewizji, nie wynikiem tej pracy.

## Odtworzenie

```bash
cargo test --offline --locked --bin p12_rich_stimulus_bridge
cargo build --offline --locked --release --bin p12_rich_stimulus_bridge
python -m unittest discover -s tests -p 'test_*.py'
python -m tools.public_eeg_benchmarks.run_rich_stimulus_screen run \
  --output benchmarks/p12/rich_stimulus_screen_v1 \
  --cache "$HOME/Library/Caches/nmm/p12_rich_stimulus_screen_v1"
python -m tools.public_eeg_benchmarks.run_rich_stimulus_screen verify \
  --output benchmarks/p12/rich_stimulus_screen_v1 \
  --cache "$HOME/Library/Caches/nmm/p12_rich_stimulus_screen_v1"
```

`run` wymaga nowych ścieżek i obejmuje także pełne powtórzenie; odtworzenie
istniejącej rewizji wymaga innych ścieżek. `verify` niczego nie nadpisuje
i nie uruchamia kolejnych symulacji. Środowisko zgodne z istniejącymi
`requirements-assr2.txt`; surowe audio i przebiegi pozostają w cache.
