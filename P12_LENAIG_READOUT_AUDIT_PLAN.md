# P-12 — audyt miary i lokalnej liniowości NMM

2026-09-22. Kontynuacja na polecenie użytkownika po nieudanym sprawdzianie
dziewięciu profili Lenaig2026. Plan zapisany przed nowymi obliczeniami.
Wcześniejsze wyniki, przebiegi i parametry są znane; to audyt eksploracyjny,
nie niezależne potwierdzenie i nie otwarcie nowego EEG.

## Cel i podstawa naukowa

Rozdzielić trzy możliwe przyczyny: utrata informacji przez pojedynczą moc
40 Hz; prawie liniowa odpowiedź samego NMM przy badanych wejściach;
obciążenie mocy odpowiedzi przez szum przy zaledwie czterech replikach.

- [Wilson i Collins 2019](https://elifesciences.org/articles/49547): odzyskanie
  modelu zależy od badanego zakresu parametrów i modeli odniesienia.
  Dodajemy mocniejsze odniesienie wyprowadzone z obecnego NMM; nie wybieramy
  alternatyw na podstawie dopasowania do ludzi.
- [Guého i in., BIOSIGNALS 2026](https://www.scitepress.org/Papers/2026/143375/143375.pdf):
  autorzy analizują 40 Hz i harmoniczną 80 Hz w tym eksperymencie. Uzasadnia
  to sprawdzenie pary mocy. Ich SNR względem ciszy i CSP nie jest naszą miarą.
  Pełny tekst jest zachowany i zahashowany w poprzedniej kwalifikacji.
- [Johnson i in. 2024](https://www.nature.com/articles/s41598-024-66697-4):
  pomiary u szczurów rozdzielają siłę i czasową powtarzalność odpowiedzi.
  Nie kopiujemy ich parametrów ani wniosków bezpośrednio do ludzkiego EEG.
- [van Diepen i Mazaheri 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC5813180/):
  miary fazy zależą od SNR i odpowiedzi wywołanych. Nie dodajemy ITPC/PPC
  jako automatycznego rozwiązania problemu; najpierw diagnozujemy szum.
- [Kazemi i in. 2024](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0292910):
  dynamika WC zależy od reżimu pracy. Liniowość w obecnym zakresie wejść
  nie świadczy o równoważności wszystkich NMM i filtrów w każdej sytuacji.

Wszystkie liczby i reguły poniżej są naszym projektem diagnostycznym.

## Zakres bez dodatkowego kosztu neuronów

Używamy zamrożonych 72 wejść i 648 odpowiedzi z
`lenaig_calibration_sensitivity_v1`: 9 profili × 4 nośne × 2 uszu,
po jednej odpowiedzi czystej i 4+4 zaszumionych. Bez nowych audio, nowych
symulacji NMM, neuronów, seedów neuronów, profili kalibracji lub EEG.
Nie zmieniamy kodu Rust, istniejących modułów ani starych artefaktów.
Nowe obliczenia to tylko filtry liniowe, miary i testy odzyskiwania.

## Dwa mechanistyczne modele odniesienia

Ze snapshotu bierzemy dokładne równania WC, parametry, arousal 0,5,
wyjście E−I i stan początkowy. Rozwiązujemy punkt stały przy wejściu 0,
wyznaczamy Jacobian A i pochodną po wejściu B. To obliczenie matematyczne,
bez dopasowywania do przebiegów, bodźców lub EEG. Wymagamy małej reszty
równowagi, fizycznego stanu E/I i ujemnych części rzeczywistych wartości
własnych. Niespełnienie warunku zatrzymuje analizę; nie szukamy innego punktu.

1. `wc_tangent`: filtr liniowy przybliżający cały NMM wokół tego punktu.
2. `wc_static_linear`: ta sama liniowa dynamika z zachowaniem istniejącej
   statycznej kompresji wejścia `x/(1+x)`. To model ze statyczną nieliniowością,
   jawnie osobna rodzina; nie nazywamy go filtrem całkowicie liniowym.

Dyskretyzacja odpowiada czterem podkrokom RK4 na próbkę 1 kHz oraz
odczytowi stanu przed integracją. Sprawdzamy ją niezależnie przez macierz
wykładniczą/ZOH i bezpośrednią rekurencję. Nie dodajemy przesunięcia fazy
ani zysku dopasowanych do NMM. Oba odniesienia dziedziczą parametry NMM,
więc są narzędziem diagnozy, a nie niezależnie potwierdzonym modelem biologii.

## Trzy pomiary diagnostyczne

1. Pełna czysta odpowiedź w [1,9) s: względny RMS różnicy po usunięciu
   osobnych średnich, bez dopasowania skali lub czasu; osobno LTI i model
   ze statyczną kompresją. To sprawdza podobieństwo przebiegów przed redukcją
   do pojedynczej liczby. Nie interpretujemy początkowego stanu NMM jako ERP.
2. Zespolone współczynniki 40 i 80 Hz w [1,9) s: osobno każde ucho,
   czyste i zaszumione odpowiedzi. W rankingu zachowujemy dotychczasowe
   uśrednianie replik przed mocą, potem mocy L/R, następnie logarytm.
   Harmoniczna 80 Hz może już istnieć w obwiedni po frontendzie; jej obecność
   sama nie potwierdza nieliniowości neuronów. Faza tylko diagnostyczna,
   bez założeń o fazie bodźca względem EEG.
3. Dla 4 replik liczymy moc średniej zespolonej i wariancję jej szumu:
   `v = sum(|z−mean(z)|²)/(R*(R−1))`. Różnica `|mean(z)|²−v` jest
   diagnostycznym estymatorem mocy po usunięciu biasu szumu, przy założeniu
   niezależnych replik o wspólnej średniej. Zachowujemy wartości ujemne;
   nie logarytmujemy ich, nie zerujemy i nie usuwamy takich warunków.
   Cztery seedy nie zapewniają precyzyjnego oszacowania niepewności ludzi.

## Mały sprawdzian informacji w mierze

Dokładnie dwa z góry zadane warianty: `power40` (kontrola) i `power40_80`
(dwie cechy dla każdej z tych samych czterech nośnych). Nie przeszukujemy
okien, częstotliwości ani zbiorów cech po wyniku. Oba analizujemy we
wszystkich dziewięciu profilach przy znajomości profilu: to korzystny
warunek konieczny, zanim wrócimy do nieznanej kalibracji.

Rodziny: stała, obwiednia, poprzednie 22 filtry wraz z `wc_tangent` jako
23. wariantem liniowym, `wc_static_linear`, NMM. Przewidywania czyste,
wspólne przesunięcie i nieujemna skala dla całego wektora, wybór wariantu
filtra tylko na treningu. Usuwamy osobę i całą nośną wraz z OBIEMA jej
częstotliwościami. Nie dopasowujemy osobnego zysku dla każdej częstotliwości.

Główny sprawdzian geometrii ma czyste źródła WSZYSTKICH modeli i ten sam
mechanizm dodawanego szumu pomiarowego. Osobno dokładamy wcześniej zapisane
źródła `candidate_development` i `candidate_confirmation`. Rozdzielenie
pozwala zobaczyć, czy problem pojawia się już w czystych kształtach, czy
dopiero przy szumie neuronów. Proste źródła nie otrzymują sztucznie szumu
wyciętego z NMM ani nie są podmieniane odpowiedziami NMM.

100 eksperymentów po 3 wirtualne osoby, SD 0/0,1/0,3/0,6 względem SD całego
wektora źródła. Dotychczasowe przesunięcia osób SD 0,5 i log-skale SD 0,15.
Szum pomiaru w dwóch cechach ma zadaną korelację 0,5 w obrębie osoby/nośnej;
wspólny składnik warunku między osobami ma SD 0,1 × SD szumu. Losowania
wspólne między profilami i wariantami miary; 40 Hz zachowuje to samo
losowanie po dodaniu 80 Hz. To jawne założenie, nie oszacowanie z EEG.
Okna, uszy i częstotliwości nie stają się dodatkowymi ludźmi.

Pozostają progi ≥80/100 poprawnych NMM i ≤20/100 fałszywych NMM dla każdego
prostego źródła przy SD 0,3, remisy do 1e−10 nie są trafieniem. Raportujemy
oddzielnie bramkę czystych źródeł i obu zaszumionych NMM; pełny wariant
musi przejść wszystkie bramki we wszystkich profilach. Wniosek to najwyżej
„kandydat miary do nowego sprawdzianu”, nigdy kwalifikacja biologiczna.

## Testy, odtworzenie i dalsza decyzja

Nowe moduły Python i testy: analityczny Jacobian kontra różnice skończone,
stabilność, zgodność dyskretyzacji i czasu, liniowość/superpozycja,
odróżnienie kompresji statycznej, wzorzec FFT40/80, podpisane oszacowanie
szumu i niezależny wzór z iloczynów replik, brak przecieku nośnej/częstotliwości,
wspólne losowania, remisy i kompletność bramek, uszkodzone dane i ochrona
wyników. Pełne testy Python; Rust nie zmieniamy, nie uruchamiamy binarki NMM.

Przed analizą zapisujemy hashe kodu/planu i poprzednich artefaktów. Po niej
odczytujemy cache ponownie i odtwarzamy całość bez sieci. Nowy raport
`lenaig_readout_audit_v1` wraz z prostym wyjaśnieniem i instrukcją.

Jeśli 40+80 nie przejdzie, nie dokładamy automatycznie kolejnych cech.
Raport wskaże ograniczenie przebiegów, szumu lub miary. Jeśli przejdzie,
potrzebny będzie osobny test z nowymi losowaniami oraz rzeczywista kalibracja.
W obu przypadkach EEG i holdouty pozostają zamknięte; źródło nadal
`not_qualified`, brak strojenia i promocji NMM.
