# P-02 — stała skala poziomu dźwięku i profil SPL

**Status:** `implemented`
**Priorytet:** P0
**Źródło statusu:** [`NMM_DEVELOPMENT_REGISTER.md`](NMM_DEVELOPMENT_REGISTER.md)
**Stan planu:** audyt, implementacja, testy i benchmark odbiorczy zakończone 2026-09-17
**Zależność wejściowa:** P-06 (`implemented`)
**Blokuje:** P-03, P-04, P-08 oraz końcową walidację P-10

## 1. Cel

P-02 ma sprawić, że zmiana poziomu dźwięku naprawdę dociera do modelu. Dwa
identyczne presety, z których jeden jest cichszy, nie mogą być automatycznie
sprowadzane do tej samej amplitudy przed symulacją neuronalną.

Po tej zmianie pipeline ma rozróżniać trzy rzeczy:

1. **poziom cyfrowy** — amplitudę próbek, dBFS i LUFS w pliku lub rendererze;
2. **poziom odniesienia modelu** — umowne dB SPL i ciśnienie w paskalach dla
   profilu wirtualnego;
3. **poziom przy uchu** — oszacowane dB SPL tylko dla kompletnego profilu
   zmierzonego urządzenia;
4. **wejście modelu** — wersjonowane przeliczenie ciśnienia na zakres liczbowy
   używany przez model neuronalny.

P-02 poprawia fizyczną spójność symulatora. Nie dowodzi, że score przewiduje
reakcję człowieka ani że konkretny poziom jest bezpieczny. Te twierdzenia
wymagają odpowiednio P-12 i osobnej analizy dawki dźwięku.

## 2. Co obecnie jest niepoprawne

Audyt kodu wskazał dwa miejsca, które kasują informację o poziomie:

1. [`src/pipeline.rs`](src/pipeline.rs) znajduje osobne maksimum dla lewego
   i prawego ucha, a następnie skaluje każde ucho do własnego maksimum. Usuwa to
   dużą część wpływu `master_gain` oraz może usunąć prawdziwą różnicę poziomu
   między uszami.
2. Ten sam plik przed modelem FHN liczy 95. percentyl amplitudy wyniku JR i
   dzieli przez niego cały wynik. Każdy przebieg dostaje więc własny gain.

Skutek jest prosty: parametr głośności istnieje w presecie i DSP, ale w dalszej
części NMM staje się prawie martwy. Obecne testy utrwalające takie skalowanie
nie są dowodem poprawności naukowej; w nowej ścieżce trzeba je zastąpić testami
kontrfaktycznymi poziomu.

LegacyV1 musi pozostać odtwarzalny. P-02 nie zmieni po cichu starych wyników:
stara normalizacja pozostanie przypisana do starej sygnatury, a poprawiona
skala powstanie jako nowy, jawny wariant candidate.

## 3. Wnioski z researchu

### 3.1. dBFS nie jest dB SPL

Próbka cyfrowa nie określa samodzielnie ciśnienia przy uchu. Wynik zależy od
przetwornika, wzmacniacza, słuchawek, ustawienia głośności, częstotliwości,
ułożenia słuchawek i punktu pomiarowego. ITU-T P.57 definiuje sztuczne uszy
i punkty odniesienia, a P.381 opisuje metody pomiaru zestawów słuchawkowych.

Wniosek: nie wprowadzamy jednej globalnej stałej udającej kalibrację każdego
urządzenia. Potrzebujemy profilu przypisanego do konkretnego toru albo jawnie
oznaczonego profilu wirtualnego.

### 3.2. LUFS i dB SPL mają różne role

ITU-R BS.1770 definiuje pomiar głośności programu i true peak w domenie audio.
To przydatna metryka pliku oraz komfortu, lecz nie zastępuje pomiaru ciśnienia
przy uchu. ISO 226 opisuje jednakową głośność czystych tonów w określonych
warunkach; nie jest tabelą do kalibracji słuchawek.

Wniosek: zachowujemy LUFS jako osobną metrykę cyfrową. Nie przepisujemy jej do
pola `spl_db` i nie używamy krzywych jednakowej głośności jako kalibratora.

### 3.3. Model słuchowy musi zachować poziom, ale reakcja nie jest liniowa

Odpowiedzi nerwu słuchowego zależą od ciśnienia, mają próg, ograniczony zakres
dynamiczny i nasycenie. Kształt i wzmocnienie filtrów słuchowych także zależą
od poziomu; liniowy gammatone jest tylko uproszczeniem.

