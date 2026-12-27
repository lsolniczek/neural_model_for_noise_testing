# Co pokazał audyt NMM i pomiaru odpowiedzi

**Samo dokładanie pomiaru przy 80 Hz nie wystarcza do wiarygodnego
rozpoznawania obecnego NMM. Przy tych czterech dźwiękach jego czysta
odpowiedź jest bliska odpowiedzi prostego filtra, a słabsze pomiary
dodatkowo zaburza szum.** Mamy teraz konkretniejszy powód, żeby przed
dalszą kalibracją neuronów sprawdzić siłę sygnału docierającego do nich.

## Co zrobiliśmy

Wzięliśmy zapisane odpowiedzi na cztery oryginalne nagrania: szum brązowy,
mruczenie kota, cykady i ton. Wszystkie były modulowane przy 40 Hz.
Sprawdziliśmy dziewięć wcześniejszych założeń dotyczących odtwarzania.

Z równań NMM wyprowadziliśmy jego prostsze, liniowe przybliżenie.
Przybliżenie odziedziczyło parametry NMM; nie dopasowywaliśmy go do
otrzymanych odpowiedzi ani do ludzi. Dzięki temu mogliśmy sprawdzić,
ile zachowania pełnego NMM odtwarza już prosta dynamika liniowa.

Porównaliśmy pełne przebiegi, a następnie dwa sposoby ich podsumowania:
dotychczasową moc odpowiedzi przy 40 Hz oraz parę mocy przy 40 i 80 Hz.
80 Hz to druga harmoniczna — dwukrotność rytmu bodźca. Jej obecność
nie dowodzi działania neuronów, bo może występować już w sygnale wejściowym.
Oceniliśmy też, jak cztery zapisane powtórzenia wpływają na pomiar szumu.

## Wynik

**1. Podobieństwo do filtra występuje już w pełnym przebiegu.**
Względny błąd liniowego przybliżenia wynosił około **0,012–5,9%** w
analizowanych fragmentach. To stosunek RMS różnicy do RMS zmiennej części
odpowiedzi NMM po odjęciu średnich. Nie dopasowywaliśmy skali ani czasu.
Ta liczba nie jest procentem zgodności z ludzkim mózgiem.

Największe różnice wystąpiły dla tonu w wyższych profilach wirtualnych.
Dla szumu brązowego błąd nie przekraczał około 0,47%. Osobny model z
liniową dynamiką i oryginalną kompresją wejścia miał błędy do 10,9%; samo
zachowanie tej jednej nieliniowości nie zapewniło lepszego przybliżenia.
Wniosek ograniczamy do obecnych parametrów, bodźców i poziomów.

**2. Druga częstotliwość nie dała uczciwego rozpoznawania modeli.**
Test miał rozpoznawać NMM w co najmniej 80 na 100 sztucznych eksperymentów,
a mylić każdy prostszy model z NMM najwyżej 20 razy na 100.

| Pomiar | Poprawne wskazania dla czystego NMM /100 | Najgorsze fałszywe wskazania /100 | Profile spełniające wszystkie warunki |
| --- | --- | --- | --- |
| 40 Hz | 26–47 | 35–51 | 0/9 |
| 40 i 80 Hz | 17–25 | 26–34 | 0/9 |

Zakresy obejmują dziewięć profili przy zadanym szumie pomiarowym SD 0,3.
„Czysty NMM” oznacza źródłowy przebieg bez szumu neuronów; eksperyment
syntetyczny nadal zawiera różnice między wirtualnymi osobami i szum pomiaru.
Badaliśmy też wcześniejsze zaszumione odpowiedzi NMM w dwóch zestawach
seedów. Żaden profil nie przeszedł całego zestawu warunków dla obu miar.

Pomiar 40+80 ograniczał część fałszywych wskazań, ale nadal często nie
rozpoznawał właściwego modelu. Nie traktujemy go jako poprawionej,
zatwierdzonej metody. Dodano mocniejsze modele odniesienia i inny jawny
model korelacji szumu, więc wartości z kolumny 40 Hz nie są powtórzeniem
liczników wcześniejszego testu kalibracji. SD odnosi się do całego wektora
cech; dodanie 80 Hz zmienia także jego skalę odniesienia.

**3. Część słabych odpowiedzi jest trudna do oddzielenia od szumu.**
Po odjęciu oszacowanej mocy szumu wynik nie był dodatni w **25/72**
przypadkach przy 40 Hz i **36/72** przy 80 Hz. Przypadek oznacza tu
profil, dźwięk i zestaw seedów, z mocą uśrednioną między uszami.
Dotyczyło to przede wszystkim słabszych odpowiedzi na szum/mruczenie;
przy 80 Hz także części odpowiedzi na cykady. Dla tonu takich przypadków
nie było. Zachowaliśmy wszystkie ujemne oszacowania w raporcie.

To ograniczenie estymacji z czterech powtórzeń, a nie test istotności ani
dowód braku odpowiedzi. Nie znamy też rozkładu szumu rzeczywistych ludzi.
Nie można uznać wysokiej liczby rozpoznań zaszumionego NMM za dowód jego
wyjątkowego zachowania, skoro czyste źródła pozostają trudne do odróżnienia.

## Co nam to daje i co dalej

Nie potrzebujemy teraz większej serii tych samych symulacji ani kolejnych
dowolnie dobieranych cech. Wiemy, że ograniczenie obejmuje również samą
odpowiedź modelu w obecnym zakresie wejść.

**Następny krok to audyt drogi od dźwięku do pobudzenia neuronów.**
Sprawdzimy, jakie wartości powstają kolejno przy przeliczeniu WAV,
wirtualnego poziomu, filtrów słuchowych i uśredniania kanałów. Trzeba ustalić,
czy mały napęd jest zamierzonym skutkiem przyjętej skali, czy wynikiem
nieuzasadnionego osłabienia w którymś miejscu. Należy oddzielić ewentualny
błąd implementacji od niezwalidowanego założenia o pobudzeniu neuronów.
Tego ten audyt jeszcze nie rozstrzyga.

Dopiero taki przegląd pozwoli zaplanować mały, z góry ograniczony test
zakresu pracy. Nie zwiększamy głośności ani wzmocnienia neuronów tylko po
to, żeby NMM wygrał z filtrem. Równolegle pozostają potrzebne rzeczywiste
informacje o odtwarzaniu nagrań w badaniu: poziomy, wzmocnienia i tor słuchawkowy.
[Pytania do autorów](lenaig_audio_qualification_v1/AUTHOR_REQUEST_DRAFT.md)
są przygotowane; wiadomości nie wysłano.

Źródło nadal ma status `not_qualified` do wiernego porównania z EEG.
Parametry NMM, stare wyniki i holdout pozostały zachowane. Nie otwieraliśmy
nowego EEG i nie uruchamialiśmy nowych symulacji NMM.

## Sprawdzenie wykonania

**286 testów Python przeszło, w tym 22 nowe.** Audyt odtworzono z zapisanych
przebiegów z identycznymi cechami i decyzjami; sprawdzono 720 par starych
przebiegów oraz zachowanie 271 wcześniejszych artefaktów. Nowe obliczenia
audytu trwały około 8,4 s, poza sprawdzeniem poprzedniego etapu i końcowym
odtworzeniem. Nie zmieniano kodu produkcyjnego Rust ani zależności.

[Pełny raport](lenaig_readout_audit_v1/README.md),
[plan ze źródłami naukowymi](../../P12_LENAIG_READOUT_AUDIT_PLAN.md),
[instrukcja odtworzenia](LENAIG_READOUT_AUDIT_REPRODUCTION.md).
