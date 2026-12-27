# NMM — kanoniczny rejestr rozwoju

**Stan na:** 2026-09-22
**Przejrzana rewizja bazowa NMM:** `afa171508ceda65b18ce70839af5689b83fa4707`
**Rewizja audytu P-05:** `64ba207` — po wdrożeniu P-15
**Rola dokumentu:** jedno miejsce, które mówi, co naprawdę jest w kodzie i co nadal trzeba zrobić.

Ten rejestr łączy:

- [NMM Scientific Audit and Remediation Plan](NMM_SCIENTIFIC_AUDIT_AND_REMEDIATION_PLAN.md),
- [NMM Refactor Plan](nmm_refactor.md),
- [Neural Model Improvement Roadmap](update_model.md),
- [Paper Findings](paper_findings.md),
- plany Stage 8 i Stage 8d,
- review kodu wykonane 2026-09-03,
- audyt RNG i research P-06 wykonane 2026-09-04–05,
- implementację i pełny odbiór P-06 wykonane 2026-09-17,
- pełny benchmark wiarygodności P-10 oraz decyzję o zamrożeniu promocji
  wykonane 2026-09-17,
- audyt, implementację, testy i benchmark odbiorczy P-02 wykonane 2026-09-17,
- audyt, implementację, testy i benchmark odbiorczy P-03 wykonane 2026-09-17,
- audyt kodu i research naukowo-techniczny P-15 wykonane 2026-09-17,
- implementację, pełne testy i benchmarki odbiorcze P-15 wykonane 2026-09-17,
- audyt kodu i research naukowy P-05 wykonane 2026-09-21,
- implementację i benchmark odbiorczy analizatora P-05A wykonane 2026-09-21,
- oraz review kolejności prac wykonane 2026-09-06.

Stare dokumenty nadal wyjaśniają historię i szczegóły decyzji. Ten plik jest nadrzędnym źródłem **aktualnego statusu**.

## Jak czytać status

Rejestr celowo używa tylko dwóch statusów:

- `implemented` — dokładnie opisany zakres istnieje w kodzie. Nie oznacza to automatycznie, że rozwiązanie zostało potwierdzone na ludziach ani że nie ma ograniczeń.
- `planned` — zakres nie istnieje, jest niepełny albo obecne rozwiązanie trzeba zastąpić. Zadanie uznajemy za `implemented` dopiero po spełnieniu kryteriów odbioru.

Jeżeli większy temat jest wykonany tylko częściowo, dzielimy go na dwa wpisy: wykonany fundament ma status `implemented`, a brakująca część status `planned`. Dzięki temu słowo „wdrożone” nie ukrywa niedokończonej pracy.

Priorytety:

- **P0** — bez tego wynik może być błędny albo niemożliwy do odtworzenia.
- **P1** — duży wpływ na jakość wyboru presetu i wiarygodność modelu.
- **P2** — ważne rozwinięcie, ale można je robić po ustabilizowaniu podstaw.
- **P3** — praca badawcza na później.

Prosty słownik:

- **nośna** — podstawowy kolor i zakres częstotliwości dźwięku,
- **modulacja** — rytmiczna zmiana głośności dźwięku w czasie,
- **pobudzenie / arousal** — przybliżony poziom czuwania i aktywacji,
- **proxy** — pomiar zastępczy; coś, co może być związane z celem, ale nie jest samym celem,
- **seed** — liczba startowa generatora losowego, dzięki której można powtórzyć wynik,
- **golden** — zapisany oczekiwany wynik testu regresyjnego,
- **holdout** — dane odłożone na koniec, których nie wolno używać podczas budowania modelu,
- **surrogate** — szybki model zastępczy, który tylko przewiduje przybliżony score drogiej symulacji.

## Krótkie podsumowanie

| Obszar | Co już mamy | Najważniejszy brak |
|---|---|---|
| Pipeline | Zielone testy, schema 3/4/5/6/7/8, wersjonowane drzewo seedów, replikowana ocena i replay | Bitowa gwarancja jest ograniczona do kanonicznego macOS ARM64 |
| Dźwięk | Renderer binauralny, pomieszczenie, gammatone, modulatory i wersjonowana skala poziomu CandidateV2 | Profil prawdziwego urządzenia wymaga osobnego pomiaru |
| Legacy NMM | JR, WC, FHN, półkule, habituacja, szum | Nośna dźwięku nadal wybiera rodzinę rytmu korowego |
| Candidate V2 | Dynamiczne populacje E/I, własny przebieg i wynik, analiza ASSR z audio | Parametry i scoring wymagają walidacji na danych ludzi |
| Cele | Dziewięć opisanych celów, jawne etykiety dowodów | Wagi i idealne pasma są głównie ręcznymi założeniami |
| Optymalizacja | DE, etapy, ograniczenia, surrogate jako filtr i CRN finalistów | Kategorie są nadal traktowane jak liczby, a kontrakt surrogate wymaga naprawy |
| Walidacja | Schemat danych, podział po uczestnikach, benchmarki i raporty | Brak pełnej walidacji na rzeczywistych danych uczestników |

## Indeks zadań

| ID | Status | Priorytet | Krótki zakres |
|---|---|---:|---|
| I-01 | `implemented` | — | Wspólny pipeline i sygnatura modelu |
| I-02 | `implemented` | — | Słuchowe przygotowanie dźwięku |
| I-03 | `implemented` | — | Rdzeń dynamiczny LegacyV1 |
| I-04 | `implemented` | — | CET, ASSR i PLV |
| I-05 | `implemented` | — | Pobudzenie i bramka wzgórzowa |
| I-06 | `implemented` | — | Habituacja i stochastic JR |
| I-07 | `implemented` | — | Diagnostyka i cechy CandidateV2 |
| I-08 | `implemented` | — | Cele i metryki akustyczne |
| I-09 | `implemented` | — | DE i filtr surrogate |
| I-10 | `implemented` | — | Infrastruktura kalibracji EEG |
| I-11 | `implemented` | — | Kontrakt interpretacji wyniku |
| P-01 | `implemented` | P0 | Zielony baseline i CI |
| P-02 | `implemented` | P0 | Kalibracja amplitudy i SPL |
| P-03 | `implemented` | P0 | Rozdzielenie nośnej od modulacji |
| P-04 | `implemented` | P0 | Dynamiczny CandidateV2, priors, własny wynik i replay schema 8/9 |
| P-05 | `planned` | P1 | P-05A/B i audyt C dla ds005048 wdrożone; szersza walidacja C otwarta |
| P-05A | `implemented` | P1 | Analizator odpowiedzi względem audio, kontrole i replay schema 7 |
| P-05B | `implemented` | P1 | Własna dynamiczna odpowiedź Candidate w analizatorze ASSR |
| P-05C / ds005048 | `implemented` | P1 | Audyt danych i porównanie modeli; brak dowodu przewagi, faza niedostępna |
| P-06 | `implemented` | P0 | Seedy i odporność na losowość |
| P-07 | `planned` | P1 | Pobudzenie z niepewnością |
| P-08 | `planned` | P0 | Nowy, wielowymiarowy scoring |
| P-09 | `planned` | P1 | Ciągłe profile osób |
| P-10 | `planned` | P0 | Kod eksperymentalny gotowy; promocja zamrożona do ustabilizowania modelu i krótszego protokołu |
| P-11 | `planned` | P1 | Kontrakt i walidacja surrogate |
| P-12 | `planned` | P0/P1 | Pilotaże development wdrożone; KV2TM S1–S3 po kwalifikacji znaczników, opisowo bez przewagi NMM; końcowy holdout pozostaje |
| P-13 | `planned` | P1/P3 | Granice celu Sleep i przyszły closed-loop |
| P-14 | `planned` | P2/P3 | Dynamiczne półkule i wiele kolumn |
| P-15 | `implemented` | P1 | Decymacja bez aliasingu |
| P-16 | `planned` | P0/P1 | Jeden status i poprawna dokumentacja |

## Powiązanie ze starszymi planami

| Starszy wpis | Stan w tym rejestrze |
|---|---|
| Audit F1: nośna pomieszana z rytmem | Fundament rozdzielenia: I-07; dokończenie: P-03 i P-04 |
| Audit F2: ręczne cele pasm EEG | Semantyka celów: I-08; nowy scoring: P-08 |
| Audit F3: `disturb` poza głównym pipeline’em | Kanoniczna ścieżka: I-01; naprawa regresji: P-01 |
| Audit F4: heurystyczne pobudzenie | Obecny gate: I-05; latentne pobudzenie: P-07 |
| Audit F5: ADHD oparte głównie na stochastic resonance | Obecny profil: I-08; nowe profile i kalibracja: P-09 i P-12 |
| Audit F6: ASSR tylko jako gain | Obecna ścieżka: I-04; pełny model odpowiedzi: P-05 |
| Audit F7: uproszczone sprzężenie półkul | Obecny net-effect: I-03; model dynamiczny: P-14 |
| Audit F8: zbyt silne twierdzenia o śnie | Etykiety zakresu: I-11; dalsza granica produktu: P-13 |
| Audit F9: niespójna dokumentacja | P-16 |
| Refactor Stage 0–2 | I-01, I-07 i P-01 |
| Refactor Stage 3 | I-07 i P-03 |
| Refactor Stage 4 | I-07 i P-04 |
| Refactor Stage 5 | I-05 i P-07 |
| Refactor Stage 6–7 | I-08, P-08 i P-09 |
| Refactor Stage 8 | I-10, I-11 i P-12 |
| Refactor Stage 9 | P-12 i zasady promocji w P-16 |
| `update_model.md` Priority 1–13 | I-02–I-07 oraz P-02, P-05, P-15 |
| `update_model.md` Priority 14 | I-09 i P-11 |
| `update_model.md` Priority 28 | I-08, I-09 i P-10 |
| Stage 8/8d | I-10 i P-12 |

---

# Zadania `implemented`

## I-01. Jedna ścieżka oceny i sygnatura modelu

**Status:** `implemented`
**Kod:** [`src/pipeline.rs`](src/pipeline.rs), [`src/model_signature.rs`](src/model_signature.rs), [`src/export.rs`](src/export.rs), [`src/disturb.rs`](src/disturb.rs)

**Problem:** Wcześniej różne komendy mogły liczyć wynik trochę inaczej. Wtedy nie było jasne, czy różnica pochodzi z presetu, czy z innej ścieżki programu.

**Co zrobiono:** Główna ocena przechodzi przez wspólny pipeline. Wynik może zawierać wersję modelu, profil scoringu, flagi i parametry potrzebne do opisania przebiegu. `disturb` ma dostęp do kanonicznej ścieżki oraz jawnego trybu ablation.

**Pomysł rozwiązania:** Każda komenda ma korzystać z tych samych etapów: renderowanie, analiza słuchowa, model korowy, scoring i eksport. Każdy wynik ma zapisywać kompletną sygnaturę wykonania.

**Dlaczego warto:** Bez wspólnej ścieżki nie da się uczciwie porównywać wyników ani znaleźć regresji.

