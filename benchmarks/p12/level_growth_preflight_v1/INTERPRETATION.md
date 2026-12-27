# Co pokazał test siły pobudzenia NMM

**Zmiana gain wpływa na kształt krzywej, nie tylko na jej wysokość. Próg techniczny 1% został przekroczony.** Wynik całego etapu: `synthetic_controls_passed`.

Największa różnica po dopasowaniu jednej skali wyjścia wynosi
**8.78213%**, dla gain [1.0, 16.0].
Mierzymy różnicę kształtu krzywych mocy, nie procent zgodności z EEG.
Nawet duża różnica skrajnych gain nie dowodzi, że da się odróżnić sąsiednie
ustawienia w danych ludzi. Macierz poniżej pokazuje wszystkie pary.

Wykonano **866 trajektorii jednego ucha**,
w tym 2 dodatkowe kontrole ścieżki produkcyjnej; limit 1000.
1374 par przebiegów odtworzono identycznie.
Gain=4 odtwarza produkcję dokładnie w porównanym warunku 60 dB:
wejście, kanały, E, I i E−I. Maksymalny błąd wirtualnego poziomu:
0.00950655 dB (limit 0,1).
Czas wywołań symulacji: 27.52 s bez kompilacji.

Kontrola dłuższego sygnału: `steady_state_passed`; największa zmiana amplitudy 9.27999e-10% (limit 1%).

Dwie repliki szumu modelu: mediana względnej zmiany amplitudy 5.27%, 95. percentyl 92.8%. To diagnostyka krótkich przebiegów, nie szacowanie szumu EEG ani precyzji gain.

Przesunięcie wirtualnego poziomu -3 dB: największa różnica kształtów 6.69854%.

Przesunięcie wirtualnego poziomu +3 dB: największa różnica kształtów 11.0813%.

![Krzywe i różnice kształtu](shape_comparison.png)

## Co to daje i czego nie ustala

To kontrolowany eksperyment komputerowy na tonach z dziewięcioma poziomami.
Poziomy są wirtualne. Nie odtwarzaliśmy dźwięków człowiekowi, nie otwieraliśmy
nowego EEG i nie dobieraliśmy najlepszego gain. Parametry produkcyjne
pozostają niezmienione.

Zaliczenie testu oznacza jedynie, że przyszłe odpowiednie pomiary mogłyby
ograniczyć ustawienie wejścia. Dane KV2TM zmieniają głębokość pulsowania,
a nie tworzą takiej samej siatki poziomów. Ten wynik nie kwalifikuje ich
automatycznie do strojenia i nie wykazuje przewagi NMM nad filtrem lub
statycznym kompresorem. S4–S12 i pozostałe holdouty pozostają zamknięte.

## Czysta moc E−I przy 39,0625 Hz

Jednostki: kwadrat bezwymiarowej amplitudy szczytowej, nie µV².

| Gain | 40 dB | 45 dB | 50 dB | 55 dB | 60 dB | 65 dB | 70 dB | 75 dB | 80 dB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5.11151e-11 | 1.61584e-10 | 5.10663e-10 | 1.6131e-09 | 5.09123e-09 | 1.60446e-08 | 5.04279e-08 | 1.57739e-07 | 4.89228e-07 |
| 1.41421 | 1.02252e-10 | 3.23293e-10 | 1.02202e-09 | 3.23013e-09 | 1.02045e-08 | 3.22123e-08 | 1.01542e-07 | 3.1927e-07 | 9.99141e-07 |
| 2 | 2.04567e-10 | 6.46939e-10 | 2.04603e-09 | 6.47138e-09 | 2.04713e-08 | 6.47744e-08 | 2.05038e-07 | 6.49415e-07 | 2.05824e-06 |
| 2.82843 | 4.09312e-10 | 1.29487e-09 | 4.09766e-09 | 1.29743e-08 | 4.11199e-08 | 1.30545e-07 | 4.1567e-07 | 1.33021e-06 | 4.29203e-06 |
| 4 | 8.19125e-10 | 2.59257e-09 | 8.21121e-09 | 2.6038e-08 | 8.27435e-08 | 2.63931e-07 | 8.47416e-07 | 2.75169e-06 | 9.10511e-06 |
| 5.65685 | 1.63967e-09 | 5.19314e-09 | 1.64674e-08 | 5.23298e-08 | 1.66922e-07 | 5.36005e-07 | 1.74134e-06 | 5.77189e-06 | 1.97862e-05 |
| 8 | 3.28336e-09 | 1.04089e-08 | 3.30626e-08 | 1.05382e-07 | 3.37945e-07 | 1.09546e-06 | 3.61844e-06 | 1.2346e-05 | 4.4461e-05 |
| 11.3137 | 6.57811e-09 | 2.08821e-08 | 6.64883e-08 | 2.12824e-07 | 6.87658e-07 | 2.25896e-06 | 7.63832e-06 | 2.714e-05 | 0.000104581 |
| 16 | 1.31885e-08 | 4.19465e-08 | 1.3401e-07 | 4.31541e-07 | 1.40928e-06 | 4.71735e-06 | 1.64845e-05 | 6.19618e-05 | 0.000261219 |

[Pełne liczby](summary.json) · [protokół](protocol.json) ·
[odtworzenie](../LEVEL_GROWTH_PREFLIGHT_REPRODUCTION.md).
