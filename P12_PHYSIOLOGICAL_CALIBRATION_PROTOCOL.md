# P-12: pierwsza kalibracja względem człowieka

Data: 2026-09-23. Status: **protokół przygotowany; źródło oczekuje na dane**.
Nie wykonano dopasowania ani nowych symulacji. Ten dokument nie zmienia
`fixed_pressure_mean_v1`, parametrów produkcyjnych ani wcześniejszych wyników.

## 1. Cel i granice wniosku

Sprawdzić, czy jedno wspólne ustawienie modelu przewiduje wzrost odpowiedzi
EEG przy zwiększaniu poziomu tego samego tonu. Najpierw porównujemy kształt
zależności odpowiedzi od poziomu; skala wyjścia modelu wymaga dopasowania,
ponieważ E−I nie jest napięciem mierzonym na skórze głowy.

To pierwszy punkt odniesienia dla wejścia audio → model. Jedna częstotliwość
modulacji nie identyfikuje stałych czasowych E/I, rezonansu ani mechanizmu
powstawania EEG. Wynik nie uzasadni skuteczności szumów, presetów, snu,
koncentracji ani indywidualnych profili mózgu. Zgodność z EEG nie jest miarą
korzyści dla użytkownika. P-12/P-05C pozostaną otwarte naukowo.

## 2. Wybór badania i warunek rozpoczęcia

