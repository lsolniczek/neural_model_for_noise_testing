# P-03 — rozdzielenie nośnej, modulacji i poziomu

**Status:** `implemented`
**Priorytet:** P0
**Stan planu:** audyt, implementacja, testy regresji i benchmark odbiorczy zakończone 2026-09-17
**Źródło statusu:** [`NMM_DEVELOPMENT_REGISTER.md`](NMM_DEVELOPMENT_REGISTER.md)
**Zależności wejściowe:** P-02 i P-06 (`implemented`)
**Przekazuje wynik do:** P-04, P-05 i P-08

## 1. Zaktualizowany cel

P-03 ma zbudować poprawną reprezentację bodźca dla CandidateV2. Model ma
przechowywać osobno:

1. **nośną** — w których miejscach ślimaka znajduje się energia dźwięku;
2. **modulację** — jak szybko i jak mocno zmieniają się obwiednie dźwięku;
3. **poziom** — jak duże jest skalibrowane wejście akustyczne;
4. **stan** — osobne, jawne założenie o pobudzeniu słuchacza.

Częstotliwość nośnej nie może sama wybierać rytmu korowego. Tempo odpowiedzi
rytmicznej ma pochodzić z obwiedni faktycznie wyrenderowanego audio. Nośna i
poziom nadal mogą zmieniać **siłę** odpowiedzi, ponieważ układ słuchowy nie ma
jednakowej czułości dla wszystkich częstotliwości i poziomów.

P-03 kończy się na poprawnym ekstraktorze i kontrakcie wejścia CandidateV2.
Nie buduje jeszcze dynamicznego modelu korowego, nie kalibruje ludzkiego ASSR
i nie zastępuje produkcyjnego score. Te obowiązki należą odpowiednio do P-04,
P-05, P-12 i P-08.

## 2. Co już jest dobre

Repozytorium ma potrzebny fundament:

- bank gammatone tworzy obwiednie kanałów słuchowych;
- `CochlearFeatures`, `TemporalModulationFeatures` i `LatentStateEstimate` są
  osobnymi typami;
- CandidateV2 ma osobne moduły dla wolnych, alfa, beta i gamma modulacji;
- P-02 zachowuje skalibrowaną amplitudę i rozdziela profil wirtualny od pomiaru
  urządzenia;
- LegacyV1 jest wersjonowany i może pozostać bez zmian.

To oznacza, że nie trzeba zaczynać od zera. Obecne elementy są jednak głównie
diagnostyką i nie spełniają jeszcze celu P-03.

## 3. Wynik audytu obecnej implementacji

### 3.1. CandidateV2 nadal korzysta z wyniku LegacyV1

`model_version = candidate_v2` tworzy `candidate_cortical_response`, ale główny
model korowy i aktywny score nadal są liczone przez ścieżkę LegacyV1. Nowa
odpowiedź jest pomocniczym polem diagnostycznym. P-03 nie powinno udawać, że
CandidateV2 jest już osobnym NMM; właściwe przełączenie dynamiki jest zakresem
P-04.

### 3.2. Standaryzacja usuwa wielkość modulacji

Każde z czterech pasm jest obecnie centrowane i dzielone przez własne
odchylenie standardowe. Dzięki temu łatwo znaleźć częstotliwość zmian, ale
modulacja 10% może wyglądać podobnie do modulacji 80%. Tak policzone
`total_modulation_power` nie jest mocą bezwzględną i nie ma stałej jednostki.

Trzeba zachować równolegle:

- moc zmian obwiedni na stałej skali z P-02;
- siłę względną, czyli zmianę obwiedni odniesioną do jej średniej;
- widmo znormalizowane wyłącznie do porównania kształtu, jawnie nazwane jako
  wielkość bez jednostki.

Dla sinusoidalnej modulacji można porównać odzyskaną wartość z jej znaną
głębokością. Dla złożonego szumu należy mówić o względnym RMS/energii obwiedni,
a nie udawać, że istnieje jedna dokładna „głębokość modulacji”.

### 3.3. Analiza zaczyna się w niewłaściwym miejscu pipeline'u

Ekstraktor Candidate dostaje pasma po opcjonalnym CET i po tłumieniu ASSR,
które jest wyliczane z konfiguracji presetu. W efekcie cecha opisana jako
wyliczona z audio może już zawierać zmianę narzuconą przez metadane presetu.

P-03 ma pobierać skalibrowane obwiednie gammatone **przed** CET, bramką
korową i transferem ASSR. Dalsze moduły mogą czytać te cechy, lecz nie mogą ich
wcześniej modyfikować.

