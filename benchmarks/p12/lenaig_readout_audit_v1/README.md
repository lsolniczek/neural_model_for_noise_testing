# Lenaig2026 — audyt odczytu i lokalnej liniowości

Wszystkie profile przeszły: 40 Hz **False**;
40+80 Hz **False**.
To eksploracyjny test komputerowy. Źródło nadal `not_qualified` do wiernego
porównania z EEG; brak strojenia neuronów, promocji lub nowych danych ludzi.

## Czy różnice giną już w przebiegu?

Błąd względny RMS całych czystych przebiegów po odjęciu osobnych średnich,
bez dopasowania skali lub przesunięcia czasu, w [1,9) s:

- Liniowe przybliżenie NMM: 0.0118–5.8982%.
- Liniowa dynamika z oryginalną kompresją wejścia: 0.0191–10.8991%.

To zakres dla 72 odpowiedzi (9 profili × 4 nośne × 2 uszu). Oba odniesienia
wyprowadzono z równań zamrożonego NMM wokół spoczynku, bez dopasowania do
przebiegów lub EEG. Drugi model zawiera statyczną nieliniowość. Podobieństwo
w tym zakresie nie oznacza równoważności przy wszystkich możliwych wejściach.
Szczegóły, błędy fazy 40/80 i przesunięcia średnich: `audit_features.json`.

## Czy druga częstotliwość pomaga rozpoznać NMM?

Każda liczba oznacza wskazania NMM na 100 eksperymentów przy SD szumu 0,3.
Wymagane ≥80 dla czystego NMM i dla obu zapisanych zaszumionych NMM oraz
≤20 fałszywych wskazań dla KAŻDEGO prostego źródła. Remisy nie są trafieniami.
Pełny wariant musi przejść we wszystkich dziewięciu profilach.

| Miara | Profil | Czysty NMM /100 | Zaszumiony NMM development / confirmation | Najwięcej fałszywych /100 (źródło) | Przeszedł |
| --- | --- | --- | --- | --- | --- |
| power40 | g50_flat | 30 | 29 / 0 | 38 (res_f60_q1) | NIE |
| power40 | g50_bass | 26 | 23 / 0 | 35 (lp_o1_tau0.01) | NIE |
| power40 | g50_treble | 32 | 37 / 10 | 41 (res_f60_q1) | NIE |
| power40 | g60_flat | 39 | 63 / 59 | 46 (res_f20_q0.5) | NIE |
| power40 | g60_bass | 39 | 56 / 41 | 42 (lp_o2_tau0.005) | NIE |
| power40 | g60_treble | 40 | 87 / 90 | 48 (res_f60_q1) | NIE |
| power40 | g70_flat | 47 | 78 / 81 | 51 (res_f20_q0.5) | NIE |
| power40 | g70_bass | 46 | 76 / 82 | 46 (lp_o2_tau0.005) | NIE |
| power40 | g70_treble | 44 | 77 / 87 | 51 (res_f60_q1) | NIE |
| power40_80 | g50_flat | 17 | 70 / 66 | 26 (lp_o1_tau0.04) | NIE |
| power40_80 | g50_bass | 17 | 47 / 38 | 26 (res_f10_q2) | NIE |
| power40_80 | g50_treble | 18 | 86 / 74 | 31 (lp_o1_tau0.04) | NIE |
| power40_80 | g60_flat | 17 | 55 / 41 | 27 (lp_o1_tau0.04) | NIE |
| power40_80 | g60_bass | 17 | 28 / 19 | 26 (lp_o1_tau0.04) | NIE |
| power40_80 | g60_treble | 20 | 80 / 67 | 32 (lp_o1_tau0.04) | NIE |
| power40_80 | g70_flat | 19 | 35 / 29 | 28 (lp_o1_tau0.04) | NIE |
| power40_80 | g70_bass | 22 | 10 / 17 | 28 (lp_o1_tau0.04) | NIE |
| power40_80 | g70_treble | 25 | 61 / 55 | 34 (lp_o1_tau0.04) | NIE |

Główna kontrola używa czystych źródeł wszystkich modeli z tym samym
mechanizmem dodawanego szumu pomiarowego. Kolumna zaszumiona wykorzystuje
wcześniej zapisane cztery repliki neuronalne na ucho i fazę, więc ocenia
również wpływ tej ograniczonej liczby replik. Wynik nie jest nowym testem
na ludziach; 80/100 nie oznacza 80% pewności prawdziwości modelu.

Trzy wirtualne osoby; trening wyklucza testowaną osobę i całą nośną wraz
z obiema częstotliwościami. Jeden wspólny wyraz wolny i nieujemna skala.
23 filtry liniowe (22 wcześniejsze i przybliżenie WC), model ze statyczną
kompresją, obwiednia, stała i NMM. Wariant filtra wybierany tylko na treningu.
Pełne wyniki 29 źródeł × 4 poziomów szumu, remisy, MAE i przedziały Wilsona
w `model_design.json`. Te same losowania między profilami/miarami; SD szumu
liczone względem SD całego wektora cech. Dodanie 80 Hz zmienia także ten
punkt odniesienia: nie są to dwie miary z identycznym absolutnym szumem w dB.
Dodano mocniejsze odniesienia i jawny model korelacji szumu, więc kolumna
40 Hz nie odtwarza liczników z wcześniejszego testu kalibracji.

## Wpływ szumu

Po odjęciu oszacowanej mocy szumu od mocy średniej z czterech replik wynik
nie był dodatni w 25/72 przypadkach
przy 40 Hz i 36/72 przy 80 Hz
(9 profili × 4 nośne × 2 zestawy seedów; uszy połączone mocą).
To diagnostyka ograniczeń pomiaru, bez testu istotności. Ujemne wartości
zachowano, nie logarytmowano ani nie usunięto. Cztery repliki nie są
dodatkowymi osobami. Statystyki szumu znajdują się w `audit_features.json`.

## Decyzja i odtworzenie

Kod decyzji: `audit_input_operating_range_and_physical_calibration_before_neural_tuning`. Nie dobieramy następnych cech ani parametrów
po tym wyniku. Dalszy zakres wyznacza osobny plan; pomiary fizycznego toru
autorów nadal są potrzebne. Żaden wariant nie daje zgody na otwarcie holdoutu.

**0 nowych symulacji NMM, 0 nowych próbek EEG.** Odczytano istniejące wejścia
i odpowiedzi. `verification.json` potwierdza odtworzenie cech i porównań,
hashe źródeł, kodu, poprzednich artefaktów i cache. `result_seal.json` podaje
czas obliczeń (nie obejmuje osobnej weryfikacji po zapisie).

[Plan i źródła naukowe](../../../P12_LENAIG_READOUT_AUDIT_PLAN.md),
[instrukcja](../LENAIG_READOUT_AUDIT_REPRODUCTION.md),
[prosta interpretacja](../LENAIG_READOUT_AUDIT_INTERPRETATION.md).
