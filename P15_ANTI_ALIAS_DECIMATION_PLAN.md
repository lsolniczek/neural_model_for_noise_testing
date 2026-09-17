# P-15 — kontrolowana decymacja bez aliasingu

**Status:** `implemented`
**Priorytet:** P1
**Stan planu:** audyt kodu i research naukowo-techniczny zakończone 2026-09-17
**Stan wdrożenia:** implementacja i odbiór zakończone 2026-09-17
**Źródło statusu:** [`NMM_DEVELOPMENT_REGISTER.md`](NMM_DEVELOPMENT_REGISTER.md)
**Zależności wejściowe:** P-02, P-03 i P-06 (`implemented`)
**Przekazuje wynik do:** P-04, P-05, P-08 oraz wznowienia P-10

## 1. Zaktualizowany cel

P-15 ma bezpiecznie zmienić częstotliwość próbkowania obwiedni słuchowych z
48 kHz na 1 kHz. Po tej zmianie sygnał spoza użytecznego pasma nie może udawać
wolniejszego rytmu po redukcji próbkowania. Jednocześnie filtr nie może
istotnie zmieniać amplitudy ani relacji fazowych modulacji, które model naprawdę
analizuje.

Zakres użyteczny wynika z P-03 i wynosi **0–80 Hz**. Częstotliwość Nyquista po
decymacji wynosi 500 Hz, dlatego projekt ma szerokie pasmo przejściowe od 80 do
500 Hz. Nie próbujemy zachować zawartości 80–500 Hz: obecny model jej nie
interpretuje, a usunięcie jej przed decymacją chroni pasmo 0–80 Hz przed
aliasingiem.

P-15 zachowuje:

1. częstotliwość wyjściową 1 kHz, na której pracują modele neuronowe;
2. biologiczny filtr obwiedni 80 Hz jako osobny etap modelu słuchowego;
3. skalę poziomu z P-02;
4. strukturę kanałów, uszu i grup nośnych z P-03;
5. historyczne zachowanie LegacyV1 oraz odtwarzanie eksportów schema 2–5.

P-15 nie stroi odpowiedzi człowieka, nie zmienia modelu korowego i nie poprawia
score. Jest naprawą przetwarzania sygnału przed tymi etapami.

## 2. Co robi obecna implementacja

Obecna funkcja `decimate` dzieli sygnał na bloki po 48 próbek, liczy średnią
każdego bloku i zostawia jedną wartość. Matematycznie jest to 48-próbkowy filtr
prostokątny, a następnie redukcja 48:1.

Ten sam sposób jest używany w dwóch miejscach:

- dla czterech grup obwiedni podawanych do NMM;
- podczas strumieniowego zapisu 32 obwiedni kanałów gammatone dla cech P-03.

Obie ścieżki mają obecnie zgodny rytm bloków, a sam filtr prostokątny ma fazę
liniową. Problemem nie jest więc dowolne, nieliniowe przesuwanie fazy. Problemem
jest słabe tłumienie oraz brak jawnego kontraktu czasu: kod nie zapisuje, do
jakiej chwili odnosi się próbka będąca średnią całego bloku.

## 3. Wynik audytu

### 3.1. Uśrednianie bloków nie jest wystarczającym filtrem antyaliasingowym

Filtr prostokątny ma pierwsze listki boczne tylko około 13 dB poniżej pasma
głównego. Test w repozytorium pokazuje, że składowa 300 Hz zachowuje około 74%
mocy. To dokumentuje obecną wadę, zamiast dowodzić poprawności decymacji.

### 3.2. Filtr obwiedni 80 Hz nie rozwiązuje problemu samodzielnie

W `gammatone.rs` znajduje się jednobiegunowy filtr dolnoprzepustowy. Przy
80 Hz jego odpowiedź spada o około 3 dB, a dalej maleje łagodnie, około
20 dB na dekadę. Jest to sensowny model ograniczonej rozdzielczości czasowej
układu słuchowego, ale nie ostry filtr antyaliasingowy.

Wstępne obliczenie odpowiedzi obecnego łańcucha pokazuje, że składowa 920 Hz,
która po decymacji może pojawić się jako 80 Hz, jest tłumiona łącznie tylko o
około 42,6 dB. Przy 500 Hz łączne tłumienie wynosi około 20 dB. Nie ma w kodzie
progu, który uzasadniałby, że takie wartości są zawsze pomijalne.

### 3.3. P-03 i NMM muszą korzystać z dokładnie tej samej osi czasu