### 3.4. Cztery pasma są łączone zbyt wcześnie

Obecny kod najpierw agreguje kanały ślimakowe do czterech szerokich grup, potem
standaryzuje grupy i uśrednia je z równymi wagami. Literatura o bankach filtrów
modulacyjnych stosuje analizę obwiedni w kanałach słuchowych, a dopiero później
łączy informację między kanałami. Wczesne uśrednienie może ukryć modulację
lokalną, sztucznie wzmocnić słabe pasma albo zmieszać zgodne i niezgodne rytmy.

Docelowy kontrakt powinien przechować wynik co najmniej per ucho i per grupa
nośnej. Implementacja może analizować pełne kanały strumieniowo, aby nie
trzymać ogromnej macierzy próbek.

### 3.5. Uszy są uśredniane przed analizą

Jedna średnia lewego i prawego ucha może ukryć różne głębokości, fazy albo
rytmy binauralne. P-03 ma najpierw tworzyć cechy dla każdego ucha, a wspólną
cechę binauralną liczyć jako jawne podsumowanie. Różnica między uszami nie może
znikać przypadkiem.

### 3.6. „Dominująca częstotliwość” jest zbyt pewna

Próg 3% udziału największego koszyka widma jest ręczną stałą. Szum bez
zamierzonego LFO ma własne, losowe zmiany obwiedni i może wytworzyć najwyższy
koszyk. Ponadto obecny Candidate sumuje tylko zakres do 50 Hz, mimo że
ekstraktor i front-end dopuszczają modulację do 80 Hz.

Zamiast pojedynczej pewnej etykiety potrzebujemy listy pików wraz z ich mocą,
prominencją, szerokością i rozdzielczością pomiaru. Brak wystarczającego dowodu
na okresowy pik ma być poprawnym wynikiem. Zakres 50–80 Hz trzeba zachować dla
późniejszego modelu P-05, nawet jeśli P-04 nie skieruje go do modułu korowego.

## 4. Wnioski z badań

### 4.1. Częstotliwość nośnej i tempo modulacji są osobnymi osiami

