# ASSR2: audyt projektu walidacji i niezależna ocena QC

**Wynik: obecny zestaw nie pozwala wiarygodnie uszeregować trzech modeli
po dopasowaniu przesunięcia i skali.** Niezależna ocena jakości EEG oczekuje
na dwie osoby z doświadczeniem w EEG. Nie jest zakończoną walidacją biologiczną.

Model obsługuje tu dwa bodźce: 20,48 i 40,96 Hz. Dwa swobodne parametry
kalibracji pozwalają każdemu z trzech modeli odtworzyć te same dwie średnie.
Dodatkowi ludzie, bloki i zadania wzrokowe powtarzają te same wejścia akustyczne.
Ograniczenie dodatniej skali również nie rozdziela tych zamrożonych przewidywań.

| Rodzina | Rząd modelu obserwacji | Liczba odrębnych bodźców | Niewykorzystane wymiary warunków |
| --- | ---: | ---: | ---: |
| Stała średnia | 1 | 2 | 1 |
| Obwiednia akustyczna | 2 | 2 | 0 |
| Model liniowy | 2 | 2 | 0 |
| Candidate NMM | 2 | 2 | 0 |

W 100 symulacjach dla każdej z trzech rodzin test opuszczania jednej osoby
dawał remis wszystkich modeli; maksymalna różnica MAE wyniosła 8.88e-16.
To test matematycznego ograniczenia projektu, nie estymacja mocy badania.
Pokonanie stałej średniej wykazałoby jedynie zależność od bodźca.
Szczegóły i wszystkie wyniki: [identifiability.json](identifiability.json).

## Paczka do niezależnej oceny

[Paczka ZIP](independent_review.zip) zawiera 72 obrazów
oraz formularz `index.html`, który działa po rozpakowaniu bez internetu.
Każda osoba z pilotażu dostarcza 12 okien pozostawionych i 12 odrzuconych przez
automat. Kolejność jest wymieszana, a identyfikatory nie ujawniają osoby,
warunku, czasu w nagraniu ani decyzji QC. Recenzenci dostają **tylko ZIP**,
pracują oddzielnie i zwracają dwa pliki JSON. Nie wysłano paczki do nikogo.

Klucz jest wyłącznie dla koordynatora: [selection.json](coordinator/selection.json).
Zrównoważona próbka nie odzwierciedla proporcji w całym zapisie, dlatego
ocenę błędów ważymy prawdopodobieństwem wylosowania, następnie równo osobami.
Zgodne, jednoznaczne oceny stanowią roboczy punkt odniesienia; rozbieżności
i „niepewne” pozostają nierozstrzygnięte i mają osobno podany udział.
Nie tworzymy przedziałów ufności, traktując okna jak niezależnych ludzi.

## Decyzje i dalsza praca

1. Zebrać dwie niezależne oceny i zinterpretować błędy oraz rozbieżności.
2. Zaprojektować bogatszy zestaw bodźców w zwalidowanym zakresie modelu,
   a następnie przeprowadzić odzyskiwanie modeli na symulowanych danych.
3. Ujednolicić okna i estymator widma EEG / eksportowanych przebiegów modelu.
   Obecne wskaźniki SNR nie są wymienne.
4. Dopiero po tych testach ustalić praktyczny próg poprawy, liczebność,
   podział ludzi i zamrozić protokół przed otwarciem kolejnego holdoutu.

81,92 Hz pozostaje wynikiem EEG poza zwalidowanym zakresem modelu.
Trzy znane osoby pozostają development. Nie otwarto danych nowych osób,
nie wykonano empirycznego rankingu i nie zmieniono masek, progów ani runtime.
Pełny protokół, badania naukowe i polecenia odtworzenia:
[P12_ASSR2_VALIDATION_PROTOCOL.md](../../../P12_ASSR2_VALIDATION_PROTOCOL.md).
