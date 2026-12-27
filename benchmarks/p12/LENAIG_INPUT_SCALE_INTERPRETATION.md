# Co ustaliliśmy o sile dźwięku docierającego do NMM

**Przeliczenia w badanej ścieżce działają zgodnie z zapisanymi równaniami.
Nie znaleźliśmy przypadkowego osłabienia przez błędny przelicznik lub
dodatkowe dzielenie. Do sprawdzenia pozostaje założenie, jak silnie dany
dźwięk powinien pobudzać model neuronów.**

Niezależnie odtworzyliśmy całą drogę od ośmiu kanałów oryginalnych nagrań
do 72 wejść neuronalnych. Wynik zgodził się z wcześniejszymi obliczeniami
Rust z różnicami bliskimi precyzji liczb. Nie stroiliśmy neuronów i nie
uruchamialiśmy ich nowych symulacji.

## Skąd bierze się małe pobudzenie

Są trzy składające się na nie elementy.

**Pliki mają bardzo różne amplitudy cyfrowe.** Nasz neutralny profil
„60 dB” oznacza poziom dla ustalonego tonu odniesienia, a nie dla każdego
nagrania. Przy tym założeniu dostajemy:

| Nagranie | Wirtualny poziom w paśmie modelu |
| --- | --- |
| Mruczenie kota | około 28 dB |
| Szum brązowy | około 34,5 dB |
| Cykady | około 44–49 dB |
| Ton | około 69–71 dB |

Zakresy wynikają z różnic między uszami; pasmo obejmuje 50–8000 Hz.
**To nie są zmierzone poziomy, które słyszeli uczestnicy badania.**
Autorzy opisują wyrównanie odczuwanej głośności pod konkretne słuchawki.
Brakuje nam liczbowego opisu odtwarzania, który pozwoliłby odtworzyć
ciśnienie przy uchu. Nie możemy zastąpić go samym RMS pliku ani uznać
powyższych różnic za błąd eksperymentu autorów.

**Model uśrednia odpowiedzi wszystkich 32 kanałów słuchowych.** Kanały
odpowiadają różnym zakresom częstotliwości. Jeżeli silnie reagują tylko
niektóre, wspólna średnia jest mniejsza od najsilniejszego kanału.
Dla tonu wynosiła około 7% jego średniej, dla mruczenia 19%, dla cykad
10–11%, a dla szumu brązowego 53–54% w profilu neutralnym.
To nie oznacza, że utraciliśmy taki procent fizycznej energii dźwięku:
porównujemy średnie obwiednie, nie energię. Reguła jest zgodna z przyjętym
[planem P-04](../../P04_DYNAMIC_CANDIDATE_PLAN.md); jej adekwatność
fizjologiczna pozostaje niepotwierdzona.

**Skala obwiedni nie jest jeszcze skalą pracy neuronów.** Obwiednie dzielimy
przez stałe odniesienie do tonu 85 dB. Następnie średnia trafia do funkcji,
która ogranicza pobudzenie, i jest mnożona przez 4. Obecne wartości wejścia
w analizowanym oknie wynosiły około 0,000115–0,0489. Przy tak małych
wartościach kompresja zmniejsza szczyty najwyżej o około 4,7%, więc sama
nieliniowość wejścia jest słaba. To pomaga zrozumieć wcześniejsze
podobieństwo NMM do filtra, ale nie ustala prawidłowej skali dla człowieka.
Zakres dotyczy [1,9) s; wcześniejsze większe maksima obejmowały całe 10 s.

## Co jeszcze sprawdziliśmy

Zmiana profilu o +10 dB zwiększa amplitudę dokładnie tak, jak powinna:
około 3,16 razy. Przeszły wszystkie 48 porównań. Nie znaleziono brakującego
czynnika RMS/peak, ukrytej normalizacji każdego pliku ani drugiego
dzielenia przez 32 w tej ścieżce.

Filtr zmniejszający częstotliwość próbkowania praktycznie zachowuje
amplitudę przy 40 i 80 Hz. Osobne wygładzanie obwiedni daje około −0,98 dB
przy 40 Hz i −3,03 dB przy 80 Hz. Nie wyjaśnia to samo dużych różnic
między nagraniami. Wzajemne fazy kanałów dodatkowo zmniejszają rytmiczną
część ich średniej; szczegóły zachowano dla obu częstotliwości.