Wniosek: P-02 ma najpierw doprowadzić do modelu prawdziwą, stałą skalę. Nie
będziemy jednak wymagać, aby końcowy score rósł liniowo lub zawsze monotonicznie
z SPL. Dokładniejszą kompresję ślimakową można później dodać jako osobny,
walidowany komponent candidate, bez rozszerzania P-02.

### 3.4. Bezpieczeństwo zależy od poziomu i czasu

ITU-T H.870 opiera ocenę ekspozycji na poziomie A-ważonym, czasie i dawce oraz
wskazuje kilka źródeł niepewności pomiaru słuchawek. Jedna chwilowa wartość SPL
nie wystarcza do stwierdzenia, że odsłuch jest bezpieczny.

Wniosek: P-02 może eksportować dane potrzebne przyszłemu modułowi ekspozycji,
ale nie doda etykiety `safe`. A-ważenie służy raportowi ekspozycji; nie wolno
stosować go do sygnału wejściowego NMM, bo zmieniłoby widmo badanego bodźca.

## 4. Kontrakt profilu kalibracyjnego

Wprowadzamy wersjonowany `LevelCalibrationProfile`. Minimalny profil zapisuje:

- identyfikator, wersję schematu i hash całej treści;
- rodzaj: `virtual_reference` albo `measured_device`;
- częstotliwość próbkowania i definicję sygnału odniesienia;
- cyfrowy RMS sygnału odniesienia w dBFS;
- zmierzony lub umowny poziom odniesienia w dB SPL;
- punkt odniesienia pomiaru, osobno dla lewego i prawego kanału;
- korekcję częstotliwościową dla obu kanałów albo jawne założenie płaskiego
  toru wirtualnego;
- identyfikator urządzenia, toru wyjściowego i pozycję regulatora głośności;
- metodę, aparaturę, datę pomiaru i deklarowaną niepewność — obowiązkowe dla
  `measured_device`;
- zakres poziomów i częstotliwości, w którym profil wolno stosować.

Dla liniowego toru punkt startowy jest następujący:

```text
L_spl = reference_spl_db + (signal_rms_dbfs - reference_rms_dbfs)
p_rms = 20 µPa × 10^(L_spl / 20)
```

Korekcja częstotliwościowa działa przed grupowaniem pasm. Sam punkt 1 kHz może
ustalić ogólny gain, ale nie wystarcza do kolorowych i szerokopasmowych szumów.

Pierwsza implementacja zawiera dwa poziomy zaufania:

1. `virtual_reference_v1` — stały profil do CI, porównań algorytmów i fixture'ów.
   Jest deterministyczny, ale nie opisuje prawdziwych słuchawek.
2. `measured_device_v1` — profil konkretnego toru z kompletnymi metadanymi.
   Tylko taki profil pozwala nazwać wynik oszacowaniem SPL dla urządzenia.

Brak profilu nie uruchamia cichego fallbacku. Candidate zwraca czytelny błąd
albo pole `spl_status = uncalibrated`, zależnie od rodzaju komendy. Wartość
umowna nigdy nie może być eksportowana jako pomiar urządzenia.

## 5. Plan implementacji

### Etap A — typy, nazwy i wersjonowanie

1. Dodać typy `LevelCalibrationProfile`, `CalibrationKind`,
   `AcousticReferencePoint` i `CalibrationUncertainty`.
2. Dodać wersjonowany tryb przygotowania poziomu, np.
   `NormalizationMode::CalibratedPressureV1`; historyczne wartości serde nadal
   odtwarzają `GlobalPerEar` lub `PerBandPerEar`.
3. Rozszerzyć sygnaturę modelu o ID, wersję i hash profilu, stały gain wejścia
   neuronalnego oraz politykę limitera.
4. W eksporcie rozdzielić nazwy `digital_*`, `model_reference_*`,
   `estimated_device_spl_*` i `model_input_*`. Dodać rodzaj kalibracji,
   status i niepewność.
5. Opisać jednostki każdego pola. Wartości bez jednostki lub o niejasnej
   semantyce nie przechodzą review.

### Etap B — stałe przeliczenie poziomu

1. Dodać czystą funkcję przeliczającą RMS/dBFS na SPL i paskale według profilu.
2. Zastosować osobne korekcje kanałów bez normalizowania każdego ucha do jego
   maksimum. Zachować fizyczną różnicę poziomu lewo–prawo.
3. Zastosować korekcję częstotliwościową profilu przed wejściem do banku
   filtrów albo matematycznie równoważne, przetestowane wzmocnienia pasm.
