# KV2TM — po wyjaśnieniu znaczników S3

Status: **descriptive_weak_model_discrimination**.

## Co było problemem

Trzeci blok S3 zawiera jeden impuls synchronizacji i 60 znaczników bodźców. W tabeli są trzy impulsy synchronizacji i te same 60 bodźców.
Cztery poprawne bloki tej osoby pozwalają jednoznacznie przypisać zachowany impuls do trzeciego w tabeli. Dwa pierwsze są nieobecne w udostępnionym zapisie.
Przyczyna utraty impulsów w rejestracji lub eksporcie pozostaje nieznana. Nie tworzymy nowych znaczników, próbek ani odpowiedzi EEG.

| Hipoteza: zachowany impuls | Offset zegara [ms] | Różnica od odniesienia [ms] | Dopuszczalna |
| --- | ---: | ---: | --- |
| 1 | -354.702 | -303.868 | nie |
| 2 | -203.261 | -152.428 | nie |
| 3 | -50.885 | -0.052 | tak |

Mediana odniesienia: -50.833 ms. Tolerancja różnicy: 5 ms. Największa reszta zgodności czasów wszystkich 60 bodźców: 1.357 ms.

24 celowe usunięcia impulsów synchronizacji z poprawnych bloków zachowały wszystkie granice pomiarów. 480 usunięć obejmujących bodziec zostało odrzuconych. Odniesienie każdorazowo pomijało testowany blok.

## Dane EEG

| Osoba | Technicznie poprawne próby | Po QC | Pełne główne warunki |
| --- | ---: | ---: | ---: |
| S1 | 300/300 | 266/300 | 10/10 |
| S2 | 300/300 | 280/300 | 10/10 |
| S3 | 300/300 | 271/300 | 10/10 |

![EEG i opisowe przewidywania](EEG_comparison.png)

## Porównanie modeli

Mniejszy błąd oznacza bliższe przewidywanie wybranej cechy EEG. Dopasowanie przesunięcia i nieujemnej skali oraz wybór filtra korzystały wyłącznie z treningu: pomijaliśmy jednocześnie osobę i głębokość modulacji przy obu częstotliwościach.
Parametry neuronów NMM pozostały bez zmian. Każda osoba i każdy warunek mają równą wagę.

| Model | MAE 77 dB | MAE 80 dB — główny | MAE 83 dB |
| --- | ---: | ---: | ---: |
| Stała odpowiedź | 5.7211 | 5.7211 | 5.7211 |
| Obwiednia dźwięku | 4.4043 | 4.4043 | 4.4043 |
| Filtr liniowy | 4.3583 | 4.3583 | 4.3583 |
| NMM | 4.3594 | 4.3674 | 4.3545 |

**Wynik pozostaje opisowy.** Sprawdzian rozróżnialności z v1 nadal nie przechodzi: przy 80 dB NMM odzyskuje się w 39–45/100 prób, a najgorsze błędne wskazanie NMM dla prostego źródła wynosi 46/100. Naprawa znaczników nie rozwiązuje tego ograniczenia. Nie ogłaszamy zwycięzcy ani promocji.

## Zakres i odtworzenie

S1–S2, ich współczynniki EEG i przewidywania modeli skopiowano z v1 bez zmiany. Ponownie obliczono wyłącznie S3. To jawna poprawka po wcześniejszej ekspozycji danych development, nie nowe badanie ślepe.
Zachowano ROI, okno [1,11) s, koherentny estymator, progi QC, minimum 6/10 prób i wymóg trzech pełnych osób. Nominalne 77/80/83 dB są założeniami wirtualnymi; nie wybieramy poziomu według wyników EEG.
QC nie ma niezależnego potwierdzenia eksperckiego; jednostki pozostają źródłowe, a faza akustyczna nie jest kwalifikowana. S4–S12 i wcześniejsze holdouty pozostają nieanalizowane.

[Audyt przypisania](qualification.json) · [celowe uszkodzenia danych](source_injection_tests.json) · [wyniki](results.json) · [weryfikacja](verification.json)

[Plan](../../../P12_KV2TM_MARKER_REPAIR_PLAN.md) · [poprzedni raport](../kv2tm_pilot_v1/INTERPRETATION.md) · [instrukcja](../KV2TM_REPRODUCTION.md)
