# Kontrola wejścia do NMM

Wynik: **kontrole inżynierskie przeszły**. 46 warunków,
920 symulacji uszu z pełnym powtórzeniem,
1472 par przebiegów identycznych próbka po próbce.
Niezależna kontrola obejmuje 460 opisów wejścia.

Sprawdziliśmy ciszę, ton oraz biały i różowy szum, na trzech wirtualnych
poziomach głośności, bez pulsowania oraz z pulsowaniem 40/80 razy na sekundę.
Ten sam dźwięk trafia do dwóch niezależnych populacji neuronów. Każdy warunek
ma wersję bez szumu wewnętrznego i cztery wersje z takim szumem.

Największy błąd wirtualnego poziomu: 0.0109559 dB
(limit 0,1 dB). Zakres szczytu uśrednionego wejścia: [0.0, 0.1419377813885264].
Maksymalne zmniejszenie sygnału przez kompresję w oknie [1,9) s:
12.430%.
Dwa przebiegi eksperymentu zajęły 46.8 s
(bez kompilacji i weryfikacji plików).

Skala wejścia i dodawany szum mają teraz jawnie zapisane znaczenie.
To pomaga wykrywać błędne przeliczenia i odtwarzać wyniki. Nie dowodzi,
że model odtwarza EEG człowieka, ani że wirtualne dB odpowiadają rzeczywistemu
odsłuchowi. Nie stroiliśmy wzmocnienia ani nie wymagaliśmy przewagi 40 Hz.

Poniżej czyste odpowiedzi lewego ucha; pełne wyniki obu uszu i wszystkich
powtórzeń są w features.json. Amplituda oznacza moduł współczynnika Fouriera
na dokładnej częstotliwości w oknie [1,9) s, bez dopasowania modelu.

