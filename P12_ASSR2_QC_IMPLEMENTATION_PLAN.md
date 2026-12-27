# P-12 / P-05C — plan kontroli jakości EEG po pilotażu ASSR2

Data: 2026-09-22. Status: implementacja, testy i audyt fp05–fp07 wykonane;
maski zamrożone przed nowymi wynikami ASSR. To procedura development,
bez niezależnego potwierdzenia etykiet artefaktów. Dowody i pomiary:
[raport QC](benchmarks/p12/assr2_qc_v1/README.md).
Wnioski o pokryciu i wrażliwości progów:
[interpretacja wyników](benchmarks/p12/assr2_qc_v1/INTERPRETATION.md).

## Zapis wdrożenia

- Dodano osobne narzędzia `assr2_qc.py`, `run_assr2_qc.py` i
  `report_assr2_qc.py`; etapy `audit`, `freeze`, `analyze` chronią konfigurację,
  kod, źródła, maski i oryginalny pilotaż sumami SHA256.
- Zachowano ustalone progi i okna. Zapisano SOS, padding 3 s typu `odd`,
  efektywne rzędy 8 (EEG) i 16 (EOG), margines brzegowy 5 s. Test impulsu
  i skoku przy 2048 Hz daje maksymalny ogon poza marginesem poniżej
  5,6 × 10⁻⁶ amplitudy wejściowej (tolerancja 10⁻⁴).
- Przed analizą przejrzano 58 przykładów bez etykiet bodźca i wyniku.
  Poprawki dotyczyły tylko czytelności wykresów: odjęcie mediany w prezentacji
  i rysowanie każdej próbki. Potwierdzono identyczność masek i wyboru przykładów.
- Zamrożenie poprzedziło 125 testów Python: 103 dotychczasowe i 22 nowe,
  bez błędów i pominięć. Nowe testy obejmują pełną ścieżkę trzech sztucznych
  BDF / 54 bloków, bez pobierania danych ludzi. CI instaluje zależności ASSR2.
- Wariant podstawowy zachowuje 774/972 okna czasu (79,6%) i 23/27 pełnych
  warunków. Surowszy: 690 okien, 18 warunków; łagodniejszy: 857 okien,
  25 warunków. Wymogu 9 okien w każdym z obu bloków nie obniżono.
- Przegląd ujawnił również mniejsze zdarzenia poniżej progu. Zachowane
  okna nie oznaczają potwierdzonego braku wszystkich zakłóceń.
- Odtworzono wszystkie 108 pomiarów blok × kanał z pilotażu; maksymalna
  różnica SNR to 3,11 × 10⁻¹⁵ dB. Audyt trwał 11,7 s przy szczycie
  1496 MiB, ponowny pomiar 2,5 s przy 947 MiB. Testy i przegląd są osobne.

Poniżej zachowano specyfikację i kryteria, według których wdrożono tę rewizję.

## Cel i warunek powodzenia

Ustalić, które fragmenty pilotażu można wykorzystać do pomiaru odpowiedzi
na modulację, oraz pokazać, jak ich wyłączenie wpływa na wyniki i pokrycie
warunków. Zachować oryginalne próbki EEG w pozostawionych fragmentach.

Sukcesem jest odtwarzalna decyzja o jakości z uzasadnieniem, nie wzrost SNR
ani zachowanie przewagi 40,96 Hz. Narzędzie może działać poprawnie, a dane
po kontroli jakości mogą okazać się niewystarczające. Te oceny mają być osobne.

Punkt odniesienia: [raport pilotażu](benchmarks/p12/assr2_pilot/README.md).
636/1944 okien **kanałowych** przekroczyło opisowy próg 150 µV. Nie oznacza
to 636 potwierdzonych artefaktów. Istnieją 972 różne przedziały czasu
(54 bloki × 18 okien), mierzone w dwóch kanałach. Nie wolno utożsamiać tych liczb.

## Decyzje projektowe

1. Podstawowa metoda to wykrywanie i wyłączanie odcinków. W pierwszej wersji
   bez ICA, regresyjnego odejmowania EOG, interpolacji kanałów, naprawy próbek
   i automatycznego dobierania progów. Dostępna, skromna liczba elektrod
   przemawia za prostą procedurą, którą można dokładnie sprawdzić.