Preferowane źródło: **Van Eeckhoutte, Wouters i Francart (2018), Part I**,
[publikacja](https://pmc.ncbi.nlm.nih.gov/articles/PMC6196616/),
DOI `10.1177/2331216518805352`. Interesuje nas kohorta 19 osób dla nośnej
1 kHz: AM 100%, rzeczywista częstotliwość 39,0625 Hz, poziomy
40–80 dB SPL co 5 dB, osobne prezentacje do uszu. Autorzy opisują
kalibrację słuchawek w sprzęgaczu. To uzasadnia wybór celu; nie zastępuje
manifestu i sprawdzenia udostępnionych plików.

[Przegląd źródeł](benchmarks/p12/calibration_target_v1/SOURCE_REVIEW.md)
opisuje alternatywy i ograniczenia dostępu. Nie znaleziono potwierdzonego
publicznego depozytu danych indywidualnych wybranego badania. Brak wyniku
wyszukiwania nie dowodzi, że taki depozyt nie istnieje.

Przed otwarciem nowych wyników EEG wymagamy:

1. Anonimowego manifestu uczestnik–sesja–ucho–warunek, potwierdzenia kohorty
   i braku powtórnego liczenia osób. Stałych identyfikatorów do podziału.
2. Raw EEG z eventami albo zespolonych współczynników Fouriera z pojedynczych
   epok i kanałów, wraz z QC. Same krzywe z artykułu lub amplitudy po
   odrzuceniu odpowiedzi nieistotnych statystycznie nie wystarczą.
3. Definicji SPL: pełny sygnał AM czy nośna odniesienia; RMS czy inna miara;
   bodźców albo kodu ich generacji; przypisania poziomów i opisu kalibracji
   słuchawek. Nie utożsamiamy pomiaru w sprzęgaczu z ciśnieniem przy błonie
   bębenkowej każdej osoby. Raport zachowa miejsce odniesienia pomiaru.
4. Informacji o filtrach, referencji, zegarze, czasie początku, brakujących
   próbach i jednostkach EEG. Korekty czasu wyłącznie według metadanych,
   nigdy przez wyszukiwanie największej odpowiedzi w EEG.
5. Warunków wykorzystania danych i SHA256 plików. Licencja artykułu nie
   określa automatycznie warunków wykorzystania otrzymanego EEG.

Nie zastępujemy braków domyślnym SPL. Przy braku danych dopuszczamy jedynie
test syntetyczny z oznaczeniem `virtual`, bez wniosku o kalibracji człowieka.
[Gotowy projekt prośby o dane](benchmarks/p12/calibration_target_v1/DATA_REQUEST_DRAFT.md)
nie został wysłany.

## 3. Podział danych przed analizą odpowiedzi

Docelowo 19 osób: **12 development, 7 test**. Po otrzymaniu samego manifestu
sortujemy unikalne identyfikatory kohorty po SHA256 UTF-8 ciągu
`p12-level-growth-v1|<source_subject_id>`; pierwsze 12 to development.
Pierwsze 3 z tej dwunastki stanowią pilot techniczny. Wszystkie sesje,
uszy i epoki osoby należą do jednej części. Rozstrzygnięcie ewentualnego
remisu hasha: porządek identyfikatora. Nie dobieramy osób według jakości
odpowiedzi. Inna liczba uczestników wymaga jawnej poprawki protokołu
przed otwarciem ich wyników, bez automatycznego zmniejszenia testu.

| Zastosowanie | Osoby | Poziomy SPL | Kiedy wolno analizować wynik |
| --- | --- | --- | --- |
| Pilot importu/QC | 3 z development | 40, 50, 60, 70, 80 | Po kwalifikacji źródła |
| Dopasowanie i wybór ustawienia | 12 development | 40, 50, 60, 70, 80 | Po zamknięciu QC pilota |
| Główny test nowych osób i bodźców | 7 test | 45, 55, 65, 75 | Po zamrożeniu modeli i predykcji |
| Kontrola samych nowych osób | Te same 7 test | 40, 50, 60, 70, 80 | Razem z testem głównym |
| Kontrola nowych poziomów | 12 development | 45, 55, 65, 75 | Razem z testem głównym |

Podstawowy zakres to **stymulacja lewego ucha**. Prawe ucho i inne nośne
pozostają poza bieżącym eksperymentem; nie są dodatkowymi niezależnymi osobami.
Istniejące holdouty ASSR2, KV2TM i ds005048 pozostają zamknięte.
Wykresy i wyniki publikacji były znane podczas wyboru celu: to prospektywny
podział ponownej analizy danych, a nie całkowicie nieznane badanie.

## 4. Miara odpowiedzi i obsługa szumu

Własna decyzja analityczna: podstawową miarą będzie **moc odpowiedzi
zsynchronizowanej z bodźcem**, z korektą dodatniego obciążenia przez szum.
Nie kopiujemy selekcji tylko istotnych odpowiedzi z publikacji. Zachowujemy
również słabe odpowiedzi, wynik ujemny estymatora i brak wykrycia.

Referencja Cz; stały zestaw 20 kanałów tylnych: P1–P10, PO7, PO8, PO3, PO4,
O1, O2, Iz, Oz, POz, Pz. Przed startem analiz zamrażamy ich mapowanie oraz
jednostki w importerze. Brak wymaganego kanału oznacza niepełny warunek,
a nie wybór zastępczego kanału według siły odpowiedzi.

Proponowany, wymagający testu na pilocie preprocessing: ciągły filtr
Butterwortha 2 Hz, rząd 2, SOS forward/backward w float64; następnie epoki
1,024 s od potwierdzonego początku bodźca. Jest to nasza jawna implementacja,
nie deklaracja identyczności z nieudostępnionym kodem MATLAB autorów.
Odrzucamy pierwszą epokę jako rozruch oraz 5% pozostałych epok z największym
peak-to-peak na którymkolwiek kanale stałego zestawu po referencji.
Liczba odrzucanych epok: ceil(0,05 K); remis rozstrzyga indeks czasu.
Epoki z NaN, przerwami lub nasyceniem przetwornika odpadają wcześniej.
Minimum 200 poprawnych epok na warunek. Nie odrzucamy epok według 39 Hz.
Zmiany QC po pilocie muszą być zapisane przed otwarciem reszty development.
Jeżeli otrzymamy wyłącznie współczynniki epok, sprawdzamy zgodność ich
normalizacji i preprocessingu z tym protokołem. Nie udajemy, że ponownie
przefiltrowaliśmy raw EEG; niezgodność wymaga poprawki przed dopasowaniem.

Dla kanału c i poprawnej epoki k wyznaczamy zespoloną amplitudę szczytową:

`z[k,c] = (2/N) Σ x[n,c] exp(−2π i · 39.0625 · t[n])`.

Po usunięciu średniej epoki, bez okna taper, stosujemy czas względem
potwierdzonego początku bodźca. Każda epoka zawiera dokładnie 40 okresów.
Dla K epok estymator kanałowy wynosi:

`P[c] = (|Σ z[k,c]|² − Σ |z[k,c]|²) / (K (K−1))`.

Wynik to średnia P[c] po stałych kanałach, w µV². Jest to kwadrat amplitudy
szczytowej odpowiedzi okresowej, nie całkowita moc EEG ani RMS sygnału.
Wzór usuwa składnik własnej mocy szumu przy nieskorelowanym szumie epok;
nie usuwa artefaktu zsynchronizowanego z bodźcem. Sprawdzamy dryf,
korelację szumu kolejnych epok i widmo obok 39,0625 Hz. Przy naruszeniu
założenia niezależności wynik wymaga poprawki estymatora przed pełnym
dopasowaniem. Nie obcinamy P do zera i nie logarytmujemy ujemnych wartości.
Amplituda bez tej korekty, szum i udział wykrytych odpowiedzi są dodatkowymi
opisami QC, nigdy filtrem włączenia do głównego porównania.

Model mierzymy tym samym operatorem Fouriera na E−I. Główną predykcją jest
czysta odpowiedź okresowa; repliki OU służą kontroli wrażliwości. Szum
modelu nie jest szumem elektrod. Nie dopasowujemy go do poziomu szumu EEG.

## 5. Mała liczba parametrów i uczciwe porównanie

Wspólne dla modeli: to samo audio, poziom, frontend, pooling i pomiar
częstotliwości. Bez normalizacji każdego bodźca. Normal/median,
arousal 0,5; stałe E/I, baseline i konfiguracja szumu pozostają zamrożone.
Nie wprowadzamy parametrów dla konkretnych osób, uszu lub poziomów.

| Model | Parametry dobierane na development |
| --- | --- |
| Stała odpowiedź | Jedna nieujemna stała mocy |
| Obwiednia / filtr liniowy LTI | Jeden nieujemny mnożnik mocy |
| Statyczny kompresor `u_c(x)=c*x/(c+x)` | c z 9 wartości i mnożnik mocy |
| Obecny NMM, gain=4 | Jeden mnożnik mocy; neurony bez zmian |
| NMM z regulowanym wejściem | Gain z 9 wartości i mnożnik mocy |

Przy jednej częstotliwości liniowy filtr i obwiednia różnią się skalą,
wchłoniętą przez dopasowany mnożnik. Raportujemy tę równoważność, bez
pozornego konkursu wielu filtrów. Kompresor kontroluje, czy ewentualną
poprawę wyjaśnia samo nasycenie bez dynamiki neuronalnej.

Gain: `4 * 2^(k/2)`, k od −4 do 4, czyli od 1 do 16, w tym obecne 4.
c: `[0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1, 3, 10]`, w jednostkach
bezwymiarowej średniej obwiedni x. Zakresy to jawne wybory inżynierskie,
nie oszacowania fizjologiczne z literatury. Brak poszerzania siatki po teście.

Najpierw bez EEG sprawdzamy kształty krzywych po usunięciu dowolnej skali
wyjścia. Dla każdej pary gain dopasowujemy jeden mnożnik metodą najmniejszych
kwadratów po dziewięciu poziomach i liczymy względną różnicę RMS.
Dokładnie: dla każdej uporządkowanej pary i,j minimalizujemy
`||q_i − a*q_j|| / ||q_i||`, a≥0. Dwie zerowe krzywe dają różnicę 0,
a dokładnie jedna zerowa krzywa różnicę 1. Nie dzielimy przez zero.
Jeżeli nawet najbardziej różne krzywe różnią się o mniej niż 1%, nie
dopasowujemy gain: pozostaje 4, a zadanie oznaczamy `gain_not_identifiable`.
Próg 1% jest technicznym warunkiem zatrzymania, nie miarą biologiczną.
Później niepewność EEG może wykazać brak identyfikowalności mimo przejścia
tego testu. Przy płaskim profilu błędu raportujemy zakres, nie „prawdziwy gain”.

Dla q=modelowej mocy i y=EEG: `prediction=a*q`, a≥0, bez offsetu.
Mnożnik wyznaczamy analitycznie przez najmniejsze kwadraty, z jednakową
wagą uczestników i jednakową wagą dostępnych poziomów danej osoby.
Ustawienie gain/c wybieramy przez leave-one-participant-out na development,
za każdym razem dopasowując a wyłącznie na pozostałych osobach i pięciu
poziomach uczących. Remis: mniejszy indeks zapisanej siatki.
Przy zerowej predykcji q ustawiamy a=0 i raportujemy brak odpowiedzi;
nie przyznajemy takiemu modelowi dowolnie wielkiego mnożnika.
Po wyborze ustawienia ponownie dopasowujemy a na całym development.
Taki sam budżet strojenia kształtu obowiązuje kompresor i NMM.

## 6. Budżet i kontrole numeryczne

Cache wspólny dla osób: nie mnożymy liczby symulacji przez uczestników,
elektrody, epoki, bootstrap ani foldy. Jednostka budżetu: jedna trajektoria
jednego ucha; bridge liczący oba uszy kosztowałby dwie, więc nowy bridge
musi wywoływać symulację monauralną i zliczać rzeczywiste wywołania.

| Część | Rachunek z replay | Trajektorie |
| --- | --- | ---: |
| Podstawowa siatka | 9 gain × 9 poziomów × (clean + 2 OU) × 2 | 486 |
| Wrażliwość poziomu ±3 dB | 9 gain × 9 poziomów × 2 przesunięcia × clean × 2 | 324 |
| Stabilność po wydłużeniu | 9 gain × 3 poziomy × clean × 2 | 54 |
| **Razem** | Jedno ucho | **864** |

Twardy limit 1000, w tym replay i ponowne próby. To limit przyszłego
eksperymentu; obecnie wykonano zero trajektorii. ±3 dB jest analizą
wrażliwości na arbitralne przesunięcie poziomu, nie pomiarem niepewności
sprzętu i nie substytutem kalibracji. Nie wybieramy przesunięcia według EEG.
Budżet jest wspólny dla preflight i późniejszego użycia predykcji.
Nie uruchamiamy całej siatki ponownie po otrzymaniu danych. Jeżeli manifest
zmieni definicję bodźca lub poziomu i unieważni cache, potrzebna jest nowa
wersja protokołu z jawnym kosztem; stary koszt pozostaje w rejestrze.

Audio podstawowe 10,24 s; pomiar [1,024; 9,216) s. Dłuższe 20,48 s
dla 40/60/80 dB; porównanie z późnym oknem [11,264; 19,456) s.
Oba okna mają 320 okresów. Limit różnicy amplitudy clean: 1% względem
większej amplitudy, przy obu <1e−12 traktujemy je jako brak odpowiedzi.
Nieprzejście oznacza `steady_state_not_established`, bez dopasowania EEG
i bez automatycznego wydłużania przebiegów. Zgodność dwóch okien nie
dowodzi stabilności przez pełną sesję eksperymentu; sprawdzamy ją w EEG.

48 kHz audio; frontend 1 kHz; FIR i kontrakt wejścia bez zmian. Bodźce
odtwarzamy według zakwalifikowanego manifestu (w tym definicji poziomu AM).
Przed danymi wolno użyć syntetycznego SAM z poziomem pełnego sygnału RMS,
ale wyłącznie jako wirtualnego eksperymentu inżynierskiego.

Seed główny `2026092302`, rozdzielone domeny i indeksy replik. Te same
strumienie dla wszystkich gain jako common random numbers; adres domeny,
ucha i repliki zapisany w manifeście. Clean ma noise_std=0, dwa OU=0,015.
Replay na tym samym toolchain/build profile. Szacowany koszt dopiero po
zmierzeniu jednej części; limit czasu obliczeń 15 min bez kompilacji,
limit surowego cache 2 GiB. Przekroczenie zapisuje przerwanie, nie sukces.

## 7. Kryteria odczytania wyniku

Główna miara: pierwiastek ze średniej po osobach z ich średnich kwadratów
błędów mocy (µV²). Wagi osób równe; brak normalizacji na wynikach testowych.
Raport pokazuje też wynik każdej osoby, kompletność i krzywe w jednostkach
bezwzględnych. Minimum 10 osób development i 6 test z co najmniej 4/5
poziomów uczących oraz 3/4 sprawdzających. Brakujące odpowiedzi statystyczne
nie są brakującymi danymi; braki techniczne raportujemy bez imputacji.
Niespełnienie minimum: `insufficient_data`, bez decyzji o modelu.

Przed otwarciem testu wskazujemy najlepszego prostego konkurenta według
CV development. Wszystkie zamrożone modele oceniamy jednorazowo.
Kandydat do dalszej walidacji musi na głównym teście zmniejszyć RMSE
o co najmniej **10% względem prostego konkurenta oraz obecnego NMM**,
a dolna granica 80% przedziału bootstrap różnicy RMSE musi być >0 dla
obu porównań. 2000 bootstrapów po osobach, seed `2026092303`, przedziały
percentylowe; dodatkowo pokazujemy 95%. Nie liczymy elektrod jako osób.
Przy zerowym błędzie konkurenta nie orzekamy względnej przewagi.
Wrażliwość ±3 dB pokazujemy oddzielnie; odwrócenie rankingu oznacza
`calibration_sensitive`, bez kwalifikacji fizjologicznej ustawienia.
W tej kontroli gain/c i skala wyjścia pozostają takie jak przy nominalnej
kalibracji; nie dopasowujemy ich ponownie do testu lub przesunięcia poziomu.

10% i 80% są pragmatycznymi progami do decyzji o dalszych pracach, nie
progami klinicznymi, dowodem mechanizmu lub „80% pewności działania NMM”.
Mały test może pozostać nierozstrzygający. Brak przewagi nie dowodzi
równoważności modeli; uzasadnia preferencję prostszego rozwiązania dla
tej ograniczonej funkcji. Żaden wynik automatycznie nie zmienia defaultu
ani nie otwiera optymalizacji presetów.

## 8. Kolejność wdrożenia i testy

1. **Kwalifikacja źródła:** zapisać dane dostępu, kalibrację, manifest i
   hashe. Utrzymać status oczekiwania, jeśli brakuje odpowiedzi autorów.
2. **Niezależny mały test syntetyczny:** nowy offline bridge i narzędzia
   `level_growth_v1`, bez zmiany zapieczętowanych wersji. Sprawdzić zakres
   wejścia, rozróżnialność gain i steady state przed kosztami importu EEG.
   Ta część może powstać w czasie oczekiwania na dane.
   Jawnie zapisać każdy zmieniony gain w konfiguracji eksperymentu.
   Istniejący produkcyjny kontrakt weryfikuje snapshot parametrów, więc
   wariantów offline nie przedstawiamy jako standardowych snapshotów
   produkcyjnych. Użyć istniejącego kernela monauralnego, bez jego zmian;
   gain=4 musi odtworzyć lewy przebieg produkcyjny dla tego samego wejścia.
3. **Importer i pilot trzech osób:** otwierać tylko development × poziomy
   uczące. Ocenić QC i estymator; zachować wszystkie niewykryte odpowiedzi.
4. **Dopasowanie:** zamknąć konfigurację, wykonać CV, zapisać predykcje
   pozostałych warunków oraz ich hashe przed dostępem do odpowiedzi testu.
5. **Jednorazowa ocena:** opublikować również brak przewagi, brak danych
   lub brak identyfikowalności. Poprawki po otwarciu testu to nowy etap,
   bez ponownego nazywania tych samych danych niezależnym testem.

Wymagane testy przyszłej implementacji: znany sygnał i szum w estymatorze
(w tym brak obcinania wyników ujemnych); zgodność wzoru skróconego z
niezależną sumą par epok; jednostki peak/RMS i dB SPL; 39,0625 zamiast 40 Hz;
odrzucenie brakujących kanałów/eventów; nierozłączne grupowanie osób;
blokada dostępu do testu przed zamrożeniem; analityczna skala bez przecieku;
równoważność LTI przy jednej częstotliwości; obsługa zerowej predykcji;
budżet monauralny i przerwanie; replay; kontrola wszystkich wcześniejszych
pieczęci. Nie uruchamiamy pełnej siatki milionów symulacji.

Stan dokumentacji, warunków startu i budżetu zapisano też w
[protocol.json](benchmarks/p12/calibration_target_v1/protocol.json).