4. Wprowadzić jeden stały, wersjonowany gain łączący jednostki akustyczne ze
   skalą liczbową JR/WC. Gain nie zależy od badanego presetu.
5. Zachować niezmienioną ścieżkę LegacyV1 i jej goldeny.

### Etap C — usunięcie ukrytej normalizacji z candidate

1. W candidate usunąć maksimum liczone per ucho i per przebieg.
2. Zastąpić p95 przed FHN stałym gainem zapisanym w sygnaturze.
3. Limiter pozostawić wyłącznie jako ochronę awaryjną. Raportować liczbę i
   odsetek obciętych próbek; przekroczenie tolerancji ma unieważnić ocenę,
   zamiast poprawiać ją przez ukryte skalowanie.
4. Zwracać błąd dla NaN, nieskończoności, profilu poza zakresem i sprzecznych
   metadanych.
5. Zaktualizować komentarze oraz testy, które dziś sugerują, że p95 zachowuje
   bezwzględną amplitudę.

### Etap D — integracja z CLI i replay

1. Dodać jawny wybór profilu dla komend candidate; zapewnić wbudowany profil
   `virtual_reference_v1` dla testów i badań bez urządzenia.
2. Zapisywać profil lub jego treść adresowalną hashem razem z wynikiem.
3. Replay odrzuca brakujący lub zmieniony profil i pokazuje oczekiwany hash.
4. `master_gain` ma zmieniać poziom cyfrowy przed kalibracją; clipping DSP
   pozostaje osobnym, raportowanym błędem jakości.
5. Istniejące metryki LUFS i true peak pozostają w sekcji cyfrowej, niezależnie
   od pól SPL.

### Etap E — pomiar i decyzja o odbiorze

1. Uruchomić macierz fixture'ów na kanonicznym środowisku CI i zapisać wyniki
   z pełną sygnaturą. Na drugim systemie, jeżeli jest dostępny, sprawdzić
   tolerancję liczbową bez rozszerzania obietnicy bitowego replay poza
   platformę wspieraną przez P-06.
2. Ponowić benchmark P-06 dla docelowej ścieżki candidate, bo zmieni się skala
   wejścia i wariancja wyników.
3. Po P-15 ponowić testy poziomu i fazy, ponieważ nowa decymacja może zmienić
   amplitudę pasm.
4. Dla profilu urządzenia porównać obliczony i zmierzony poziom dla tonów oraz
   szumów pasmowych. Próg ustalić przed pomiarem na podstawie niepewności
   aparatury i metody, a nie dobrać po zobaczeniu wyników.

### Mapa zmian w repozytorium

| Miejsce | Planowana odpowiedzialność |
|---|---|
| nowy `src/level_calibration.rs` | typ profilu, walidacja, hash oraz przeliczenia dBFS ↔ dB SPL ↔ Pa |
| `src/model_signature.rs` | nowy tryb poziomu i pełny snapshot użytego profilu |
| `src/pipeline.rs` | candidate bez maksimum per ucho i p95 per przebieg; stałe gainy i diagnostyka limitera |
| `src/export.rs` | osobne pola cyfrowe, SPL, wejście modelu, status i niepewność |
| `src/main.rs` | wybór profilu i czytelne błędy CLI |
| `src/regression_tests.rs` | replay LegacyV1 oraz testy kontrfaktyczne candidate |
| `calibration/README.md` | wyjaśnienie różnicy między kalibracją poziomu P-02 a danymi walidacyjnymi P-12 |
| `benchmarks/p02/` | wersjonowany manifest, fixture'y i podsumowanie odbioru |

## 6. Plan testów

### 6.1. Testy jednostkowe przeliczeń

- Sygnał równy cyfrowemu odniesieniu daje dokładnie poziom odniesienia profilu.
- Zwiększenie RMS o `6.0206 dB` zwiększa obliczony SPL o `6.0206 dB` w liniowym
  zakresie.
- `20 µPa` daje `0 dB SPL`, a odwrotne przeliczenie wraca do tej samej wartości.
- Cisza, subnormalne próbki i bardzo małe liczby mają jawny, skończony wynik.
- Zły sample rate, pusta krzywa, nieuporządkowane częstotliwości i NaN są
  odrzucane.
- Hash profilu zmienia się po zmianie każdego pola wpływającego na wynik.

Dla samych wzorów używamy tolerancji `1e-9 dB`. Nie dotyczy ona przetwarzania
filtrami ani pomiaru prawdziwego urządzenia.

### 6.2. Testy kontrfaktyczne pipeline'u