2. Filtry służą wyłącznie pomocniczej detekcji zakłóceń. Pomiar ASSR korzysta
   z oryginalnego EEG, odniesienia do Nz i dotychczasowego detrendu liniowego.
   Filtrowanie kopii do QC nie może zmienić danych pomiarowych ani Status.
3. Wspólna maska czasu dla Fz i FCz: nie porównujemy kanałów po wybraniu
   dla każdego innego zestawu korzystnych fragmentów.
4. Detektor nie otrzymuje częstotliwości bodźca, nazwy zadania wzrokowego,
   SNR, wyników modelu ani oczekiwanego kierunku efektu. Warunki dołączamy
   dopiero w raporcie pokrycia i analizie wyników.
5. fp05–fp07 pozostają development. Ich wyniki były już oglądane; nowa
   procedura jest rozwojowa, a jej zamrożenie nie oznacza prerejestracji
   przed pierwszym zobaczeniem tych danych.
6. Oryginalny protokół, pomiary, kod pilotażu i jego hashe zachowujemy.
   Nowa analiza otrzymuje osobny katalog i rewizję `assr2_qc_v1`.

## 1. Kontrakt źródła i dodatkowe kanały

Wykorzystać istniejący cache trzech BDF i zweryfikowane logi, bez pobierania
pozostałych uczestników. Sprawdzić SHA256, nagłówki, jednostki, częstotliwość
próbkowania, długość plików i zgodność wszystkich 54 bloków z logami.

Czytać Fz, FCz, Nz, Fpz, Cheek i Status. Zbudować pomocniczy sygnał
`EOG_proxy = Fpz - Cheek`, zgodnie z konstrukcją w kodzie autorów.
Jest to wskaźnik możliwych zakłóceń ocznych, a nie niezależnie zweryfikowana
etykieta mrugnięcia. Pozostałe elektrody mogą służyć wykresom diagnostycznym.

Brak wymaganego kanału lub błędne jednostki mają powodować jawny status
niedostępnej kontroli jakości. Nie zastępować kanałów i nie uznawać braku
EOG za dowód braku zakłóceń. Nieprawidłowe fragmenty kanałów pomocniczych
oznaczać jako `qc_unavailable` w odpowiadającym czasie.

Zachować dotychczasowe początki audio z kanału Status. Nie estymować nowych
opóźnień na podstawie EEG. Rozbieżność lewego i prawego detektora oraz brak
akustycznego pomiaru przy uchu pozostają ograniczeniami.

## 2. Diagnostyka i reguły oznaczania czasu

Pierwsza wersja ma jawne parametry startowe. Są to wybory inżynierskie do
sprawdzenia, nie uniwersalne normy jakości EEG ani wartości wyprowadzone
z tego, który wariant daje wyższy SNR.

| Element | Ustalony wariant podstawowy |
| --- | --- |
| Sygnał EEG do detekcji | Fz−Nz i FCz−Nz, kopia po filtrze górnoprzepustowym 1 Hz |
| Sygnał EOG do detekcji | Fpz−Cheek, kopia po filtrze 1–10 Hz |
| Filtry QC | Butterworth w SOS, parametr `N=4`, przejście w przód i wstecz; zapisać współczynniki i efektywny rząd, również dla bandpass |
| Krótkie okno detekcji | 0,5 s, krok 0,25 s, siatka zakotwiczona w czasie nagrania |
| Próg EEG | peak-to-peak >150 µV w którymkolwiek kanale pomiarowym kopii QC |
| Próg EOG | peak-to-peak >200 µV w EOG proxy po filtrze QC |
| Margines zaznaczonego odcinka | 0,25 s przed i po; nakładające się przedziały łączone |
| Utrata sygnału | co najmniej 1 s o peak-to-peak ≤0,1 µV w wymaganym surowym kanale; jawna przyczyna, bez imputacji |
| Błędy twarde | NaN/Inf, clipping względem zakresu ADC z nagłówka, brak próbek, niewiarygodne markery |

