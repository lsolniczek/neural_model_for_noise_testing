# P-12 — mały test rozróżnialności i użyteczności, rewizja 1

2026-09-22. Użytkownik zaakceptował lżejszą ścieżkę dla prototypu. Bieżący
etap sprawdza, czy niewielki eksperyment może odróżnić model NMM od prostych
wyjaśnień. Nie zastępuje przyszłego porównania z ludźmi. Nie zmienia
zamrożonego protokołu ASSR2 ani kryteriów końcowej promocji komponentu.

## Procedura ustalona przed symulacjami

12 bodźców: nośna 500 Hz, tempa 10,24 / 20,48 / 30,72 / 40,96 / 61,44 /
76,80 Hz, głębokości modulacji 25% i 100%. Dodatkowo jeden niemodulowany
ton kontrolny. Cały sygnał, łącznie z rampami 10 ms, normalizujemy do
−30,2 dBFS RMS. To wyrównanie fizycznej energii sygnału cyfrowego, nie dowód
jednakowej odczuwanej głośności. Poziom SPL pozostaje nieznany; używamy
dotychczasowej wirtualnej kalibracji. 15 s audio 48 kHz, model 1 kHz.

Zakres jest inżynierskim panelem, a nie rekonstrukcją konkretnego badania.
Tempa leżą w obecnym paśmie modelu i dokładnie na siatce widma. Okna pomiaru
zaczynają się 2 s po początku; dwa okna po 6,25 s kończą się w 14,5 s.
W każdym modelu: liniowe usunięcie trendu, periodyczne okno Hann, jednostronne
PSD, średnia mocy okien przed logarytmem. Główną cechą jest logarytm PSD przy
tempie modulacji. Wskaźnik SNR modelu pozostaje diagnostyką, nie EEG SNR.
Kontrola niemodulowana sprawdza moc tła i nie jest trzynastym punktem
w rankingu krzywych modulacji.

Rodziny porównania:

- stała średnia;
- obwiednia po wspólnym przetwarzaniu słuchowym i łączeniu kanałów;
- filtr liniowy: jedna lub dwie kaskadowe sekcje, czas 2,5 / 5 / 10 / 20 /
  40 ms. Dziesięć wariantów wybieranych wyłącznie na treningu;
- Candidate WC z obecnymi parametrami, bez dopasowywania parametrów dynamiki.

Ta rodzina filtrów jest silniejszym odniesieniem niż jeden z góry ustalony
filtr 10 ms, ale nie wyczerpuje wszystkich możliwych prostych modeli.
Każda rodzina ma wspólne dla warunków przesunięcie i swobodny współczynnik
skali, dopasowywane tylko na treningu. Gdy warianty filtra mają identyczny
wynik treningowy, uśredniamy ich predykcje; kolejność listy nie wyznacza zwycięzcy.

## Budżet i losowość

Dla każdego z 13 sygnałów: jedna odpowiedź bez szumu i osiem odpowiedzi
z dotychczasowym szumem modelu. Razem **13 + 104 symulacje dynamiki**, bez
poszukiwania presetów lub optymalizacji NMM. Pierwsze cztery strumienie są
development, kolejne cztery confirmation; oddzielne adresy seed zależą od
warunku i powtórzenia. Confirmation oznacza nowe losowania w symulacji,
nie niezależne dane ludzi. Surowe przebiegi modelu trafiają do lokalnego cache.

Oceniamy dwa z góry określone panele: wszystkie 12 warunków i sześć warunków
o pełnej modulacji. Niczego nie dobieramy po wynikach EEG.

## Co dokładnie testujemy

1. Geometrię przewidywań po dopuszczonej kalibracji. Dodatkowo odległość
   Candidate od najlepiej pasującego prostego modelu na całym panelu;
   to opis podobieństwa, nie błąd na danych testowych.
