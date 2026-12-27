# ASSR2 — audyt jakości przed ponownym pomiarem

Etap development; przegląd bez etykiet bodźca i bez nowych wyników ASSR.

54 bloków, 972 przedziałów czasu; 1944 pomiarów kanałowych. Maski wspólne dla Fz i FCz.

| Wariant | Zachowane przedziały | Wyłączone | QC niedostępne | Tylko wolne zmiany |
| --- | ---: | ---: | ---: | ---: |
| strict | 690 | 282 | 0 | 192 |
| primary | 774 | 198 | 0 | 231 |
| lenient | 857 | 115 | 0 | 289 |

Wolne zmiany: surowe przekroczenie 150 µV w oknie 6,25 s bez przekroczeń w detektorze QC 0,5 s i bez innych przyczyn. To opis, nie rozpoznanie fizjologiczne.

Przyczyny nakładają się. Pełne liczniki i czasy: `qc_summary.json` oraz `qc_intervals.json`.

Przykłady wybrano deterministycznie; maksymalnie pięć z każdej grupy na osobę. Na wykresie każdego kanału odjęto jego medianę wyłącznie dla czytelności; dane i maski pozostają bez zmian. Czerwone pola pokazują odcinki detekcji z marginesem; odrzucane jest całe przecinające je okno. EOG proxy nie stanowi potwierdzonej etykiety mrugnięcia.

![fp05 EOG](diagnostics_fp05_EOG.png)

![fp05 EEG_without_EOG](diagnostics_fp05_EEG_without_EOG.png)

![fp05 slow_only](diagnostics_fp05_slow_only.png)

![fp05 unflagged](diagnostics_fp05_unflagged.png)

![fp06 EOG](diagnostics_fp06_EOG.png)

![fp06 EEG_without_EOG](diagnostics_fp06_EEG_without_EOG.png)

![fp06 slow_only](diagnostics_fp06_slow_only.png)

![fp06 unflagged](diagnostics_fp06_unflagged.png)

![fp07 EOG](diagnostics_fp07_EOG.png)

![fp07 EEG_without_EOG](diagnostics_fp07_EEG_without_EOG.png)

![fp07 slow_only](diagnostics_fp07_slow_only.png)

![fp07 unflagged](diagnostics_fp07_unflagged.png)