P-03 analizuje kanały gammatone, a NMM dostaje ich cztery zagregowane grupy.
Osobne implementacje filtra mogłyby z czasem dostać inne opóźnienie albo inne
zachowanie na brzegach sygnału. Najbezpieczniej przefiltrować i zdecymować
kanały raz, a następnie z tych samych próbek utworzyć grupy nośne dla NMM.
Filtracja, decymacja i liniowe uśrednianie kanałów mogą być wykonane w tej
kolejności bez zmiany wyniku matematycznego.

### 3.4. LegacyV1 nie powinien zmienić znaczenia

Zmiana wspólnej funkcji `decimate` zmieniłaby historyczne goldeny, eksporty i
wyniki LegacyV1. Poprawny filtr ma być nową rewizją CandidateV2. Replay schema
2–5 musi jawnie wybrać stare uśrednianie blokowe. Nowy domyślny Candidate
otrzyma nową schemę i pełny opis filtra.

### 3.5. Sam współczynnik 48 w sygnaturze nie wystarcza

Dwa filtry mogą mieć ten sam sygnał wejściowy, współczynnik 48 i wyjście 1 kHz,
a mimo to dawać różne amplitudy, aliasy i opóźnienie. Sygnatura musi zapisać
rewizję filtra, granice pasm, liczbę współczynników, opóźnienie, sposób
wyrównania czasu oraz hash współczynników.

## 4. Wnioski z badań

### 4.1. Przed redukcją próbkowania potrzebny jest filtr