2. Odzyskiwanie modeli: generujemy dane z każdej rodziny oraz czterech
   reprezentatywnych wariantów liniowych. Dodatkowe źródło Candidate używa
   średniej mocy czterech nowych strumieni confirmation.
3. Po 100 sztucznych eksperymentów na źródło i poziom szumu, z ośmioma
   wirtualnymi osobami. Każda ma losowe przesunięcie i skalę; część zakłóceń
   warunku jest wspólna dla osób. To próba obliczeniowa, nie dobór liczebności ludzi.
4. Opuszczamy jedną osobę i całe tempo pulsowania, obejmujące obie głębokości.
   Kalibracja i wybór wariantu liniowego nie widzą ani tej osoby, ani tego
   tempa. Błąd MAE ma równe wagi osób i temp. Wyniki różniące się najwyżej
   o `1e-10` są remisami.
5. Sprawdzamy szum niezależny o SD 0 / 0,1 / 0,3 / 0,6 względem SD krzywej
   sygnału. Zmienność osobnicza i przesunięcia pozostają także w wierszu 0.

Roboczy próg przydatności projektu: poprawne odzyskanie każdej niestałej
rodziny w co najmniej 80/100 symulacji przy szumie 0,3. Raportujemy wszystkie
komórki i pomyłki, także kontrolę stałej średniej. **80% to tutaj częstość
poprawnego rozpoznania źródła danych sztucznych**, nie pewność prawdziwości
modelu, wynik na ludziach ani formalny test statystyczny. Poziomy szumu są
założeniami testu obciążeniowego; nie zostały oszacowane z EEG.

Jeżeli oba panele przejdą, wybieramy mniejszy. Jeżeli żaden nie przejdzie,
nie zmieniamy progów, modeli ani szumu po wyniku, aby uzyskać sukces.
Raportujemy, jak bardzo trzeba poprawić projekt lub ograniczyć twierdzenie.
Wynik negatywny również zamyka ten niewielki eksperyment.

## Dane ludzi i interpretacja

Równolegle kwalifikujemy dokumentację publicznych badań: różnorodność
warunków, identyczność bodźców, czas prezentacji, poziom, estymator i dostęp
do plików. Publikacje mogą zawierać znane wyniki zbiorcze; nie oznacza to
odczytu nowych zapisów indywidualnych. Nie łączymy różnych eksperymentów
jako jednej kohorty i nie podmieniamy protokołu RMS na inny bez jawnej rewizji.

Niezależna ocena paczki QC ASSR2 pozostaje otwarta i nie blokuje symulacji.
Przyszły mały test eksploracyjny z EEG wymaga kwalifikacji konkretnego źródła,
odpowiedniego pomiaru, jawnego podziału osób i sprawdzenia jakości. Nie będzie
automatyczną promocją ani dowodem skuteczności presetów. Stary holdout
pozostaje zamknięty.

Metoda symulacji i odzyskiwania modeli opiera się na
[Wilson i Collins, 2019](https://elifesciences.org/articles/49547).
Dobór konkretnych bodźców, budżetu oraz roboczego progu jest decyzją
inżynierską tej rewizji, a nie zaleceniem liczbowym z publikacji.

## Odtworzenie

```bash
cargo test --offline --locked --bin p12_exploratory_bridge
cargo build --offline --locked --release --bin p12_exploratory_bridge
python -m unittest discover -s tests -p 'test_*.py' -v
python -m tools.public_eeg_benchmarks.run_exploratory_screen \
  --bridge target/release/p12_exploratory_bridge \
  --cache "$HOME/Library/Caches/nmm/p12_exploratory_screen_v1" \
  --output benchmarks/p12/exploratory_screen_v1
```

Środowisko Python używa dotychczasowych `requirements-assr2.txt`.
Katalogi wyjściowe muszą być nowe i puste. Do odtworzenia istniejącej rewizji
należy wybrać nowe ścieżki. Żaden krok nie pobiera EEG ani nie otwiera holdoutu.
