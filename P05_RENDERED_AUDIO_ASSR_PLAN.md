# P-05 — odpowiedź na rytm rzeczywistego dźwięku

**Status:** `planned`
**Stan audytu i researchu:** 2026-09-21
**Stan wdrożenia:** P-05A/B oraz audyt P-05C/ds005048 `implemented` — 2026-09-21;
szersza walidacja P-05C i końcowy holdout `planned`.
**Przejrzany kod:** `64ba207` — po wdrożeniu P-02, P-03 i P-15
**Źródło statusu:** [NMM_DEVELOPMENT_REGISTER.md](NMM_DEVELOPMENT_REGISTER.md)
**Zależności:** P-02, P-03, P-06 i P-15; odpowiedź dynamiczna: P-04;
walidacja biologiczna: P-12; użycie w score: P-08.

## 1. Zaktualizowany cel

P-05 ma sprawdzać, jakie rytmy docierają do modelu z rzeczywiście
wyrenderowanego dźwięku i jak odpowiedź modelu jest z nimi związana. Dla
każdego rozróżnialnego rytmu trzeba osobno opisać siłę odpowiedzi, zgodność
czasową z bodźcem, jakość pomiaru i różnicę względem kontroli.

ASSR to odpowiedź układu słuchowego na powtarzający się bodziec. Wykrycie
rytmu w audio jest opisem bodźca; dopiero analiza osobnej odpowiedzi
neuronalnej może dać miarę ASSR. Sam filtr albo widmo obwiedni nie dowodzi,
że mózg zsynchronizował się z dźwiękiem.

**Decyzja po audycie:** kierunek jest dobry, lecz wcześniejszy zakres mieszał
pomiar bodźca, model odpowiedzi i jego walidację. Rozdzielamy zadanie na
P-05A (analizator i kontrole), P-05B (integracja z dynamiką P-04) oraz P-05C
(sprawdzenie na danych w P-12). Całe P-05 pozostaje `planned` do odbioru tych
etapów. P-05A można wdrożyć teraz bez czekania na EEG i bez tworzenia drugiego
konkurencyjnego modelu korowego.

## 2. Wynik audytu kodu

| Miejsce | Obecne zachowanie | Potrzebna zmiana |
|---|---|---|
| `src/auditory/assr.rs::active_modulators` | Czyta tylko `kind == 4 || kind == 5`; waży częstotliwości przez deklarowane depth × volume | Nowa ścieżka pobiera rytmy i referencje z próbek audio, niezależnie od typu generatora |
| `src/pipeline.rs::prepare_canonical_auditory_state` | Jedna średnia gainów mnoży AC wszystkich grup obu uszu; przy CET dotyczy szybkiej gałęzi | Zachować różne tempa, uszy i nośne; nowy analizator nie może dziedziczyć tej transformacji metadanych |
| `AssrTransfer::apply` | Istnieje filtr FFT, ale główny pipeline go nie wywołuje | Samo podłączenie tej funkcji nie rozwiązuje pomiaru fazy, kontroli ani walidacji |
| `diagnostics_for_modulation` | Jitter jest funkcją samej częstotliwości, a `phase_consistency_heuristic` i `expected_plv_ceiling` zawierają tę samą wartość | Rozdzielić jawne założenie od pomiaru odpowiedzi; brak danych oznacza brak wyniku |
| `src/neural/performance.rs::compute_plv` | Porównuje EEG z idealnym sinusem o częstotliwości wskazanej przez preset | W nowej ścieżce odnieść odpowiedź do rzeczywistej obwiedni, z zachowaniem wspólnego czasu |
| `src/auditory/candidate_features_v1.rs` | P-03 zachowuje widma mocy i zgodność faz między kanałami bodźca | PSD nie zawiera pełnej fazy w czasie; potrzebne są również zachowane próbki obwiedni P-15 |
| `src/neural/candidate_v2.rs` | Algebraiczny szkic zawiera ręczny bonus 40 Hz; score nadal pochodzi z dotychczasowej ścieżki korowej | W P-04 mierzyć własną dynamiczną odpowiedź; nie traktować bonusu jako wyniku walidacji |
| `src/bin/assr_condition_bridge.rs` | Generuje proxy z podanej częstotliwości i krzywych gain; nie renderuje bodźca | Nowy most walidacyjny musi porównywać odpowiedź na udokumentowany bodziec |