Badanie fMRI u czuwających makaków pokazało oddzielne mapy częstotliwości
dźwięku i tempa modulacji; w rdzeniu kory słuchowej ich gradienty były w
przybliżeniu prostopadłe. To wspiera architekturę, w której nośna nie wybiera
z góry rytmu odpowiedzi ([Baumann et al. 2015](https://pubmed.ncbi.nlm.nih.gov/25590651/)).

Nie oznacza to pełnej niezależności każdego neuronu ani całej kory. Dlatego w
kodzie rozdzielamy osie danych i dopuszczamy później jawne, kalibrowane
interakcje między nimi.

### 4.2. Tempo powinno być stabilne, siła odpowiedzi może zależeć od nośnej

Dla modulacji około 40 Hz amplituda ludzkiego ASSR zmieniała się wyraźnie wraz
z częstotliwością nośnej; w badaniu odpowiedź dla 250 Hz była większa niż dla
4 kHz. Test P-03 nie może więc wymagać identycznej odpowiedzi neuronalnej dla
każdej nośnej ([Ross et al. 2003](https://pubmed.ncbi.nlm.nih.gov/14644459/)).

Poprawne wymaganie brzmi: zmiana nośnej nie zmienia **wykrytego tempa** tej
samej obwiedni, natomiast różnicę siły zachowujemy jako osobny efekt nośnej,
poziomu i przyszłej funkcji czułości.

### 4.3. Jedna liczba nie opisuje całej odpowiedzi na modulację

Nagrania z A1 czuwających makaków pokazały zarówno synchronizację do obwiedni,
jak i zmianę średniego firing rate bez synchronizacji. Wynik zależał także od
tego, czy odpowiedź porównywano z ciszą, czy z niemodulowaną nośną
([Yin et al. 2011](https://pmc.ncbi.nlm.nih.gov/articles/PMC3059165/)).

P-03 powinno więc dostarczyć widmo, siłę względną i bezwzględną oraz jakość
piku. P-05 później policzy i skalibruje osobno amplitudę odpowiedzi,
synchronizację/PLV oraz stabilność czasową.

### 4.4. Modulację analizuje się po filtracji słuchowej, przed integracją

Modele zweryfikowane w eksperymentach psychofizycznych stosują bank filtrów
modulacyjnych do obwiedni kanałów słuchowych, a integrację między kanałami
wykonują później. Uwzględniają też naturalne fluktuacje obwiedni nośnika
szumowego ([Dau et al. 1997a](https://doi.org/10.1121/1.420344),
[Dau et al. 1997b](https://doi.org/10.1121/1.420345),
[Ewert i Dau 2000](https://pubmed.ncbi.nlm.nih.gov/11008819/)).

To uzasadnia usunięcie standaryzacji per pasmo i zachowanie struktury
nośna × tempo modulacji. Uzasadnia też kontrolę z niemodulowanym nośnikiem:
szerokopasmowa energia zmian nie jest automatycznie celową modulacją.

### 4.5. Poziom i głębokość modulacji muszą pozostać rozdzielone

Reakcja na modulację zależy zarówno od głębokości, jak i poziomu nośnej;
odpowiedź nie musi być liniowa ani monotoniczna w całym zakresie
([Phillips i Hall 1987](https://pubmed.ncbi.nlm.nih.gov/3653310/)).

P-02 dostarcza stałą skalę poziomu. P-03 nie może jej ponownie normalizować.
Powinno raportować jednocześnie wartość względną modulacji i bezwzględną moc
zmian. Dopiero model z danymi empirycznymi może zdecydować, jak obie wielkości
wpływają na odpowiedź neuronalną.

## 5. Zaktualizowany zakres implementacji

### Etap A — kontrakt danych

1. Zachować `CochlearFeatures`, ale rozszerzyć je o cechy per ucho i per
   kanał/grupę nośnej, bez kasowania skali z P-02.
2. Rozszerzyć `TemporalModulationFeatures` o wyniki per ucho i per grupę,
   listę pików oraz moc bezwzględną i względną.
3. Dodać jawne `LevelFeatures` jako widok danych P-02, bez drugiej niezależnej
   kalibracji i bez kopiowania semantyki profilu.
4. Każde pole otrzymuje jednostkę albo nazwę mówiącą, że jest bezwymiarowe.
5. Wersjonować kontrakt w sygnaturze i eksporcie; starszy JSON zachowuje swoją
   dotychczasową interpretację.

### Etap B — czysty punkt pobrania cech

1. Pobrać skalibrowane obwiednie bezpośrednio za front-endem gammatone.
2. Obliczyć modulację przed CET, bramką wzgórzową, ASSR i modelem korowym.
3. Zachować osobne uszy i kanały/grupy do końca analizy modulacyjnej.
4. Łączyć kanały dopiero po obliczeniu ich widm, przy użyciu jawnych wag.
5. Nie dzielić sygnału przez odchylenie standardowe badanego pasma.

### Etap C — cechy modulacji

1. Oddzielić średnią obwiednię od jej zmian w czasie.
2. Zachować absolutną moc AC na stałej skali CandidateV2.
3. Policzyć względny RMS/energię obwiedni względem jej średniej.
4. Zastosować bank pasm modulacyjnych obejmujący co najmniej 0,5–80 Hz i
   zachować pełne widmo użyte do podsumowania.
5. Wykrywać wiele pików z prominencją i rozdzielczością; nie wymuszać
   `dominant_modulation_hz`, gdy dane nie odróżniają piku od tła.
6. Raportować zgodność modulacji między kanałami i uszami zamiast niszczącego
   uśrednienia próbek.

### Etap D — routing CandidateV2

1. Moduł rytmiczny wybiera wyłącznie tempo modulacji, nie indeks pasma nośnej.
2. Kontekst nośnej może wpływać na jawny gain/czułość, ale nie zmienia etykiety
   wykrytego tempa.
3. Poziom wpływa osobnym wejściem i nie jest odtwarzany z unormowanej
   modulacji.
4. Arousal pozostaje osobnym polem z podanym źródłem.
5. Wynik P-03 pozostaje diagnostyką do czasu wdrożenia P-04 i nowego scoringu.

## 6. Testy i kryteria odbioru

### Testy jednostkowe

- Sinusoidalna obwiednia 4, 10, 20, 40 i 60 Hz jest odzyskiwana z błędem nie
  większym niż rozdzielczość użytego widma.
- Przy stałej nośnej wzrost głębokości `0 → 0,1 → 0,3 → 0,6` daje rosnącą
  względną i bezwzględną siłę modulacji.
- Przy stałej względnej głębokości zmiana poziomu zachowuje wartość względną,
  a zmienia moc bezwzględną zgodnie ze skalą P-02 w liniowym zakresie.
- Dwa rytmy obecne jednocześnie pozostają dwoma pikami.
- Lewa i prawa obwiednia o różnej fazie lub głębokości pozostają widoczne
  osobno.
- Modulacja 50–80 Hz nie znika z eksportu.

### Testy kontrfaktyczne pipeline'u

- Ta sama obwiednia na nośnych 250 Hz, 1 kHz i 4 kHz zachowuje wykryte tempo.
  Siła odpowiedzi może się różnić i ta różnica musi być przypisana do
  kontekstu nośnej, nie do innego modułu rytmicznego.
- Ta sama nośna z różnymi tempami zmienia wybrany moduł zgodnie z tempem.
- Zmiana koloru szumu bez zmiany jego obwiedni nie może sama przełączyć
  modułu wolnego na gamma ani odwrotnie.
- Niemodulowany ton i dopasowany niemodulowany szum nie tworzą pewnego piku
  okresowego; naturalne fluktuacje szumu pozostają raportowane jako tło.
- Cechy Candidate są identyczne niezależnie od włączenia późniejszego CET lub
  transferu ASSR, ponieważ powstają przed tymi etapami.
- LegacyV1 zachowuje dotychczasowe goldeny.

### Benchmark odbiorczy

Odbiór składa się z kontrolowanych testów ekstraktora oraz benchmarku
renderera. Testy kontrolowane obejmują tony AM i wąskopasmową nośną przechodzące
przez gammatone, dwa jednoczesne rytmy oraz przypadki binauralne. Benchmark DSP
niezależnie zmienia cztery osie: kolor nośnej, tempo, względną głębokość i
poziom; obejmuje też niemodulowane kontrole i używa wersjonowanego panelu seedów
P-06. Ten podział pozwala osobno znaleźć błąd ekstraktora i błąd renderera.

Przed uruchomieniem benchmarku trzeba zapisać progi dla:

- błędu odzyskania tempa;
- monotoniczności siły względem głębokości;
- niezmienności cechy względnej przy zmianie poziomu;
- odsetka fałszywych pików w kontrolach;
- zależności wyboru modułu od tempa i niezależności tego wyboru od nośnej.

P-03 otrzymuje status `implemented` dopiero wtedy, gdy macierz przechodzi,
pełna sygnatura pozwala odtworzyć cechy, a testy LegacyV1 pozostają zielone.
Po P-15 trzeba ponowić testy amplitudy i fazy, ponieważ zmieni się decymacja.

### Wynik odbioru 2026-09-17

P-03 spełniło kryteria odbioru:

- `cochlear_modulation_v1` analizuje 32 skalibrowane obwiednie gammatone przed
  CET i ASSR, a eksportuje wyniki per ucho i cztery grupy nośnej;
- osobno zapisuje bezwzględną gęstość/moc na skali P-02 i względną
  gęstość/moc/RMS obwiedni;
- Welch ma poprawną normalizację jednostek, a piki wymagają co najmniej
  4 cykli i prominencji 6 dB;
- routing 0,5–50 Hz korzysta wyłącznie z wiarygodnych pików, a 50–80 Hz jest
  jawnie oznaczone jako zakres poza obecnym modelem korowym; nie ma specjalnego
  bonusu dla 40 Hz;
- schema 5 zapisuje rewizję oraz parametry ekstraktora, a replay porównuje
  cechy i routing. Schema 4 zachowuje `standardized_bands_v0`;
- publiczne API `try_extract_candidate_stimulus_features` kończy pracę przed
  JR/WC/FHN, więc benchmark nie uruchamia modelu korowego;
- zamrożony benchmark 216 renderów przeszedł: wykrywanie `1,0`, błąd tempa p95
  `0,1171875 Hz`, niezależność routingu od nośnej `1,0`, minimalne Spearman
  głębokości `1,0`, zmienność względnego RMS z poziomem p95 `0,0441 dB`, błąd
  skali mocy p95 `0,11545 dB`, fałszywe piki `0,0`, niezmienność CET/ASSR `1,0`;
- `cargo test --locked --all-targets` oraz 64 testy Python przeszły, w tym
  historyczne goldeny LegacyV1 i test zgodności z P-02.

Artefakty i dokładna komenda są w [`benchmarks/p03`](benchmarks/p03/README.md).

## 7. Granice interpretacji

Po P-03 będziemy mogli wiarygodnie powiedzieć: „renderer wytworzył taką
strukturę nośnej, poziomu i obwiedni, a ekstraktor jej nie pomieszał”. Nie
będziemy jeszcze mogli powiedzieć: „ten dźwięk wywoła u człowieka rytm 10 Hz”
ani „ten preset poprawi koncentrację”. Pierwsze twierdzenie wymaga P-04, P-05
i walidacji P-12, a drugie dodatkowo poprawnego scoringu i danych
behawioralnych.
