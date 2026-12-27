# P-12 — mały komputerowy test projektu

Sprawdzono 12 modulowanych dźwięków i jedną kontrolę bez modulacji.
NMM porównano ze stałą średnią, obwiednią akustyczną oraz rodziną 10 filtrów liniowych.
Wszystkie przebiegi zmierzono tym samym estymatorem. Nie analizowano nowych osób.

## Wynik

**Żaden panel nie spełnia roboczego progu rozróżnialności przy założonym szumie.**

Próg oznacza co najmniej 80 poprawnych wskazań rodziny na 100 sztucznych eksperymentów
dla każdego niestałego źródła, przy szumie 0,3 SD krzywej. To założenie inżynierskie;
nie oznacza 80% pewności modelu ani 80% skuteczności na ludziach.

| Panel | Warunki | Najbliższy prosty filtr | Różnica kształtu (względny RMSE) | Najsłabsze odzyskiwanie przy szumie 0,3 |
| --- | ---: | --- | ---: | ---: |
| all_12 | 12 | o1_tau0.005 | 10.700% | 79% |
| full_depth_6 | 6 | o2_tau0.0025 | 8.966% | 24% |

Odległość kształtu jest opisowym dopasowaniem na całym panelu, nie błędem testowym.
Odzyskiwanie testuje jednocześnie nową osobę i tempo pominięte w dopasowaniu.
Pierwszy poziom szumu (0) nadal zawiera zróżnicowane skale i przesunięcia osób.
Kontrola stałej średniej może dawać remis: wszystkie rodziny potrafią przewidzieć stałą.

![Wyniki odzyskiwania](model_recovery.png)

## Zestaw bodźców

| Tempo pulsowania [Hz] | Głębokości modulacji | Nośna [Hz] | Poziom RMS [dBFS] |
| ---: | --- | ---: | ---: |
| 10.24 | 25%, 100% | 500 | −30,2 |
| 20.48 | 25%, 100% | 500 | −30,2 |
| 30.72 | 25%, 100% | 500 | −30,2 |
| 40.96 | 25%, 100% | 500 | −30,2 |
| 61.44 | 25%, 100% | 500 | −30,2 |
| 76.8 | 25%, 100% | 500 | −30,2 |

Dodatkowa kontrola to ton 500 Hz bez pulsowania, o tym samym poziomie RMS.
Wyrównano energię sygnałów, nie zmierzono subiektywnej głośności ani rzeczywistego SPL.

## Zakres dowodu i dalsza decyzja

To test projektu przy założonym szumie. Nie jest rankingiem modeli na EEG,
doborem liczby uczestników ani walidacją skuteczności presetów.
Parametry NMM, progi QC i holdout pozostają bez zmian.

Pełne macierze pomyłek, wyniki kontroli i wszystkie poziomy szumu: [results.json](results.json).
Moce mierzone wspólnym estymatorem i kontrola: [features.json](features.json).
[Protokół i testy](../../../P12_EXPLORATORY_SCREEN_PLAN.md).
[Kwalifikacja istniejących danych EEG](../EXPLORATORY_DATASET_REVIEW_2026-09-22.md).

Obliczenia i raport: 7.3 s (bez kompilacji). 13 odpowiedzi bez szumu i 104 z szumem.
Surowe przebiegi modelu są w lokalnym cache wskazanym przez input_manifest.json; ich hashe
zawiera model_manifest.json. Przegląd niezależnych ekspertów EEG nadal oczekuje.
