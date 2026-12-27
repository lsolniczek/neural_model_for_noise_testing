# ASSR2 QC — odczyt wyników i dalsze użycie

2026-09-22. Uzupełnienie po analizie zamrożonych masek; nie zmienia reguł,
wykluczeń ani pomiarów w [raporcie](README.md). Sprawdzenie końcowe zapisano
w `report_review.json`.

Procedura działa technicznie: 125 testów przeszło bez pominięć, odtworzono
108 wcześniejszych pomiarów blok × kanał z maksymalną różnicą SNR
3,11 × 10⁻¹⁵ dB. Oryginalny pilotaż, źródła oraz zamrożone artefakty QC
pozostały niezmienione. Przejrzano 58 przykładów jakości i końcowy wykres.
To potwierdzenie implementacji, nie niezależna walidacja etykiet zakłóceń.

Wariant podstawowy pozostawia 774/972 okna (79,6%). Wymóg minimum 9/18
okien w każdym z dwóch bloków spełniają 23/27 warunków. Odpadają:

| Osoba | Tempo | Zadanie wzrokowe | Blok z niedostatecznym pokryciem | Zachowane okna w tym bloku |
| --- | ---: | --- | ---: | ---: |
| fp05 | 81,92 Hz | low | 9 | 6/18 |
| fp06 | 20,48 Hz | no | 6 | 3/18 |
| fp07 | 81,92 Hz | no | 3 | 1/18 |
| fp07 | 40,96 Hz | no | 10 | 8/18 |

`no` oznacza brak zadania wzrokowego; dźwięk nadal jest odtwarzany.
Nie obniżamy progu dla bloku z ośmioma oknami. Nie usuwamy całej osoby
z raportu z powodu pojedynczego niekompletnego warunku.

W podstawowym wariancie pełne porównanie wszystkich trzech temp pozostaje
dostępne dla sześciu par osoba × zadanie: fp05/no, fp05/high, fp06/low,
fp06/high, fp07/low, fp07/high. We wszystkich sześciu największy SNR Fz−Nz
wypada przy 40,96 Hz. Jest to opis tych nagrań, nie wynik populacyjny ani
dowód przewagi modelu.

Wrażliwość na reguły QC jest istotna dla dalszego użycia. Surowszy wariant
daje 18/27 pełnych warunków i trzy kompletne porównania temp; łagodniejszy
25/27 i siedem porównań. Ponadto dla fp07/high przy 81,92 Hz SNR Fz−Nz
wynosi 1,97 dB przed QC, −0,30 dB po podstawowej masce i 1,86 dB po
łagodniejszej. Przy surowszej masce warunek jest niedostępny. Różnica
podstawowy–łagodniejszy przekracza 2 dB na tej samej osobie i w tym samym
warunku; nie należy przedstawiać wielkości tej odpowiedzi jako stabilnej.

W tabeli porównań raportu każda para „przed → po” używa tych samych osób
i warunków. Zestaw osób różni się natomiast między wariantami, więc nie
wolno bezpośrednio porównywać ich średnich jako czystego efektu zmiany progu.
Nie wybieramy wariantu na podstawie lepszego SNR ani zgodności z modelem.

Przykłady wizualne pokazują również mniejsze przejściowe zakłócenia, które
pozostają poniżej progów, oraz wolne zmiany niepowodujące odrzucenia.
Detektor nie zapewnia pełnego oczyszczenia sygnału. Jego celem w tej rewizji
jest jawna, odtwarzalna selekcja czasu przy zachowaniu oryginalnych próbek.

Następny krok powinien polegać na określeniu protokołu porównania modeli
z użyciem dostępnych warunków i prostych modeli odniesienia. Ten pilotaż
sam go nie rozstrzyga. Większa kohorta, inne okna lub nowe progi wymagają
osobnej rewizji. Nadal brakuje indywidualnego SPL i kwalifikacji fazy
akustycznej, a 81,92 Hz nie mieści się w zweryfikowanym zakresie modelu.
Holdout ds005048 pozostaje zamknięty; P-10 i scoring nie zmieniają statusu.
