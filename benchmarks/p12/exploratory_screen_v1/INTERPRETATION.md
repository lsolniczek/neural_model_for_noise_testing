# Co daje ten eksperyment

2026-09-22. Interpretacja dopisana po zakończeniu obliczeń. Oryginalny
[raport](README.md), [protokół](protocol.json), kryterium i wyniki pozostają
bez zmian; ich integralność opisuje `run_seal.json`.

**Zestaw 12 dźwięków jest obiecującym projektem dalszego testu. Nie spełnił
jednak całego ustalonego kryterium, a zestaw sześciu jest wyraźnie słabszy.**
Nie trzeba wracać do milionów symulacji ani rozszerzać obecnego ASSR2
o kolejnych uczestników z tymi samymi dwoma przydatnymi tempami.

## Co sprawdziliśmy

Program dostał dane sztucznie wytworzone przez NMM albo przez prostsze
modele. Sprawdziliśmy, czy potrafi wskazać ich pochodzenie mimo dodanych
zakłóceń i różnic między ośmioma wirtualnymi osobami. Nie dostał odpowiedzi
testowanej osoby ani testowanego tempa podczas dopasowania.

12 dźwięków łączy sześć temp pulsowania z dwiema głębokościami modulacji.
Zmiana głębokości pomaga ujawnić różnice, które giną przy samych zmianach
tempa. Wszystkie sygnały mają tę samą energię RMS, a odpowiedzi modeli
zmierzono tą samą metodą. Dodatkowy ton bez modulacji służy kontroli tła.

Wyniki poniżej dotyczą wyłącznie ustalonego poziomu sztucznego szumu 0,3
odchylenia standardowego krzywej. Każda komórka to 100 sztucznych eksperymentów.

| Faktyczne źródło sztucznych danych | Poprawne wskazanie rodziny: 12 dźwięków | 6 dźwięków |
| --- | ---: | ---: |
| NMM bez szumu wewnętrznego | 97/100 | 77/100 |
| NMM z nowymi losowaniami szumu wewnętrznego | 85/100 | 82/100 |
| Obwiednia akustyczna | 97/100 | 63/100 |
| Filtr jednokrotny, 2,5 ms | 94/100 | 24/100 |
| Filtr jednokrotny, 10 ms | 79/100 | 81/100 |
| Filtr dwukrotny, 10 ms | 99/100 | 93/100 |
| Filtr dwukrotny, 40 ms | 100/100 | 100/100 |
| Stała średnia — kontrola, poza kryterium | 59/100 | 57/100 |

Próg wymagał co najmniej 80/100 dla każdego badanego niestałego źródła.
Panel 12 nie przeszedł przez wynik 79/100 jednego prostego filtra; w tych
próbach NMM błędnie zwyciężył 21 razy. Przy stałej średniej NMM błędnie
zwyciężył 14 razy. Sam wysoki wynik odzyskiwania NMM nie wystarcza więc
do uznania, że program umie niezawodnie odrzucać prostsze wyjaśnienia.

79 i 80 dzieli tylko jedna próba, a sto losowych prób daje przybliżenie
obarczone zmiennością Monte Carlo. Zapisujemy formalne niespełnienie progu,
ale nie traktujemy tej różnicy jako dowodu zasadniczej nieprzydatności projektu.
Nie obniżamy progu, nie zmieniamy losowania i nie powtarzamy wyboru do skutku.

## Co to oznacza dla dalszej pracy

Mamy działający, tani sposób sprawdzania projektu eksperymentu przed analizą
EEG. Główne uruchomienie wykonało 117 symulacji dynamiki oraz 6400 lekkich
sztucznych eksperymentów porównawczych w około 7,3 s, bez kompilacji.
Powtórzenie do kontroli odtwarzalności to osobne 117 symulacji.

**Rekomendacja: przejść do kwalifikacji warunków publicznego zbioru OSF
KV2TM i osobnej symulacji odpowiadającej dokładnie temu badaniu.** Dostęp
do katalogu i skryptów potwierdzono w [przeglądzie dostępu](DATASET_ACCESS.md).
Nie uznajemy panelu 12 za zatwierdzony protokół badania ludzi. Zbiór OSF ma
inne bodźce, więc nie można przenieść na niego wartości 85–97/100.

Kolejna mała rewizja powinna najpierw wyjaśnić mapowanie znaczników,
poziom dźwięku i warunki obu uszu, odtworzyć bodźce oraz ponowić wspólny
pomiar i sprawdzian rozróżniania modeli. Dopiero wtedy można ustalić mały
podzbiór osób development i przeanalizować EEG. Nie ma uzasadnienia dla
pobierania teraz wszystkich archiwów ani dostrajania NMM do tych wyników.

## Granice wniosków

- 80% oznacza roboczą częstość rozpoznania źródła danych sztucznych,
  nie prawdopodobieństwo prawdziwości NMM ani skuteczność na ludziach.
- Test dotyczy jednego ustawienia NMM i poziomu energii, założonego modelu
  zakłóceń oraz wybranej rodziny filtrów. Nie sprawdza wszystkich prostych
  wyjaśnień. Dopasowanie wybiera spośród dziesięciu filtrów; jako źródła danych
  sprawdzono cztery z góry ustalone warianty.
- Różnica kształtu 10,70% w raporcie jest opisowym dopasowaniem na wszystkich
  punktach, nie błędem przewidywania EEG. Sztucznego szumu nie oszacowano z EEG.
- Nowe losowania NMM nie są niezależną kohortą ludzi. Kontrola niemodulowana
  nie uczestniczyła w dopasowaniu krzywych.
- P-12/P-05C pozostają otwarte naukowo. Niezależna ocena QC ASSR2 nadal
  oczekuje; nie zmieniono wcześniejszych wyników ani nie otwarto holdoutu.

[Weryfikacja techniczna](verification.json) obejmuje testy, zgodność powtórzenia
oraz integralność wcześniejszych artefaktów.
