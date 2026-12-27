# P-12 — wynik testu tonów i szumów v1

Panel `all_36` spełnił robocze kryteria komputerowe. Następny krok to kwalifikacja dokładnego źródła EEG.

| Panel | Losowania | Poprawne NMM (wymagane ≥80) | Najwięcej fałszywych NMM (wymagane ≤20) | Oba zbiory przeszły |
| --- | --- | --- | --- | --- |
| tone_12 | development | 96/100 | 27/100 (constant_mean) | NIE |
| tone_12 | confirmation | 95/100 | 25/100 (constant_mean) | NIE |
| noise_24 | development | 95/100 | 22/100 (constant_mean) | NIE |
| noise_24 | confirmation | 93/100 | 17/100 (constant_mean) | NIE |
| all_36 | development | 92/100 | 19/100 (constant_mean) | TAK |
| all_36 | confirmation | 94/100 | 20/100 (constant_mean) | TAK |

W tabeli szum pomiaru SD 0,3 względem SD krzywej. Każda komórka to 100
sztucznych eksperymentów po 3 wirtualne osoby. Pełne macierze, remisy,
pozostałe poziomy szumu i 95% przedziały Wilsona: `model_design.json`.
80/100 to częstość rozpoznania sztucznego źródła, nie 80% pewności biologicznej.

Trzy nośne, sześć temp, dwie głębokości; osobne szumy nośne i neuronalne
confirmation. Filtry: 10 dolnoprzepustowych i 12 rezonansowych, wybór i
kalibracja tylko na treningu. Przewidywania zamrożone na development.
Kontrole niemodulowane zapisano w `model_features.json`, poza rankingiem.
Wynik zależy od ustalonego pojedynczego poziomu wirtualnego i miary mocy
zsynchronizowanej z bodźcem; nie rozstrzyga wszystkich możliwych pomiarów NMM.

650 symulacji + 650 pełnego replay = 1300 (limit 1500). Bez strojenia NMM,
poszukiwania presetów, otwierania nowych EEG lub holdoutów. Żaden zbiór EEG
nie jest jeszcze zakwalifikowany dla całej siatki; nawet pozytywny wynik
nie upoważnia do wskazania zwycięzcy na danych ludzi ani promocji modelu.

Protokół i hashe źródeł zapisano przed symulacjami w `design_seal.json`.
Źródła naukowe i dostępność danych: [przegląd](../RICH_STIMULUS_DATASET_REVIEW_2026-09-22.md).
Plan: [P12_RICH_STIMULUS_SCREEN_PLAN](../../../P12_RICH_STIMULUS_SCREEN_PLAN.md).