Istotny szczegół: P-03 przechowuje kanałowe obwiednie w
`AuditoryPreparedState.candidate_left_channels/candidate_right_channels` przed
CET/ASSR, lecz eksport `CandidateStimulusFeaturesV1` zawiera ich podsumowania.
P-05 ma wykorzystać istniejące próbki, bez odtwarzania fazy z PSD i bez
ponownego renderowania audio. `cross_channel_phase_consistency` opisuje
zgodność kanałów słuchowych, nie synchronizację neuronów ani prób EEG.

Sprawdzenie obecnej formuły jittera daje dla 20/40/80 Hz odpowiednio
około 10,98/7,93/5,56 ms, a dla wynikającego z niej `expected_plv_ceiling`
0,386/0,137/0,020. Formuła nie ma lokalnego minimum jittera przy 40 Hz.
Nie jest odtworzeniem wyniku Johnson et al. ani oszacowaniem z sygnału.
Nie należy naprawiać tego przez wpisanie kolejnej krzywej wymuszającej 40 Hz.

W audycie uruchomiono `cargo test --locked --lib auditory::assr::tests -- --nocapture`:
**29 passed, 0 failed**. To potwierdza działanie obecnego kodu. Testy kształtu
założonej krzywej i oddzielnych pól nie potwierdzają mechanizmu biologicznego.

## 3. Co wynika z badań

Poniżej oddzielamy wynik badania od naszej decyzji projektowej. Jest to
ukierunkowany przegląd badań pierwotnych i metod, nie przegląd systematyczny.
Przeszukano także nowsze publikacje; datą odcięcia jest 2026-09-21.
Tam, gdzie dostępny był tylko abstrakt, nie przyjmujemy liczbowych parametrów
modelu bez pełnej metody i danych.

### 3.1. Duża odpowiedź uśredniona nie oznacza dużej odpowiedzi w każdym cyklu

