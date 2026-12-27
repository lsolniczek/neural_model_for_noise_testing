# P-12 — wrażliwość na założenia kalibracji, v1

2026-09-22. Użytkownik zaakceptował test wrażliwości jako wariant dostępny
bez dodatkowych pomiarów autorów. Ta osobna rewizja rozszerza pracę po
kwalifikacji Lenaig2026; nie zmienia jej wyniku `not_qualified` ani nie
upoważnia do analizy EEG. Nie rekonstruujemy fizycznego eksperymentu.

## Pytanie i ograniczenia

Czy przy czterech opublikowanych WAV AM40 potrafimy rozpoznać dane
syntetyczne NMM i unikać fałszywego wskazania NMM, kiedy zmienimy założenia
o poziomie i charakterystyce odtwarzania? Czy wniosek przetrwa, gdy biblioteka
przewidywań zakłada jeden profil, a sztuczne dane powstają przy innym?

Wartości poniżej są z góry zadanymi obciążeniami testowymi, nie pomiarami
Shure, zakresem ufności lub przeliczeniem 50/56/60/66 phon na SPL. Nie
obejmują nieznanych wzmocnień osobnych bodźców, fazy toru, dopasowania
dokładnej pary słuchawek, interakcji uszu ani indywidualnej anatomii.
Negatywny wynik wystarczy do odrzucenia odporności w badanej siatce;
pozytywny nie kwalifikuje jeszcze prawdziwego wejścia ani EEG.

## Zamrożone wejście i dziewięć profili

- Cztery oryginalne WAV ze zweryfikowanego commitu autorki i ich hashe z
  `lenaig_audio_qualification_v1/source_receipts.json`. 48 kHz, PCM16,
  10 s stereo; rozdzielenie na L/R i dokładna reprezentacja float32.
  Bez wyrównywania RMS, filtrowania, dodawania AM, zmiany długości lub ramp.
- Poziomy wirtualnego sygnału odniesienia: 50, 60, 70 dB dla tonu 1 kHz
  o RMS −20 dBFS. To wspólne przeliczenie dla wszystkich czterech plików
  i obu uszu; nie nadajemy każdemu WAV takiego samego poziomu. Zakres
  obejmuje 20 dB zmiany wzmocnienia w obecnym modelu; nie estymuje toru autora.
- Charakterystyki przy 50/1000/8000 Hz: neutralna `[0,0,0]`, basowa
  `[+6,0,−6]`, wysoka `[−6,0,+6]` dB. Logarytmiczna interpolacja istniejącego
  profilu NMM, te same offsety L/R; oryginalne różnice stereo zostają.
  To przybliżenie amplitudowe w kanałach gammatone, nie pełna odpowiedź
  impulsowa słuchawek. Pasmo modelu pozostaje 50–8000 Hz.
- Profil odniesienia dla wszystkich głównych porównań: 60 dB, neutralny.
  Nie wybieramy go na podstawie wyników. Brak strojenia parametrów neuronów.

## Budżet i pomiar

9 profili × 4 WAV × 2 uszu × (1 bez szumu + 4 development + 4 confirmation)
= 648 symulacji; pełny replay kolejnych 648, **1296 / limit 1500**.
Ten sam seed neuronalny dla danego bodźca/ucha/fazy/repliki we wszystkich
profilach ogranicza wpływ losowości przy ocenie zmiany kalibracji. Seedy
różnych uszu, faz, bodźców i replik są rozdzielone. Confirmation zmienia
szum neuronalny; nie jest niezależnym audio, osobą ani fizycznym pomiarem.

WC Normal, medianowe parametry, arousal 0,5, szum 0,015, gammatone/FIR
i pooling bez zmian. Dla NMM i prostych modeli dokładnie to samo wejście.
Cecha: zespolony współczynnik 40 Hz w [1,9) s, usunięcie średniej, okno
prostokątne, uśrednienie replik przed mocą, następnie średnia mocy L/R
i `10 log10`. To jawne, symetryczne proxy dwóch niezależnych populacji;
nie model lokalizacji źródeł EEG ani SNR względem ciszy z publikacji.