- Ten sam preset z `master_gain × 2` daje około `+6.02 dB` na wejściu modelu,
  dopóki DSP nie klipuje.
- Różnica `6 dB` między kanałami pozostaje różnicą `6 dB` po przygotowaniu
  słuchowym; nie znika przez osobne normalizacje uszu.
- Ta sama fala przy 40, 55, 70 i 85 dB SPL daje ściśle uporządkowany **drive**.
  Końcowy score ma być skończony i reagować na zmianę, lecz nie musi rosnąć.
- Zmiana widma przy stałym szerokopasmowym SPL zmienia rozkład energii pasm,
  ale nie uruchamia automatycznej renormalizacji całości.
- Profil z asymetrią kanałów wpływa tylko na zadeklarowany kanał.
- Limiter nie uruchamia się w nominalnym zakresie. W teście przeciążenia
  licznik clippingu rośnie i wynik staje się nieważny.

W profilu wirtualnym błędy relacji `+6.0206 dB` i różnicy kanałów mają być nie
większe niż `0.05 dB`. Dla urządzenia obowiązuje osobny próg wynikający z
zapisanego budżetu niepewności.

### 6.3. Testy zgodności i odtwarzania

- Historyczne fixture'y LegacyV1 pozostają bitowo zgodne na wspieranej
  platformie.
- Ten sam preset, profil, seed i sygnatura candidate dają ten sam wynik.
- Zmiana lub brak profilu powoduje błąd replay, nie cichy fallback.
- Stary JSON bez nowych pól ładuje starą semantykę; nie jest automatycznie
  oznaczany jako skalibrowany.
- Eksport nie zawiera `estimated_device_spl_db`, gdy profil nie jest
  kompletnym `measured_device`; profil wirtualny raportuje wyłącznie
  `model_reference_level_db_spl`.

### 6.4. Fixture'y akustyczne

Macierz obejmuje co najmniej:

- sinus 1 kHz do sprawdzenia punktu odniesienia;
- tony w środku każdego pasma gammatone;
- biały i różowy szum;
- sygnał z kontrolowaną modulacją;
- ciszę;
- lewy/prawy kanał z kontrolowaną różnicą poziomu;
- poziomy 40, 55, 70 i 85 dB SPL w profilu wirtualnym.

Dla `measured_device_v1` dodajemy pomiar po ponownym założeniu słuchawek i
raportujemy średnią, rozrzut oraz budżet niepewności. Nie wpisujemy jednej
uniwersalnej tolerancji dla wszystkich urządzeń.

## 7. Kryteria odbioru

P-02 może dostać status `implemented`, gdy łącznie:

1. Candidate nie używa maksimum ani percentyla policzonego z bieżącego presetu
   do ustawiania gainu wejścia.
2. Różnice poziomu między presetami i uszami przechodzą przez pipeline zgodnie
   z testami kontrfaktycznymi.
3. Profil, jego hash, jednostki, punkt odniesienia i niepewność są widoczne
   w eksporcie oraz wymagane przez replay.
4. Wirtualny profil jest jednoznacznie opisany jako umowny, a urządzeniowy
   wymaga kompletnych metadanych pomiaru.
5. Limiter i clipping są raportowane i nie służą jako normalizacja.
6. LegacyV1 zachowuje dotychczasowe goldeny.
7. Testy jednostkowe, integracyjne, replay i fixture'y przechodzą.
8. Benchmark replik P-06 jest powtórzony dla docelowej konfiguracji candidate.
9. Dokumentacja nie nazywa LUFS wartością SPL i nie obiecuje bezpieczeństwa na
   podstawie pojedynczego poziomu.

## 8. Czego P-02 świadomie nie rozwiązuje

- pełnej, nieliniowej fizjologii ślimaka;
- różnic słuchu pomiędzy osobami;
- walidacji score wobec EEG lub zachowania człowieka;
- bezpiecznej dawki odsłuchu w czasie;
- automatycznego doboru najlepszego presetu;
- przyspieszenia P-10.

Te granice chronią P-02 przed połączeniem kalibracji jednostek, biologii,
bezpieczeństwa i optymalizacji w jedną zmianę, której nie dałoby się uczciwie
odebrać.

## 9. Wynik implementacji i odbioru

CandidateV2 używa teraz `CalibratedPressureV1` i wymaga jawnego profilu
kalibracji oraz seedów rozdzielonych domenowo. Wbudowany
`virtual-reference-v1` służy do powtarzalnych badań i nie jest przedstawiany
jako pomiar słuchawek. Profil `measured_device` jest akceptowany wyłącznie z
kompletnym opisem toru, metody, aparatury, daty i niepewności.