[Johnson et al. 2024](https://www.nature.com/articles/s41598-024-66697-4)
badali EEG i sygnały warstw A1 u sześciu szczurów, dla 20–80 Hz. Silny ASSR
przy 40 Hz wiązał się z większą powtarzalnością czasową, a nie największą
amplitudą chwilową ani większą zgodnością faz między warstwami.

**Wniosek projektowy:** mierzyć osobno amplitudę/moc pojedynczych odpowiedzi,
odpowiedź uśrednioną względem bodźca i stabilność fazy. To podstawa testu
rozdzielającego mechanizmy, nie gotowa krzywa jittera dla człowieka i nie
nakaz, aby każdy preset osiągał maksimum przy 40 Hz.

### 3.2. Nośna, poziom, głębokość i obecność innych dźwięków mają znaczenie

[Ross et al. 2000](https://pubmed.ncbi.nlm.nih.gov/10955634/) w ludzkim MEG
mierzyli amplitudę i fazę przy różnych tempach, poziomach, głębokościach oraz
nośnych. W wolniejszych warunkach silne bywały harmoniczne.
[Ross et al. 2003](https://pubmed.ncbi.nlm.nih.gov/14644459/) pokazali zależność
ASSR od nośnej i tłumienie przez dodatkowy dźwięk.
[Mühler et al. 2018](https://link.springer.com/article/10.1007/s00405-018-5097-y)
stwierdzili interakcje przy jednoczesnym pobudzaniu 40 i 80 Hz u ludzi.

**Wniosek projektowy:** utrzymać strukturę tempo × ucho × nośna oraz poziom
z P-02. Osobno analizować harmoniczne i dwa niezależne rytmy. Iloczyn trzech
niezależnych gainów i liniowe dodawanie odpowiedzi mogą być prostym modelem
porównawczym, ale ich trafność wymaga sprawdzenia. Nie kopiować amplitud MEG
do jednostek EEG ani nie ekstrapolować jednego pomiaru na całe 0,5–80 Hz.

### 3.3. Potrzebna jest kontrola z dźwiękiem bez zamierzonej modulacji

[Yin et al. 2011](https://pmc.ncbi.nlm.nih.gov/articles/PMC3059165/) w A1
czuwających makaków rozdzielali zmianę częstości wyładowań i synchronizację.
Porównanie z niemodulowaną nośną prowadziło do innych wniosków niż porównanie
wyłącznie z ciszą.

**Wniosek projektowy:** stosować ciszę oraz niemodulowany bodziec dopasowany
pod względem nośnej, poziomu i czasu. Naturalna obwiednia szumu może wywoływać
reakcję także bez LFO; nie wymagamy dokładnie zerowego ASSR każdej kontroli.
Wymagamy kontrolowanej częstości fałszywych wykryć i jawnego porównania.
Vector strength liczony ze spike'ów nie jest zamiennikiem metryki EEG.

### 3.4. PLV wymaga kontroli liczby obserwacji i jakości sygnału

[Vinck et al. 2010](https://pubmed.ncbi.nlm.nih.gov/20114076/) opisali bias PLV
dla skończonej liczby obserwacji oraz estymator PPC.
[van Diepen i Mazaheri 2018](https://www.nature.com/articles/s41598-018-20423-z)
pokazali w symulacjach wpływ amplitudy, SNR i odpowiedzi wywołanych na ITPC.

**Wniosek projektowy:** raportować liczbę niezależnych prób, szum i niepewność;
odróżniać synchronizację w czasie od zgodności między próbami. Samo dodanie
PPC nie usuwa wpływu SNR. Pokrywające się okna ani kolejne próbki filtrowanego
sygnału nie są niezależnymi powtórzeniami eksperymentu.

### 3.5. Dudnienie binauralne potrzebuje osobnego mechanizmu

[Schwarz i Taylor 2005](https://pubmed.ncbi.nlm.nih.gov/15721080/)
badali odpowiedzi na dwa różne tony podawane osobno do uszu i porównywali je
z dudnieniami powstającymi w jednym uchu. Połączenie binauralne zachodzi
centralnie.

**Wniosek projektowy:** dwa stałe tony o różnych częstotliwościach w osobnych
uszach mogą nie mieć odpowiedniej modulacji w żadnej obwiedni monauralnej.
P-05A nie może obiecywać wykrycia „każdego modulatora” ani utożsamiać braku
piku obwiedni z brakiem możliwej odpowiedzi binauralnej. Modelowanie tego
mechanizmu przekazujemy do P-14; wynik bieżący oznacza zakres ograniczony do
modulacji obwiedni, z jawnym brakiem obsługi centralnych beatów. Nie sumujemy
audio obu uszu, by sztucznie stworzyć taką modulację.
Ten podzakres P-14 potrzebuje reprezentacji różnic czasu/fazy sygnałów usznych
przed utratą struktury nośnej. Samo sprzężenie półkul korowych nie zastępuje
modelu centralnego przetwarzania binauralnego.

## 4. Zakres i kolejność wdrożenia

### P-05A — analizator, referencje i kontrole; wdrożone 2026-09-21

1. Wprowadzić wersjonowany kontrakt wejścia: skalibrowane próbki obwiedni
   po P-15, fs, początek czasu, maska ważnych próbek, ucho/kanał/grupa,
   opis poziomu oraz lista badanych częstotliwości. Piki wykryte z audio
   odróżnić od częstotliwości zadanych protokołem testu.
2. Zbudować referencje fazowe z tych próbek przed CET, gainem ASSR i bramką.
   Zachować wiele rytmów; komponentów nierozdzielalnych przy danym czasie
   obserwacji nie raportować jako dwóch pewnych odpowiedzi. Uwzględnić zakres
   0,5–80 Hz, ale nie deklarować jednakowej walidacji biologicznej całego pasma.
3. Przyjmować osobno sygnał odpowiedzi z oznaczeniem pochodzenia:
   `synthetic`, `legacy_model`, `candidate_dynamic` albo `observed_eeg`.
   Bez sygnału odpowiedzi zwracać wyłącznie cechy bodźca. Adapter Legacy może
   służyć porównaniom; nie zamienia dotychczasowego modelu w nowy Candidate.
4. Zaimplementować wspólne miary odpowiedzi z sekcji 5, ich warunki ważności
   i kontrolę fałszywych wykryć. Nie używać heurystycznego jittera jako pomiaru.
5. Dodać jawne pary bodziec–kontrola w benchmarku. Kontrolę buduje manifest
   eksperymentu: dla dowolnego złożonego presetu wyłączenie dwóch typów LFO
   nie gwarantuje usunięcia rytmu. Brak dopasowanej kontroli ma być widoczny.
6. Dodać eksport/replay i benchmark P-05. Nowe pola są diagnostyczne i nie
   zmieniają score, wejścia starego NMM ani znaczenia `--assr`.

Nie dodajemy na tym etapie produkcyjnego filtra „biologicznego ASSR” z
gwarantowanym szczytem 40 Hz. Prosty, jawny transfer zespolony może być
fixture'em do testu analizatora i późniejszym modelem porównawczym. Parametry
amplitudy, fazy i opóźnienia takiego fixture'u są znane, a nie wyuczone na
wynikach testu.

### P-05B — rzeczywista odpowiedź Candidate; wdrożone z P-04

1. Zasilić mały model dynamiczny czystym, wersjonowanym wejściem P-03/P-15.
   W nowej ścieżce nie używać metadanych LFO do tłumienia ani wyboru rytmu.
2. Podłączyć jego własny przebieg odpowiedzi do analizatora P-05A; oszacować
   amplitudę, synchronizację i zmienność czasu z przebiegów, nie z samego tempa.
3. Ustalić jedno miejsce modelowania rezonansu korowego. Gdy realizuje go
   dynamika P-04, nie nakładać dodatkowo starej krzywej ASSR i bonusu 40 Hz.
4. Przeprowadzić odzyskiwanie znanych parametrów i testy wrażliwości.
   Dopasowywać tylko parametry możliwe do rozróżnienia na dostępnych danych.

### P-05C — ocena empiryczna; w P-12

1. Zamrozić populację docelową, protokół, miary i modele porównawcze.
2. Porównać predykcję z ludzkim EEG/MEG na danych rozwojowych, a potem na
   odłożonych uczestnikach. Oddzielić kalibrację i ocenę; nie dobierać kanałów,
   pasm ani progów po zobaczeniu wyniku holdout.
3. Testować różne tempa, nośne, poziomy i głębokości w zakresie twierdzeń.
   Zapisywać wynik negatywny i zakres bez danych zamiast ogłaszać ogólną
   walidację na podstawie jednego warunku 40 Hz.
4. Dopiero dowody z P-12 mogą uzasadnić wpływ metryk na scoring w P-08.

## 5. Kontrakt pomiaru, który trzeba ustalić przed kodowaniem

### Sygnał i czas

- Wykorzystywać próbki obu uszu osobno; wagi integracji wybierać jawnie na
  podstawie bodźca, bez dopasowania ich do maksymalnego PLV odpowiedzi.
- Odrzucać rozruch oraz brzegi wszystkich użytych filtrów z obu sygnałów
  według wspólnej maski. P-15 ma kompensowane opóźnienie FIR 6 ms; nie odejmować
  go drugi raz. Opóźnienie biologiczne front-endu jest osobną częścią modelu.
- Zapisać filtr analizy, jego pasmo, czas okna i rzeczywistą rozdzielczość.
  Zero-padding nie zwiększa zdolności rozdzielenia bliskich rytmów.
- Częstotliwości wybierać z bodźca albo protokołu, nigdy przez szukanie
  największej odpowiedzi i sprawdzanie jej na tych samych danych bez korekcji.

### Amplituda i faza

- Dla wyrównanych prób i zespolonych współczynników odpowiedzi `Y_k(f)`
  rozróżniać `mean(|Y_k|²)` od `|mean(Y_k)|²`. Druga miara maleje przy
  rozrzucie fazy nawet wtedy, gdy siła poszczególnych odpowiedzi się nie zmienia.
  Jawnie zapisać normalizację, jednostkę i wyrównanie do fazy bodźca.
- Osobno raportować PLV bodziec–odpowiedź w czasie oraz ITPC między
  niezależnymi próbami wyrównanymi do bodźca. Dla takich prób można liczyć
  `PPC = (K * PLV² - 1) / (K - 1)` przy `K > 1`; wynik może być ujemny.
  Nie stosować interpretacji niezależnych prób do K skorelowanych próbek.
- Mierzyć szum/SNR w ustalonym paśmie odniesienia, wykluczając inne rytmy,
  harmoniczne i przeciek widmowy. Przy braku sygnału nie nadawać fazie znaczenia.
- Średnia faza przy jednym tempie określa opóźnienie tylko modulo okres.
  Bezwzględna latencja wymaga dodatkowego odniesienia czasowego albo
  uzasadnionego rozwinięcia fazy w wielu częstotliwościach. Rozrzut opóźnień
  między cyklami wymaga identyfikowalnych cykli i dostatecznej jakości sygnału.
- Zależność `R = exp(-0.5 * (2π f σ_t)²)` jest kontrolą matematyczną dla
  założonego gaussowskiego jittera. Odwrócenie jej nie daje niezależnego pomiaru
  neuronalnego jittera; w szczególności niski SNR również obniża R.
- Dla transferu `H(f)` amplituda skaluje się przez `|H|`, a moc przez `|H|²`.
  Współczynnik nazwany „energy gain” nie może niejawnie mnożyć amplitudy.

### Kontrole i powtórzenia

- Bodziec i kontrola: ta sama rodzina nośnej, geometria, czas, profil poziomu
  i w miarę możliwości sparowane strumienie szumu. Wyrównać faktycznie
  wyrenderowany RMS/poziom; samo ustawienie `depth=0` zmienia też RMS AM.
  Podać odchyłki dopasowania; nie wymagać identycznych prążków bocznych, które
  są skutkiem samej modulacji.
- Odróżnić powtórzenie tego samego audio przy niezależnym szumie neuronowym
  od nowej realizacji nośnika. Powielenie identycznego deterministycznego
  wyniku nie tworzy niezależnych prób. P-06 panel score nie określa automatycznie
  liczby prób wystarczającej dla ITPC.
- Zamrożony losowy szum może mieć powtarzalną obwiednię. Porównywać też nowe
  realizacje nośnika i kontrolę niezwiązaną z bodźcem; zachować oba źródła
  zmienności w manifeście.
- Do kontroli fazowej stosować niezależne randomizacje między próbami lub
  odpowiednio skonstruowane dane zerowe. Jeden stały shift idealnego sinusa
  nie obniża PLV i nie jest poprawną kontrolą braku synchronizacji.
- Brak odpowiedzi, za krótki sygnał, niska jakość fazy, brak kontroli lub
  nieobsługiwany mechanizm mają osobne statusy i wartości `null`, zamiast
  domyślnego zera lub idealnej synchronizacji.

## 6. Dane, które mamy, i czego nimi nie sprawdzimy

Repozytorium ma zbiór ds005048 oraz adapter EEG. Według
[publikacji źródłowej](https://www.nature.com/articles/s41598-024-63727-z)
i [repozytorium danych](https://github.com/OpenNeuroDatasets/ds005048) bodźcem
była nośna 5 kHz przerywana z częstością 40 Hz, z wypełnieniem 4%, a przerwy
między próbami zawierały ciszę. Badano starsze osoby z otępieniem.

To może sprawdzać wybrany komponent w konkretnym protokole. Nie identyfikuje
krzywej odpowiedzi po częstotliwości ani zależności od poziomu i głębokości.
Cisza nie zastępuje niemodulowanej nośnej. Opis poziomu w publikacji nie daje
podstaw do automatycznego przypisania precyzyjnego dB SPL z P-02.

Aktualny konwerter emituje tylko zdarzenia `Stimulus`, używa pierwszego kanału
i nie oblicza ITPC/PLV między próbami — zob.
[opis adaptera](benchmarks/public_eeg/ds005048_real_layout.md) oraz
[zakres benchmarku](benchmarks/public_eeg/README.md).
PLV między obszarami mózgu w publikacji nie jest PLV bodziec–odpowiedź.
Obecny most modelu operuje wyłącznie tempem, więc nie odwzorowuje tego bodźca.

Przed walidacją P-05C potrzebny jest audyt synchronizacji bodźca z EEG,
polityki kanałów i artefaktów oraz danych obejmujących więcej temp i kontrolę
niemodulowaną. Odtworzony bodziec oznaczać jako rekonstrukcję; bez oryginalnego
audio i dokładnej synchronizacji nie deklarować pomiaru absolutnej latencji.
Brak odpowiedniego datasetu pozostaje jawną luką P-12; nie blokuje P-05A.

## 7. Testy i warunki odbioru

Dokładne tolerancje numeryczne, liczby prób i budżet czasu trzeba zapisać
w manifeście przed uruchomieniem benchmarku. Są kryteriami inżynierskimi,
nie wartościami biologicznymi wyprowadzonymi z samych cytowanych artykułów.

| Grupa | Sprawdzian | Warunek |
|---|---|---|
| Pochodzenie | To samo audio z innymi metadanymi LFO; inne audio przy tych samych etykietach | Nowy wynik zależy od próbek; metadane nie zastępują pomiaru |
| Skala | Znany gain i opóźnienie; stała amplituda z różną fazą między próbami; amplituda rosnąca przy stałej fazie | Poprawne jednostki i rozdzielenie mocy pojedynczych prób od mocy uśrednienia |
| Jitter | Znane opóźnienia i kontrolowany rozrzut w syntetycznych odpowiedziach | Odzyskanie wartości w zadanej tolerancji; brak „pomiaru” jittera z samej częstotliwości |
| Brak synchronizacji | Losowe fazy między próbami i różne liczby prób | PPC/ITPC zgodne z kontrolą i niepewnością; bias małego K nie jest efektem biologicznym |
| Jakość | Zmienny SNR przy tym samym mechanizmie odpowiedzi; cisza; za krótki sygnał | Spadek pewności i poprawne statusy; brak pozornego PLV z zerowej amplitudy |
| Wiele rytmów | Dwa rozdzielalne tempa, harmoniczne, bliskie tempa, różne rytmy w uszach, przeciwne fazy | Osobne wyniki albo jawna nierozdzielalność; brak przypadkowego kasowania przez średnią uszu |
| Czas | Znany shift, brzegi filtrów, rozruch, stała oraz zmienna faza wejściowa | Poprawna oś czasu, wykryte ograniczenia latencji, brak sztucznej reakcji od brzegu |
| Kontrole audio | AM i niemodulowana nośna przy wyrównanym poziomie, szum o wielu seedach, cisza | Raportowana różnica i kontrolowany błąd fałszywych wykryć, nie obowiązek zera w każdym szumie |
| Binaural | Dwa stałe tony w osobnych uszach oraz dwa tony w jednym uchu | Rozdzielenie centralnego mechanizmu od akustycznego dudnienia; brak sztucznego miksowania uszu |
| Reprodukowalność | Powtórny eksport/replay; zmiana parametrów analizy lub referencji | Ten sam wynik dla tej samej sygnatury; wykrycie niezgodności |
| Kompatybilność | Legacy i zapisane schema 2–6 | Dotychczasowe wyniki i znaczenie pól zachowane |

W benchmarku zacząć od małego zestawu analitycznego i istniejących renderów
P-03/P-15, uzupełnionych o fazę i kontrole. Wiele eksperymentów z jitterem
wykonać na tanich sygnałach 1 kHz bez kosztownego renderowania i NMM.
Przed rozszerzeniem zmierzyć runtime; nie uruchamiać zamrożonego P-10.
Progi detekcji wybierać na osobnych fixture'ach, a sprawdzian wykonać na
odłożonych seedach; wiele pików wymaga jawnej korekcji wielokrotnych porównań.

**Odbiór P-05A:** poprawny analizator na znanych sygnałach, testy kontrolne,
integracja diagnostyczna, zgodny eksport/replay oraz koszt zapisany w raporcie.
Nie wymaga maksimum 40 Hz ani biologicznej predykcji bez P-04.

**Odbiór P-05B:** własna odpowiedź dynamicznego Candidate zasila analizator,
parametry przechodzą odzyskiwanie, a rezonans nie jest naliczany wielokrotnie.
Jeśli zmienia się aktywny wynik, ponowić odpowiedni benchmark P-06.

**Odbiór P-05C:** protokół i raport na prawdziwych danych, porównanie z prostym
modelem akustycznym i modelem liniowym, niepewność oraz zakres poparcia
empirycznego. Negatywny wynik jest wynikiem audytu; nie zezwala na promocję
mechanizmu ani twierdzenie o skuteczności presetów.

## 8. Mapa zmian do następnego planu implementacyjnego

- `src/auditory/`: nowy moduł analizy odpowiedzi i kontrakt referencji;
  obecny `assr.rs` zachowuje historyczną semantykę.
- `src/pipeline.rs`: udostępnienie czystych próbek, wspólnego czasu i źródła
  odpowiedzi; nowa diagnostyka z osobną rewizją w sygnaturze.
- `src/neural/performance.rs`: nowe miary jako osobny kontrakt;
  nie zmieniać znaczenia istniejącego `plv` w starych eksportach.
- `src/export.rs`, CLI/API i replay: wersjonowane wyniki, statusy braków,
  parametry filtrów/okien, referencje i identyfikatory prób. Numer nowej
  schemy ustalić przy wdrożeniu; schema 2–6 odtwarzać historycznie.
- `benchmarks/p05/`: manifest, pary kontroli, wyniki i raport kosztu.
- P-04 oraz `tools/public_eeg_benchmarks/`: późniejsze adaptery odpowiedzi
  dynamicznej i rzeczywistych powtórzeń EEG, bez nadpisywania starego mostu.

Powyższe sekcje zachowują ustalenia audytu sprzed implementacji. Zakres
wdrożenia i granice poniżej rozstrzygają, co jest już dostępne w kodzie.


## 9. Wdrożenie P-05A i wynik odbioru

Dodano `auditory::assr_analysis` z publicznym API pomiaru osobnych przebiegów
referencji i odpowiedzi, walidacją czasu/prób, kontrolą jakości, wieloma
częstotliwościami i jawnymi statusami brakujących danych. Miary amplitudy,
mocy pojedynczych prób, mocy uśrednienia, zgodności faz w oknach i między
niezależnymi próbami mają oddzielne pola. PPC ma jackknife SE, a test fazowy
korzysta z powtarzalnych surogatów i korekcji liczby porównań.

Do pomiaru czasu używamy zespolonej demodulacji z oknem Hann, bez nowego filtra
biologicznego. `time_plv` oznacza średnią zgodność faz w niepokrywających się
oknach wewnątrz prób, nie próbka-po-próbce PLV Hilberta. Rozrzut lagów między
próbami jest miarą kołową; jitter cykli i absolutna latencja są dostępne tylko
z jawnymi parami znaczników zdarzeń. Samo tempo nie generuje jittera.

Integracja jest **opcjonalna**, przez `SimulationConfig.assr_analysis_enabled`
lub `evaluate --assr-analysis`. Wymaga front-endu Candidate P-03/P-15 i jawnego
profilu poziomu. W historycznej ścieżce (`candidate_dynamics: None`) włącza schema 7 z parametrami analizy w sygnaturze. Eksport
zapisuje wyniki, statusy, identyfikatory i hashe próbek; replay je porównuje.
Wyłączenie zachowuje schema 6, stary score i dotychczasowy koszt obliczeń.

Adapter zachowuje 32 kanały na ucho i porównuje je z tym samym łącznym wyjściem
obecnego modelu korowego, oznaczonym `legacy_model`. Nie przypisuje tego EEG
konkretnemu uchu. Dodatkowe odcięcie początku wynosi 1 s od startu symulacji
korowej, a końca 6 ms. Ustawienia i ważny zakres są zapisane. Jedna realizacja
pipeline'u nie tworzy niezależnych prób: ITPC/PPC, moc uśrednienia i test
istotności pozostają w niej `null`. Agregacja score P-06 nie jest eksperymentem
ASSR. Kontrola musi być jawnie dostarczona przez protokół.

[Benchmark P-05](benchmarks/p05/README.md) przeszedł zamrożone progi:

- 10 warunków analitycznych: pięć temp, z jitterem i bez;
- 100 testów zerowych na osobnych seedach: 6 fałszywych detekcji, przy
  inżynierskim limicie 8/100; przedział Wilsona 95% to około 2,8–12,5%, więc
  nie jest to dowód populacyjnej granicy błędu 8%;
- 24 pary wyrenderowanej modulacji i kontroli o wyrównanym RMS: wszystkie
  przechodzą, dla 3 nośnych, 2 temp, 2 głębokości i 2 poziomów;
- maksymalny błąd amplitudy 0,0000294, fazy 0,0000478 rad, kołowego rozrzutu
  opóźnień 0,0386 ms; błąd dopasowania poziomu poniżej 0,000001 dB;
- finalny przebieg release około 13,8 s, przy limicie 180 s.

Pełny odbiór regresji: 1387 testów Rust zaliczonych, 0 błędów, 11 pominiętych;
64 testy Python zaliczone. Replay historycznej schema 6 oraz nowej schema 7
przechodzi. Dla 5-sekundowego presetu mediana czasu CLI z eksportem wzrosła
z 0,972 do 1,002 s (3 pomiary na tryb), przy dokładnie identycznym score.
To pomiar jednego przypadku, nie ogólna granica narzutu.

To odbiór inżynierski na syntetycznych odpowiedziach. P-05B wdrożono następnie
z P-04; dalszy zakres P-05C pozostaje częścią P-12 (aktualny odbiór poniżej).

## 10. Integracja P-05B — 2026-09-21

Schema 8 automatycznie analizuje własny przebieg E-I odpowiedniego ucha,
z `response_source=candidate_dynamic` i jednostką
`dimensionless_population_difference`. Referencje to 64 czyste kanały P-03/P-15.
Wspólna maska usuwa pierwszą sekundę rozruchu kory i 6 ms końca FIR; opóźnienie
FIR nie jest odejmowane ponownie. Stare gainy ASSR i bonus 40 Hz nie działają.
W pojedynczym przebiegu ITPC/PPC pozostają niedostępne. Osobny benchmark
sprawdza 16 niezależnych realizacji modelu na każde z pięciu tempów, bez
utożsamiania ich z próbami EEG ludzi ani z oknami jednego sygnału.

Odzyskiwanie parametrów, dopasowane kontrole audio i zakres ograniczeń:
[P04_DYNAMIC_CANDIDATE_PLAN.md](P04_DYNAMIC_CANDIDATE_PLAN.md) oraz
[benchmarks/p04/README.md](benchmarks/p04/README.md).
Schema 7 nadal odtwarza historyczne źródło `legacy_model`.

## 11. P-05C — wdrożenie audytu ds005048

Nowy [plan i protokół](P12_P05C_EMPIRICAL_VALIDATION_PLAN.md) oraz
[raport](benchmarks/p12/results/development.md) realizują zakres rozwojowy.
Nowy most odtwarza opisane audio 5 kHz / 40 Hz / 4% duty i uruchamia frontend
P-03/P-15 oraz rzeczywisty WC. Historyczny most rate-only pozostaje osobnym,
starym narzędziem. Porównujemy Candidate z akustyką, filtrem liniowym i stałą
średnią, na tych samych uczestnikach i próbach, z kalibracją wyłącznie na treningu.

Pełne źródła 35 osób są sprawdzone; analizę wykonano na 26 osobach, 7 stanowi
zamknięty holdout, 2 wykluczono na podstawie metadanych. Primary to SNR 40 Hz
na Fz; Cz jest analizą pomocniczą. Moc ma jawne nieokreślone jednostki źródłowe.
Różnica bodziec–cisza wynosi 0,849 dB (95% CI [0,374; 1,353]). Candidate,
akustyka i filtr mają ten sam błąd 1,194 dB: dwa warunki z liniową kalibracją
nie identyfikują przewagi mechanizmu. To nierozstrzygający wynik porównania,
nie potwierdzenie biologii WC.

Audyt ujawnił rozbieżność markerów SET/TSV do 4 ms. Pomiary fazy otrzymują
status `marker_disagreement` i `null`; nie stroimy przesunięcia na EEG.
Nie mamy oryginalnego audio ani wiarygodnego poziomu fizycznego. Nadal brakuje
różnych temp, poziomów, głębokości oraz dopasowanej niemodulowanej kontroli.
Szersza walidacja C i promocja pozostają otwarte. Końcowego holdoutu nie
zużyto; ścieżkę `freeze`/`holdout` przetestowano na danych syntetycznych.
