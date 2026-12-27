# S3: problem wyjaśniony, pilotaż trzech osób domknięty

W udostępnionym zapisie trzeciego bloku S3 brakowało dwóch pierwszych
impulsów synchronizacji. Impuls trzeci i znaczniki wszystkich 60 dźwięków
były obecne. Nie musieliśmy odtwarzać ani przesuwać żadnej próbki EEG.
Nie wiemy, dlaczego dwa impulsy zniknęły podczas rejestracji lub eksportu.

Pierwszy czytnik wymagał zgodności wszystkich 63 zdarzeń z tabelą i dlatego
zatrzymał tę osobę. Nowa wersja pozwala rozpoznać brakującą synchronizację,
jeżeli czasy jednoznacznie potwierdzają zachowanie wszystkich właściwych prób.
Podstawą były pozostałe cztery poprawne bloki S3, wyłącznie ich czasy.

## Jak sprawdziliśmy poprawkę

Spośród trzech możliwych przypisań zachowanego impulsu tylko jedno zgadzało
się z zegarem poprawnych bloków. Różnica wyniosła 0,052 ms przy tolerancji
5 ms. Pozostałe przypisania różniły się o 152 i 304 ms. Największa reszta
zgodności czasów 60 dźwięków wyniosła 1,357 ms. To kontrola przypisania prób,
nie pomiar opóźnienia słuchawek ani kwalifikacja absolutnej fazy dźwięku.

Następnie celowo uszkodziliśmy poprawne zapisy znaczników:

- Wszystkie 24 przypadki usunięcia synchronizacji zachowały właściwe granice
  pomiarów. W każdym przypadku odniesienie pochodziło z innych bloków.
- Wszystkie 480 przypadków obejmujących brak znacznika dźwięku zostały odrzucone.
- Osobne testy sprawdziły niejednoznaczność, błędny zegar, niepoprawne kody,
  dodatkowe impulsy oraz identyczne cechy EEG i etykiety w obu wersjach czytnika.

Cały zestaw 203 testów Python, w tym 13 nowych, przeszedł. Oryginalny kod
i wyniki v1 pozostają zachowane. Nie zmienialiśmy Rust ani parametrów NMM.

## Co otrzymaliśmy

| Osoba | Próby po kontroli jakości | Pełne główne warunki |
| --- | ---: | ---: |
| S1 | 266/300 | 10/10 |
| S2 | 280/300 | 10/10 |
| S3 | 271/300 | 10/10 |

Łącznie zachowano 817/900 prób i komplet 30 głównych warunków osoba × bodziec.
W jednym głównym warunku S3 zostało 6/10 prób, czyli dokładnie ustalone minimum.
Automatyczne QC nadal wymaga niezależnej oceny eksperckiej.

Teraz wykonaliśmy także opisowe porównanie przewidywań EEG. Za każdym razem
ocenialiśmy osobę i głębokość modulacji, których nie wykorzystano do
dopasowania przesunięcia i skali odpowiedzi. Parametry neuronów pozostały stałe.
S1–S2 oraz przewidywania modeli pochodzą bez zmian z poprzedniej wersji.

| Model | Średni błąd przy głównym ustawieniu 80 dB |
| --- | ---: |
| Stała odpowiedź | 5,7211 |
| Obwiednia dźwięku | 4,4043 |
| Prosty filtr liniowy | 4,3583 |
| NMM | 4,3674 |

Błędy są w dB mierzonej cechy EEG, nie w procentach trafności ani w dB
głośności dźwięku. Mniejsza liczba oznacza bliższe przewidywanie tej cechy.
NMM i filtr mają bardzo podobne błędy w tym pilotażu. Wynik nie wykazuje
przewagi NMM i nie dowodzi równoważności obu modeli w innych warunkach.

![EEG oraz przewidywania](EEG_comparison.png)

Linia modelu „stała odpowiedź” może zmieniać się między punktami: każdy punkt
pochodzi z osobnego sprawdzianu, w którym pominięto inną głębokość i obliczono
stałą z pozostałych danych. Krzywe pozostałych modeli również łączą osobne
przewidywania dla pominiętych danych.

## Co nadal ogranicza wniosek

Sprawdzian na danych sztucznych z poprzedniej wersji nadal nie rozróżnia
wiarygodnie modeli: NMM 39–45/100 przy wymaganych co najmniej 80/100;
najgorsze błędne wskazanie NMM 46/100 przy dopuszczalnych najwyżej 20/100.
Poprawka S3 rozwiązuje problem danych, nie ten problem projektu eksperymentu.

To trzy osoby development, jawna poprawka po wcześniejszej analizie i
wirtualne założenie poziomu dźwięku. Nie jest to końcowy test na nowych osobach.
S4–S12 i wcześniejsze holdouty pozostają nieanalizowane. Nie ogłoszono zwycięzcy,
nie zmieniono scoringu i nie dostrojono parametrów neuronów NMM.

Najbliższy krok naukowy to mały, ograniczony test komputerowy bodźców
lepiej rozróżniających NMM i prosty filtr, powiązany z dostępnymi danymi EEG.
Nie ma już technicznej potrzeby szukania zastępstwa za S3 ani zmniejszania
wymaganej liczby osób.

[Pełny raport i wszystkie poziomy](README.md) · [audyt przypisania](qualification.json) ·
[weryfikacja i powtórzenie od surowego S3](verification.json) ·
[testy](test_validation.json) · [instrukcja odtworzenia](../KV2TM_REPRODUCTION.md).