Z candidate usunięto normalizację maksimum osobno dla każdego ucha,
normalizację amplitudy osobno dla każdego pasma i gain FHN liczony z p95
bieżącego przebiegu. Zastępują je analityczny gain filtrów gammatone oraz stały
`FHN_EEG_GAIN_V1 = 0.8137176814120619`. Wartość wybrano z 200 pomiarów:
5 presetów × 5 profili mózgu × 8 replik. Limity wejścia, clipping i wyjście
poza zakres profilu unieważniają ocenę zamiast zmieniać jej skalę.

Sygnatura schema 4 zawiera pełny profil, jego hash, stałe gainy i limity.
Eksport rozdziela poziom cyfrowy, umowny poziom odniesienia modelu, oszacowanie
dla zmierzonego urządzenia oraz wejście neuronalne. Replay sprawdza te dane i
odrzuca profil o zmienionej treści. LegacyV1 zachowuje stare schematy i starą
normalizację.

Benchmark P-06 powtórzono dla CandidateV2 na 1600 realizacjach i 14 400
wierszach score. Panel 16 replik spełnił progi odbioru: błąd p95 względem
referencji 64-seedowej wyniósł `0.00746264`, mediana Spearmana `1.0`, a
zgodność top-1 lub wynik nierozstrzygnięty `1.0`. Jest to ustawienie wybrane dla
tego benchmarku candidate; globalna wartość domyślna pozostaje 64, ponieważ jej
zmiana wymaga osobnej decyzji. Artefakty są w [`benchmarks/p02`](benchmarks/p02/README.md).

Odbiór objął pełne `cargo test --locked --all-targets`, 64 testy Pythona,
weryfikację historycznego baseline'u, test CLI eksportu i replay oraz testy
kontrfaktyczne `+6.0206 dB`, asymetrii kanałów, porządku 40/55/70/85 dB SPL,
ciszy, limitów i hash profilu. Ponowne pomiary na prawdziwym urządzeniu należą
do użycia konkretnego profilu `measured_device`; ponowienie testów amplitudy i
fazy po zmianie decymacji pozostaje częścią P-15.

## 10. Źródła

- [ITU-R BS.1770-5 — programme loudness i true peak](https://www.itu.int/rec/R-REC-BS.1770-5-202311-I)
- [ITU-T P.57 — sztuczne uszy i punkty odniesienia](https://www.itu.int/dms_pubrec/itu-t/rec/p/T-REC-P.57-202106-I%21%21TOC-HTM-E.htm)
- [ITU-T P.381 — pomiary słuchawek i headsetów](https://www.itu.int/epublications/publication/itu-t-p-381-2023-03-technical-requirements-and-test-methods-for-analogue-wired-headsets-or-headphones-and-corresponding-universal-interface-of-termina)
- [ITU-T H.870 — poziom, czas i dawka w bezpiecznym słuchaniu](https://www.itu.int/rec/T-REC-H.870-202203-I/en)
- [ISO 226:2023 — krzywe jednakowej głośności](https://www.iso.org/standard/83117.html)
- [ISO 532-2 — definicja SPL i odniesienie 20 µPa](https://www.iso.org/obp/ui?_escaped_fragment_=iso%3Astd%3Aiso%3A532%3A-2%3Aed-1%3Av1%3Aen)
- [Lütkenhöner 2008 — zależność odpowiedzi słuchowej od intensywności](https://pmc.ncbi.nlm.nih.gov/articles/PMC2536805/)
- [Heil et al. 2011 — funkcje poziom–odpowiedź nerwu słuchowego](https://pmc.ncbi.nlm.nih.gov/articles/PMC6703539/)
- [Irino i Patterson 2006 — poziomozależny, kompresyjny filtr gammachirp](https://pubmed.ncbi.nlm.nih.gov/19330044/)

## 11. Decyzja o kolejności

P-02 jest ukończone. Następnym aktywnym zadaniem jest P-03. P-10 zostaje
zamrożone: jego kod
eksperymentalny i wyniki benchmarku zachowujemy, ale nie uruchamiamy kosztownej
optymalizacji ani nie promujemy `mixed-v2`. Zmiana skali w P-02 zmieni rozkład
score i unieważniłaby dziś wykonane porównanie optymalizatorów jako dowód
promocji. Do P-10 wracamy po ustabilizowaniu ścieżki candidate, scoringu,
decymacji i kontraktu surrogate; wtedy projektujemy krótszy, adaptacyjny
protokół na aktualnym modelu.