Klasyczna teoria przetwarzania wieloczęstotliwościowego wymaga ograniczenia
pasma przed decymacją; inaczej kopie widma nakładają się po zmianie
częstotliwości próbkowania. Crochiere i Rabiner pokazali też, jak realizować
takie filtry wydajnie oraz kiedy warto dzielić dużą redukcję na etapy
([Crochiere i Rabiner 1975](https://web.ece.ucsb.edu/Faculty/Rabiner/ece259/Reprints/087_optimum%20fir%20digital%20filters)).

W naszym przypadku redukcja 48:1 jest duża, ale zachowywane pasmo kończy się na
80 Hz, daleko od nowego Nyquista 500 Hz. Dlatego najpierw wybieramy prosty,
jednostopniowy FIR wykonywany polifazowo. Wielostopniowa wersja ma sens dopiero,
jeśli pomiar czasu wykaże rzeczywisty problem wydajności.

### 4.2. Liniowa faza daje kontrolowane opóźnienie

Symetryczny FIR ma liniową fazę: wszystkie częstotliwości w paśmie są
przesuwane o ten sam, znany czas. Metody projektowania takich filtrów są dobrze
ustalone ([Parks i McClellan 1972](https://doi.org/10.1109/TCT.1972.1083419),
[Kaiser i Schafer 1980](https://doi.org/10.1109/TASSP.1980.1163349)).

To jest lepszy wybór niż ogólne „FIR/IIR” z poprzedniego planu. Typowy IIR
byłby krótszy, ale jego opóźnienie zależałoby od częstotliwości. Dla cech fazy,
PLV i porównania kanałów wymagałoby to dodatkowej korekcji oraz trudniejszego
kontraktu.

### 4.3. Filtr biologiczny i filtr techniczny mają inne zadania

Modele słuchowe stosują łagodne ograniczenie szybkich zmian obwiedni, a potem
osobną analizę modulacji. Przykładowo model Jepsena, Ewerta i Dau używa
jednobiegunowego filtra obwiedni 150 Hz przed bankiem modulacyjnym
([Jepsen et al. 2008](https://pubmed.ncbi.nlm.nih.gov/18646987/)); wcześniejszy
model Dau analizuje obwiednie w banku filtrów modulacyjnych
([Dau et al. 1997](https://pubmed.ncbi.nlm.nih.gov/9373976/)).

To wspiera pozostawienie naszego 80 Hz jako jawnego założenia modelu
słuchowego. Nie wspiera użycia tego łagodnego filtra jako jedynej ochrony przed
technicznym aliasingiem.

### 4.4. Trzeba mierzyć skutki filtra, a nie tylko podać jego nazwę

Przegląd praktyk dla sygnałów EEG/MEG podkreśla raportowanie odpowiedzi
częstotliwościowej, rzędu, tętnień, opóźnienia, przyczynowości i artefaktów
brzegowych, ponieważ źle dobrany filtr może zmienić amplitudę i czas badanego
efektu ([Widmann et al. 2015](https://pubmed.ncbi.nlm.nih.gov/25128257/)).

Dlatego odbiór P-15 obejmie zmierzoną charakterystykę, test impulsu, sinusów,
faz, brzegów oraz pełny test pipeline'u. Sam fakt użycia FIR nie będzie
wystarczającym dowodem.

## 5. Wybrany projekt techniczny

### 5.1. Rewizje

Wprowadzić jawny kontrakt decymacji, co najmniej:

- `BlockAverageV0` — obecna ścieżka dla LegacyV1 i replay schema 2–5;
- `LinearPhaseFirV1` — nowa domyślna ścieżka CandidateV2.

Candidate z nowym filtrem otrzyma kolejną wersję sygnatury. Stare schematy nie
będą automatycznie migrowane do nowego wyniku podczas replay.

### 5.2. Specyfikacja `LinearPhaseFirV1`

Punkt startowy do implementacji:

| Parametr | Wartość docelowa |
|---|---:|
| Częstotliwość wejściowa | 48 000 Hz |
| Częstotliwość wyjściowa | 1 000 Hz |
| Współczynnik | 48 |
| Pasmo zachowywane | 0–80 Hz |
| Początek pasma zaporowego | 500 Hz |
| Maksymalne tętnienie 0–80 Hz | 0,01 dB |
| Minimalne tłumienie 500–24 000 Hz | 80 dB |
| Typ | symetryczny FIR, liniowa faza |
| Projekt referencyjny | okno Kaisera, sinc, 577 współczynników |
| Referencyjna częstotliwość odcięcia | 290 Hz |
| Referencyjne `beta` Kaisera | 7,85726 |
| Opóźnienie grupowe | 288 próbek wejścia = 6 próbek wyjścia = 6 ms |

Liczba 577 jest dogodna, ponieważ środek filtra wypada dokładnie po
`6 × 48` próbkach. Wstępne obliczenie projektu referencyjnego daje tętnienie
poniżej 0,002 dB i tłumienie pasma zaporowego około 81 dB. Te liczby nie są
jeszcze wynikiem odbioru: implementacja musi wygenerować własny raport na
gęstej siatce częstotliwości i dopiero wtedy współczynniki zostaną zamrożone.

Współczynniki mają być stałą, recenzowalną tabelą lub artefaktem generowanym
deterministycznie i sprawdzanym hashem. Nie mogą zależeć od platformowego
projektowania filtra podczas każdej ewaluacji.

### 5.3. Realizacja i czas

1. Zaimplementować jeden współdzielony rdzeń FIR-decimatora.
2. Liczyć tylko próbki wyjściowe, używając postaci polifazowej lub równoważnej
   konwolucji przy krokach co 48 próbek.
3. Jawnie skompensować sześć próbek opóźnienia w trybie offline, aby próbka
   wyjściowa miała opisany czas odniesienia.
4. Zamrozić zachowanie początku i końca sygnału oraz długość
   `floor(input_len / 48)`; warm-up nadal usuwa początkowy stan filtrów.
5. Po filtracji kanałów tworzyć cztery grupy nośne dla NMM z dokładnie tych
   samych zdecymowanych próbek, które analizuje P-03.
6. Nie zmieniać skali DC: suma współczynników ma wynosić 1.

Jeśli benchmark czasu wykaże istotny koszt, można zoptymalizować tę samą
odpowiedź filtra albo rozważyć wersjonowaną realizację wielostopniową. Nie wolno
obniżyć progów amplitudy lub aliasingu wyłącznie dla szybkości.

### 5.4. Sygnatura i eksport

Nowa sygnatura ma zawierać:

- rewizję decymatora;
- częstotliwość wejścia i wyjścia oraz współczynnik;
- krawędź pasma zachowywanego i zaporowego;
- deklarowane tętnienie i tłumienie;
- typ/rodzinę projektu, liczbę współczynników i ich hash;
- opóźnienie w próbkach wejściowych, wyjściowych i sekundach;
- regułę kompensacji opóźnienia oraz zachowanie brzegów.

Replay ma odrzucać zmienione parametry lub hash. Eksport schema 2–5 nadal
odtwarza `BlockAverageV0`.

## 6. Plan implementacji

### Etap A — kontrakt i moduł decymacji

1. Dodać typ rewizji, snapshot sygnatury i nową schemę.
2. Przenieść stare uśrednianie do nazwanej implementacji legacy.
3. Dodać moduł `LinearPhaseFirV1` z walidacją parametrów, odpowiedzi i hasha.
4. Udostępnić ten sam rdzeń dla danych wsadowych i strumieniowych.

### Etap B — integracja CandidateV2

1. W kanale gammatone zastąpić sumowanie bloków filtrem FIR dla nowej rewizji.
2. Z zdecymowanych kanałów utworzyć grupy nośne podawane do NMM.
3. Zachować pełnopasmowe dane potrzebne przez diagnostykę poziomu P-02.
4. Dopiero po decymacji odrzucić warm-up i przekazać dane do P-03, CET, ASSR
   oraz modelu korowego.
5. Nie zmieniać kodu LegacyV1 ani historycznej ścieżki `disturb` ablation.

### Etap C — replay i diagnostyka

1. Zapisać pełny snapshot filtra w eksporcie.
2. Odtwarzać schema 2–5 ze starym decymatorem i nową schemę z FIR.
3. Dodać do CLI krótką diagnostykę rewizji, pasma, tłumienia i opóźnienia.
4. Dodać testy manipulacji parametrami oraz hashem eksportu.

### Etap D — artefakt odbiorczy

Utworzyć `benchmarks/p15` z manifestem, surowymi wynikami i podsumowaniem.
Manifest ma zamrozić rewizję NMM i DSP, sygnaturę, współczynniki/hash, siatkę
częstotliwości, progi, długości sygnałów, przypadki brzegowe i panel seedów.

## 7. Testy i kryteria odbioru

### 7.1. Testy jednostkowe filtra

- suma współczynników daje gain DC równy 1 w tolerancji numerycznej;
- współczynniki są symetryczne, a impuls potwierdza opóźnienie 288/48 = 6;
- na gęstej siatce 0–80 Hz tętnienie nie przekracza 0,01 dB;
- na gęstej siatce 500–24 000 Hz tłumienie wynosi co najmniej 80 dB;
- sinusoida 0,5, 4, 10, 40, 60 i 80 Hz zachowuje amplitudę zgodnie z
  charakterystyką;
- składowe `k × 1000 ± f` dla `f = 0,5, 4, 10, 40, 60, 80 Hz` nie tworzą
  widocznego aliasu w paśmie P-03 powyżej zadeklarowanego progu;
- względna faza dwóch kanałów po kompensacji zmienia się o najwyżej
  `1e-6 rad` dla stabilnych sinusów w paśmie 0,5–80 Hz;
- długość, cisza, sygnał stały, bardzo krótki sygnał i reszta krótsza niż 48
  próbek mają jawnie przetestowane zachowanie;
- wszystkie wyniki są skończone, a błędne parametry są odrzucane.

### 7.2. Testy integracyjne

- ten sam sygnał kanałowy po agregacji daje te same grupy nośne, które trafiają
  do NMM;
- lewy i prawy kanał zachowują różnicę poziomu oraz fazy;
- kontrfaktyczne `+6,0206 dB` z P-02 nadal daje oczekiwaną zmianę wejścia;
- tony i nośne wąskopasmowe AM 4, 10, 20, 40 i 60 Hz przechodzą przez prawdziwy
  gammatone i są poprawnie odzyskiwane przez P-03;
- przypadki 920, 940, 960, 990, 1010, 1040 i 1080 Hz sprawdzają bezpośrednio,
  że pierwsza rodzina aliasów nie udaje 80, 60, 40 ani 10 Hz;
- P-03 zachowuje wiele pików i nie kasuje różnicy między uszami;
- włączenie CET/ASSR nadal nie zmienia cech pobieranych przed tymi etapami;
- schema 2–5 replay daje dotychczasowy wynik, a LegacyV1 pozostaje bitowo
  zgodny na wspieranej platformie;
- nowa schema odtwarza wynik i odrzuca zmieniony filtr lub hash.

### 7.3. Benchmarki regresyjne

Po integracji trzeba:

1. uruchomić pełny benchmark P-15 amplitudy, fazy i aliasów;
2. ponowić zamrożony benchmark P-03 i wymagać przejścia jego obecnych progów;
3. ponowić macierz poziomu P-02;
4. ponowić benchmark replik P-06 dla docelowego Candidate, ponieważ zmiana
   wejścia może zmienić rozkład score i wymagany panel seedów;
5. zapisać różnice wyników Candidate przed/po zmianie bez wymagania ich bitowej
   zgodności;
6. uruchomić pełne testy Rust, Python, eksport CLI i replay.

Koszt czasowy i pamięciowy ma być zapisany. Wzrost czasu pełnej ewaluacji o
więcej niż 25% na tym samym fixture uruchamia optymalizację implementacji albo
udokumentowaną decyzję, ale nie pozwala osłabić progów jakości filtra.

## 8. Warunki zamknięcia P-15

P-15 otrzyma status `implemented` dopiero, gdy:

1. CandidateV2 używa wersjonowanego filtra spełniającego zmierzone progi;
2. P-03 i wejście NMM korzystają z tych samych zdecymowanych kanałów i czasu;
3. amplituda oraz faza użytecznego pasma przechodzą testy;
4. aliasy spoza nowego Nyquista są tłumione zgodnie ze specyfikacją;
5. sygnatura i replay jednoznacznie identyfikują filtr;
6. stare schematy oraz LegacyV1 zachowują dotychczasowy wynik;
7. benchmarki P-02, P-03 i P-06 zostały ponowione i mają zapisany wynik;
8. artefakt `benchmarks/p15` oraz pełne testy repozytorium są zielone.

## 9. Wynik odbioru

Wdrożenie spełniło zamrożone kryteria:

- tętnienie 0–80 Hz: 0,00149 dB przy limicie 0,01 dB;
- tłumienie od 500 Hz: 81,05 dB przy minimum 80 dB;
- największy błąd amplitudy sinusów w paśmie: 0,00147 dB;
- największy błąd fazy: mniej niż `1e-12°`;
- najgorszy zmierzony alias: −86,88 dB;
- narzut mediany pełnej ewaluacji: 18,9% przy limicie 25%;
- P-03: wszystkie 8 kryteriów zaliczone;
- P-02: 200 pomiarów, gain schema 6 równy `0.8136854020009808`;
- P-06: 1600 realizacji i 14 400 wyników; najmniejszy przechodzący panel nadal
  ma 16 replik.
- pełny test Rust: 1363 zaliczone, 0 błędów, 11 celowo pominiętych; testy
  Python: 64 zaliczone.

Dowody znajdują się w [`benchmarks/p15`](benchmarks/p15), a zgodność schema 5
w [`baselines/compatibility/p15_schema5_block_average`](baselines/compatibility/p15_schema5_block_average).

## 10. Czego P-15 nie rozwiązuje

- biologicznej poprawności częstotliwości odcięcia 80 Hz;
- nieliniowego modelu komórek rzęsatych i kompresji ślimakowej;
- kalibracji ludzkiego ASSR i PLV;
- dynamiki CandidateV2 oraz nowego scoringu;
- wyboru najlepszego presetu;
- skrócenia zamrożonego protokołu P-10.

Te zadania należą odpowiednio do przyszłych zmian modelu, P-04, P-05, P-08,
P-12 i późniejszego wznowienia P-10.

## 11. Źródła

- [Crochiere i Rabiner 1975 — FIR dla decymacji i układy wielostopniowe](https://web.ece.ucsb.edu/Faculty/Rabiner/ece259/Reprints/087_optimum%20fir%20digital%20filters)
- [Parks i McClellan 1972 — projektowanie liniowofazowych FIR](https://doi.org/10.1109/TCT.1972.1083419)
- [Kaiser i Schafer 1980 — okno I0-sinh/Kaisera](https://doi.org/10.1109/TASSP.1980.1163349)
- [Hohmann 2002 — kontrolowana analiza filtrem gammatone](https://www.amtoolbox.org/amt-1.6.0/doc/models/hohmann2002.php)
- [Dau, Kollmeier i Kohlrausch 1997 — bank filtrów modulacyjnych](https://pubmed.ncbi.nlm.nih.gov/9373976/)
- [Jepsen, Ewert i Dau 2008 — osobny filtr obwiedni i analiza modulacji](https://pubmed.ncbi.nlm.nih.gov/18646987/)
- [Widmann, Schröger i Maess 2015 — raportowanie odpowiedzi, fazy i artefaktów filtrów](https://pubmed.ncbi.nlm.nih.gov/25128257/)

## 12. Decyzja o kolejności

P-15 jest zamknięte. Następne jest P-05, a później P-04 zgodnie z rejestrem.
P-10 pozostaje
zamrożone, ponieważ filtr zmieni wejście i może zmienić rozkład wyników
CandidateV2. Do kosztownej optymalizacji wrócimy dopiero na ustabilizowanym
modelu i scoringu.
