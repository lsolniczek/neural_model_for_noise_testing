# Co pokazał test założeń kalibracji

Wdrożyliśmy i wykonaliśmy zaplanowany test. **Nie znaleźliśmy wariantu,
w którym obecny sprawdzian niezawodnie odróżniał NMM od prostych modeli.**
Dotyczy to dziewięciu zadanych profili wirtualnych, nie wszystkich możliwych
kalibracji i nie jakości przewidywań na ludziach.

## Co zrobiliśmy

Wzięliśmy cztery oryginalne nagrania: ton, szum brązowy, cykady i mruczenie
kota. Zachowaliśmy próbki, ich wzajemne poziomy i różnice między uszami.
Zmieniały się założenia o tym, jak sprzęt przekształca nagranie w dźwięk:
trzy poziomy wzmocnienia i trzy charakterystyki częstotliwościowe.

NMM i proste modele otrzymywały ten sam sygnał wejściowy. Sprawdziliśmy:

- co się dzieje, gdy porównanie zna użyty profil;
- co się dzieje, gdy stale zakłada jeden profil, a sztuczne dane pochodzą
  z innego sposobu odtwarzania.

Używaliśmy wyłącznie sztucznych odpowiedzi. „Osoby” w teście to losowe
przesunięcia, skale i szum; nie nowe osoby z archiwum EEG. Ponowny zestaw
losowań zmieniał szum NMM, zachowując te same nagrania.

## Jaki jest wynik

Żaden z dziewięciu profili nie spełnił jednocześnie obu wymagań w obu
zestawach losowań: rozpoznać NMM co najmniej 80 razy na 100 oraz pomylić
proste źródło z NMM najwyżej 20 razy na 100. Oba tryby dały 0/9.

Przykład pokazujący, dlaczego potrzebujemy obu wymagań:

| Przypadek | Poprawnie wskazane NMM | Najwięcej błędnych wskazań NMM dla prostego źródła |
| --- | --- | --- |
| Znany profil 60/treble, development | 89/100 | 48/100 |
| Ten sam profil, confirmation | 96/100 | 52/100 |

Wysoka rozpoznawalność samego NMM nie wystarczyła: test zbyt często
przypisywał NMM dane, które wygenerował prostszy mechanizm. Nie wybieraliśmy
więc tego wariantu jako sukcesu.

W głównym trybie ze stałą kalibracją odzyskanie NMM wynosiło 2–74/100,
a najgorsze błędne wskazania 20–75/100, zależnie od profilu i fazy.
Te zakresy pokazują wrażliwość na założenia, ale nie określają niepewności
rzeczywistego badania: nie znamy jeszcze jego kalibracji.

## Dlaczego tak mogło się stać

W tej kolekcji wszystkie cztery dźwięki pulsują przy 40 Hz. Obecnie z każdej
odpowiedzi zachowujemy jedną liczbę opisującą moc tego pulsowania. Czyste
przewidywania NMM i obwiedni są wtedy bardzo podobne po dopasowaniu wspólnej
skali i przesunięcia. Zapisana względna reszta takiego dopasowania mieści
się w przybliżeniu w 0,00039–0,00344; to diagnostyka podobieństwa krzywych,
nie błąd względem EEG i nie skuteczność modelu.

Wnioskujemy, że trzeba sprawdzić, czy jedna liczba przy jednym tempie
pulsowania zachowuje wystarczająco dużo informacji o działaniu modeli.
Test nie rozstrzyga, co stałoby się po zastosowaniu prawdziwego toru autorów
lub innej, osobno uzasadnionej miary. Wszystkie przebiegi były skończone,
nie przekroczono limitu napędu; nie ma sygnału, że wynik jest skutkiem
awarii numerycznej lub obcięcia wartości wejściowych.

## Co nam to daje i co dalej

Mamy działające narzędzie pokazujące, jak założenia odtwarzania wpływają
na porównanie. Zachowuje oryginalne WAV i pozwala odtworzyć cały wynik.
264 testy Python i trzy Rust przeszły; wykonano 648 symulacji i 648
powtórzeń, 720 przebiegów odtworzyło się identycznie. Test z powtórzeniem
trwał około 50 s. Zachowano 258 wcześniejszych artefaktów.

Następny krok to audyt obecnej miary odpowiedzi i identyfikowalności dla
czterech nośnych, przed dalszym zwiększaniem liczby symulacji lub zmianą
neuronów. Równolegle nadal potrzebujemy od autorów rzeczywistych ustawień
i pomiarów odtwarzania. Po ich otrzymaniu powstanie nowy, oddzielnie
zamrożony test wejścia i miary; obecnego wyniku nie przepisujemy.

Nie przechodzimy jeszcze do nowych EEG, strojenia presetów ani promocji
NMM. Kwalifikacja fizycznego wejścia nadal ma status `not_qualified`.

[Pełny raport](lenaig_calibration_sensitivity_v1/README.md),
[weryfikacja](lenaig_calibration_sensitivity_v1/verification.json),
[instrukcja odtworzenia](LENAIG_CALIBRATION_SENSITIVITY_REPRODUCTION.md),
[plan](../../P12_LENAIG_CALIBRATION_SENSITIVITY_PLAN.md).
