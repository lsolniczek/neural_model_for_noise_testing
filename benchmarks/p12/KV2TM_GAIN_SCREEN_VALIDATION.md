# Weryfikacja sprawdzianu gain KV2TM — 2026-09-23

Kontrole techniczne **przeszły**. Decyzja naukowa pozostaje negatywna dla
strojenia gain na tej cesze KV2TM: prosty filtr przewiduje pominięte
głębokości syntetycznego NMM gain=4 z błędem poniżej 1% przy każdym z trzech
poziomów. Test nie porównywał dopasowania modeli do EEG.

- 13 nowych testów Python i 13 istniejących testów `level_growth`: wszystkie
  zaliczone, bez pominięć. Nowa kontrola prawdziwego binarnego bridge obejmuje
  pięć odmów przed symulacją: protokół, budżet, bilet, hash wejścia, ponowne
  wykorzystanie biletu. Nie zużywa trajektorii.
- `cargo check --offline --locked --bin p12_kv2tm_gain_bridge` oraz build
  release przeszły. Istniejących ostrzeżeń biblioteki nie zmieniano.
  Kernel nie został zmieniony; pełnego zestawu Rust nie powtarzano.
- W eksperymencie ukończono i zarezerwowano 594 trajektorie, w tym replay.
  Żadnego nieudanego wywołania symulacji. 891 par E/I/E−I identycznych
  próbka po próbce. Wszystkie 33 historyczne czyste odpowiedzi gain=4
  odtworzone dokładnie po połączeniu uszu.
- Osobny proces `verify` sprawdził pieczęcie i ponownie obliczył cechy,
  predykcje pominiętych głębokości, decyzję oraz koszt, bez nowych symulacji.
- Niezależny DFT z iloczynem zespolonym: 324 pomiary, największa różnica
  mocy względem FFT 3,79e−19; współczynnika zespolonego 5,53e−16.
  Porównanie uwzględnia skalę sygnału i zakres argumentów fazowych; dotyczy
  także kontroli niemodulowanej o niemal zerowej mocy.
- Niezależne `numpy.linalg.lstsq`: 243 pary kształtów, największa różnica
  miary 4,12e−16. Dla 675 foldów ponownie dopasowano wszystkie warianty
  tylko na części uczącej, sprawdzono wybór i predykcje odłożonych punktów.
  Największa względna różnica skali 8,44e−16; różnica wektora predykcji
  względem normy celu 8,43e−16.
- Zachowano 414 wcześniej chronionych plików. Pieczęć projektu obejmuje
  5 plików kodu/testów/planu i 70 plików źródłowego cache. Pieczęć wyniku
  obejmuje 17 plików. Dokumentacja niniejszej weryfikacji powstała po wyniku,
  poza zamrożonym katalogiem eksperymentu.
- Wykres sprawdzono wizualnie. Składnia YAML CI przeszła parser Ruby Psych.
  GitHub Actions nie uruchamiano z tej sesji. CI wykonuje lekkie testy,
  bez eksperymentu, pobierania lub analizy EEG.

Cache: **208 624 861 bajtów** (199 MiB), limit 512 MiB. Wywołania symulacji:
**5,55 s** bez kompilacji, limit 900 s. Liczba trajektorii: 594, limit 1000.
Poprzednie 866 trajektorii testu krzywej poziomu pozostaje w historii;
nie zaliczamy ich ponownie do nowego eksperymentu.

Wszystkie foldy przy gain=4 wybrały ten sam prosty filtr: jeden stopień,
tau=40 ms. Jest to brzeg uprzednio ustalonej siatki; nie rozszerzano jej
po wyniku, a uzyskany błąd już spełnia regułę zatrzymania. Wynik nie ustala
stałej czasowej mózgu. 1% to techniczny próg różnicy, nie procent pewności.

[Liczby kontrolne](KV2TM_GAIN_SCREEN_VALIDATION.json) ·
[wynik](kv2tm_gain_screen_v1/INTERPRETATION.md) ·
[odtworzenie](KV2TM_GAIN_SCREEN_REPRODUCTION.md).
