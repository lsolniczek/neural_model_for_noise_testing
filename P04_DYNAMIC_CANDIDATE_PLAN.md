# P-04 + P-05B — dynamiczny Candidate

Stan: `implemented` technicznie, 2026-09-21. Zakres wynika z rejestru i sekcji P-05B
w `P05_RENDERED_AUDIO_ASSR_PLAN.md`.

## Kontrakt przed implementacją

- Mały model typu Wilson–Cowan: po jednej parze populacji E/I na ucho.
  Uszy pozostają osobne; połączenia binauralne i półkulowe należą do P-14.
- Wejście: średnia skalibrowanych obwiedni kanałów P-03/P-15, stałe wagi,
  bez dzielenia przez maksimum presetu. Nośna nie wybiera oscylatora.
- Dwa równania: `tau_E dE/dt = -E + sigmoid(8E - 10I + P + g*u - 3)`;
  `tau_I dI/dt = -I + sigmoid(10E - 2I - 3)`.
  `u = mean_channels/(1 + mean_channels)`; `P = baseline + a*(arousal-.5)`.
  Wyjście `E-I`, jednostki modelowe, bez kalibracji do mikrovoltów EEG.
- RK4 z podkrokami, wejście stałe przez próbkę 1 ms; skończony szum wejścia
  OU o stałej 20 ms, osobny strumień RNG na ucho. Nie jest to biały szum
  dodany do pochodnej; porównanie podkroków używa tego samego przebiegu OU.
- Rozkłady jednostajne parametrów są jawnymi założeniami inżynierskimi.
  Domyślnie mediana; opcjonalny seed parametrów wybiera tę samą wirtualną
  osobę dla wszystkich powtórzeń. Seed realizacji zmienia bodziec i szum.
  Kierunki profili mózgu zmieniają priors; nie są walidacją kliniczną.
- Stan domyślny arousal=.5; jawny `fixed_arousal` go zastępuje. Brak
  niekalibrowanej bramki zależnej od metadanych presetu.
- Candidate omija stare CET/ASSR/gating/tonotopowe JR. FHN pozostaje jedynie
  dotychczasowym odczytem aktywności z nowego przebiegu do istniejącej
  formuły celu. P-08 ma zmienić tę prowizoryczną formułę scoringową.
- Analizator P-05A otrzymuje odpowiedź odpowiedniego ucha z etykietą
  `candidate_dynamic`, bez ręcznego bonusu 40 Hz. Okna ani repliki score
  nie stają się automatycznie niezależnymi próbami ASSR.
- Schema 8 zapisuje konfigurację, priors, zrealizowane parametry, przebiegi
  i ich hashe. Replay schema 2–7 zachowuje stare obliczenia. LegacyV1
  pozostaje domyślnym modelem aplikacji.

## Odbiór

1. Własny stan, pamięć po impulsie, skończone i ograniczone odpowiedzi,
   wpływ poziomu, arousal i profilu; izolacja i zamiana uszu.
2. Powtarzalność seedów i rozdzielenie strumieni; brak wpływu dawnych
   przełączników ASSR/CET/gate na nową dynamikę.
3. Zbieżność RK4: względny RMS 4 vs 8 podkroków < 0.001 na panelu
   syntetycznym; brak wymogu maksimum 40 Hz.
4. Benchmark znanych parametrów: odzyskanie tau_I i gain przy zamrożonych
   pozostałych parametrach, z wieloma tempami i poziomami oraz osobnym
   bodźcem sprawdzającym; błąd każdego parametru <= 10%, błąd RMS
   przewidywania na odłożonym bodźcu <= 5%. Pokazać cały profil błędu,
   nie deklarować identyfikowalności wszystkich parametrów.
5. Integracja: score i widmo z nowego przebiegu, P-05B z właściwego ucha;
   export/replay wraz z wykrywaniem braków i zmian danych; stare goldeny.
6. Pełne testy Rust/Python; zmierzone koszty i zapisany benchmark.

## Podstawa i granice

[Wilson i Cowan 1972](https://pubmed.ncbi.nlm.nih.gov/4332108/) uzasadniają
architekturę populacji E/I. Podane tutaj stałe i uproszczona sigmoida są
naszym wariantem inżynierskim, nie odtworzeniem parametrów ludzkiego ASSR.
[Gonçalves et al. 2020](https://elifesciences.org/articles/56261) wskazują
potrzebę badania wielu zgodnych parametrów i niepewności. Nie wdrażamy
SNPE; ograniczony eksperyment odzyskiwania jest testem technicznym.
Ocena ludzkiego EEG i przewagi nad prostym filtrem pozostaje w P-12/P-05C.

## Wynik odbioru

- Rdzeń E/I, kanoniczna ścieżka, zapis schema 8 i P-05B wdrożone.
- 1403 testy Rust zaliczone, 11 wcześniejszych testów pozostaje ignorowanych;
  64 testy Python zaliczone. Po doprecyzowaniu metadanych i okna diagnostyki
  ponownie zaliczono 4 testy integracyjne P-04 oraz `cargo check --all-targets`.
- Benchmark: 3 przypadki odzyskiwania parametrów, 4 pary audio–kontrola,
  5 tempów i po 16 niezależnych realizacji szumu. Maksymalny błąd tau_I 2.44%,
  gain 1.49%, RMS na odłożonym bodźcu 3.76%; wszystkie przyjęte progi zaliczone.
  Czas całego panelu około 11 sekund w release na bieżącej maszynie.
- Replay wcześniejszych schema 6 i 7 zaliczony. Odtworzenie schema 8 obejmuje
  także niestandardowy profil, seed parametrów i fixed arousal.
- JSON musi zachowywać dokładną reprezentację `f64`; włączono
  `serde_json/float_roundtrip`. Test obejmuje wszystkie 5 profili oraz
  mediany i dwa seedy parametrów. Stare eksporty przeszły replay po zmianie.

Szczegóły: [benchmark](benchmarks/p04/README.md),
[wyniki](benchmarks/p04/results/summary.json),
[przykład użycia](API_DOCUMENTATION.md).
Nie promujemy Candidate do domyślnego modelu. Następny zakres w rejestrze:
P-12/P-05C, czyli weryfikacja na ludzkim EEG i porównanie z prostszymi modelami.
P-08 później zastępuje zachowaną prowizoryczną formułę wyniku.