Filtry uruchamiać na ciągłych, poprawnych odcinkach, a nie niezależnie na
każdym oknie 0,5 s czy 6,25 s. Nie filtrować przez luki i fragmenty NaN.
Początkowy margines wyłączenia przy granicach ciągłego odcinka: 5 s;
sprawdzić go testem odpowiedzi impulsowej i skokowej. Współczynniki,
padding oraz uzasadniony testami margines muszą zostać zapisane przed
zamrożeniem masek. Jeśli test wykazuje wpływ granicy poza marginesem,
poprawić tę regułę w jawnej rewizji przed analizą wyników QC.

Surowe przekroczenie 150 µV, które znika po usunięciu wolnych zmian w kopii
QC i nie współwystępuje z inną przyczyną, oznaczać osobno jako
`slow_variation_flag`. Sam ten sygnał nie odrzuca okna. Nie deklarować
automatycznie, że zidentyfikowano jego fizjologiczną przyczynę.

Zapisać każdą przyczynę i kanał, także przy ich nakładaniu. Ta wersja nie
gwarantuje wykrycia wszystkich artefaktów mięśniowych ani sieciowych.
Nie dodawać notch lub nowego filtra pasma pomiarowego w celu poprawienia SNR.

## 3. Kontrola reguł i zamrożenie

Przed liczeniem nowych wyników ASSR wygenerować raport QC: przebiegi,
liczbę i czas oznaczeń, udział poszczególnych przyczyn oraz utracone dane.

Do przeglądu wybrać maksymalnie 20 przykładów na osobę: po pięć z grup
EOG, skok EEG bez EOG, tylko wolne zmiany, brak flag. Wybór deterministyczny
z seedem 20260922, bez próbkowania z powtórzeniami; jeśli grupa jest mniejsza,
pokazać wszystkie jej przykłady. Ukryć tempo, obciążenie wzrokowe i SNR.
Przegląd ma wykrywać błędy procedury i opisywać niepewność, nie służyć
ręcznemu wybieraniu okien pod efekt. Nie traktować go jako klinicznego
zbioru prawdziwych etykiet artefaktów.

Po testach i audycie zapisać `protocol_freeze.json` z hashami konfiguracji,
kodu, źródeł i masek. Każda późniejsza zmiana wymaga osobnej rewizji i
raportu różnicy, a nie nadpisania poprzedniego wyniku. `analyze` ma odmawiać
pracy przy niezgodności tych hashy.

## 4. Ponowny pomiar na zachowanych oknach

Zachować siatkę pilotażu: 18 okien po 6,25 s, od 2 do 114,5 s po początku
audio, dokładne częstotliwości i te same koszyki tła.

- Odrzucać całe okno pomiarowe przecinające oznaczony zły odcinek lub czas
  `qc_unavailable`. Wspólna maska Fz/FCz jest sumą przyczyn dla obu kanałów,
  referencji i EOG proxy. Nie sklejać pozostałych próbek w nową oś czasu.
- Przy obliczeniach fazy zachować oryginalny indeks okna i pozycję próbek.
  Fragmenty tego samego bloku nadal nie stają się niezależnymi próbami.
- Do wyniku bloku wymagać co najmniej **9 z 18** zachowanych okien, a do
  kompletnego warunku **obu fizycznych bloków**. To próg pokrycia tej wersji,
  nie twierdzenie o wystarczającej mocy statystycznej.
- Nie obniżać minimum, nie skracać okien i nie dobierać innych osób, gdy
  danych jest za mało. Raportować `insufficient_clean_data` i brak wyniku.
  Ewentualne krótsze okna wymagają oddzielnego protokołu.
- Najpierw uśredniać moce zachowanych okien wewnątrz bloku, następnie moce
  obu bloków z równą wagą, dopiero potem obliczać SNR. W podsumowaniach osoby
  mają równe wagi, niezależnie od liczby pozostałych okien.
- Porównania temp pokazywać na wspólnym kompletnym zestawie warunków danej
  osoby i obciążenia wzrokowego. Raportować też wszystkie braki i pokrycie,
  aby zmiana składu danych nie wyglądała jak zmiana odpowiedzi.

