# Lenaig2026 — skąd bierze się siła wejścia do NMM

**Niezależne odtworzenie zgadza się z zapisanymi 72 wejściami Rust.**
Nie znaleziono niezgodności przeliczeń w badanej ścieżce. Nie jest to
potwierdzenie, że obwiednie pobudzają wirtualne neurony tak jak u człowieka.
Źródło nadal `not_qualified`, bez fizycznej kalibracji odtwarzania.

## Droga sygnału i jednostki

1. Oryginalny PCM16 / 32768 daje cyfrowe próbki, bez normalizacji WAV.
2. RMS tonu odniesienia −20 dBFS to 0,1. Profil określa jego wirtualne
   ciśnienie RMS; +10 dB zwiększa amplitudę o sqrt(10), nie 10 razy.
3. Każdy z 32 filtrów gammatone odzyskuje w przybliżeniu amplitudę
   szczytową tonu w swoim środku. Następują moduł, wygładzanie 80 Hz
   oraz kalibrowane wzmocnienie w częstotliwości środka kanału.
4. Mianownik to szczytowe ciśnienie tonu 85 dB: około 0,503 Pa.
   Wynik jest bezwymiarowym stosunkiem amplitud. **Nie jest spikes/s.**
5. FIR zmniejsza częstotliwość próbkowania do 1 kHz. Drobne wartości
   ujemne są obcinane przed sumą; suma jest dzielona raz przez 32.
6. Do tła pobudzenia 0,8 dochodzi `4*x/(1+x)` i szum OU o SD 0,015.
   Parametry te są niezwalidowanymi założeniami modelowymi.

W szczególności 85 dB jest stałym odniesieniem amplitudy kanału. Nie oznacza,
że ton 85 dB po uśrednieniu wszystkich kanałów da wejście `x=1`, ani że
u człowieka przy tej głośności występuje połowa maksymalnego pobudzenia.
Historyczne komentarze „firing rate” przy obwiedniach nie nadają im jednostki
częstości wyładowań. Ścieżka realizuje moduł zespolonego filtra, nie literalne
prostowanie jednopołówkowe rzeczywistego przebiegu i nie pełny model nerwu.

## Cztery nagrania przy g60_flat

Zakresy w tabeli oznaczają lewe/prawe ucho. g60_flat oznacza 60 dB dla
tonu odniesienia −20 dBFS. Nie oznacza 60 dB dla każdego oryginalnego WAV.
Poziom pasmowy dotyczy 50–8000 Hz i jest wirtualny.

| Dźwięk | Cyfrowy RMS dBFS | Wirtualny poziom pasmowy dB | Średnia kanałów / największa średnia kanału | Peak wejścia x | AC RMS przyrostu / SD OU |
| --- | --- | --- | --- | --- | --- |
| brownnoise | -45.4–-45.4 | 34.5–34.6 | 53–53.8% | 0.000579–0.000594 | 0.0113–0.0113 |
| catspurring | -52.1–-51.9 | 27.9–28.1 | 19.1–19.2% | 0.000383–0.000385 | 0.0178–0.0179 |
| cicadas | -35.6–-31.4 | 44.2–48.6 | 10.4–11.1% | 0.00134–0.00206 | 0.0481–0.0751 |
| sinusoid | -11–-9.09 | 69–70.9 | 7.07–7.18% | 0.0123–0.0153 | 0.979–1.21 |

Ostatnia kolumna porównuje skale o różnych pasmach; nie jest SNR przy
40/80 Hz ani testem wykrywalności. Średnia kanałów uwzględnia także kanały
słabiej pobudzone. To świadomie przyjęta reguła, a nie wykryte dodatkowe
dzielenie w kodzie. Nie zastępujemy jej sumą, maksimum ani średnią tylko
aktywnych kanałów na podstawie tego wyniku. Cyfrowe proporcje WAV nie
określają rzeczywistych proporcji ciśnienia bez toru i ustawień odtwarzania.

W całych 9 profilach peak wejścia w oknie [1,9) s wyniósł
0.000115–0.0489. Kompresja zmniejszała największe
wartości o 0.0115–4.66%.
To opis obecnego zakresu; nie wyznacza właściwego wzmocnienia neuronów.

## Czy winny jest filtr wygładzający lub decymacja?

Analityczne tłumienie poszczególnych etapów:

- 40 Hz: wygładzanie -0.9782 dB, FIR 0.000700 dB.
- 80 Hz: wygładzanie -3.0330 dB, FIR -0.000322 dB.

To odpowiedź samego wygładzania i FIR, bez wpływu szerokości gammatone,
rozkładu kanałów i ich faz. Całość jest w `input_scale_features.json`:
statystyki wszystkich 2304 kanałów warunków, 40/80, znoszenie faz,
udział energii pasma, obcięcia FIR i wartości przed/po kompresji.

## Kontrola numeryczna i dalsza decyzja

- 72 wejścia odtworzone: maksymalna różnica próbki 3.61e-16;
  największy względny RMS błędu 7.63e-15.
- Poziomy z niezależnego Welcha: największy błąd 1.36e-12 dB.
- Wszystkie 48 kontroli +10 dB przeszło bez normalizacji sygnałem.
- Ujemne próbki kanałowe FIR wewnątrz okna: 18.
- 0 nowych symulacji NMM; 0 nowych próbek ludzkiego EEG; stare wyniki zachowane.

Kod decyzji: `versioned_input_contract_and_independent_drive_validation_before_tuning`. Potrzebne są jawne, wersjonowane
jednostki połączenia frontendu z neuronami oraz osobny mały test jego
zakresu, odniesiony do zewnętrznego celu fizjologicznego. Nie można wybrać
gain tylko dlatego, że wtedy NMM wygrywa z filtrem. Rzeczywista kalibracja
toru pozostaje osobnym wymaganiem. Nie zmieniono progów ani holdoutu.

[Plan i źródła naukowe](../../../P12_LENAIG_INPUT_SCALE_AUDIT_PLAN.md),
[prosta interpretacja](../LENAIG_INPUT_SCALE_INTERPRETATION.md),
[odtworzenie](../LENAIG_INPUT_SCALE_REPRODUCTION.md).