Zapisujemy też wyniki osobnych uszu, poziomy wirtualne pasma, peak napędu
oraz udział próbek przekraczających limit 4. Bramka numeryczna wymaga
skończonych przebiegów i braku przekroczeń napędu. Nie ograniczamy lub
naprawiamy wejść, żeby zmieściły się w limicie.

## Porównanie bez wybierania korzystnego profilu

Rodziny: stała, obwiednia, 22 wcześniejsze filtry liniowe, NMM. Wybór filtra
oraz wspólne przesunięcie/nieujemna skala tylko na treningu. Opuszczamy
jedną wirtualną osobę i całą nośną; pozostałe trzy nośne służą do treningu.
100 eksperymentów × 3 wirtualne osoby, SD szumu 0/0,1/0,3/0,6, dotychczasowe
założenia zmienności osób. Losowania pomiaru wspólne między profilami i
trybami, aby różnic nie powodowały nowe próby losowe.

Dwa z góry określone tryby:

1. `fixed_reference` (główny): przewidywania z czystych odpowiedzi profilu
   60/neutralny dla danych generowanych przy każdym z dziewięciu profili.
2. `matched_profile` (diagnostyczny): przewidywania zakładają profil użyty
   do generacji. Pokazuje, czy nawet znajomość profilu pomaga identyfikacji.

Nie łączymy dziewięciu scenariuszy w 36 warunków jednej osoby: to różne
hipotezy o torze, nie nowe bodźce eksperymentu. Brak wyboru „najlepszego”.
Wynik odporny w siatce wymaga w KAŻDYM profilu i OBU fazach, przy SD 0,3:
odzyskania NMM ≥80/100 i fałszywego NMM ≤20/100 dla KAŻDEGO prostego
źródła, z przejściem kontroli numerycznej. Remisy nie są trafieniem.
Pełne wyniki, remisy, 95% Wilson i zakresy między profilami są raportowane.
80/100 nie jest 80% prawdopodobieństwa poprawności biologicznej.

Jedno tempo 40 Hz ogranicza identyfikację filtrów: w stanie ustalonym ich
wzmocnienie przy tej częstotliwości może zostać pochłonięte przez przesunięcie
logarytmicznej miary. Zapisujemy diagnostykę podobieństwa krzywych i sprawdzamy
tę własność na sygnale kontrolnym; drobne różnice na brzegu okna nie będą
interpretowane jako dowód odmiennego mechanizmu biologicznego.

## Implementacja i odbiór

Osobne moduły Python, binarka Rust i katalog wyników; istniejący kod,
modele, Cargo.toml/Cargo.lock, plany i wyniki pozostają zachowane. Przed
symulacjami zapisujemy protokół, wersje, hashe nowego kodu/binarki oraz
łańcuch poprzednich artefaktów. Runner nie pobiera danych ani nie otwiera EEG.

Testy: dokładne zachowanie PCM i stereo; komplet profili i budżetu;
powtarzalne i parowane seedy; zysk 10 dB i kierunek charakterystyki;
niezależny wzorzec FFT, uśrednianie replik/mocy uszu; filtry 40 Hz;
brak przecieku osoby/nośnej; stałe przewidywania w głównym trybie;
odmowa niepełnych źródeł/faz/profili, uszkodzonych plików i nadpisania;
brak bramki biologicznej nawet przy pozytywnym wyniku syntetycznym.
Potem pełne testy Python, testy nowej binarki Rust, run i replay 648+648,
ponowny odczyt przebiegów i odtworzenie cech/decyzji, `git diff --check`.

Po wyniku: osobno status odporności testowej i nadal brak fizycznej kalibracji.
Po niepowodzeniu bez dodatkowych profili i strojenia; wskazać, czy problemem
jest kalibracja, czy już sama siatka czterech nośnych/miara odpowiedzi.

Podstawa metodyczna: [Wilson i Collins 2019](https://elifesciences.org/articles/49547)
(odzyskiwanie modeli przed interpretacją danych); [Lam i in. 2022](https://arxiv.org/abs/2205.04728)
(porównanie metod kalibracji słuchawek; sam model urządzenia/poziom elektryczny
nie zastępuje pomiaru akustycznego). Konkretne dziewięć profili to nasza
decyzja testowa, nie liczby zaczerpnięte z tych prac.