Raport zestawia wynik pierwotny ze wszystkimi poprawnymi oknami oraz wynik
po masce QC. Na dokładnie tych samych zachowanych próbkach pomiar przed i
po procedurze ma być taki sam: różnica wynika z selekcji czasu, nie z naprawy
sygnału. Nie nazywać samego wzrostu SNR dowodem poprawy jakości.

## 5. Sprawdzenie wrażliwości

Z góry ustalone trzy warianty, bez przeszukiwania kombinacji:

| Wariant | Próg EEG | Próg EOG |
| --- | ---: | ---: |
| Surowszy | 100 µV | 150 µV |
| Podstawowy | 150 µV | 200 µV |
| Łagodniejszy | 200 µV | 250 µV |

Pozostałe reguły identyczne. Wszystkie warianty zapisać i pokazać; wariant
podstawowy nie zmienia się dlatego, że inny lepiej zgadza się z modelem.
Pokrycie ma być monotoniczne przy zmianie samych progów. Duże różnice
wyników lub dostępności warunków oznaczają wrażliwość na procedurę, którą
należy opisać. PSD pojedynczych okien można policzyć raz i ponownie używać.

## 6. Podział implementacji

| Plik/obszar | Odpowiedzialność |
| --- | --- |
| `tools/public_eeg_benchmarks/assr2_qc.py` | Kanały pomocnicze, detektory, przedziały czasu, maski, pomiar na masce i agregacja z wymaganym pokryciem |
| `tools/public_eeg_benchmarks/run_assr2_qc.py` | Etapy `audit`, `freeze`, `analyze`; ochrona źródeł i starego raportu; wybór tylko fp05–fp07 |
| `tools/public_eeg_benchmarks/report_assr2_qc.py` | Raport przyczyn, przykłady bez etykiet bodźca, pokrycie i wszystkie trzy warianty |
| `benchmarks/p12/assr2_qc_v1/` | Konfiguracja, zamrożenie, manifest wejść, maski, wyniki, raport i weryfikacja |
| `tests/public_eeg_benchmarks/test_assr2_qc.py` | Testy sygnałów, masek, agregacji, integralności i izolacji wyników |
| CI i dokumentacja | Nowe testy offline; linki do raportu i aktualny stan P-12/P-05C |

Korzystać z istniejącego MNE/NumPy/SciPy i pomocników czytnika pilotażu.
Zachować jego źródła i ścieżkę obliczeń v1; nowy pomiar na masce porównać
z nim numerycznie. CI ma instalować przypięte zależności potrzebne nowym
testom i używać małych sztucznych BDF, bez pobierania ludzkiego EEG.

Artefakty: `qc_windows.jsonl` (identyfikatory i przyczyny), `qc_summary.json`,
`retention_by_condition.csv`, `results.json`, `README.md`, wykresy oraz
`verification.json`. Każdy wynik odwołuje się do konkretnej rewizji i maski.
Oddzielić 972 przedziały czasu od 1944 pomiarów kanałowych.

Wykonanie: osoby kolejno, odczyt sygnału z cache, bez symulacji nowych
parametrów modelu. Mierzyć czas i szczytową pamięć. Cel inżynierski dla
trzech osób: do kilku minut obliczeń i około 2 GB RAM; przekroczenie opisać
i usunąć zbędne kopie, bez zmniejszania wymaganej analizy.

## 7. Plan testów i kryteria odbioru

### Sygnały syntetyczne

1. Czyste sinusoidy 20,48/40,96/81,92 Hz z ustalonym szumem i realistycznie
   niską amplitudą: brak odrzuceń z powodu obecności badanego rytmu; zgodność
   mocy i fazy na wspólnym zestawie próbek z obliczeniem referencyjnym.
2. Kontrolowany wolny dryf: osobna flaga amplitudy surowej; brak automatycznego
   odrzucenia, jeżeli kopie QC i inne reguły nie wykrywają zakłócenia.
3. Sztuczne mrugnięcie, skok elektrody i płaski fragment: właściwa przyczyna,
   kanał, margines i okna; zdarzenie na granicy obejmuje oba przecięte okna.
