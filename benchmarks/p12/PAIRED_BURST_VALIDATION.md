# Weryfikacja par krótkich szumów — 2026-09-23

Kontrole techniczne **przeszły**. Eksperyment **nie spełnił** uprzednio
ustalonych kryteriów rozróżnialności: wpływ wcześniejszego szumu wynosi
0,142–0,286% odpowiedzi izolowanej, poniżej progu 1%. Zgodnie z planem
zakończono po pierwszej realizacji szumu i kontrolach. Nie analizowano EEG.

- **67 testów Python zaliczonych bez pominięć:** 19 nowych `paired_burst`,
  22 istniejące `lenaig_readout_audit`, 17 `rich_stimulus_screen` oraz
  9 `input_drive_contract`. Nowy test rzeczywistego bridge zawiera
  13 niepoprawnych żądań; wszystkie odrzucono przed symulacją neuronów.
- `cargo check --offline --locked --bin p12_paired_burst_bridge` i build
  release przeszły. Istniejących ostrzeżeń biblioteki nie zmieniano.
  Kernel pozostał bez zmian; pełnego zestawu Rust nie powtarzano.
- Zarezerwowano i ukończono **80 trajektorii**, w tym pełny replay.
  Wszystkie **201 par śladów** (kanały, napęd, E, I, E−I oraz suma uszu)
  identyczne próbka po próbce. **11 porównań z kontraktem produkcyjnym**
  dokładnych. Nie było nieudanych wywołań symulacji.
- Cisza w obu oknach kontrolnych nie wykazuje dryfu. Zwiększenie ciszy
  początkowej z 2 do 4 s daje dokładnie ten sam przebieg po odjęciu ciszy
  przy wszystkich trzech poziomach. Wyniku nie wyjaśnia rozruch modelu.
- Osobny proces `run_paired_burst verify` odtworzył bodźce, wszystkie
  predykcje, decyzję i budżet; sprawdził pieczęcie bez nowych trajektorii.
- Niezależnie od funkcji odczytu zrekonstruowano z surowych plików
  odpowiedzi izolowane, warunkowe i wpływ historii dla **15 warunków**.
  Największa różnica względem zapisanego wyniku: **0**.
- Dla **75 foldów** niezależne `numpy.linalg.lstsq` ponownie dopasowało
  wszystkie warianty wyłącznie na części uczącej. Wybrane warianty są
  zgodne. Największa względna różnica skali: **1,46e−15**; różnica
  predykcji względem normy odpowiedzi izolowanej: **5,74e−16**;
  różnica miary błędu: **5,56e−17**. Ta kontrola korzysta z tego samego
  zamrożonego banku filtrów, ale niezależnego sposobu dopasowania i oceny.
- Zachowano **440 wcześniejszych plików**. Pieczęć projektu obejmuje
  **8 plików kodu/testów/protokołu/dokumentacji** oraz **75 plików audio
  i manifestu**. Pieczęć wyniku obejmuje **20 plików**. Obie realizacje
  audio zamrożono przed symulacją; drugiej nie przepuszczono przez NMM.
  Dokumentacja tej weryfikacji powstała poza zamrożonym katalogiem wyniku.
- Wykres sprawdzono wizualnie. CI rozszerzono o lekkie testy i budowanie
  bridge. Parser Ruby Psych potwierdził składnię YAML; 13 lokalnych
  odnośników dokumentacji oraz kontrola białych znaków przeszły.
  Pełny eksperyment i EEG pozostają poza CI. GitHub Actions nie
  uruchamiano z tej sesji.

Plan zachowuje historyczny status sprzed wykonania, ponieważ stanowi
część zamrożonego projektu. Aktualny status wykonania jest zapisany
w [rejestrze](../../NMM_DEVELOPMENT_REGISTER.md) i niniejszej weryfikacji.

Obliczenia zajęły **11,05 s** bez kompilacji, przy limicie 300 s. Same
wywołania bridge: **7,98 s**. Cache: **156 578 361 bajtów** (149,3 MiB),
limit 512 MiB. Liczba trajektorii: **80**, cap 200; warunkowo planowane
72 trajektorie potwierdzające nie zostały uruchomione.

Nie jest to dowód identyczności całych odpowiedzi. Najlepsza rodzina
liniowa ma błąd pełnej odpowiedzi **3,25% / 4,68% / 6,76%** przy
67/70/73 dB. Wszystkie jej foldy wybierają `wc_tangent`, czyli liniowe
przybliżenie obecnego kernela. Natomiast błąd odtworzenia wpływu historii
przy 70 dB wynosi **0,192%** odpowiedzi izolowanej. Wpływ historii na
samym napędzie po frontendzie wynosi około **0,0116%**; nie przypisujemy
całego efektu wyłącznie NMM. Nie stroimy gain i nie rozszerzamy siatki
po obejrzeniu wyniku. Próg 1% jest techniczny, nie oznacza pewności
biologicznej. P-12/P-05C pozostają otwarte naukowo.

[Liczby kontrolne](PAIRED_BURST_VALIDATION.json) ·
[wynik](paired_burst_v1/INTERPRETATION.md) ·
[odtworzenie](PAIRED_BURST_REPRODUCTION.md).