**Prace naukowe i metodyczne:** [Sandve et al. 2013 — zasady odtwarzalnych analiz obliczeniowych](https://doi.org/10.1371/journal.pcbi.1003285), [Wilson et al. 2014 — dobre praktyki oprogramowania naukowego](https://doi.org/10.1371/journal.pbio.1001745).

**Stan po P-06:** `run_seed` steruje objętymi kontraktem strumieniami przez schema 3; schema 2 pozostaje odtwarzana jako jawny `LegacyFixedV1`.

## I-02. Słuchowe przygotowanie dźwięku

**Status:** `implemented`
**Kod:** [`src/auditory/gammatone.rs`](src/auditory/gammatone.rs), [`src/auditory/crossover.rs`](src/auditory/crossover.rs), [`src/pipeline.rs`](src/pipeline.rs), [`src/preset.rs`](src/preset.rs)

**Problem:** Surowej próbki audio nie można podać wprost do modelu mózgu. Najpierw trzeba oszacować, jak energia dźwięku rozkłada się w pasmach słuchowych i w obu uszach.

**Co zrobiono:** Renderer tworzy sygnały lewego i prawego ucha, uwzględnia ruch i pomieszczenie, a filtrbank gammatone dzieli sygnał na grupy częstotliwości. Potem obwiednie są redukowane do częstotliwości potrzebnej przez NMM.

**Pomysł rozwiązania:** Zachować gammatone jako praktyczny front-end, ale wersjonować jego parametry, filtr decymacji i sposób kalibracji poziomu.

**Dlaczego warto:** Jest to potrzebny most między presetem audio a modelem neuronalnym.

**Prace naukowe:** [Hohmann 2002 — analiza dźwięku filtrem gammatone](https://www.amtoolbox.org/amt-1.6.0/doc/models/hohmann2002.php), [Glasberg i Moore — rozwój modeli głośności dźwięków zmiennych w czasie](https://pmc.ncbi.nlm.nih.gov/articles/PMC4227665/).

**Znane ograniczenie:** CandidateV2 zachowuje bezwzględny poziom przez profil
P-02, ale LegacyV1 celowo zachowuje dawną normalizację dla odtwarzalności.
CandidateV2 schema 6 używa filtra P-15; LegacyV1 i schema 2–5 celowo zachowują
historyczne uśrednianie blokowe dla odtwarzalności.

## I-03. Dynamiczny rdzeń LegacyV1

**Status:** `implemented`
**Kod:** [`src/neural/jansen_rit.rs`](src/neural/jansen_rit.rs), [`src/neural/wilson_cowan.rs`](src/neural/wilson_cowan.rs), [`src/neural/fhn.rs`](src/neural/fhn.rs), [`src/brain_type.rs`](src/brain_type.rs)

**Problem:** Potrzebny był model, który nie tylko mierzy widmo dźwięku, ale tworzy dynamiczną, EEG-podobną odpowiedź populacji neuronów.

**Co zrobiono:** LegacyV1 zawiera modele Jansen–Rit, Wilson–Cowan i FitzHugh–Nagumo, osobne półkule oraz opóźniony efekt międzypółkulowy.

**Pomysł rozwiązania:** Zachować ten rdzeń jako zamrożony punkt odniesienia. Nowe mechanizmy rozwijać obok niego, pod nową wersją, zamiast po cichu zmieniać znaczenie starego wyniku.

**Dlaczego warto:** LegacyV1 daje użyteczny model dynamiczny i bazę do testów porównawczych.

**Prace naukowe:** [Jansen i Rit 1995 — model kolumn korowych](https://pubmed.ncbi.nlm.nih.gov/7578475/), [Wilson i Cowan 1972 — dynamika populacji pobudzających i hamujących](https://pubmed.ncbi.nlm.nih.gov/4332108/), [Slater i Isaacson 2020 — międzypółkulowy wpływ w korze słuchowej](https://pubmed.ncbi.nlm.nih.gov/32769158/).

**Znane ograniczenie:** Pasmo nośne wybiera dziś rodzinę i parametry rytmu, a półkule nie są sprzężone wewnątrz równań. Obsługują to P-03, P-04 i P-14.

## I-04. CET, ASSR i miary zgodności fazy

**Status:** `implemented`
**Kod:** [`src/auditory/assr.rs`](src/auditory/assr.rs), [`src/auditory/crossover.rs`](src/auditory/crossover.rs), [`src/neural/performance.rs`](src/neural/performance.rs), [`src/pipeline.rs`](src/pipeline.rs)

**Problem:** Kolor szumu nie opisuje rytmu obwiedni. Preset może mieć wolną modulację, 40 Hz albo kilka modulacji naraz i model powinien to widzieć.

**Co zrobiono:** CET rozdziela wolną i szybką część obwiedni. ASSR ma krzywą transferu, a wynik zawiera miary PLV i envelope PLV.

**Pomysł rozwiązania:** Traktować obwiednię jako oddzielny sygnał czasowy, a amplitudę i stabilność fazy raportować osobno.

**Dlaczego warto:** Dzięki temu modulowany brązowy i modulowany biały szum mogą mieć tę samą częstotliwość modulacji, choć różnią się nośną.

**Prace naukowe:** [Yin et al. 2011 — kodowanie modulacji amplitudy w A1](https://pubmed.ncbi.nlm.nih.gov/21148093/), [Ross et al. 2003 — wpływ nośnej na odpowiedź 40 Hz](https://pubmed.ncbi.nlm.nih.gov/14644459/), [Johnson et al. 2024 — rezonans i czasowa stabilność ASSR](https://www.nature.com/articles/s41598-024-66697-4).

**Znane ograniczenie:** Produkcyjny ASSR nadal korzysta głównie z metadanych
modulatorów i jednego gainu. Diagnostyczny jitter i wynikająca z niego
zgodność fazy są założeniami, nie pomiarem odpowiedzi. Dokończenie opisuje
P-05, z dynamiką w P-04 i walidacją w P-12.

## I-05. Jawny model pobudzenia i bramka wzgórzowa

**Status:** `implemented`
**Kod:** [`src/auditory/thalamic_gate.rs`](src/auditory/thalamic_gate.rs), [`src/auditory/physiological_thalamic_gate.rs`](src/auditory/physiological_thalamic_gate.rs), [`src/pipeline.rs`](src/pipeline.rs)

**Problem:** Ten sam dźwięk może dawać inną odpowiedź zależnie od stanu czuwania. Wcześniej stan był ukryty w stałych parametrach.

**Co zrobiono:** Pipeline ma jawny wybór modelu arousal, wartość stałą oraz heurystyczną i fizjologiczną bramkę wzgórzową. Wynik może podać źródło oszacowania pobudzenia.

**Pomysł rozwiązania:** Zachować obecne bramki jako eksperymentalne warianty, ale nie traktować ich jako pomiaru prawdziwego stanu użytkownika.

**Dlaczego warto:** Jawne założenie można testować i zmieniać. Ukrytego założenia nie da się kontrolować.

**Prace naukowe:** [Destexhe et al. 1996 — dynamika komórek TC/RE i oscylacji wzgórzowych](https://pubmed.ncbi.nlm.nih.gov/8890314/).

**Znane ograniczenie:** Mapowanie jasności, ruchu i pogłosu na pobudzenie jest ręczną hipotezą. Kalibrację opisuje P-07.

## I-06. Habituacja i stochastic JR

**Status:** `implemented`
**Kod:** [`src/neural/jansen_rit.rs`](src/neural/jansen_rit.rs), [`src/pipeline.rs`](src/pipeline.rs)

**Problem:** Całkowicie deterministyczny model reaguje identycznie w każdej chwili i nie słabnie przy długim bodźcu. To zbyt proste w porównaniu z działaniem układu nerwowego.

**Co zrobiono:** Dodano krótkotrwałe osłabianie odpowiedzi oraz losowy składnik w równaniach JR.

**Pomysł rozwiązania:** Pozostawić te mechanizmy, ale dokładnie określić miejsce dodawania szumu, jednostki, osobne strumienie losowe i rozkład parametrów.

**Dlaczego warto:** Model może pokazać różnicę między krótką reakcją a długotrwałym działaniem i może mierzyć zmienność wyniku.

**Prace naukowe:** [Buckwar, Ableidinger i Hinterleitner 2017 — stochastyczny Jansen–Rit](https://doi.org/10.1186/s13408-017-0046-4), [Tsodyks i Markram 1997 — depresja synaptyczna](https://pubmed.ncbi.nlm.nih.gov/9012851/).

**Stan po P-06:** Instancje JR mają rozdzielone, adresowane strumienie dla półkuli i pasma. P-06 nie zatwierdza jednak dyskretyzacji stochastic JR ani parametrów szumu; ewentualna promocja wymaga osobnej walidacji numerycznej i P-12.

## I-07. Diagnostyka okresowa/aperiodyczna i cechy CandidateV2

**Status:** `implemented`
**Kod:** [`src/neural/aperiodic.rs`](src/neural/aperiodic.rs), [`src/auditory/features.rs`](src/auditory/features.rs), [`src/neural/candidate_v2.rs`](src/neural/candidate_v2.rs)

**Problem:** Sama moc w paśmie alfa lub gamma nie mówi, czy istnieje wyraźny rytm. Może to być tylko zmiana szerokiego tła widma. Trzeba też oddzielić kolor dźwięku od rytmu obwiedni.

**Co zrobiono:** Dodano diagnostykę tła aperiodycznego, pików okresowych, cechy ślimakowe, widmo modulacji oraz oddzielny namespace CandidateResearchV2.

**Pomysł rozwiązania:** Najpierw pokazywać nowe cechy jako diagnostykę, a dopiero po testach pozwolić im zmieniać produkcyjny wynik.

**Dlaczego warto:** Możemy zobaczyć, z czego naprawdę wynika score, bez natychmiastowego zerwania zgodności LegacyV1.

**Prace naukowe:** [Donoghue et al. 2020 — rozdzielenie okresowych pików i tła aperiodycznego](https://pmc.ncbi.nlm.nih.gov/articles/PMC8106550/), [Yin et al. 2011](https://pubmed.ncbi.nlm.nih.gov/21148093/).

**Stan po P-03:** Stary ekstraktor `standardized_bands_v0` pozostaje wyłącznie
dla zgodności schema 4. Nowy `cochlear_modulation_v1` analizuje osobno kanały i
uszy przed CET/ASSR, zachowuje moc względną i bezwzględną oraz eksportuje
wiarygodność wielu pików. Po P-04 schema 8 ma własną dynamikę E/I.
Stary szkic algebraiczny i stara kora pozostają dla replay schema 4–7.

## I-08. Cele, etykiety dowodów i metryki akustyczne

**Status:** `implemented`
**Kod:** [`src/scoring.rs`](src/scoring.rs), [`src/acoustic_score.rs`](src/acoustic_score.rs), [`docs/practical_evaluation_contract.md`](docs/practical_evaluation_contract.md)

**Problem:** Nazwy takie jak „focus”, „flow” i „sleep” łatwo pomylić z udowodnionym efektem u człowieka. Jednocześnie cele takie jak izolacja mają ważny, czysto akustyczny składnik.

**Co zrobiono:** Dziewięć celów ma opis produktu, proxy neuronalne, proxy akustyczne i poziom dowodów. Dla Shield i Isolation można łączyć score NMM z metrykami akustycznymi. Dostępny jest również tryb ograniczeń komfortu.

**Pomysł rozwiązania:** Zawsze pokazywać osobno: co zmierzono w dźwięku, co przewidział symulator i czego nie potwierdzono na ludziach.

**Dlaczego warto:** Użytkownik nie powinien odczytać wysokiego score jako diagnozy ani gwarancji działania.

**Prace naukowe:** [Donoghue et al. 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC8106550/), [Klimesch 1999 — indywidualna częstotliwość alfa](https://pubmed.ncbi.nlm.nih.gov/10209231/), [Nigg et al. 2024 — meta-analiza hałasu i ADHD](https://pmc.ncbi.nlm.nih.gov/articles/PMC11283987/), [Ngo et al. 2013 — zamknięta pętla podczas snu](https://pubmed.ncbi.nlm.nih.gov/23583623/).

**Znane ograniczenie:** Idealne udziały pasm, firing rate i wagi są ręcznie dobrane. Brakująca metryka ograniczenia może zachować się jak brak naruszenia. Nowy scoring opisuje P-08.

## I-09. Optymalizacja DE i surrogate jako filtr

**Status:** `implemented`
**Kod:** [`src/optimizer/differential_evolution.rs`](src/optimizer/differential_evolution.rs), [`src/surrogate.rs`](src/surrogate.rs), [`tools/train_surrogate.py`](tools/train_surrogate.py), [`src/main.rs`](src/main.rs)

**Problem:** Pełna symulacja każdego kandydata jest kosztowna, a ręczne strojenie setek parametrów jest bardzo trudne.

**Co zrobiono:** Differential Evolution tworzy kandydatów, działa etapami i może używać ograniczeń. MLP przewiduje przybliżony score i służy wyłącznie do wstępnego rankingu. Wybrani kandydaci oraz wynik końcowy są ponownie oceniani prawdziwym pipeline’em.

**Pomysł rozwiązania:** Surrogate ma oszczędzać czas, ale nigdy nie może sam zatwierdzić finalnego presetu.

**Dlaczego warto:** Zachowujemy kontrolę jakości, a jednocześnie możemy przeszukać więcej wariantów.

**Prace naukowe:** [Storn i Price 1997 — Differential Evolution](https://doi.org/10.1023/A:1008202821328), [Jin 2011 — surrogate-assisted evolutionary computation](https://doi.org/10.1016/j.swevo.2011.05.001).

**Znane ograniczenie:** DE źle traktuje kategorie i martwe geny, a kontrakt danych MLP jest niepełny. Obsługują to P-10 i P-11.

## I-10. Infrastruktura kalibracji i publicznych benchmarków EEG

**Status:** `implemented`
**Kod:** [`calibration/README.md`](calibration/README.md), [`tools/calibration`](tools/calibration), [`benchmarks/public_eeg/README.md`](benchmarks/public_eeg/README.md), [`tools/public_eeg_benchmarks`](tools/public_eeg_benchmarks)

**Problem:** Bez stałego formatu danych, podziałów i raportów każdy eksperyment może liczyć metryki inaczej albo przypadkiem użyć tej samej osoby do treningu i testu.

**Co zrobiono:** Są schematy danych, walidator, podział po uczestnikach, holdout, raporty, rejestr publicznych datasetów, kontrola provenance i converter dla ds005048.

**Pomysł rozwiązania:** Utrzymać walidację offline, zapisywać pochodzenie każdego pliku i porównywać rodziny modeli na wspólnych obserwacjach.

**Dlaczego warto:** Jest to podstawa do uczciwego sprawdzenia, czy model przewiduje dane, których wcześniej nie widział.

**Prace naukowe i metodyczne:** [Varoquaux 2018 — duża niepewność cross-validation przy małych próbach](https://pubmed.ncbi.nlm.nih.gov/28655633/), [Pernet et al. 2020 — zalecenia COBIDAS dla EEG/MEG](https://doi.org/10.1038/s41593-020-00709-0), [Gonçalves et al. 2020 — wnioskowanie dla modeli mechanistycznych](https://elifesciences.org/articles/56261).

**Znane ograniczenie:** Historyczne artefakty I-10 to głównie fixtures i most condition-level. P-12 dodaje audyt rzeczywistych danych ds005048, ale nadal nie ma pełnej walidacji finalnych celów ani dowodu przewagi Candidate.

## I-11. Praktyczny kontrakt interpretacji

**Status:** `implemented`
**Kod:** [`docs/practical_evaluation_contract.md`](docs/practical_evaluation_contract.md), [`stage8_practical_plan.md`](stage8_practical_plan.md), [`src/scoring.rs`](src/scoring.rs)

**Problem:** Wynik symulatora łatwo opisać zbyt mocnym językiem, np. „ten preset poprawia koncentrację”, mimo że model pokazuje jedynie dopasowanie do własnych proxy.

**Co zrobiono:** Cele mają jawne granice interpretacji i poziomy dowodów. Dokumentacja odróżnia cel produktu od twierdzenia biologicznego.

**Pomysł rozwiązania:** Każdy raport powinien mówić „score modelu” lub „proxy”, dopóki osobne badanie nie potwierdzi efektu u ludzi.

**Dlaczego warto:** Chroni to przed błędną interpretacją modelu jako urządzenia diagnostycznego lub klinicznego.

**Prace naukowe:** [Ngo et al. 2013](https://pubmed.ncbi.nlm.nih.gov/23583623/) pokazuje, że dla snu znaczenie ma faza i zamknięta pętla; [Nigg et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11283987/) pokazuje niewielki średni efekt oraz różnice między grupami zamiast uniwersalnej korzyści.

**Znane ograniczenie:** Starsze pliki nadal zawierają mocniejsze lub nieaktualne opisy. Porządki dokumentacyjne opisuje P-16.

## P-01. Zielony i odtwarzalny baseline

**Status:** `implemented`
**Priorytet:** P0
**Kod i artefakty:** [`src/model_signature.rs`](src/model_signature.rs), [`src/export.rs`](src/export.rs), [`baselines/goldens/p01_current_v1.json`](baselines/goldens/p01_current_v1.json), [`.github/CI.md`](.github/CI.md)

**Problem:** Testy regresyjne opisywały stary renderer brown noise, jeden test przepełniał standardowy stos, test discovery Pythona znajdował zero testów, a NMM zależał od przypadkowej lokalnej wersji DSP.

**Co zrobiono:** Zmiana renderera została jawnie nazwana `dsp_brown_hf_v2`, a DSP przypięto do commita `20611c7e2b93e170657cda432f4faca41028f2fe`. Duża pula obiektów DSP jest budowana na stercie i przechodzi test na stosie 2 MiB bez alokacji w ścieżce renderowania. ModelSignature schema 2 zapisuje wersję oraz commit renderera. Komenda `replay-export` odbudowuje konfigurację, ponownie ocenia preset i pokazuje różnice pól. Goldeny są w wersjonowanym manifeście. Historyczny baseline schema 2 pozostaje niezmieniony i może być sprawdzany przez aktualne narzędzie. Publiczne testy Python korzystają z jawnie oznaczonego snapshotu mostu ASSR, a job Rust sprawdza ten snapshot z prawdziwym binarium po pobraniu prywatnego DSP. CI oraz zwykłe `unittest discover` uruchamiają rzeczywiste testy.

**Dlaczego warto:** Kolejne zmiany modelu mają teraz jednoznaczny punkt odniesienia. Różnica wyniku nie jest mylona ze zmianą zależności, platformy ani ukrytym obejściem stosu.

**Prace naukowe i metodyczne:** [Sandve et al. 2013](https://doi.org/10.1371/journal.pcbi.1003285), [Wilson et al. 2014](https://doi.org/10.1371/journal.pbio.1001745).

**Dowód odbioru:** `cargo test --locked --all-targets` — lib 517/517, bridge ASSR 1/1 i główne binarium 679/679, bez `RUST_MIN_STACK`; DSP core 759/759 oraz jawny test stosu 2 MiB; `python3 -m unittest discover -s tests` — 64/64; integralność historycznego baseline — poprawna. Testy pominięte są wyłącznie jawnie oznaczonymi testami eksploracyjnymi/drukującymi.

## P-06. Prawdziwe seedy i odporność na losowość

**Status:** `implemented`
**Priorytet:** P0
**Kod:** [`src/reproducibility.rs`](src/reproducibility.rs), [`src/replicated.rs`](src/replicated.rs), [`src/pipeline.rs`](src/pipeline.rs), [`src/export.rs`](src/export.rs), [`src/bin/p06_replication_benchmark.rs`](src/bin/p06_replication_benchmark.rs)
**Plan i pełny odbiór:** [`P06_SEEDS_AND_ROBUSTNESS_PLAN.md`](P06_SEEDS_AND_ROBUSTNESS_PLAN.md)

**Problem:** Stałe, współdzielone seedy JR i osobne ukryte generatory DSP, ruchu,
pomieszczenia oraz zakłóceń nie podlegały jednemu kontraktowi. Seed DE był
mieszany z seedem symulacji, a wybór najlepszego presetu opierał się na jednej
realizacji.

**Co zrobiono:** `SeedTreeV1` wyprowadza przez BLAKE3 osobne, typowane domeny,
a objęte kontraktem strumienie używają przypiętego `ChaCha12Rng`. Schema 3
zapisuje regułę seedowania i rewizje RNG, natomiast schema 2 jest odtwarzana
wyłącznie jako `LegacyFixedV1`. DSP, ruch, JR, pomieszczenie, zakłócenia,
genomy datasetu i optymalizator otrzymują adresowane strumienie. Replikowana
ocena raportuje wynik per seed, średnią, sample SD, SE oraz 95% CI. Finaliści
korzystają ze wspólnego panelu CRN rozłącznego z wyszukiwaniem i mogą zwrócić
`unique`, `inconclusive` albo `insufficient_distinct_candidates`.

**Benchmark:** Wersjonowany panel obejmuje pięć presetów, pięć profili,
dziewięć celów i 64 realizacje referencyjne. Żaden panel do 32 realizacji nie
spełnił wszystkich progów: dla `N=32` mediana Spearmana i zgodność top-1
przeszły, lecz 95. percentyl błędu średniej wyniósł `0.0139268243` przy limicie
`0.01`. Domyślne `evaluate`, `disturb` i ocena finalistów używają więc 64
realizacji; `generate-data` zachowuje domyślnie jedną realizację.

**Dowód odbioru:** DSP `v0.4.0` jest przypięty do
`81b51fad005bb6522cbbf42ef08ca4a3c6c9ab06`. Implementacja NMM jest w
`68ec6b0bc3e4a3c0e3bab853e8a2d06e38d3a66c` i
`99e58bc67d0b9a141becf524386fddc1b1d018ae`. Pełne testy DSP i NMM,
discovery Pythona, historyczny baseline oraz
[GitHub Actions run 6, attempt 2](https://github.com/lsolniczek/neural_model_for_noise_testing/actions/runs/35168103760)
przeszły. Manifest, surowe 14 400 wierszy i podsumowanie są w
[`benchmarks/p06`](benchmarks/p06/README.md).

**Granica interpretacji:** P-06 zapewnia reprodukcję i uczciwsze porównanie
symulacji. Nie potwierdza biologicznej trafności modelu ani wpływu presetu na
człowieka; ten dowód należy do P-12.

---

# Zadania rozwojowe

## P-02. Stała kalibracja amplitudy i SPL

**Status:** `implemented`
**Priorytet:** P0
**Dotyczy:** Audit F2, `update_model.md` Priority 1, nowe review normalizacji
**Szczegółowy plan:** [`P02_LEVEL_CALIBRATION_PLAN.md`](P02_LEVEL_CALIBRATION_PLAN.md)

**Problem:** Pipeline normalizuje każde ucho do własnego maksimum, a FHN dzieli
każdy wynik przez jego własny percentyl 95. Przez to cichy i głośny wariant
mogą wyglądać dla modelu prawie tak samo, a prawdziwa różnica poziomu między
uszami może zniknąć. Jednocześnie poziom cyfrowy, LUFS, oszacowanie SPL i
wejście NMM nie mają dziś osobnych, jednoznacznych znaczeń.

**Pomysł na rozwiązanie:**

1. Zachować LegacyV1 bez zmian i dodać nowy, wersjonowany tryb candidate.
2. Wprowadzić profil kalibracji z cyfrowym punktem odniesienia, SPL, punktem
   pomiarowym, kanałami, odpowiedzią częstotliwościową i niepewnością.
3. Udostępnić jawnie umowny profil wirtualny do CI oraz osobny profil zmierzonego
   urządzenia. Bez pomiaru nie nazywać wyniku rzeczywistym SPL słuchawek.
4. Zastąpić normalizację per preset i p95 stałymi gainami zapisanymi w sygnaturze
   modelu. Limiter ma jedynie wykrywać przeciążenie i raportować clipping.
5. Rozdzielić pola cyfrowe (`dBFS`, `LUFS`), oszacowany poziom przy uchu
   (`dB SPL`, Pa) oraz skalę wejścia modelu.
6. Zachować różnicę poziomu lewo–prawo i dodać testy kontrfaktyczne: `+6.0206 dB`
   cyfrowo daje `+6.0206 dB` w skalibrowanym drive w liniowym zakresie.
7. Wymagać monotoniczności samego wejścia modelu, ale nie końcowego score,
   ponieważ biologiczna odpowiedź ma próg, kompresję i nasycenie.
8. Po zmianie skali ponowić benchmark P-06; po P-15 ponowić testy amplitudy
   i fazy.

**Dlaczego warto:** Poziom dźwięku wpływa na słyszalność, komfort i siłę odpowiedzi. Optymalizator nie powinien traktować `master_gain` jako prawie martwego parametru.

**Prace naukowe i standardy:** [ITU-R BS.1770-5 — głośność programu i true peak](https://www.itu.int/rec/R-REC-BS.1770-5-202311-I),
[ITU-T P.57 — sztuczne uszy](https://www.itu.int/dms_pubrec/itu-t/rec/p/T-REC-P.57-202106-I%21%21TOC-HTM-E.htm),
[ITU-T P.381 — pomiary słuchawek](https://www.itu.int/epublications/publication/itu-t-p-381-2023-03-technical-requirements-and-test-methods-for-analogue-wired-headsets-or-headphones-and-corresponding-universal-interface-of-termina),
[ITU-T H.870 — dawka odsłuchu](https://www.itu.int/rec/T-REC-H.870-202203-I/en),
[Heil et al. — funkcje poziom–odpowiedź nerwu słuchowego](https://pmc.ncbi.nlm.nih.gov/articles/PMC6703539/),
[Irino i Patterson — poziomozależny gammachirp](https://pubmed.ncbi.nlm.nih.gov/19330044/).

**Kryteria odbioru:** Brak normalizacji zależnej od maksimum lub p95 badanego
presetu w candidate path; jawny i hashowany profil kalibracji; zachowane
różnice poziomu między presetami i kanałami; clipping widoczny i traktowany
jako błąd; SPL eksportowany tylko z odpowiednim statusem oraz niepewnością;
replay wymaga tego samego profilu; LegacyV1 zachowuje goldeny; testy jednostek,
pipeline'u i ponowiony benchmark P-06 przechodzą.

**Wynik odbioru:** CandidateV2 wymaga jawnego profilu, używa stałych gainów i
schema 4, raportuje osobno dBFS, umowny SPL, SPL zmierzonego urządzenia i drive,
a replay sprawdza hash pełnego profilu. Gain FHN wybrano na 200 pomiarach.
Powtórzony benchmark P-06 objął 1600 realizacji i 14 400 wierszy; panel 16
replik przeszedł wszystkie progi (`p95 error = 0.00746264`, Spearman `1.0`,
top-1/inconclusive `1.0`). Globalne ustawienie 64 replik pozostaje bez zmian.
Pełne wyniki i komendy są w [`benchmarks/p02`](benchmarks/p02/README.md).

## P-03. Pełne oddzielenie nośnej od modulacji

**Status:** `implemented`
**Priorytet:** P0
**Dotyczy:** Audit F1, Refactor Stage 3
**Szczegółowy audyt i zaktualizowany zakres:** [`P03_CARRIER_MODULATION_SEPARATION_PLAN.md`](P03_CARRIER_MODULATION_SEPARATION_PLAN.md)

**Problem:** LegacyV1 nadal pozwala, aby pasmo nośne wybierało rodzinę modelu
korowego. Candidate ma osobne typy cech, ale dzieli każde pasmo przez jego
własne odchylenie, zbyt wcześnie łączy kanały i uszy oraz analizuje sygnał po
opcjonalnych transformacjach CET/ASSR. Przez to wykrywa tempo, ale kasuje
znaczną część informacji o sile modulacji i nie daje jeszcze czystego wejścia
do CandidateV2.

**Wdrożone rozwiązanie:**

1. Utrzymać osobne, wersjonowane dane nośnej, modulacji, poziomu P-02 i stanu.
2. Pobierać skalibrowane obwiednie gammatone przed CET, bramką, ASSR i modelem
   korowym.
3. Analizować modulację per ucho i per kanał/grupę nośnej, a integrować dopiero
   po obliczeniu widm.
4. Bez standaryzacji per pasmo zachować bezwzględną moc zmian, względny
   RMS/energię obwiedni, pełne pasmo 0,5–80 Hz oraz wiele pików z miarą jakości.
5. Pozwolić tempu modulacji wybierać moduł rytmiczny. Nośna i poziom mogą
   wpływać na jawny gain odpowiedzi, lecz nie mogą zmieniać wykrytego tempa.
6. Rozróżniać celową okresową modulację od naturalnych fluktuacji nośnika
   szumowego i nie wymuszać dominującego piku przy słabym dowodzie.
7. Zachować P-03 jako poprawny ekstraktor i routing diagnostyczny; dynamiczny
   NMM, biologiczny ASSR i nowy score należą do P-04, P-05 i P-08.

**Dlaczego warto:** Usuwa najważniejszą zależność wpisaną z góry do wyniku i pozwala modelowi naprawdę porównywać presety.

**Prace naukowe:** [Baumann et al. 2015 — osobne mapy częstotliwości i tempa](https://pubmed.ncbi.nlm.nih.gov/25590651/),
[Yin et al. 2011 — czasowy i częstościowy kod modulacji](https://pmc.ncbi.nlm.nih.gov/articles/PMC3059165/),
[Ross et al. 2003 — wpływ nośnej na siłę ASSR](https://pubmed.ncbi.nlm.nih.gov/14644459/),
[Dau et al. 1997 — bank filtrów modulacyjnych](https://doi.org/10.1121/1.420344),
[Ewert i Dau 2000 — widmo mocy obwiedni](https://pubmed.ncbi.nlm.nih.gov/11008819/).

**Kryteria odbioru:** Candidate nie wybiera modułu rytmicznego na podstawie
indeksu nośnej; ta sama obwiednia na różnych nośnych zachowuje tempo, lecz może
mieć inną jawną siłę odpowiedzi; różne tempa na tej samej nośnej zmieniają
moduł; cechy zachowują skalę względną i bezwzględną, uszy i zakres 0,5–80 Hz;
kontrole bez okresowej modulacji nie tworzą pewnych pików; replay odtwarza
cechy; LegacyV1 zachowuje goldeny; benchmark macierzy nośna × tempo ×
głębokość × poziom przechodzi według progów zapisanych przed uruchomieniem.

**Wynik odbioru:** Dodano `cochlear_modulation_v1`, schema 5, publiczne API
ekstrakcji bez modeli korowych, eksport/replay pełnych cech oraz routing bez
premii 40 Hz. Benchmark 216 renderów przeszedł wszystkie zamrożone progi:
wykrywanie `100%`, błąd tempa p95 `0,1172 Hz`, niezależność od nośnej `100%`,
Spearman głębokości `1,0`, fałszywe piki `0%`, a błędy poziomu pozostały poniżej
`0,25 dB`. Pełne wyniki są w [`benchmarks/p03`](benchmarks/p03/README.md).
LegacyV1 oraz schema 4 zachowują dotychczasowe zachowanie; P-03 pozostaje
diagnostyką i nie zmienia score przed P-04/P-08.

## P-04. CandidateV2 jako rzeczywisty model dynamiczny

**Status:** `implemented`
**Priorytet:** P0
**Dotyczy:** Refactor Stage 4, obecny `candidate_v2.rs`

**Problem przed wdrożeniem:** CandidateV2 oblicza odpowiedzi modułów prostymi mnożeniami i ręczną krzywą 40 Hz. Pobiera profil mózgu i arousal, ale nie używa ich do dynamiki. `model_version` nie przełącza głównego modelu korowego.

**Pomysł na rozwiązanie:**

1. Zbudować dynamiczny model odpowiedzi z jawnym wejściem modulacji, poziomu i stanu.
2. Zacząć od małego, identyfikowalnego modelu JR/WC zamiast wielu niekalibrowanych kolumn.
3. Zdefiniować parametry priors jako rozkłady, nie pojedyncze „prawdziwe” wartości.
4. Podłączyć `ModelVersion::CandidateV2` do kanonicznej ścieżki bez zmiany domyślnego LegacyV1.
5. Candidate score liczyć z odpowiedzi candidate, nie z wyjścia legacy.
6. Przed promocją wykonać testy syntetyczne oraz odzyskiwania znanych parametrów.
7. W ramach P-05B podłączyć własny przebieg odpowiedzi do analizatora P-05A.
   Modelować rezonans korowy w jednym miejscu: nowej dynamiki nie wzmacniać
   równocześnie starym gainem ASSR i ręcznym bonusem 40 Hz.

**Dlaczego warto:** Dopiero wtedy „candidate model” będzie innym NMM, a nie dodatkową formułą scoringową.

**Prace naukowe:** [Jansen i Rit 1995](https://pubmed.ncbi.nlm.nih.gov/7578475/), [Wilson i Cowan 1972](https://pubmed.ncbi.nlm.nih.gov/4332108/), [Gonçalves et al. 2020](https://elifesciences.org/articles/56261).

**Kryteria odbioru:** Candidate ma własny stan w czasie, używa jawnie arousal i profilu parametrów, można go wybrać z CLI/API, eksportuje własny wynik i przechodzi testy syntetyczne bez naruszenia goldenów LegacyV1.

**Wynik wdrożenia (2026-09-21):** Nowe uruchomienie CandidateV2 wybiera schema 8:
po jednej dynamicznej parze E/I na ucho, wejście z czystych kanałów P-03/P-15,
stałe wagi wejścia, jawne priors i stan, osobne strumienie szumu. Wynik pochodzi
z tej odpowiedzi; istniejący FHN służy jako odczyt do dotychczasowej formuły celu.
Stare ASSR/CET/gate i algebraiczny bonus 40 Hz są pominięte. P-05B analizuje
właściwy przebieg każdego ucha. Eksport zapisuje parametry, stany i hashe;
replay schema 2–7 zachowuje wcześniejszą ścieżkę.

**Odbiór techniczny:** odzyskiwanie dwóch znanych parametrów (błąd < 3%),
sprawdzenie na odłożonym bodźcu (RMS < 3.8%), zbieżność RK4, kontrole audio,
niezależne realizacje modelu i regresja. Nie oznacza to walidacji ludzkiego EEG.

**Plan i dowody:** [P04_DYNAMIC_CANDIDATE_PLAN.md](P04_DYNAMIC_CANDIDATE_PLAN.md),
[benchmark P-04](benchmarks/p04/README.md).
Dalsze ograniczenia: P-12/P-05C — dane ludzi i prostsze modele odniesienia;
P-08 — formuła scoringu; P-07 — kalibracja stanu; P-14 — centralna binauralność.

## P-05. ASSR z rzeczywistego audio i osobnego sygnału odpowiedzi

**Status:** `planned`
**Priorytet:** P1
**Dotyczy:** Audit F6, Refactor Stage 2 i 4, `update_model.md` Priority 13
**Szczegółowy audyt i zaktualizowany zakres:** [`P05_RENDERED_AUDIO_ASSR_PLAN.md`](P05_RENDERED_AUDIO_ASSR_PLAN.md)

**Problem:** Główna ścieżka ASSR odczytuje kilka typów modulatora z
konfiguracji presetu, raportuje jedną dominującą częstotliwość i skaluje AC
wszystkich pasm średnim gainem. P-03 i P-15 już dostarczają czyste, skalibrowane
obwiednie, ale obecna diagnostyka fazy wynika z założonej formuły. Widmo mocy
bodźca nie jest pomiarem odpowiedzi mózgu i nie wystarcza do odzyskania fazy.

**Zaktualizowany cel:** Osobno opisać rytmy dźwięku i odpowiedź na każdy z
nich: jej siłę, zgodność czasową z bodźcem, niepewność oraz różnicę względem
dopasowanej kontroli. Zachować uszy, nośne i poziom. Nie wymuszać przewagi
40 Hz kolejną ręczną krzywą.

**Kolejność rozwiązania:**

1. **P-05A — `implemented`:** analizator czystych obwiedni P-03/P-15 oraz osobnego
   sygnału odpowiedzi. Rzeczywista referencja fazowa, wiele rytmów, osobne
   miary amplitudy i synchronizacji, kontrole, eksport/replay. Weryfikacja na
   znanych sygnałach; integracja diagnostyczna bez wpływu na score.
2. **P-05B — `implemented` z P-04:** własna dynamiczna odpowiedź Candidate
   zasila analizator; stare gainy i dodatkowy bonus 40 Hz są pominięte.
3. **P-05C — audyt ds005048 `implemented`, szersza walidacja otwarta:**
   wykonano porównanie Candidate z akustyką, filtrem liniowym i stałą średnią
   w CV po uczestnikach. Dwa warunki nie rozróżniają mechanizmów; wynik nie
   uzasadnia promocji. 7 osób pozostaje na zamkniętym holdoucie fazy D.
   [Raport i ograniczenia](benchmarks/p12/README.md).

**Dlaczego warto:** Model oceni rytm rzeczywistego dźwięku, a pomiar oddzieli
dużą odpowiedź od odpowiedzi regularnej w czasie. Nie pomyli założenia
wpisanego w kod z dowodem, że mózg zareagował w taki sposób.

**Prace naukowe:** [Yin et al. 2011](https://pubmed.ncbi.nlm.nih.gov/21148093/), [Ross et al. 2003](https://pubmed.ncbi.nlm.nih.gov/14644459/), [Johnson et al. 2024](https://www.nature.com/articles/s41598-024-66697-4).
Uzupełnienie audytu: [Ross et al. 2000 — amplituda i faza ludzkiego ASSR](https://pubmed.ncbi.nlm.nih.gov/10955634/),
[Vinck et al. 2010 — bias PLV i PPC](https://pubmed.ncbi.nlm.nih.gov/20114076/),
[van Diepen i Mazaheri 2018 — wpływ SNR na ITPC](https://www.nature.com/articles/s41598-018-20423-z),
[Mühler et al. 2018 — interakcje wielu rytmów](https://link.springer.com/article/10.1007/s00405-018-5097-y),
[Schwarz i Taylor 2005 — dudnienia binauralne](https://pubmed.ncbi.nlm.nih.gov/15721080/).
Johnson et al. badali szczury, a Yin et al. makaki; są to przesłanki dla
architektury, nie gotowe parametry fizjologii człowieka.

**Kryteria odbioru:** Nowa analiza zależy od audio i niezależnego przebiegu
odpowiedzi. Rozdzielalne rytmy mają osobne wyniki, amplituda i zgodność fazy
przechodzą niezależne testy, a kontrola błędu uwzględnia SNR i liczbę prób.
Brak danych jest jawnym statusem. Naturalny szum kontrolny nie musi mieć
zerowej odpowiedzi. Centralne dudnienia binauralne pozostają poza analizą
samych obwiedni — mechanizm należy do P-14. Replay schema 2–6 i wyniki Legacy
zostają zachowane. Etap A nie zamyka całego P-05; odbiór B/C wymaga dynamiki
oraz raportu empirycznego, a promocja dodatniego dowodu w zadanym zakresie.

**Wynik audytu 2026-09-21:** 29 obecnych testów modułu ASSR przechodzi.
Potwierdzają działanie heurystyki; nie potwierdzają biologicznej predykcji.
Zaktualizowano zakres i kolejność.

**Wdrożenie P-05A 2026-09-21:** opcjonalne `--assr-analysis`, osobne miary
amplitudy i fazy, rzeczywiste referencje 32 kanałów na ucho, kontrola jakości
i niezależności prób, jawne kontrole oraz wersjonowany eksport/replay schema 7.
Score pozostaje identyczny. Obecny adapter opisuje wyjście `legacy_model`;
pojedynczej symulacji nie przedstawia jako zestawu niezależnych prób EEG.
Benchmark przeszedł: 24 pary audio–kontrola, 100 testów zerowych (6 detekcji
przy limicie 8) oraz odzyskiwanie zadanej amplitudy, fazy i rozrzutu lagów.
Dowody i zakres: [`benchmarks/p05`](benchmarks/p05/README.md).
Pełna regresja: 1387 testów Rust i 64 testy Python zaliczone; historyczna
schema 6 i nowa schema 7 przechodzą release replay.
P-05 jako całość pozostaje `planned` do szerszej oceny empirycznej C.
Audyt ds005048 opisano w P-12 i [planie P-12/P-05C](P12_P05C_EMPIRICAL_VALIDATION_PLAN.md).

## P-07. Pobudzenie jako zmienna z niepewnością

**Status:** `planned`
**Priorytet:** P1
**Dotyczy:** Audit F4, Refactor Stage 5

**Problem:** Dzisiejszy gate zmienia jasność, ruch i pogłos w jedną wartość pobudzenia według ręcznie wybranej formuły. Model zachowuje się tak, jakby tę wartość znał dokładnie.

**Pomysł na rozwiązanie:**

1. Traktować arousal jako wejście podane przez użytkownika, rozkład wartości albo osobny model empiryczny.
2. Nie mieszać estymacji arousal z dynamiką wzgórzową w jednej funkcji.
3. Pokazywać score dla kilku możliwych poziomów pobudzenia.
4. Kalibrować mapowanie z użyciem subiektywnej oceny, pupilometrii, tętna/HRV i EEG, jeżeli takie dane zostaną zebrane.
5. Pozostawić obecną heurystykę jako `legacy_heuristic`, nie jako biologiczną prawdę.

**Dlaczego warto:** Ten sam preset może być uspokajający dla jednej osoby i pobudzający dla innej. Model powinien pokazywać tę niepewność.

**Prace naukowe:** [Destexhe et al. 1996](https://pubmed.ncbi.nlm.nih.gov/8890314/), [Nigg et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11283987/).

**Kryteria odbioru:** Źródło arousal jest jawne; można podać rozkład lub serię wartości; raport pokazuje wrażliwość wyniku; brak niekalibrowanego automatycznego gate w candidate default.

## P-08. Scoring oparty na niezależnych pomiarach

**Status:** `planned`
**Priorytet:** P0
**Dotyczy:** Audit F2 i F8, Refactor Stage 6, `update_model.md` Priority 6 i 28

**Problem:** Pięć względnych mocy pasm sumuje się do jedności, więc nie jest pięcioma niezależnymi informacjami. Obecny score porównuje je osobno do ręcznych ideałów, dodaje bonusy PLV i może dojść do limitu 1.0. Brakująca metryka ograniczenia nie zawsze powoduje błąd.

**Pomysł na rozwiązanie:**

1. Rozdzielić wynik na widoczne osie: akustyka, poziom, periodic peaks, aperiodic background, entrainment, stabilność i niepewność.
2. Używać mocy piku ponad tłem zamiast samego udziału pasma.
3. Dostosować granice pasm do indywidualnej częstotliwości alfa, jeśli jest znana.
4. Nie dodawać bonusów poza znormalizowaną sumą wag.
5. Brak wymaganej metryki traktować jako `not_evaluable`, nie jako zero kary.
6. Ręczne cele zachować pod nazwą `legacy_product_heuristic`.
7. Nowe wagi wyznaczać tylko na treningu, a oceniać na zablokowanym holdoucie.

**Dlaczego warto:** Score stanie się łatwiejszy do wyjaśnienia i trudniej będzie go sztucznie podbić kilkoma zależnymi metrykami.

**Prace naukowe:** [Donoghue et al. 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC8106550/), [Klimesch 1999](https://pubmed.ncbi.nlm.nih.gov/10209231/), [Johnson et al. 2024](https://www.nature.com/articles/s41598-024-66697-4).

**Kryteria odbioru:** Składowe score sumują się według jawnych wag; brak danych nie przechodzi jako brak naruszenia; periodic i aperiodic są osobne; każdy cel ma kartę danych, zakres i źródło wag.

## P-09. Profile osób zamiast etykiet „typ mózgu”

**Status:** `planned`
**Priorytet:** P1
**Dotyczy:** Audit F5, Refactor Stage 7

**Problem:** `Normal`, `HighAlpha`, `ADHD`, `Aging` i `Anxious` są zestawami ręcznych parametrów. Nazwa grupy sugeruje większą pewność, niż daje kod. Osoby w tej samej grupie bardzo się różnią.

**Pomysł na rozwiązanie:**

1. Zastąpić twarde etykiety profilem ciągłych cech: IAF, wiek, słuch, bazowe pobudzenie, reaktywność ASSR, habituacja i parametry E/I.
2. Każdy parametr opisać rozkładem i źródłem danych.
3. Etykiety grupowe zachować jedynie jako opcjonalne priors populacyjne.
4. Nie wyprowadzać jednego mechanizmu ADHD wyłącznie ze stochastic resonance.
5. Wynik raportować jako rozkład po możliwych profilach, nie jedną liczbę.

**Dlaczego warto:** Model będzie personalizowalny i przestanie traktować diagnozę jako jeden sztywny „rodzaj mózgu”.

**Prace naukowe:** [Klimesch 1999](https://pubmed.ncbi.nlm.nih.gov/10209231/), [Nigg et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11283987/), [Donoghue et al. 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC8106550/).

**Kryteria odbioru:** Profil ma ciągłe parametry i niepewność; etykieta kliniczna nie wybiera bezpośrednio jednego kompletu stałych; eksport pokazuje wykorzystany prior; walidacja jest dzielona po uczestnikach.

## P-10. Optymalizator dla zmiennych mieszanych i realnego presetu

**Status:** `planned`
**Priorytet:** P0
**Dotyczy:** `update_model.md` Priority 14 i 28, review przestrzeni optymalizacji

**Problem:** Historyczne dokumenty opisywały genom 230D, ale zamrożona ścieżka
`legacy-v1` ma obecnie 211 pól i nadal odejmuje kody kategorii tak, jakby
`color=2` leżał pomiędzy `color=1` i `color=3`. Nieaktywne obiekty tworzą
martwe wymiary. `spatial_mode` nie był stosowany przez
`Preset::apply_to_engine`, a populacja mniejsza niż cztery mogła zawiesić
`pick_three`. Krótkie okno po warm-upie nie dawało wiarygodnej podstawy do
wyboru czasu oceny i liczby realizacji.

**Pomysł na rozwiązanie:**

1. Natychmiast zastosować `spatial_mode` albo usunąć go z genomu.
2. Walidować populację `>= 4`, zakres `F`, `CR`, `K`, liczbę generacji i czas oceny.
3. Usunąć `source_count` jako niezależny gen, jeśli można go wyliczyć z aktywnych źródeł.
4. Osobno optymalizować strukturę/kategorie i parametry ciągłe.
5. Geny nieaktywnego obiektu wykluczyć z dystansu crowding i mutacji.
6. Użyć odbicia lub resamplingu zamiast samego clampowania granic.
7. Restart i wybór najlepszego mają korzystać z pełnego porównania ograniczeń, nie tylko surowego fitnessu.
8. Stosować adaptacyjne `F`, `CR` i redukcję populacji dopiero po testach porównawczych z obecną metodą.
9. Końcowe etapy liczyć na dłuższych oknach, adekwatnych do najniższej analizowanej częstotliwości.

**Dlaczego warto:** Optymalizator będzie szukał po parametrach, które rzeczywiście zmieniają audio, i przestanie nadawać sztuczny porządek kategoriom.

**Stan implementacji przed zamrożeniem 2026-09-17:**

1. Dodano wersjonowany `mixed-v2` o 423 polach i ośmiu stabilnych slotach.
   Kategorie są dziedziczone lub losowane jako etykiety. Parametry ciągłe są
   mutowane arytmetycznie tylko wtedy, gdy dawcy należą do tej samej aktywnej
   gałęzi. Pola nieaktywne mają wartość kanoniczną i nie uczestniczą w
   dystansie crowding.
2. `source_count` jest wyliczany z masek aktywności, `spatial_mode` jest
   ustalony na ścieżkę obiektową, a nieużywany anchor wyciszony. Genom obejmuje
   między innymi `spread`, Blue i pełny zakres RandomPulse. Kontekst pokoju i
   układu współrzędnych jest zamrożony poza genomem.
3. Nowe ewaluacje używają rewizji `dsp_only_v2`: akustyka pokoju pochodzi tylko
   z DSP. Stare sygnatury bez pola rewizji odtwarzają historyczną ścieżkę z
   dodatkowym syntetycznym RIR.
4. Walidacja odrzuca populację mniejszą niż cztery, błędne `F`, `CR`, liczby
   generacji, panele finalistów i czas nieprzekraczający warm-upu. Dostępne są
   polityki granic clamp, reflect i resample oraz poprawne porównanie ograniczeń
   przy restartach.
5. Jako warianty eksperymentalne dodano crowding, częściowy restart, SHADE z
   pamięcią udanych `F`/`CR` i liniową redukcję populacji. Restart zawsze
   ocenia nowe osobniki przed użyciem ich jako dawców.
6. Eksport zapisuje schemat, rewizję pokoju, seedy, konfigurację DE, hash
   zamrożonego kontekstu, liczniki duplikatów i martwych prób oraz — w trybie
   constrained — wynik ograniczeń. `mixed-v2` jawnie odrzuca stary surrogate i stary format logu do
   czasu wykonania P-11.
7. Dodano dwa odtwarzalne narzędzia: benchmark czasu i liczby realizacji oraz
   dwuetapowe porównanie wariantów optymalizatora. Dokładna procedura znajduje
   się w [`benchmarks/p10/README.md`](benchmarks/p10/README.md).
8. Pełny benchmark wiarygodności z 2026-09-17 zebrał 24 192 obserwacje. Żaden
   czas krótszy niż referencyjne 60 s nie przeszedł progów. Najmniejszy panel,
   który przeszedł, to N=32. Dla 30 s Spearman wyniósł 0,974, lecz p95 błędu
   0,131 i top-1 55,6%; dla N=32 wartości wyniosły odpowiednio 0,99977, 0,00605
   i 100%. Hashe artefaktów są zgodne z manifestem w
   [`benchmarks/p10/reliability/`](benchmarks/p10/reliability/).
9. Wybrany budżet ujawnił blocker obliczeniowy. Zamrożony development wymaga
   około 51,3 mln replik, a confirmation 19,0–23,9 mln. Pomiar na Apple M1 Pro
   daje dolne oszacowanie 406–434 dni przy ośmiu pracownikach. Przed dalszym
   wznowieniem trzeba zaprojektować i sprawdzić adaptacyjne budżetowanie lub
   wielopoziomową selekcję na ustabilizowanym modelu; szczegóły kosztu zawiera
   [`cost_estimate.json`](benchmarks/p10/reliability/cost_estimate.json).

**Decyzja o zamrożeniu:** `mixed-v2` pozostaje eksperymentalny, a `legacy-v1`
domyślny. Nie rozwijamy teraz adaptacyjnego budżetowania, nie uruchamiamy pełnej
optymalizacji i nie promujemy nowej ścieżki. P-02, P-03 i P-15 już zmieniły
model lub jego wynik, a P-04 i P-08 zmienią go ponownie; obecny benchmark nie
może więc być końcowym dowodem dla przyszłej wersji. Do P-10 wracamy po
ustabilizowaniu tych elementów oraz kontraktu P-11. Wtedy najpierw projektujemy wykonalny,
adaptacyjny protokół, a dopiero potem wykonujemy development i niezależne
confirmation. Artefakty z 2026-09-17 pozostają dowodem dla obecnej rewizji:
potwierdzają wiarygodność 60 s/N=32 i pokazują, że stałego protokołu nie można
wykonać w rozsądnym czasie.

**Prace naukowe:** [Storn i Price 1997](https://doi.org/10.1023/A:1008202821328),
[JADE — Zhang i Sanderson 2009](https://doi.org/10.1109/TEVC.2009.2014613),
[L-SHADE — Tanabe i Fukunaga 2014](https://doi.org/10.1109/CEC.2014.6900380),
[Thomsen 2004 — crowding DE](https://doi.org/10.1109/CEC.2004.1331058),
[Takahama i Sakai 2009 — ograniczenia ε](https://doi.org/10.1527/tjsai.24.34),
[Lin et al. 2018 — DE dla zmiennych mieszanych](https://doi.org/10.1016/j.ins.2018.07.035),
[Talbi 2024 — taksonomia optymalizacji mieszanej](https://doi.org/10.1016/j.swevo.2024.101642),
[Glasserman i Yao 1992 — wspólne liczby losowe](https://doi.org/10.1287/mnsc.38.6.884),
[Derrac et al. 2011 — porównania statystyczne](https://doi.org/10.1016/j.swevo.2011.02.002).

**Kryteria odbioru:** Testy kontraktu potwierdzają kanoniczne pola nieaktywne,
brak prób zmieniających wyłącznie martwe pola, poprawne zakresy wszystkich
gałęzi oraz czytelne błędy konfiguracji. Benchmark czasu musi osiągnąć
p95 błędu bezwzględnego `<= 0.01`, Spearmana `>= 0.90` i zgodność top-1
`>= 95%` względem 60 s/64 realizacji. Kandydat może zastąpić `legacy-v1`
tylko wtedy, gdy niezależne potwierdzenie wykaże brak istotnej utraty jakości
dla każdego celu, dolną jednostronną granicę bootstrap powyżej `-0.01`, spadek
duplikatów co najmniej o 50%, zero martwych prób i częstość ścisłej
wykonalności nie gorszą o więcej niż 5 punktów procentowych.

## P-11. Nowy kontrakt i walidacja surrogate

**Status:** `planned`
**Priorytet:** P1
**Dotyczy:** `update_model.md` Priority 14, `paper_findings.md` B2–B4, nowe review datasetu

**Problem:** MLP nie dostaje wszystkich parametrów, które wpływają na etykietę. Trening i runtime inaczej skalują dane. Ten sam genom trafia do losowego train i validation, a zapisywany genom może różnić się od zaokrąglonego presetu, który naprawdę oceniono.

**Pomysł na rozwiązanie:**

1. Utworzyć wersjonowany `SurrogateFeatureSchema` obejmujący pełną sygnaturę wpływającą na score.
2. Zapisywać dokładnie kanoniczny, zaokrąglony genom użyty w symulacji.
3. Zapisywać scalery, hash datasetu, wersję pipeline’u i modelu w pliku wag.
4. Dzielić dane po unikalnym genomie i całym przebiegu optymalizacji.
5. Zostawić oddzielny, nigdy niewidziany zbiór trajektorii.
6. Mierzyć Spearman, top-K recall i regret, a nie tylko MSE/R².
7. Dodać ensemble lub inną miarę niepewności; kandydat o dużej niepewności musi trafić do prawdziwej symulacji.

**Dlaczego warto:** Surrogate ma dobrze wybierać najlepszych kandydatów poza danymi treningowymi, a nie tylko odtwarzać średni score znanych wierszy.

**Prace naukowe:** [Jin 2011](https://doi.org/10.1016/j.swevo.2011.05.001), [Varoquaux 2018](https://pubmed.ncbi.nlm.nih.gov/28655633/), [Gonçalves et al. 2020](https://elifesciences.org/articles/56261).

**Kryteria odbioru:** Brak wycieku genomów między splitami; runtime korzysta ze scalerów z artefaktu; plik wag odrzuca niezgodną sygnaturę; raport zawiera top-K recall/regret i wynik na całych niewidzianych trajektoriach.

## P-12. Walidacja na prawdziwych danych i promocja komponentów

**Status:** `planned`
**Priorytet:** P0 dla twierdzeń o działaniu na ludzi, P1 dla narzędzia badawczego
**Dotyczy:** Audit Stage 5–6, Refactor Stage 8–9, Stage 8c/8d

**Problem wyjściowy:** Historyczne fixtures i most condition-level sprawdzały głównie przepływ danych, a kalibracja redukowała różne cechy do jednej średniej. Nowa ścieżka usuwa te ograniczenia techniczne, ale pojedynczy warunek 40 Hz nie pozwala zweryfikować mechanizmu ani skuteczności presetów.

**Pomysł na rozwiązanie:**

1. Dokończyć źródłowo zweryfikowany przebieg na pełnych plikach ds005048.
2. Najpierw walidować komponenty: wykrycie częstotliwości modulacji, siłę i stabilność ASSR, periodic/aperiodic oraz akustykę.
3. Nie używać walidacji komponentu jako dowodu skuteczności celu.
4. Dla własnego badania wielokrotnie mierzyć te same osoby, dodać warunek kontrolny, losową kolejność i pomiar SPL.
5. Dopasowywać wielowymiarowy model regularizowany lub model efektów mieszanych, zamiast średniej cech i jednej regresji.
6. Utrzymać podział po uczestnikach, nested CV oraz zamknięty holdout.
7. Promować tylko komponent, który spełni wcześniej zapisane progi na holdoucie.

**Dlaczego warto:** To jedyna droga, aby przejść od „symulator lubi ten preset” do „model przewiduje rzeczywistą odpowiedź”.

**Prace naukowe i metodyczne:** [Pernet et al. 2020 — COBIDAS EEG/MEG](https://doi.org/10.1038/s41593-020-00709-0), [Varoquaux 2018](https://pubmed.ncbi.nlm.nih.gov/28655633/), [Yu et al. 2022 — mixed-effects w neuronauce](https://pmc.ncbi.nlm.nih.gov/articles/PMC8763600/), [Gonçalves et al. 2020](https://elifesciences.org/articles/56261).

**Kryteria odbioru:** Co najmniej jeden benchmark korzysta z pełnych, zweryfikowanych danych źródłowych; model ma wynik na zamkniętym holdoucie z przedziałem ufności; raport wyraźnie oddziela walidację komponentu od walidacji celu.

**Wdrożenie faz A/C — 2026-09-21:**

- Wielowymiarowa ridge, skalowanie na treningu, nested CV po uczestnikach,
  poprawiona agregacja predykcji i CI. Wspólny support dotyczy treningu i testu.
- Pełna kontrola źródła 35 osób: annex SHA-256, Git, semantyka SET/FDT/JSON/TSV.
- Zamrożony protokół: Fz jako primary, Cz jako analiza pomocnicza, okno 2–18 s,
  26 osób development, 7 holdout, 2 wykluczenia na podstawie metadanych.
- Rzeczywista rekonstrukcja audio → P-03/P-15 → P-04, filtr liniowy i model
  akustyczny. P-05 opisuje odpowiedź Candidate; brak zmiany runtime/scoringu.
- 446 odcinków Fz, 210 par bodziec–cisza. Różnica SNR 0,849 dB,
  95% CI [0,374; 1,353]. Candidate i obie proste rodziny mają MAE 1,194 dB:
  ich kalibrowane predykcje są równoważne przy tych dwóch warunkach.
- Rozbieżność markerów do 4 ms blokuje pomiary fazy. Cisza nie zastępuje
  dopasowanej niemodulowanej nośnej. Brak dowodu przewagi mechanizmu.
- Narzędzia zamrożenia readoutu i jednokrotnej oceny holdoutu są wdrożone
  i sprawdzone syntetycznie. Rzeczywisty holdout pozostaje zamknięty do fazy D.

**Dowody:** [plan](P12_P05C_EMPIRICAL_VALIDATION_PLAN.md),
[protokół, polecenia i ograniczenia](benchmarks/p12/README.md),
[raport rzeczywistych danych](benchmarks/p12/results/development.md).
Całe P-12 pozostaje `planned`: nie spełniono końcowego odbioru na holdoucie
ani wymagań danych dla szerszych twierdzeń o modelu. Następny krok naukowy to
właściwy zbiór rozróżniający modele, nie dodawanie parametrów dla tych samych danych.

**Dalszy pilotaż ASSR2 (2026-09-21):** wykonano audyt i opisową analizę
fp05–fp07, łącznie 54 bloków; te osoby są development i pozostają wyłączone
z przyszłego holdoutu. Zgodność logów i zarejestrowanych zboczy audio potwierdzona,
opóźnienie audio względem triggera programu 138,67–148,44 ms. Dalsza walidacja
wymaga kontroli artefaktów, uzupełnienia poziomów i kwalifikacji synchronizacji;
81,92 Hz zmierzono tylko w EEG, poza aktualnym zakresem modelu. Brak rankingu
modeli i promocji. [Raport oraz odtwarzalne narzędzia](benchmarks/p12/assr2_pilot/README.md).

**Kontrola jakości ASSR2 (2026-09-22), zakres `implemented`:** wykonano
[plan QC](P12_ASSR2_QC_IMPLEMENTATION_PLAN.md) i osobną rewizję
[`assr2_qc_v1`](benchmarks/p12/assr2_qc_v1/README.md). Detekcja nie otrzymuje
etykiet bodźca ani wyników ASSR. Wspólna maska Fz/FCz obejmuje również
referencję Nz i pomocnicze EOG; filtry służą detekcji, a pomiar wykorzystuje
zachowane oryginalne próbki. Po przeglądzie 58 przykładów i 125 testach Python
zamrożono konfigurację, kod, źródła i maski przed ponowną analizą.
Wariant podstawowy zachował 774/972 okna czasu (79,6%) i 23/27 pełnych
warunków osoba × tempo × zadanie. Warianty surowszy/łagodniejszy dały
odpowiednio 690/857 okien i 18/25 warunków. Braki nie są uzupełniane,
a zachowane fragmenty nie są gwarantowanie wolne od wszystkich zakłóceń.
Pełne porównanie trzech temp w wariancie podstawowym obejmuje 6/9 par
osoba × zadanie. [Interpretacja](benchmarks/p12/assr2_qc_v1/INTERPRETATION.md)
wskazuje także odpowiedź 81,92 Hz wrażliwą na wybór progu u fp07/high.
Oryginalne artefakty pilotażu zachowano. Szersza walidacja, brakujący SPL,
faza akustyczna i protokół porównania modeli pozostają otwarte; P-12/P-05C
nie uzyskują przez ten etap pełnego odbioru.

**Audyt projektu walidacji ASSR2 (2026-09-22), zakres `implemented`:**
[protokół i research](P12_ASSR2_VALIDATION_PROTOCOL.md) oraz
[raport i paczka niezależnej oceny](benchmarks/p12/assr2_validation_design_v1/README.md).
Sprawdzian przestrzeni predykcji i 300 prób odzyskiwania modeli potwierdzają,
że przy 20,48/40,96 Hz i swobodnym przesunięciu oraz skali Candidate, model
liniowy i obwiednia akustyczna są nierozróżnialne. Wszystkie próby dają remis.
Dodanie osób lub powtarzanie obciążeń wzrokowych nie tworzy nowych wejść
akustycznych. Przygotowano 72 losowe fragmenty do dwóch niezależnych ocen EEG,
formularz bez decyzji QC oraz agregację z wagami doboru próby. Oceny ludzi
pozostają oczekiwane; dotychczasowy przegląd asystenta ich nie zastępuje.
Następny krok to bogatszy projekt bodźców w zwalidowanym zakresie, test
odzyskiwania modeli i wspólny estymator widma. Próg praktycznej przewagi
i liczebność pozostają nieustalone. Nie otwarto nowych osób ani holdoutu,
nie wykonano empirycznego rankingu i nie zmieniono progów QC ani runtime.

**Mały test komputerowy P-12 (2026-09-22), zakres `implemented`:**
wykonano [plan](P12_EXPLORATORY_SCREEN_PLAN.md) oraz
[117 symulacji dynamiki i porównanie modeli](benchmarks/p12/exploratory_screen_v1/README.md).
Panel 12 dźwięków obejmuje sześć temp i dwie głębokości modulacji przy stałym
RMS; osobny ton kontrolny jest niemodulowany. NMM, obwiednia i dziesięć
wariantów filtra mają wspólny estymator i dopasowanie wyłącznie na treningu.
Przy ustalonym sztucznym szumie NMM odzyskuje się w 97/100 prób bez szumu
wewnętrznego i 85/100 z nowymi losowaniami. Najsłabszy prosty filtr uzyskał
79/100 przy progu 80/100; formalnie żaden panel nie przeszedł całego kryterium.
Sześć dźwięków ma znacznie słabszy najgorszy wynik 24/100.
[Interpretacja](benchmarks/p12/exploratory_screen_v1/INTERPRETATION.md)
kwalifikuje 12 warunków jako obiecujący kierunek, nie dowód wiarygodności NMM
na ludziach. 80% opisuje odzyskiwanie danych sztucznych, nie pewność modelu.
163 testy Python i trzy testy nowego mostu Rust przechodzą; osobne powtórzenie
odtwarza 13 hashy audio, 130 przebiegów oraz pełne wyniki. Zachowano 132
wcześniejsze artefakty. Nie otwarto nowych osób ani holdoutu.
Ten etap skierował prace na [kwalifikację OSF KV2TM](benchmarks/p12/exploratory_screen_v1/DATASET_ACCESS.md)
i osobną symulację dokładnych warunków źródła przed analizą EEG.

**Pilotaż KV2TM (2026-09-22), zakres techniczny `implemented`:** wykonano
[plan](P12_KV2TM_PILOT_IMPLEMENTATION_PLAN.md), pięć etapów runnera i
[raport z interpretacją](benchmarks/p12/kv2tm_pilot_v1/INTERPRETATION.md).
Pełne archiwa S1–S3 sprawdzono SHA-256; przewidywania zamrożono przed analizą
odpowiedzi EEG. Odtworzono 35/40 Hz × pięć głębokości, niemodulowaną nośną
w drugim uchu i trzy założone poziomy 77/80/83 dB. 1386 symulacji ucha trwało
około 21 s. Bez strojenia parametrów neuronów i bez zmiany runtime/scoringu.

Przy głównym poziomie 80 dB odzyskiwanie NMM wynosi 39/100 i 45/100 dla
niezależnych losowań; najgorszy prosty model jest błędnie uznawany za NMM
w 46/100 prób. Żaden poziom nie spełnia progów ≥80 i ≤20. To ograniczenie
projektu na danych sztucznych, nie procent trafności na ludziach.

S1 i S2 zachowują 266/300 i 280/300 prób po QC oraz komplet 10 głównych
warunków każda. S3/block3 ma 61 znaczników wobec 63 zdarzeń w tabeli;
zamrożona reguła zatrzymała tę osobę. Nie zgadywano brakujących zdarzeń,
nie wybrano zastępstwa ani nie obniżono wymogu trzech osób. Wynik jest
opisowy, bez empirycznego porównania modeli. Audyt źródła zachowuje
hipotezę brakujących impulsów synchronizacji do osobnej kwalifikacji.

190 testów Python (27 nowych), trzy testy Rust i odtworzenie wszystkich
759 przebiegów przeszły. Zachowano 150 wcześniejszych artefaktów. Instrukcja
odtworzenia: [KV2TM_REPRODUCTION](benchmarks/p12/KV2TM_REPRODUCTION.md).
Kontynuacja wyjaśniająca znaczniki S3 jest opisana poniżej. P-12/P-05C
nadal są otwarte naukowo.

**Kwalifikacja znaczników S3 (2026-09-22), zakres `implemented`:**
[plan](P12_KV2TM_MARKER_REPAIR_PLAN.md) oraz
[wynik i interpretacja](benchmarks/p12/kv2tm_marker_repair_v1/INTERPRETATION.md).
Audyt czterech poprawnych bloków jednoznacznie przypisał jedyny zachowany
impuls synchronizacji S3/block3 do trzeciego w tabeli. Dwa pierwsze impulsy
są nieobecne, wszystkie 60 znaczników bodźców zachowane. Różnica offsetu od
odniesienia 0,052 ms, największa reszta czasowa 1,357 ms. Nie odtwarzano
znaczników, próbek ani prób; przyczyna utraty w rejestracji/eksporcie nieznana.

Przed ponowną analizą EEG sprawdzono 24 celowe usunięcia synchronizacji
(granice pomiarów zachowane) i 480 braków obejmujących bodziec (wszystkie
odrzucone), z pominięciem testowanego bloku przy ustalaniu odniesienia.
203 testy Python, w tym 13 nowych, przeszły. To osobna rewizja, bez zmiany
zamrożonego kodu i wyników v1, QC, miary, modeli ani zasad porównania.

S3 zachowuje 271/300 prób po QC oraz komplet 10 warunków; razem S1–S3
817/900 prób i 30/30 głównych warunków. S1–S2 i przewidywania modeli skopiowano
bez zmiany. Opisowe MAE przy 80 dB: stała 5,7211, obwiednia 4,4043,
filtr 4,3583, NMM 4,3674 dB cechy. Błędy NMM i filtra są bardzo podobne;
brak dowodu przewagi NMM. Słaba rozróżnialność na danych sztucznych nadal
blokuje wskazanie zwycięzcy i promocję. Następny krok naukowy: ograniczony
test komputerowy lepiej rozróżniających bodźców powiązanych z danymi EEG.
S4–S12 i końcowe holdouty pozostają zamknięte; brak strojenia neuronów.

**Test tonów i szumów (2026-09-22), zakres `implemented`:**
[plan](P12_RICH_STIMULUS_SCREEN_PLAN.md),
[zamrożony wynik](benchmarks/p12/rich_stimulus_screen_v1/README.md) i
[prosta interpretacja](benchmarks/p12/RICH_STIMULUS_SCREEN_INTERPRETATION.md).
Panel 36 warunków (ton/biały/różowy, sześć temp, dwie głębokości) spełnił
roboczy próg: odzyskanie NMM 92/100 development i 94/100 confirmation,
najgorsze fałszywe NMM 19/100 i 20/100, przy wymaganiach ≥80 oraz ≤20.
Panele samych tonów i samych szumów nie przeszły obu bramek. Porównano
22 warianty filtrów, w tym rezonansowe, z doborem tylko na treningu;
confirmation zmienia nośną i szum NMM, bez zmiany przewidywań development.

Wynik jest graniczny: 95% przedział częstości dla 20/100 to około 13–29%,
więc spełnienie progu nie jest jego statystycznym potwierdzeniem z pewnością
95%. To nadal dane sztuczne, jeden poziom wirtualny i jedna miara odpowiedzi.
650 symulacji plus 650 replay (1300, limit 1500), około 101 s całego runu,
780 przebiegów identycznych, 209 starszych artefaktów bez zmiany.
220 testów Python oraz dwa testy nowego mostu Rust przeszły.

[Przegląd źródeł](benchmarks/p12/RICH_STIMULUS_DATASET_REVIEW_2026-09-22.md)
nie kwalifikuje jeszcze otwartego EEG dla pełnej siatki. Następny krok:
kwalifikacja konkretnego źródła i jego dokładnych bodźców; jeśli siatka
będzie inna, powtórzyć test rozróżnialności dla niej przed nową kohortą.
Bez zmiany parametrów NMM, promocji, strojenia presetów lub otwierania holdoutu.

**Kwalifikacja Lenaig2026 (2026-09-22), zakres `implemented`:**
[plan źródłowy](P12_LENAIG_SOURCE_QUALIFICATION_PLAN.md),
[uzupełnienie po lekturze publikacji](P12_LENAIG_AUDIO_QUALIFICATION_ADDENDUM.md),
[raport z dalszymi krokami](benchmarks/p12/lenaig_audio_qualification_v1/README.md).
Potwierdzono 96 plików GDF (48 identyfikatorów × 2 runy) i pobrano cztery
oryginalne WAV autorów: ton, szum brązowy, cykady i mruczenie kota, AM40.
WAV są przypięte do commitu, sprawdzone przez Git blob SHA-1 i SHA-256;
każdy ma 10 s, 48 kHz, PCM16 stereo. Kanały L/R nie są identyczne.

**Wynik: źródło i audio dostępne, `not_qualified` do wiernego porównania modeli.**
Brakuje powiązania wersji WAV i ustawień odtwarzania z EXP1/EXP2 oraz
liczbowej kalibracji dźwięku przy uchu. Pliki skorygowano pod Shure SE215-K;
nie można zastąpić kalibracji dowolnym SPL ani uznać phon za dB SPL.
Wspólna miara dla tego eksperymentu wymaga osobnego zamrożenia: SNR autorów
odnosi moc do ciszy, nie do naszej dotychczasowej miary.

Publikacja wskazuje pięć osób w obu grupach, więc 48 identyfikatorów nie
potwierdza 48 różnych ludzi. To koryguje wstępny opis zamrożonego planu.
Początkowe niedopasowanie ścieżek dotyczyło dodatkowego katalogu oczekiwanego
przez adapter; ścisła normalizacja potwierdza komplet danych. Stary katalog
pozostaje zachowany. Maksymalnie około 5% cyfrowej energii WAV leży ponad
8 kHz; skutki dla modelu oceniamy dopiero po rekonstrukcji toru akustycznego.

Odczytano 397 621 B nagłówków archiwum i 7 680 785 B WAV z README.
Bez dekodowania EEG, nowych symulacji lub strojenia. 247 testów Python
(27 nowych) przeszło; katalog, audyt audio i decyzja odtworzone offline,
244 wcześniejsze artefakty zachowane. Pełnego MD5 archiwum nie weryfikowano.
[Instrukcja odtworzenia](benchmarks/p12/LENAIG_QUALIFICATION_REPRODUCTION.md).

**Następny krok:** uzyskać konkretny manifest i kalibrację; przygotowano
[projekt pytań do autorów](benchmarks/p12/lenaig_audio_qualification_v1/AUTHOR_REQUEST_DRAFT.md),
bez wysyłania wiadomości. Następnie zamrozić mały test rzeczywistych czterech
bodźców (limit 1500 symulacji z replay), przed QC nowych osób. Wynik 92–94/100
z wcześniejszych 36 warunków nie przenosi się na ten zbiór z jedną częstotliwością.
P-12/P-05C pozostają otwarte naukowo; holdout i parametry NMM bez zmiany.

**Test założeń kalibracji Lenaig2026 (2026-09-22), zakres `implemented`:**
Na polecenie użytkownika wykonano osobną rewizję wirtualną, bez zmiany
statusu kwalifikacji fizycznej: [plan](P12_LENAIG_CALIBRATION_SENSITIVITY_PLAN.md),
[wynik](benchmarks/p12/lenaig_calibration_sensitivity_v1/README.md) i
[prosta interpretacja](benchmarks/p12/LENAIG_CALIBRATION_SENSITIVITY_INTERPRETATION.md).
Cztery oryginalne WAV, oba uszy, 9 profili (3 wzmocnienia × 3 charakterystyki),
bez normalizacji nagrań lub zmian neuronów. Profile są założeniami testowymi,
nie pomiarem słuchawek, zakresem ufności lub zamianą phon na SPL.

Przewidywania w trybie głównym zawsze zakładają 60/flat; drugi tryb zna
profil generujący dane. Każdy porównuje stałą, obwiednię, 22 filtry i NMM,
z wyborem filtra tylko na treningu, bez testowanej osoby i całej nośnej.
Miara to moc 40 Hz w [1,9) s, spójnie uśredniona po replikach i potem
mocach L/R. Dziewięciu profili nie łączono w 36 warunków jednego eksperymentu.

**Wynik: 0/9 profili przeszło obie bramki w każdym z dwóch trybów.**
W głównym trybie odzyskanie NMM 2–74/100, najgorsze fałszywe NMM 20–75/100.
Przykład znanego profilu 60/treble: 89/100 i 96/100 poprawnych NMM, ale
48/100 i 52/100 fałszywych, wobec wymogu ≥80 oraz ≤20. Brak wyboru
korzystnego profilu, rozszerzenia siatki lub zmiany progów po wyniku.

648 symulacji + 648 replay = 1296 / limit 1500, około 50 s obliczeń
z powtórzeniem. 720 przebiegów identycznych; cechy i decyzje odtworzone.
264 testy Python (17 nowych) i trzy Rust przeszły, 258 wcześniejszych
artefaktów zachowano. Brak przekroczeń limitu napędu, nowych EEG i strojenia.
[Odtworzenie](benchmarks/p12/LENAIG_CALIBRATION_SENSITIVITY_REPRODUCTION.md).

**Następny krok:** audyt miary i rozróżnialności przy czterech nośnych
AM40, przed kolejnymi symulacjami; nadal uzyskać pomiary toru autorów.
W badanej siatce sama znajomość profilu nie wystarczyła do uczciwego
rozpoznawania NMM. Ocena dotyczy tylko zadanych profili i modelowego proxy,
nie wszystkich możliwych kalibracji ani skuteczności na ludziach.
Fizyczne źródło nadal `not_qualified`, holdout i parametry NMM zachowane.

**Audyt odczytu i lokalnej liniowości (2026-09-22), zakres `implemented`:**
Na polecenie użytkownika wykonano następny ograniczony krok:
[plan i źródła naukowe](P12_LENAIG_READOUT_AUDIT_PLAN.md),
[raport](benchmarks/p12/lenaig_readout_audit_v1/README.md),
[proste wyjaśnienie](benchmarks/p12/LENAIG_READOUT_AUDIT_INTERPRETATION.md).
Wykorzystano istniejące 72 wejścia i 648 odpowiedzi, bez nowych symulacji
NMM lub EEG. Wyprowadzono liniowe przybliżenie WC wokół spoczynku oraz
osobne odniesienie z oryginalną statyczną kompresją; żadnego nie dopasowano
do przebiegów ani ludzi. Porównano całe przebiegi i dwie zadane miary,
40 Hz oraz 40+80 Hz, we wszystkich 9 znanych profilach.

**Wynik: 0/9 przejść dla każdej miary.** Względny błąd pełnego czystego
przebiegu liniowego względem NMM: 0,012–5,9% po usunięciu średnich,
bez dopasowania skali/czasu. Przy SD 0,3 odzyskanie czystego NMM 26–47/100
dla 40 Hz i 17–25/100 dla 40+80; najgorsze fałszywe NMM odpowiednio
35–51/100 oraz 26–34/100. Źródła czyste i oba zapisane zaszumione NMM
oceniono osobno. Dodanie mocniejszych odniesień i korelacji szumu oznacza,
że nowe liczniki 40 Hz nie są replayem poprzednich liczników kalibracji.

Diagnostyczna korekta mocy o szum czterech replik dała nie-dodatnie
oszacowania w 25/72 przypadkach przy 40 Hz i 36/72 przy 80 Hz. Zachowano
ujemne wartości; to ograniczenie pomiaru, nie test istotności lub dowód
braku odpowiedzi. Dodanie 80 Hz samo nie zapewnia identyfikowalności.

286 testów Python (22 nowe), identyczne odtworzenie cech i porównań,
720 par wcześniejszych przebiegów sprawdzonych, 271 artefaktów bez zmian.
Nowe obliczenia audytu około 8,4 s; brak zmian w Rust i zależnościach.
[Odtworzenie](benchmarks/p12/LENAIG_READOUT_AUDIT_REPRODUCTION.md).

**Następny krok:** audyt skali wejścia WAV → poziom wirtualny → frontend
słuchowy → średni napęd neuronów, przed zmianą wzmocnień lub parametrów NMM.
Ustalić, czy mały napęd jest zamierzony i naukowo uzasadniony, oraz oddzielić
ewentualny błąd implementacji od założenia modelowego. Nie dobierać skali,
cech lub bodźców wyłącznie w celu zwycięstwa NMM. Pomiary fizycznego toru
pozostają potrzebne. Źródło nadal `not_qualified`; P-12/P-05C otwarte naukowo.

**Audyt skali wejścia (2026-09-23), zakres `implemented`:**
[Plan](P12_LENAIG_INPUT_SCALE_AUDIT_PLAN.md),
[wynik](benchmarks/p12/lenaig_input_scale_audit_v1/README.md),
[prosta interpretacja](benchmarks/p12/LENAIG_INPUT_SCALE_INTERPRETATION.md).
Odtworzono niezależnie w SciPy PCM → 32 filtry zespolone → moduł i LP80
→ kalibrację kanałów → FIR → dodatnie obwiednie → średnią kanałów.
Wszystkie 72 wejścia zgadzają się z Rust: największy błąd próbki
3,61e-16, względny RMS 7,63e-15. Poziomy Welcha zgodne do 1,37e-12 dB,
48 kontroli +10 dB przeszło. Nie znaleziono niezgodności arytmetycznej
w badanej ścieżce, brak dodatkowego dzielenia lub normalizacji bodźcem.

Mały napęd wynika z cyfrowych amplitud, przyjętej skali względem szczytu
tonu 85 dB i średniej wszystkich kanałów. Przy g60_flat wirtualne poziomy
pasmowe: mruczenie ~28 dB, szum brązowy ~34,5 dB, cykady ~44–49 dB,
ton ~69–71 dB. To nie są zmierzone poziomy badania ani dowód błędu autorów.
Średnia kanałowa to ~7% największej średniej kanału dla tonu i ~53–54%
dla szumu brązowego, nie udział fizycznej energii. Jednostka obwiedni jest
stosunkiem amplitud, nie spikes/s; gain 4, odniesienie 85 dB, globalne
uśrednianie i SD OU 0,015 nie mają kwalifikacji fizjologicznej.

Wejścia w [1,9) s osiągają peak 0,000115–0,0489, kompresja redukuje szczyty
najwyżej o 4,66%. FIR praktycznie zachowuje 40/80, osobny LP80 tłumi
o 0,98/3,03 dB. Obcięcia FIR nie wyjaśniają małego napędu. Wyniki nie
uzasadniają zamiany średniej na sumę lub podniesienia gain po fakcie.

306 testów Python (20 nowych), pełne identyczne odtworzenie, 279 artefaktów
zachowanych, 720 par starych przebiegów zweryfikowanych. Zero nowych
symulacji NMM/EEG, brak zmian w Rust i zależnościach; audyt około 11,3 s.
[Odtworzenie](benchmarks/p12/LENAIG_INPUT_SCALE_REPRODUCTION.md).

**Następny krok:** wersjonowany kontrakt wejścia (jednostki, stałe odniesienie,
pooling, kompresja, szum, eksport/replay), z pierwszą wersją zachowującą
obecne wyniki, oraz mały test zakresu całej drogi audio → neurony. Przed
strojeniem wybrać zewnętrzny cel fizjologiczny i odłożone bodźce sprawdzające;
nie optymalizować gain wyłącznie pod odzyskiwanie NMM. Dla Lenaig2026
nadal potrzebna fizyczna kalibracja odtwarzania. P-12/P-05C otwarte naukowo,
źródło `not_qualified`, brak promocji i otwarcia holdoutu.


**Kontrakt wejścia i kontrola całej ścieżki (2026-09-23), zakres `implemented`:**
[Plan](P12_INPUT_DRIVE_CONTRACT_IMPLEMENTATION_PLAN.md),
[wynik i prosta interpretacja](benchmarks/p12/input_drive_contract_v1/INTERPRETATION.md),
[odtworzenie](benchmarks/p12/INPUT_DRIVE_CONTRACT_REPRODUCTION.md).
Nowy `fixed_pressure_mean_v1` opisuje rzeczywistą skalę obwiedni, średnią
32 kanałów i kompresję, bez nowego regulatora wzmocnienia. Gain i szum
pozostają w istniejącym snapshot dynamiki. Nowe dynamiczne wyniki Candidate
mają schema 9 i diagnostykę wejścia obu uszu; schema 8 oraz wcześniejsze
formaty zachowują swoją ścieżkę odtwarzania. Legacy pozostaje domyślny.

Przed zmianą zapisano trzy wzorce schema 8. Testy potwierdzają dokładnie te
same odpowiedzi, hashe wejścia/wyjścia, seedy i score w schema 8/9 w tym
samym trybie kompilacji. Oryginalne wzorce powstały w release i w tym trybie
są sprawdzane w CI; DSP wykazuje drobne różnice renderowania między debug
a release. Nie zmieniono progów zgodności ani historycznych wzorców.

Kontrola audio → neurony objęła 46 warunków: ciszę, ton 1 kHz, szum biały
oraz różowy, poziomy wirtualne 40/60/80 dB, brak AM i pulsowanie 40/80 Hz
z głębokościami 0,25/1. Z czterema replikami szumu, przebiegiem czystym,
oboma uszami i pełnym replay wykonano **920 symulacji** (limit 1000), około
**47 s obliczeń** bez kompilacji. Wszystkie **1472 pary przebiegów** identyczne;
460 diagnostyk niezależnie sprawdzonych; średnia kanałów zgodna dokładnie.
Maksymalny błąd poziomu 0,011 dB (limit 0,1), szczyt wejścia do 0,142,
redukcja przez kompresję do 12,43%. Wynik nie był kryterium doboru gain.

1420 testów Rust przeszło (11 wcześniej ignorowanych), 315 testów Python.
Nowe testy Rust obejmują formaty, niepoprawne dane,
wszystkie profile mózgu, seedy parametrów i oba tryby szumu. Poprzedni audyt
nadal weryfikuje 279 artefaktów i 720 par przebiegów. Szczegóły całego
zestawu kontroli: [walidacja](benchmarks/p12/INPUT_DRIVE_CONTRACT_VALIDATION.md).
Żadnych nowych danych EEG, strojenia, promocji modelu ani otwarcia holdoutu.

**Wybór celu fizjologicznego i protokół (2026-09-23), dokumentacja gotowa:**
[Protokół](P12_PHYSIOLOGICAL_CALIBRATION_PROTOCOL.md),
[przegląd źródeł](benchmarks/p12/calibration_target_v1/SOURCE_REVIEW.md).
Pierwszy cel to zależność odpowiedzi EEG od poziomu tonu 1 kHz AM około
40 Hz. Preferowana kohorta Van Eeckhoutte et al. 2018 daje dziewięć
poziomów i opis kalibracji w sprzęgaczu. **`target_selected_data_pending`:**
nie znaleziono potwierdzonego publicznego depozytu danych indywidualnych;
projekt prośby o dane gotowy, niewysłany. Nie zastępujemy danych wykresem.

Plan: 12 osób development (w tym pilot 3), 7 test; pięć poziomów do
dopasowania, cztery odłożone. Maksymalnie jeden parametr kształtu wejścia
i skala wyjścia; obowiązkowy konkurent ze statycznym nasyceniem oprócz LTI.
Jedna częstotliwość nie identyfikuje dynamiki E/I. Budżet przyszłej siatki
**864 trajektorie jednego ucha z replay**, twardy limit 1000; najpierw
test, czy gain zmienia kształt krzywej. Progi 10% poprawy i przedział 80%
to reguła dalszych prac, nie prawdopodobieństwo prawdziwości NMM.

**Aktualizacja kierunku (2026-09-23): praca bez kontaktu z autorami.**
Użytkownik nie może wysłać prośby; kontakt nie blokuje projektu.
[Dodatek do planu](P12_PUBLIC_DATA_ROUTE_ADDENDUM.md) odkłada empiryczny
etap Leuven jako `deferred_source_unavailable`. Historyczny protokół
pozostaje zachowany; jego podział 12/7 nie dotyczy innych zbiorów.

**Plan wykonawczy z tej aktualizacji (wykonany poniżej):** osobny test syntetyczny krzywej poziomu
i rozróżnialności gain. Zacząć od 162 czystych trajektorii z replay;
przy braku rozróżnialności zakończyć bez dalszej siatki. Pełny dotychczasowy
budżet nadal 864, cap 1000. Dostępne S1–S3 KV2TM mogą służyć dalszym analizom
rozwojowym względnych zmian, ale nie zastępują kalibracji poziomu ani
nowego niezależnego testu. Nowy plan EEG musi opierać się na danych
możliwych do pozyskania samodzielnie i osobnym zamrożonym projekcie.
Powyższa aktualizacja dotyczyła dokumentacji, bez nowych symulacji i EEG.

**Test krzywej poziomu wykonany (2026-09-23), zakres `implemented`:**
[Plan wykonania](P12_LEVEL_GROWTH_PREFLIGHT_IMPLEMENTATION.md),
[wynik](benchmarks/p12/level_growth_preflight_v1/INTERPRETATION.md),
[odtworzenie](benchmarks/p12/LEVEL_GROWTH_PREFLIGHT_REPRODUCTION.md).
Osobny bridge korzysta z istniejącego kernela i jawnie zapisuje gain offline.
Kod produkcyjny, gain domyślny i wcześniejsze wyniki nie zostały zmienione.

Pierwsze 162 trajektorie przeszły próg 1%: największa różnica kształtu mocy
po usunięciu skali to **8,782%**, między gain 1 i 16. Kontynuowano wcześniej
zaplanowane kontrole: razem **866 trajektorii**, w tym 864 siatki z replay
i 2 dodatkowe porównania z produkcją, ujęte w limicie 1000. Wszystkie
**1374 pary przebiegów replay** identyczne; gain=4 zgodny z lewym przebiegiem
produkcji w warunku kontrolnym 60 dB. Czas wywołań około **27,5 s** bez
kompilacji; cache około 500 MiB. Zweryfikowano 378 wcześniejszych plików.

Kontrola długości przeszła (maks. względna zmiana amplitudy 9,28e−12).
Po przesunięciu wirtualnego poziomu −3/+3 dB największe różnice kształtu
wynoszą 6,699%/11,081%. Blisko obecnego gain różnice są małe: 4 względem
2,828 daje 0,791%, względem 5,657 daje 1,080%. Dwie repliki OU pokazują
medianę zmiany amplitudy 5,27%, 95. percentyl 92,75%; nie są oszacowaniem
szumu EEG. Nie wybrano najlepszego gain i nie wykazano identyfikowalności
parametru u ludzi ani przewagi nad filtrem/statycznym kompresorem.

13 nowych testów narzędzia i 9 testów kontraktu wejścia przeszło; nowy
bridge przechodzi `cargo check` i build release. CI obejmuje matematykę
i cztery odmowy niepoprawnego uruchomienia przed symulacją. Pełny wynik
można ponownie sprawdzić z cache bez wykonywania nowych trajektorii.

**Krok wybrany po teście krzywej poziomu (wykonany poniżej):** sprawdzić, czy faktyczne bodźce
dostępnego KV2TM pozwalają odróżnić gain i prosty model nasycenia. Bieżący
test zmieniał poziom, KV2TM zmienia głębokość modulacji; nie przenosimy
wyniku automatycznie. Osobny mały projekt, bez otwierania S4–S12.
Do tego czasu gain pozostaje 4. Leuven odłożone bez korespondencji;
Lenaig2026 `not_qualified`, P-12/P-05C nadal otwarte naukowo. Żadnych nowych
danych EEG, dopasowania do człowieka, promocji ani otwarcia holdoutów.

**Test gain na bodźcach KV2TM wykonany (2026-09-23), zakres `implemented`:**
[Plan](P12_KV2TM_GAIN_SCREEN_PLAN.md),
[wynik](benchmarks/p12/kv2tm_gain_screen_v1/INTERPRETATION.md),
[weryfikacja](benchmarks/p12/KV2TM_GAIN_SCREEN_VALIDATION.md).
Wykorzystano dokładnie wcześniejsze wejścia 35/40 Hz × pięć głębokości,
trzy wirtualne poziomy nośnej 77/80/83 dB, dziewięć gain 1–16. Nie czytano
EEG. Proste rodziny przewidywały syntetyczny NMM, zawsze odkładając obie
częstotliwości jednej głębokości; wariant i jedną skalę wybierano tylko
na pozostałych ośmiu punktach.

**Decyzja: `do_not_fit_gain_on_kv2tm`.** Przy głównym poziomie 80 dB
największa różnica kształtu między gain wynosi **2,209%**, ale prosty
filtr przewiduje pominięte głębokości NMM przy gain=4 z błędem **0,639%**.
Przy 77/83 dB jego błąd to **0,513%/0,823%** — poniżej zamrożonego 1%
przy wszystkich poziomach. Maksymalny błąd pojedynczego punktu przy 80 dB
to **0,03145 dB**. Sąsiednie gain 2,828/5,657 różnią się od gain=4
kształtem tylko o **0,152%/0,229%**. We wszystkich piętnastu foldach
gain=4 wybierano ten sam filtr: jeden stopień, tau=40 ms.

Kompresor i kompresor z filtrem również oceniono. Przy 80 dB ich błędy
wynoszą 81,75% oraz 0,704%; sam kompresor nie wystarcza. Wynik ogranicza
wnioski z badanej cechy i bodźców, nie dowodzi biologicznej równoważności
filtra i NMM ani lepszego dopasowania filtra do człowieka. 1% jest progiem
technicznym, nie procentem pewności lub trafności EEG.

Wykonano **594 trajektorie z replay**, w około **5,55 s** bez kompilacji;
cache 199 MiB, limit 1000 trajektorii/900 s/512 MiB. Wszystkie **891 par
przebiegów** oraz **33 historyczne czyste odpowiedzi gain=4** identyczne.
13 nowych i 13 istniejących testów przeszło; bridge przechodzi check/build
release. Niezależnie sprawdzono 324 pomiary DFT, 243 porównania kształtów
i 675 dopasowań walidacyjnych przez `lstsq`. Zachowano 414 wcześniejszych
plików; pełna weryfikacja działa bez nowych symulacji. CI dodaje testy
matematyki i pięć odmów uruchomienia przed symulacją, bez pełnego eksperymentu.

**Bieżący kierunek:** zamrozić strojenie gain na tej cesze KV2TM, zachować
gain=4 i S4–S12 zamknięte. Nie uruchamiać kolejnej siatki ani testu EEG
w nadziei na rozdzielenie niemal identycznych przewidywań. Przed następnym
etapem empirycznym potrzebny jest osobny wybór dostępnego pomiaru/bodźca,
który pozwala sprawdzić różnicę między NMM a prostym filtrem. Ten wynik
nie zamyka P-12/P-05C naukowo i nie uzasadnia promocji modelu.

**Plan par krótkich szumów (2026-09-23), następnie wykonany poniżej:**
[Pary krótkich szumów — implementacja i testy](P12_PAIRED_BURST_IMPLEMENTATION_PLAN.md).
Sprawdzić wpływ pierwszego 50 ms szumu na odpowiedź na drugi po przerwach
25/50/100/250/500 ms, przy wirtualnych poziomach 67/70/73 dB. Mierzyć pełny
przebieg odpowiedzi warunkowej i różnicę względem bodźca izolowanego.
Każda para oraz oba osobne bodźce przechodzą przez ten sam frontend;
nieliniowości ucha i ogon filtra nie są dowodem działania NMM.

Przeciwnicy obejmują filtry rezonansowe, liniowe przybliżenie obecnego NMM
i statyczną kompresję z filtrem. Wariant i jedna skala wybierane tylko
na uczących przerwach; druga realizacja szumu korzysta z zamrożonych
dopasowań pierwszej. Gain=4, bez zmian kernela i strojenia ludzi.
Development z replay/kontrolami: 80 trajektorii; tylko przy przejściu
bramki dochodzą 72 confirmation, maksymalnie 152, cap 200 / 300 s / 512 MiB.
Próg 1% dotyczy jawnie zdefiniowanych różnic przebiegów i nie jest
procentem pewności. Wynik negatywny kończy projekt bez kolejnej siatki.

[Przegląd źródeł](benchmarks/p12/PAIRED_BURST_DATASET_REVIEW_2026-09-23.md)
nie kwalifikuje jeszcze publicznego surowego EEG dla tej siatki. Test
syntetyczny nie wymaga kontaktu z autorami; pozytywny wynik uzasadnia
dopiero osobny sprawdzian szumu i kwalifikację rzeczywistego badania.
Plan zamrożono przed pierwszą symulacją. Wynik wdrożenia poniżej;
holdouty pozostają zamknięte.

**Pary krótkich szumów wykonane (2026-09-23), zakres techniczny `implemented`:**
[Wynik](benchmarks/p12/paired_burst_v1/INTERPRETATION.md),
[weryfikacja](benchmarks/p12/PAIRED_BURST_VALIDATION.md),
[odtworzenie](benchmarks/p12/PAIRED_BURST_REPRODUCTION.md).
Wpływ pierwszego szumu na odpowiedź na drugi, zebrany dla pięciu przerw,
wynosi **0,141845% / 0,200186% / 0,286397%** przy 67/70/73 dB.
Wszystkie trzy wartości są poniżej uprzedniego progu 1%. Zgodnie z planem
wynik to **`not_informative_for_current_nmm`** i zakończenie po development;
drugiej realizacji szumu nie symulowano, dopasowań nie rozszerzano.

Nie oznacza to identyczności całych odpowiedzi filtra i NMM. Najlepsze
liniowe przybliżenie przewiduje pominięte przerwy z błędem odpowiedzi
**3,25% / 4,68% / 6,76%**; przy 70 dB błąd odtworzenia wpływu historii
wynosi **0,192%** względem normy odpowiedzi izolowanej. Wszystkie foldy
rodziny liniowej wybrały liniowe przybliżenie kernela (`wc_tangent`).
Próg nie dotyczy procentu pewności ani trafności przewidywania EEG.

Ukończono **80 trajektorii z replay**, około **11,05 s** obliczeń bez
kompilacji, cache **149,3 MiB**. Wszystkie **201 par śladów** identyczne;
**11 porównań z kontraktem produkcyjnym** dokładnych. Wydłużenie ciszy
początkowej z 2 do 4 s nie zmieniło odpowiedzi. **67 testów Python**
przeszło, w tym 19 nowych i 13 odmów niepoprawnych żądań bridge przed
symulacją. Check/build release przeszły. Osobny proces odtworzył analizę,
a niezależne obliczenia potwierdziły 15 warunków odczytu i 75 dopasowań.
Zachowano 440 wcześniejszych plików; kod, protokół, bodźce i wynik mają
pieczęcie integralności. CI obejmuje lekkie testy bez pełnego eksperymentu.

**Bieżący kierunek po wyniku:** zamknąć ten projekt bodźców dla obecnej
konfiguracji, pozostawić gain=4 i nie rozpoczynać na tej podstawie
strojenia do EEG ani testu odzyskiwania modeli z szumem. Przed kolejnym
eksperymentem potrzebny jest osobny audyt, jaki mechanizm model ma
przewidywać i czy obecne równania go zawierają. Ewentualna zmiana modelu
wymaga własnego uzasadnienia i planu. Ten wynik nie dowodzi, że prosty
filtr lepiej opisuje człowieka; **P-12/P-05C pozostają otwarte naukowo**.


## P-13. Osobny zakres dla snu i ewentualnej pętli zamkniętej

**Status:** `planned`
**Priorytet:** P1 dla dokumentacji, P3 dla systemu closed-loop
**Dotyczy:** Audit F8, Refactor Stage 6, `paper_findings.md` C3

**Problem:** Obecny preset jest open-loop: nie zna fazy snu użytkownika. Nie może więc przewidzieć wzmocnienia wolnych oscylacji, sprzężenia z wrzecionami ani poprawy pamięci w sposób odpowiadający badaniom closed-loop.

**Pomysł na rozwiązanie:**

1. Dla obecnego produktu ograniczyć cel Sleep do maskowania, komfortu i warunków zasypiania.
2. Usunąć z raportów sugestie poprawy pamięci lub slow-wave enhancement.
3. Jeśli powstanie produkt z EEG, utworzyć osobny model i cel `sleep_closed_loop`, z detekcją stadium i fazy w czasie rzeczywistym.
4. Walidować go osobnym protokołem snu, nie danymi z uwagi w dzień.

**Dlaczego warto:** Open-loop i closed-loop są innymi interwencjami. Ich rozdzielenie zapobiega obietnicom, których obecny system nie może sprawdzić.

**Prace naukowe:** [Ngo et al. 2013](https://pubmed.ncbi.nlm.nih.gov/23583623/), [Ngo et al. 2015 — samoograniczający się efekt powtarzanej stymulacji](https://pubmed.ncbi.nlm.nih.gov/25926443/), [Weigenand et al. 2016 — brak korzyści dla pamięci przy open-loop](https://pubmed.ncbi.nlm.nih.gov/27422437/).

**Kryteria odbioru:** Open-loop Sleep ma tylko wspierane proxy; raport nie twierdzi, że wzmacnia wolne fale lub pamięć; closed-loop, jeśli powstanie, ma osobny kontrakt, dane i wersję modelu.

## P-14. Dynamiczne sprzężenie półkul i sieć wielu kolumn

**Status:** `planned`
**Priorytet:** P2/P3
**Dotyczy:** Audit F7, `update_model.md` Priority 10–11, `paper_findings.md` A1 i C1

**Problem:** Dziś półkule są symulowane osobno, a opóźniony sygnał jest odejmowany po symulacji. To może przybliżać końcowy efekt hamujący, ale nie zmienia dynamiki drugiej półkuli w czasie.

**Pomysł na rozwiązanie:**

1. Najpierw poprawić opis obecnego mechanizmu na „zredukowany efekt netto”.
2. Dopiero po kalibracji podstaw wprowadzić sprzężenie wewnątrz równań.
3. Modelować projekcję spoidłową jako pobudzającą, która może rekrutować lokalne interneurony hamujące.
4. Porównać stałe sprzężenie, homeostatyczną kontrolę hamowania i model bez sprzężenia.
5. Multi-column oraz gap junctions traktować jako eksperyment, nie automatyczne ulepszenie.
6. Osobny podzakres wskazany przez audyt P-05: centralne dudnienia binauralne
   wymagają informacji o różnicach czasu/fazy między uszami przed utratą
   struktury nośnej. Samo sprzężenie korowych półkul nie zastępuje tego
   mechanizmu. Do czasu jego walidacji analiza obwiedni nie ocenia pełnej
   odpowiedzi na binaural beats.

**Dlaczego warto:** Pozwoli badać opóźnienie, stabilność i synchronizację w sposób przyczynowy, ale dopiero gdy prostsze elementy będą skalibrowane.

**Prace naukowe:** [Slater i Isaacson 2020](https://pubmed.ncbi.nlm.nih.gov/32769158/), [Stasinski et al. 2024 — homeodynamic feedback inhibition](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1012595), [Byrne et al. 2024 — NMM z synapsami elektrycznymi](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1012647).

**Kryteria odbioru:** Sprzężenie działa podczas integracji równań; znak i ścieżka mechanizmu są opisane poprawnie; stabilność jest przetestowana; złożony model musi pobić prosty model na holdoucie.

## P-15. Poprawna decymacja bez aliasingu

**Status:** `implemented`
**Priorytet:** P1
**Dotyczy:** `update_model.md` Priority 3
**Plan wykonawczy:** [`P15_ANTI_ALIAS_DECIMATION_PLAN.md`](P15_ANTI_ALIAS_DECIMATION_PLAN.md)

**Problem:** Redukcja 48 kHz do 1 kHz używa prostego uśredniania bloków. Tłumi część wysokich składowych, ale nie daje precyzyjnie zdefiniowanego filtra antyaliasingowego. Energia spoza nowego pasma może trafić w złe miejsce.

**Wynik audytu:** Cel pozostaje potrzebny, ale poprzedni opis był zbyt ogólny.
Jednobiegunowy filtr obwiedni 80 Hz łagodnie tłumi szybsze zmiany i nie jest
wystarczającą ochroną antyaliasingową. Obecny filtr prostokątny ma liniową fazę,
lecz słabe listki boczne i nieopisane odniesienie czasowe. Nie należy też
zmieniać wspólnej funkcji w sposób, który nadpisze znaczenie LegacyV1.

**Zaktualizowany pomysł na rozwiązanie:**

1. Zachować pasmo modulacji 0–80 Hz i użyć szerokiego pasma przejściowego
   80–500 Hz przy wyjściu 1 kHz.
2. Dodać dla CandidateV2 wersjonowany, symetryczny FIR o liniowej fazie,
   tętnieniu najwyżej 0,01 dB i tłumieniu co najmniej 80 dB od 500 Hz.
3. Wspólnie filtrować kanały używane przez P-03, a grupy nośne dla NMM tworzyć
   z tych samych zdecymowanych próbek.
4. Jawnie skompensować i zapisać opóźnienie, zachowanie brzegów oraz hash
   współczynników. Schema 2–5 i LegacyV1 zachowują stare uśrednianie blokowe.
5. Zmierzyć charakterystykę amplitudy, fazę i aliasy, a następnie ponowić
   benchmarki P-02, P-03 i P-06 dla nowego Candidate.

**Dlaczego warto:** Błąd decymacji może stworzyć nieistniejącą wolną modulację albo zmienić jej fazę, co bezpośrednio wpływa na CET i PLV.

**Prace naukowe i techniczne:** [Crochiere i Rabiner 1975 — FIR i decymacja wielostopniowa](https://web.ece.ucsb.edu/Faculty/Rabiner/ece259/Reprints/087_optimum%20fir%20digital%20filters),
[Parks i McClellan 1972 — liniowofazowe FIR](https://doi.org/10.1109/TCT.1972.1083419),
[Jepsen et al. 2008 — filtr obwiedni jako osobny element modelu słuchowego](https://pubmed.ncbi.nlm.nih.gov/18646987/),
[Widmann et al. 2015 — kontrola amplitudy, fazy, opóźnienia i artefaktów](https://pubmed.ncbi.nlm.nih.gov/25128257/).

**Kryteria odbioru:** Filtr spełnia zmierzone progi 0–80/500–24 000 Hz;
testy potwierdzają amplitudę, względną fazę, czas i brak aliasów w paśmie P-03;
parametry oraz hash są w sygnaturze i replay; P-03 oraz NMM korzystają z tych
samych próbek; LegacyV1 i schema 2–5 zachowują wynik; powtórzone benchmarki
P-02, P-03 i P-06 oraz artefakt P-15 przechodzą zapisane progi.

**Wynik wdrożenia (2026-09-17):** CandidateV2 schema 6 używa 577-próbkowego
FIR `linear_phase_fir_v1`; schema 2–5 pozostają na `block_average_v0`.
Zmierzono tętnienie 0,00149 dB, tłumienie pasma zaporowego 81,05 dB, błąd
fazy poniżej `1e-12°` i najgorszy alias testowy −86,88 dB. Narzut pełnej
ewaluacji po optymalizacji wyniósł 18,9%. P-03 przeszedł 8/8 kryteriów, P-02
ponownie ustalił bezpieczny gain dla schema 6, a P-06 ponownie wybrał 16
replik. Końcowo przeszły 1363 testy Rust i 64 testy Python. Manifesty, surowe
wyniki i podsumowania są w [`benchmarks/p15`](benchmarks/p15).

## P-16. Jeden status, poprawne komentarze i polityka twierdzeń

**Status:** `planned`
**Priorytet:** P0 dla statusu/testów, P1 dla opisów naukowych
**Dotyczy:** Audit F9 oraz wszystkie starsze roadmapy

**Problem:** `update_model.md` miesza plan, historię i bieżący status. Twierdzi m.in., że normalizacja p95 zachowuje amplitudę i że szum JR jest podawany w innym miejscu niż robi to obecny kod. Liczby przechodzących testów są nieaktualne. Podczas tworzenia rejestru trzeba było też poprawić błędne „Lu et al. 2011” na Yin et al. 2011.

**Pomysł na rozwiązanie:**

1. Ten rejestr utrzymywać jako jedyne źródło statusu.
2. `update_model.md` zamrozić jako historię lub rozdzielić na `CHANGELOG.md` i dokumenty projektowe.
3. Każdy wpis `implemented` połączyć z kodem, testem i — jeśli dotyczy — artefaktem dowodowym.
4. Nie używać `implemented` jako synonimu „zwalidowane naukowo”.
5. Dodać automatyczny check linków i listy testów w CI.
6. Razem ze zmianą kodu aktualizować komentarze o miejscu szumu, seedach, normalizacji i zakresie celu.
7. Promocję z candidate do default zapisywać jako osobną decyzję z kryteriami oraz wynikiem holdoutu.

**Dlaczego warto:** Zespół i przyszły reviewer zobaczą prawdziwy stan bez czytania kilku sprzecznych roadmap.

**Prace naukowe i metodyczne:** [Sandve et al. 2013](https://doi.org/10.1371/journal.pcbi.1003285), [Wilson et al. 2014](https://doi.org/10.1371/journal.pbio.1001745), [Pernet et al. 2020](https://doi.org/10.1038/s41593-020-00709-0).

**Kryteria odbioru:** Każdy aktywny plan wskazuje ten rejestr; brak sprzecznych statusów; komentarze odpowiadają kodowi; bieżący wynik testów jest generowany automatycznie; promocja modelu wymaga zapisanego dowodu.

---

# Kolejność realizacji

**Aktualny priorytet:** Faza 0 oraz zadania P-02 i P-03 są zamknięte. P-10 jest
zamrożone bez promocji:
kod eksperymentalny zostaje w repozytorium, ale pełny protokół wymaga ponad
70 mln replik i dotyczyłby modelu, który nadal zmieniamy. P-15 jest zamknięte;
P-05A, P-04 i P-05B są wdrożone technicznie. P-12/P-05C mają już infrastrukturę
i raport development ds005048: bez przewagi Candidate i bez dostępnego pomiaru fazy.
Mały test komputerowy wskazuje obiecujący panel 12 warunków, ale nie spełnia
całego roboczego progu rozróżnialności (79/100 wobec 80/100 dla jednego filtra).
Pilotaż KV2TM jest domknięty opisowo na S1–S3 po osobnej kwalifikacji
brakujących impulsów synchronizacji. MAE NMM 4,3674 i filtra 4,3583 dB cechy
przy 80 dB są bardzo podobne. Dokładne bodźce również słabo rozróżniają modele
w sprawdzianie sztucznym (NMM 39–45/100). Osobny test 36 warunków tonów i
szumów spełnił roboczy próg: NMM 92–94/100, fałszywe wskazania do 20/100
(na granicy). Nie ma jeszcze zakwalifikowanego EEG dla tej siatki.
Następny krok przed strojeniem: kwalifikacja konkretnego źródła EEG i
odtworzenie jego bodźców; inna siatka wymaga własnego sprawdzianu recovery.
Holdout pozostaje zamknięty do fazy D; nowe parametry modelu nie naprawią braku
rozróżniających danych. Skala poziomu,
rozdzielenie nośnej i modulacji oraz decymacja są już naprawione. Do
P-10 wracamy na ustabilizowanej wersji, razem z P-11, aby zbudować
krótszy protokół bez płacenia za benchmark nieaktualnego celu.

Dalsza kolejność rozdziela pilne naprawy, przygotowanie walidacji i rozwój modelu.
Zadania P-05, P-10, P-11, P-12 i P-13 obejmują kilka etapów, dlatego pojawiają się
w więcej niż jednej fazie z jawnym zakresem. Wykonanie części zadania nie
zmienia jego całego statusu na `implemented`.

P-12 zaczyna się od protokołu i danych rozwojowych. Wyniki na tych danych
kierują rozbudową modelu; zamknięty holdout służy dopiero do końcowej oceny
zamrożonego wariantu. P-16 jest utrzymywane na bieżąco we wszystkich fazach.

## Faza 0 — seedy w DSP i NMM (`completed`)

Punktem odniesienia był P-01 — zielony baseline (`implemented`). Etap został
zamknięty 2026-09-17:

1. DSP wydał seedowane API jako `v0.4.0` na commicie
   `81b51fad005bb6522cbbf42ef08ca4a3c6c9ab06`; NMM przypina pełny SHA.
2. Presety Tone zostały przeniesione na globalne DSP `binaural_beat`, a stare
   presety są migrowane podczas wczytywania.
3. NMM wdrożył schema 3, `SeedTreeV1`, adresowane strumienie wszystkich warstw,
   replikowaną ocenę, CRN finalistów, dataset i replay agregatów.
4. Zamrożony benchmark 64-seedowy wybrał domyślne 64 realizacje i zapisał
   manifest, raw CSV oraz podsumowanie.
5. Pełne testy DSP i NMM, Python, historyczny baseline oraz GitHub Actions na
   macOS ARM64 przeszły.

**Dowody:** commity NMM `68ec6b0` i `99e58bc`, plan odbioru
[`P06_SEEDS_AND_ROBUSTNESS_PLAN.md`](P06_SEEDS_AND_ROBUSTNESS_PLAN.md) oraz
[CI run 6, attempt 2](https://github.com/lsolniczek/neural_model_for_noise_testing/actions/runs/35168103760).

Późniejsze zmiany scoringu, skali wejścia, czasu analizy, modelu
stochastycznego, drzewa seedów, RNG, fixture'ów lub DSP wymagają ponowienia
odpowiednich testów i benchmarku P-06.

## Faza A — pilne naprawy i przygotowanie sprawdzianu

1. P-10, zakres naprawczy (`implemented`) — walidacja populacji `>= 4`,
   parametrów DE i czasu oceny; usunięcie `spatial_mode` z przestrzeni
   wyszukiwania i jawne użycie ścieżki obiektowej.
2. P-11, zakres naprawczy — zgodne skalowanie trening/runtime i jawne
   odrzucanie niezgodnych artefaktów przed dalszym używaniem filtra surrogate.
3. P-12, zakres infrastruktury (`implemented`) — naprawa agregacji foldów i przypisywania CI
   w raportach kalibracji; sprawdzenie poprawności podziałów po uczestnikach.
4. P-12, zakres protokołu ds005048 (`implemented`) — wybór danych, mierzonych wyników, prostych modeli
   odniesienia i progów odbioru; wydzielenie danych rozwojowych i zamkniętego
   holdoutu przed strojeniem nowego modelu.
5. P-16 oraz dokumentacyjna część P-13 — aktualny status, dowody odbioru
   i granice interpretacji, w tym zakres open-loop Sleep.

**Warunek przejścia:** podstawowe narzędzia nie zawieszają się na błędnych
wejściach, raporty mają poprawną semantykę, a sprawdzian przyszłego modelu
jest określony przed jego budową.

## Faza B — kalibracja poziomu i stabilność numeryczna (`P-02 completed`)

1. P-02 (`implemented`) — stała amplituda, jawny profil kalibracji SPL,
   schema 4 i powtórzony benchmark P-06.
2. Weryfikacja numeryczna rdzenia przed P-04. Benchmark P-10 względem
   60 s/64 realizacji wybrał 60 s/N=32, ale dalsze strojenie budżetu jest
   zamrożone do czasu ustabilizowania modelu.

Korzystamy z seedowania odebranego w fazie 0.
Po zmianie skali wejścia albo czasu analizy trzeba
ponowić benchmark liczby realizacji P-06 dla docelowej konfiguracji.

**Warunek przejścia:** porównanie presetów ma jawną skalę wejścia, realizacje
losowe i okno analizy; wpływ ustawień numerycznych jest zmierzony względem
wcześniej zapisanych tolerancji.

## Faza C — minimalny model i walidacja komponentów

1. P-03 — rozdzielenie nośnej i modulacji (`completed`).
2. P-15 — kontrolowana decymacja i zachowanie fazy (`completed`).
3. P-05A (`completed`) — analizator rytmów audio i osobnej odpowiedzi, rzeczywista
   referencja fazowa, kontrola niemodulowana i testy miar na znanych sygnałach.
4. P-04 razem z P-05B (`completed` technicznie) — mały dynamiczny CandidateV2 z własnym wynikiem,
   analizą odpowiedzi ASSR, testami syntetycznymi i odzyskiwaniem parametrów.
5. P-12, zakres komponentów, w tym P-05C — audyt development ds005048
   (`implemented`): porównanie z akustyką i filtrem liniowym bez przewagi
   Candidate. QC ASSR2, audyt nierozróżnialności oraz mały test 12 bodźców
   również wdrożone. Pilotaż KV2TM po kwalifikacji synchronizacji S3 daje
   pełne krzywe trzech osób i opisowe porównanie bez dowodu przewagi NMM.
   Bodźce słabo rozróżniają modele; szersza walidacja pozostaje otwarta.

**Warunek przejścia:** minimalny candidate przechodzi testy techniczne,
a wyniki walidacji komponentów określają, które mechanizmy warto rozwijać.
Brak przewagi nad prostszym modelem wymaga rewizji hipotezy, zanim dodamy
kolejne parametry i moduły.

## Faza D — scoring i profile uzasadnione danymi

1. P-07 — arousal z niepewnością, rozwijane na podstawie wyników fazy C.
2. P-08 — wielowymiarowy scoring, jawna obsługa brakujących metryk i wagi
   dopasowywane wyłącznie na danych treningowych.
3. P-09 — ciągłe profile osób, w zakresie parametrów możliwych do oszacowania
   z dostępnych danych.
4. P-12, zakres końcowego odbioru — zamrożenie modelu, scoringu i profili;
   ocena na zamkniętym holdoucie oraz decyzja o promocji dla konkretnego
   komponentu lub celu.

**Warunek przejścia:** promocja zależy od wcześniej ustalonych kryteriów
i porównania z baseline'em, a nie od samego uzyskania wyniku z CI.
Holdout nie służy do kolejnych poprawek modelu; strojenie na podstawie jego
wyniku wymaga nowego, niezależnego sprawdzianu przed kolejną promocją.

## Faza E — wydajność wyszukiwania i warunkowa rozbudowa

1. P-11, pełny zakres — nowy dataset i surrogate dla ustabilizowanego
   kontraktu; ocena top-K recall/regret oraz niewidzianych trajektorii.
2. P-10, wznowienie po P-02/P-03/P-04/P-08/P-15 i kontrakcie P-11 — walidacja
   adaptacyjnego budżetowania na aktualnym modelu, porównanie jakości na
   wiarygodnych ewaluacjach oraz osobna decyzja o zmianie wartości domyślnej.
   Gotowe mechanizmy mixed-v2, masek, crowding, restartów, SHADE i redukcji
   populacji pozostają zamrożonym punktem startowym.
3. P-14 — dynamiczne półkule i ewentualna sieć wielu kolumn wyłącznie jako
   eksperyment wymagający wykazania przewagi nad prostszym modelem.
4. P-13, zakres closed-loop — osobny przyszły projekt z własnym protokołem
   snu; nie jest zależnością obecnego narzędzia do projektowania presetów.

Przyspieszenie wyszukiwania nie zastępuje walidacji modelu. Zmiany mechanizmów
w fazie E ponownie przechodzą właściwe sprawdziany P-12 przed promocją.

# Zasada wyboru „najlepszego presetu” do czasu wykonania planu

Do czasu ukończenia P-03, P-08, P-10 i P-12 wynik należy opisywać tak:

> Najlepszy preset znaleziony dla jawnie podanej wersji symulatora, celu, profilu, konfiguracji i seedów.

Nie należy jeszcze pisać:

> Najlepszy preset dla mózgu człowieka, koncentracji, ADHD, medytacji albo snu.

Finalny raport optymalizacji powinien docelowo zawierać:

- wersję modelu i scoringu,
- pełną sygnaturę konfiguracji,
- liczbę prawdziwych ewaluacji,
- użyte seedy i długości sygnału,
- średni wynik i jego rozrzut,
- osobne wyniki akustyczne i neuronalne,
- status dostępności każdej metryki,
- wynik na holdoucie lub jasny napis, że holdout nie istnieje,
- poziom dowodów dla celu.