4. NaN/Inf i clipping w Fz/FCz, Nz oraz kanałach EOG: brak rozlania NaN przez
   filtrowanie, brak cichego przejścia, właściwy zasięg `qc_unavailable`.
5. Brzegi nagrania, krótki ciągły fragment i luka: kontrola paddingu i marginesu;
   Status oraz oryginalne kanały pomiarowe pozostają bitowo niezmienione.
6. Usunięte okna nie przesuwają czasu ani fazy pozostałych. Dwa fizyczne bloki
   pozostają dwoma blokami, niezależnie od liczby okien.

### Kontrakt i statystyki

7. Zmiana/permucja etykiet tempa, zadania lub wyników SNR nie zmienia maski.
8. Te same wejścia i konfiguracja dają identyczne decyzje QC. Surowszy próg
   nie może zachowywać okna odrzuconego przez wariant łagodniejszy.
9. Granice 8/9 zachowanych okien oraz jeden/dwa bloki dają właściwe statusy;
   brak danych nie jest zastępowany zerem ani pełnym wynikiem.
10. Nierówna liczba okien nie zmienia wag bloków/osób; agregacja obejmuje
    jawnie ten sam zestaw porównywanych warunków.
11. Niepoprawny hash, zmiana konfiguracji po `freeze`, brak kanału i zły
    format jednostek są wykrywane. Nowy runner nie nadpisuje katalogu v1.
12. Test małego BDF o znanych próbkach: dekodowanie jednostek, kanału Status,
    referencji i EOG proxy oraz przejście całej ścieżki bez sieci.

### Odbiór na pilotażu

13. Wszystkie 54 bloki pojawiają się w raporcie, także niedostępne. Każde okno
    ma jednoznaczną decyzję i komplet przyczyn; brak cichych wykluczeń osób.
14. Pokrycie według osoby, tempa, zadania i wariantu oraz wynik na tych samych
    warunkach są kompletne. Przegląd przykładów jest zapisany i odtwarzalny.
15. Kontrola regresji: istniejące 103 testy Python oraz nowe testy QC;
    odtworzenie numerycznych wyników pilotażu przy masce zachowującej wszystkie
    okna. Istniejące artefakty i ich hashe nie zmieniły się. Testy Rust
    rozszerzać tylko, jeśli implementacja faktycznie dotknie kodu Rust.

Kryterium odbioru nie wymaga odrzucenia określonego procenta danych ani
statystycznie istotnego efektu. Raport kończy się osobnymi decyzjami:
poprawność narzędzia, dostępność każdego warunku i ograniczenia dalszego użycia.

## Granice tego etapu

Ta zmiana nie odtwarza brakujących poziomów głośności, nie kalibruje fazy
akustycznej, nie poszerza modelu do 81,92 Hz i nie rozstrzyga jego przewagi.
Nie otwiera holdoutu ds005048 ani nie zmienia runtime, scoringu i P-10.
Kolejny większy zbiór i protokół porównywania modeli wymagają osobnej decyzji
po wyniku kontroli jakości, także jeśli ten wynik będzie negatywny.

## Podstawa metodyczna

- [Kod źródłowy ASSR2](https://ndownloader.figshare.com/files/24814448):
  referencja Nz, EOG z Fpz−Cheek, filtrowanie i ręczna selekcja autorów.
  Nasza procedura będzie jawną, automatyczną alternatywą, nie wierną replikacją
  ich ręcznego odrzucania. Kod nie uzasadnia uniwersalnego progu 150 µV.
- [MNE 1.8 — odrzucanie złych odcinków](https://mne.tools/1.8/auto_tutorials/preprocessing/20_rejecting_bad_data.html):
  anotacje czasu, pomocnicze EOG i kryteria peak-to-peak; dobór progów zależy
  od danych i aparatury. Stąd jawne trzy warianty oraz kontrola utraty danych.
- [Widmann, Schröger i Maess — projektowanie filtrów](https://home.uni-leipzig.de/biocog/eprints/widmann_a2015jneuroscimeth250_34.pdf):
  możliwość zniekształceń i artefaktów filtracji. Stąd oddzielenie kopii QC
  od sygnału do pomiaru oraz testy brzegów i zachowania odpowiedzi.