| Nośnik | Wirtualne dB | AM Hz | Głębokość | Szczyt wejścia | Kompresja | Odpowiedź 40 Hz | Odpowiedź 80 Hz |
|---|---:|---:|---:|---:|---:|---:|---:|
| silence | None | 0 | 0.0 | 0 | 0.000% | 0 | 0 |
| tone | 40 | 0 | 0.0 | 0.000274581 | 0.027% | 2.33725e-20 | 1.26231e-20 |
| tone | 40 | 40 | 0.25 | 0.000330568 | 0.033% | 8.98951e-06 | 3.74394e-08 |
| tone | 40 | 40 | 1.0 | 0.000426022 | 0.043% | 2.77431e-05 | 3.97556e-07 |
| tone | 40 | 80 | 0.25 | 0.000312768 | 0.031% | 1.69309e-17 | 3.03711e-06 |
| tone | 40 | 80 | 1.0 | 0.000381044 | 0.038% | 1.71059e-13 | 8.61042e-06 |
| tone | 60 | 0 | 0.0 | 0.00274581 | 0.274% | 1.49987e-34 | 8.25166e-34 |
| tone | 60 | 40 | 0.25 | 0.00330568 | 0.329% | 9.04006e-05 | 3.57974e-07 |
| tone | 60 | 40 | 1.0 | 0.00426022 | 0.424% | 0.000278821 | 3.82616e-06 |
| tone | 60 | 80 | 0.25 | 0.00312768 | 0.312% | 4.22039e-17 | 3.05067e-05 |
| tone | 60 | 80 | 1.0 | 0.00381044 | 0.380% | 1.72329e-12 | 8.64837e-05 |
| tone | 80 | 0 | 0.0 | 0.0274581 | 2.672% | 4.40145e-19 | 2.25319e-19 |
| tone | 80 | 40 | 0.25 | 0.0330568 | 3.200% | 0.000953179 | 2.09618e-06 |
| tone | 80 | 40 | 1.0 | 0.0426022 | 4.086% | 0.00292331 | 2.41152e-05 |
| tone | 80 | 80 | 0.25 | 0.0312768 | 3.033% | 5.49615e-16 | 0.00031783 |
| tone | 80 | 80 | 1.0 | 0.0381044 | 3.671% | 1.84642e-11 | 0.000900493 |
| white | 40 | 0 | 0.0 | 0.00103305 | 0.103% | 3.30041e-07 | 2.05996e-07 |
| white | 40 | 40 | 0.25 | 0.0011042 | 0.110% | 1.94419e-05 | 2.0416e-07 |
| white | 40 | 40 | 1.0 | 0.00139082 | 0.139% | 6.41865e-05 | 1.59264e-07 |
| white | 40 | 80 | 0.25 | 0.00102755 | 0.103% | 3.51507e-07 | 6.01523e-06 |
| white | 40 | 80 | 1.0 | 0.00119987 | 0.120% | 3.5004e-07 | 1.94343e-05 |
| white | 60 | 0 | 0.0 | 0.0103305 | 1.022% | 3.34956e-06 | 2.081e-06 |
| white | 60 | 40 | 0.25 | 0.011042 | 1.092% | 0.000197387 | 2.13968e-06 |
| white | 60 | 40 | 1.0 | 0.0139082 | 1.372% | 0.000650321 | 2.60863e-06 |
| white | 60 | 80 | 0.25 | 0.0102755 | 1.017% | 3.56842e-06 | 6.08744e-05 |
| white | 60 | 80 | 1.0 | 0.0119987 | 1.186% | 3.5525e-06 | 0.000196443 |
| white | 80 | 0 | 0.0 | 0.103305 | 9.363% | 3.8016e-05 | 2.2496e-05 |
| white | 80 | 40 | 0.25 | 0.11042 | 9.944% | 0.00224604 | 3.24528e-05 |
| white | 80 | 40 | 1.0 | 0.139082 | 12.210% | 0.00727994 | 0.000135708 |
| white | 80 | 80 | 0.25 | 0.102755 | 9.318% | 4.05567e-05 | 0.000668574 |
| white | 80 | 80 | 1.0 | 0.119987 | 10.713% | 4.02562e-05 | 0.00214146 |
| pink | 40 | 0 | 0.0 | 0.00112652 | 0.113% | 6.67483e-08 | 9.89948e-08 |
| pink | 40 | 40 | 0.25 | 0.00121281 | 0.121% | 1.78724e-05 | 7.11277e-08 |
| pink | 40 | 40 | 1.0 | 0.00141938 | 0.142% | 5.72927e-05 | 1.66019e-07 |
| pink | 40 | 80 | 0.25 | 0.00117755 | 0.118% | 1.72677e-07 | 4.33302e-06 |
| pink | 40 | 80 | 1.0 | 0.00126337 | 0.126% | 2.90344e-07 | 1.40081e-05 |
| pink | 60 | 0 | 0.0 | 0.0112652 | 1.114% | 6.81582e-07 | 9.9839e-07 |
| pink | 60 | 40 | 0.25 | 0.0121281 | 1.198% | 0.000181637 | 7.90821e-07 |
| pink | 60 | 40 | 1.0 | 0.0141938 | 1.400% | 0.000581169 | 2.08326e-06 |
| pink | 60 | 80 | 0.25 | 0.0117755 | 1.164% | 1.7588e-06 | 4.38803e-05 |
| pink | 60 | 80 | 1.0 | 0.0126337 | 1.248% | 2.9547e-06 | 0.00014175 |
| pink | 80 | 0 | 0.0 | 0.112652 | 10.125% | 8.4417e-06 | 1.05835e-05 |
| pink | 80 | 40 | 0.25 | 0.121281 | 10.816% | 0.00208208 | 1.65898e-05 |
| pink | 80 | 40 | 1.0 | 0.141938 | 12.430% | 0.00656615 | 0.000100306 |
| pink | 80 | 80 | 0.25 | 0.117755 | 10.535% | 2.06458e-05 | 0.000483312 |
| pink | 80 | 80 | 1.0 | 0.126337 | 11.217% | 3.41914e-05 | 0.00155486 |
