# Weryfikacja testu krzywej poziomu — 2026-09-23

Wynik: **kontrole przeszły**. Eksperyment syntetyczny wykonany do końca,
bez danych EEG i bez zmiany parametrów produkcyjnych.

- 13 nowych testów Python, w tym cztery przypadki odrzucenia przez prawdziwy
  binarny bridge przed symulacją. Zero pominiętych testów w lokalnym biegu.
- 9 istniejących testów kontraktu wejścia. Łącznie 22 testy zaliczone.
- Nowy bridge: `cargo check --offline --locked --bin p12_level_growth_bridge`
  oraz build release zakończone poprawnie. Istniejące ostrzeżenia biblioteki
  pozostawiono bez zmian; nie uruchamiano ponownie pełnego zestawu Rust.
- 866 ukończonych i zarezerwowanych trajektorii; żadnego nieudanego wywołania
  eksperymentu. Koszt obejmuje replay i dodatkowe dwa uszy kontroli produkcji.
- 1374 pary przebiegów replay identyczne; pięć porównań wejścia/stanu/wyjścia
  między narzędziem offline a produkcją identycznych przy gain=4, 60 dB.
- Osobny proces `verify` ponownie sprawdził wszystkie wyniki, reguły przejścia
  i zapisane koszty. Weryfikacja nie uruchomiła nowych trajektorii.
- Niezależny od użytego operatora DFT pomiar FFT: **461 pomiarów**, największa
  różnica amplitudy 3,47e−18. Osobne dopasowanie przez `lstsq`: **81 par
  kształtu**, największa różnica względem zapisanej miary 4,17e−16.
- 378 wcześniejszych plików zachowało sumy kontrolne. Nowa pieczęć obejmuje
  6 plików kodu/testów/planu; pieczęć wyniku obejmuje 26 plików.
- Wykres sprawdzony wizualnie; oś poziomu, gain i skala procentowa czytelne.
- Zmianę składni YAML CI sprawdzono parserem Ruby Psych. CI ma wykonywać
  testy matematyki i odrzuconych żądań, bez pełnego eksperymentu i pobierania
  EEG. GitHub Actions nie było uruchamiane z tej sesji.

Surowy cache zajmuje 523 966 879 bajtów (około 500 MiB), limit 2 GiB.
Wywołania symulacji zajęły 27,52 s bez kompilacji, limit 900 s.

Przejście testu dotyczy zakresu gain 1–16 oraz dziewięciu wirtualnych
poziomów. Nie ustala poprawnego gain człowieka. W sąsiedztwie gain=4
różnice kształtu dla dwóch sąsiednich punktów siatki to 0,791% i 1,080%.
Nie wyznaczaliśmy ich rozróżnialności w EEG ani zwycięzcy względem filtra.

[Dowody JSON](LEVEL_GROWTH_PREFLIGHT_VALIDATION.json) ·
[wynik](level_growth_preflight_v1/INTERPRETATION.md) ·
[odtworzenie](LEVEL_GROWTH_PREFLIGHT_REPRODUCTION.md).