W oknie pomiaru znaleziono tylko 18 ujemnych próbek kanałowych FIR
łącznie we wszystkich 72 warunkach. Ich obcięcie zmieniało średnie
wejście najwyżej o około 3,3×10⁻¹¹; nie wyjaśnia małego napędu.

## Co rzeczywiście wymaga poprawy

Potrzebujemy **jawnego, sprawdzalnego połączenia między miarą dźwięku
a siłą pobudzenia neuronów**. W tym etapie zapisałem jego obecne równania
i jednostki w [unit_contract.json](lenaig_input_scale_audit_v1/unit_contract.json).
To opis diagnostyczny; produkcyjny model zachował dotychczasowe działanie.

Kolejny krok powinien obejmować:

1. Wersjonowany kontrakt wejścia w konfiguracji, eksporcie i replay:
   odniesienie amplitudy, reguła łączenia kanałów, skala i kompresja,
   jednostki szumu oraz status „założenie modelowe”. Pierwsza wersja ma
   wiernie zachować obecne wyniki. Obwiedni nie opisujemy jako liczby
   wyładowań na sekundę, bo nie wykonujemy takiego przeliczenia.
2. Mały test całej drogi audio → neurony na kontrolowanych tonach i szumach,
   z poziomami oraz głębokością modulacji ustalonymi przed obliczeniami.
   Test ma pokazać zakres pracy i wrażliwość na skalę. Przed strojeniem
   trzeba wybrać zewnętrzny cel fizjologiczny i oddzielne bodźce do jego
   sprawdzenia. Sam wzrost odróżnialności NMM od filtra nie kwalifikuje skali.
3. Dla porównania z Lenaig2026 nadal uzyskać dane toru odtwarzania i zgodność
   plików/poziomów z eksperymentami. [Pytania są przygotowane](lenaig_audio_qualification_v1/AUTHOR_REQUEST_DRAFT.md);
   wiadomości nie wysłano. Bez tych danych można prowadzić jawne testy
   wirtualne, ale nie wierną kalibrację do tego konkretnego EEG.

Wcześniejszy [test odzyskiwania parametrów P-04](../p04/manifest.json)
podawał do neuronów syntetyczne wejścia o średnich 0,1 i 0,4. Sprawdzał
inne warunki niż obecne WAV i nie wyznaczał ich skali przez tor słuchowy.
Jego dobry wynik nie zastępuje kontroli całej drogi od audio.

Ten kierunek jest zgodny z [porównaniem modeli słuchowych Osses Vecchi
i in.](https://epub.oeaw.ac.at/0xc1aa5576_0x003d6d36.pdf), które rozdziela
jednostki i etapy przetwarzania, oraz [modelem kory słuchowej Zulfiqar
i in.](https://www.frontiersin.org/journals/computational-neuroscience/articles/10.3389/fncom.2019.00095/full),
w którym wejście tonotopowe i połączenia wymagają osobnych założeń.
Żadna z tych prac nie wyznacza automatycznie wzmocnienia dla naszego NMM.

## Co nam daje zakończony krok

Mamy prześledzone źródło skali i narzędzie, które wykryje jej przypadkową
zmianę. Pozwala to skupić dalszą pracę na założeniach modelowych i fizycznym
odtwarzaniu, zamiast szukać domniemanego błędu w decybelach lub filtrze FIR.
Nie zwiększaliśmy głośności ani wzmocnienia w celu uzyskania korzystnego wyniku.

**306 testów Python przeszło, w tym 20 nowych.** Ponowne obliczenia dały
identyczne cechy i podsumowanie. Sprawdzono 720 par starych przebiegów
i zachowanie 279 wcześniejszych artefaktów. Nowy audyt trwał około 11,3 s,
poza sprawdzeniem poprzednich etapów i końcowym odtworzeniem.
Kod produkcyjny Rust, parametry NMM i zależności pozostały bez zmian.
Źródło nadal `not_qualified`; nowe EEG i holdout pozostały zamknięte.

[Pełny raport](lenaig_input_scale_audit_v1/README.md),
[plan i źródła](../../P12_LENAIG_INPUT_SCALE_AUDIT_PLAN.md),
[instrukcja odtworzenia](LENAIG_INPUT_SCALE_REPRODUCTION.md).
