# KV2TM — pierwszy pilotaż development

Status: **descriptive_incomplete_people_or_conditions**.

Parametry neuronów NMM nie były dostrajane. To pilotaż, nie końcowa walidacja ani ocena skuteczności presetów.

Przeanalizowane osoby: S1, S2. Pełny panel: S1, S2.

## Rozróżnialność i poziom nominalny

| Założony poziom nośnej na ucho | Roboczy sprawdzian rozróżniania |
| --- | --- |
| 77 dB | niespełniony — wynik opisowy |
| 80 dB | niespełniony — wynik opisowy |
| 83 dB | niespełniony — wynik opisowy |

Próg 80/100 opisuje sztuczny eksperyment, nie pewność modelu ani trafność na ludziach.
Poziomy 77/80/83 dB są założeniami profilu wirtualnego; nie dobieramy ich według EEG.

![Odzyskiwanie](model_recovery.png)

## EEG i jakość

| Osoba | Próby technicznie poprawne | Po dodatkowym QC | Pełne główne warunki |
| --- | ---: | ---: | ---: |
| S1 | 300/300 | 266/300 | 10/10 |
| S2 | 300/300 | 280/300 | 10/10 |

![EEG i przewidywania](EEG_comparison.png)

## Przeszkody źródłowe

- S3: Trigger count, width or spacing disagrees with trial table

## Ograniczenia i odtworzenie

Pomiar: [1,11) s, średnia zespolona po próbach, następnie moc i średnia po ROI. Amplitudowy SNR autorów jest osobną diagnostyką.
Jednostki amplitudy pozostają jednostkami źródła; nie zakładamy µV. Referencja według publikacji: średnia całej głowy.
QC jest automatyczną kontrolą pilotażu, bez eksperckiego potwierdzenia. Nie oceniamy absolutnej fazy akustycznej.
Źródło zawiera HEOG/VEOG, lecz zamrożony detektor używa dziewięciu elektrod ROI; nie jest osobnym detektorem ruchów oczu.
S1–S3 są development; S4–S12 oraz wcześniejsze holdouty pozostają nieanalizowane. Brak strojenia i promocji.

[Protokół](protocol.json) · [wyniki](results.json) · [sprawdzian projektu](model_design.json) · [plan](../../../P12_KV2TM_PILOT_IMPLEMENTATION_PLAN.md)

Źródło: [Baker i in.](https://www.nature.com/articles/s41598-020-60602-5), [OSF KV2TM](https://osf.io/kv2tm/).
