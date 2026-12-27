# NMM Scientific Audit and Remediation Plan

> **Status dokumentu:** uzasadnienie naukowe i historia planu. Aktualny status zadań znajduje się w [NMM — kanoniczny rejestr rozwoju](NMM_DEVELOPMENT_REGISTER.md).

> **P-12 / P-05C, 2026-09-22:** wdrożono [QC pilotażu ASSR2](benchmarks/p12/assr2_qc_v1/README.md)
> na trzech osobach development. Wariant podstawowy zachowuje 23/27 pełnych
> warunków; [interpretacja](benchmarks/p12/assr2_qc_v1/INTERPRETATION.md)
> opisuje zależność pokrycia i części wyników od progów. Potwierdzono działanie
> narzędzia, bez promocji modelu i bez końcowego odbioru biologicznego.

> **Audyt projektu ASSR2, 2026-09-22:** [protokół](P12_ASSR2_VALIDATION_PROTOCOL.md)
> i [wyniki](benchmarks/p12/assr2_validation_design_v1/README.md) potwierdzają
> nierozróżnialność trzech rodzin przy dwóch obsługiwanych bodźcach i afinicznej
> kalibracji. Przygotowano paczkę 72 fragmentów do niezależnego audytu QC;
> oceny ludzi oczekują. Przed nową kohortą potrzebny jest projekt rozróżniający
> modele oraz wspólny estymator pomiaru. Holdout pozostaje zamknięty.

> **Mały test projektu, 2026-09-22:** [wynik i interpretacja](benchmarks/p12/exploratory_screen_v1/INTERPRETATION.md)
> wskazują 12 bodźców jako obiecujący kierunek: odzyskiwanie NMM 85–97/100,
> najgorszy prosty filtr 79/100 przy ustalonym progu 80/100. Próg nie został
> spełniony ani zmieniony; są to dane sztuczne, nie wiarygodność na ludziach.
> Następnie wykonano [kwalifikację OSF KV2TM](benchmarks/p12/exploratory_screen_v1/DATASET_ACCESS.md)
> i opisany poniżej pilotaż dokładnych warunków tego źródła.

> **Pilotaż KV2TM, 2026-09-22:** [wdrożenie i wynik](benchmarks/p12/kv2tm_pilot_v1/INTERPRETATION.md).
> S1–S2 mają komplet głównych warunków po QC (266/300 i 280/300 prób).
> S3/block3 zawiera 61 znaczników wobec 63 w tabeli, więc zatrzymano tę osobę
> i nie wykonano porównania wymagającego trzech osób. Przed EEG zamrożono
> 1386 symulacji ucha bez strojenia NMM. Odzyskiwanie NMM przy 80 dB wynosi
> 39–45/100, najgorsze błędne wskazanie NMM 46/100: progi niespełnione.
> 190 testów Python, trzy Rust i dokładny replay 759 przebiegów przeszły.
> Ten problem źródłowy rozwiązuje opisana poniżej osobna rewizja.

> **Kwalifikacja S3, 2026-09-22:** [wyjaśnienie i domknięty pilotaż](benchmarks/p12/kv2tm_marker_repair_v1/INTERPRETATION.md).
> W S3/block3 brakowało dwóch impulsów synchronizacji; wszystkie 60 bodźców
> ma zachowane znaczniki. Jednoznaczne przypisanie wynika z czasów czterech
> poprawnych bloków, bez użycia amplitud EEG. 24 kontrolowane usunięcia
> synchronizacji i 480 braków obejmujących bodziec przeszły oczekiwane kontrole.
> S3 zachowuje 271/300 prób i komplet 10 warunków. Pełny pilotaż trzech osób
> daje opisowe MAE 4,3674 dla NMM i 4,3583 dla filtra przy 80 dB; brak dowodu
> przewagi NMM. 203 testy Python przeszły, v1 pozostaje zachowane.
> Przed strojeniem potrzebny jest projekt lepiej rozróżniający modele.
> Brak promocji, S4–S12 i końcowe holdouty pozostają nieanalizowane.

> **Test tonów i szumów, 2026-09-22:** [plan](P12_RICH_STIMULUS_SCREEN_PLAN.md)
> i [interpretacja](benchmarks/p12/RICH_STIMULUS_SCREEN_INTERPRETATION.md).
> Pełny panel 36 warunków spełnił robocze kryteria syntetyczne: NMM 92–94/100,
> fałszywe NMM do 20/100. To wynik graniczny, nie potwierdzenie przewagi na EEG;
> przedział Wilsona dla 20/100 sięga około 29%. Biblioteka odniesienia zawiera
> 22 filtry, także rezonansowe. 1300 symulacji z pełnym replay, 780 identycznych
> przebiegów, 220 testów Python i dwa Rust; starsze wyniki bez zmian.
> Nie zakwalifikowano jeszcze EEG dla pełnej siatki. Następny etap wymaga
> konkretnego źródła i jego bodźców, bez przenoszenia sukcesu tego panelu
> na inny eksperyment. Parametry NMM i zasady promocji pozostają bez zmiany.

> **Kwalifikacja Lenaig2026, 2026-09-22:** [raport](benchmarks/p12/lenaig_audio_qualification_v1/README.md)
> potwierdza katalog 96 GDF i cztery oryginalne WAV autorów, w tym brązowy
> szum, wszystkie przy AM40. Źródło pozostaje `not_qualified` do wiernego
> porównania modeli: brakuje potwierdzonego przypisania plików/ustawień do
> eksperymentów i kalibracji WAV → ciśnienie przy uchu. Korekcja słuchawek,
> różne kanały stereo oraz wartości w phonach wymagają odtworzenia toru,
> nie arbitralnego SPL. Wspólny estymator pomiaru będzie osobnym protokołem.
> Pięć osób w obu grupach według publikacji oznacza potrzebę mapy ID albo
> projektu ograniczonego do jednej grupy. To korekta wstępnych metadanych,
> nie zmiana progów. 247 testów Python przeszło; katalog, WAV i decyzja
> mają zgodny replay, 244 wcześniejsze artefakty pozostały bez zmiany.
> Nie analizowano nowego EEG ani nie uruchamiano NMM. Następnie uzupełnić
> metadane odtwarzania i sprawdzić rozróżnialność dokładnej siatki AM40
> przed pilotażem. [Pytania do autorów](benchmarks/p12/lenaig_audio_qualification_v1/AUTHOR_REQUEST_DRAFT.md)
> są przygotowane, nie wysłane. Wynik dla 36 warunków nie kwalifikuje tej siatki.

> **Wrażliwość kalibracji Lenaig2026, 2026-09-22:** [interpretacja](benchmarks/p12/LENAIG_CALIBRATION_SENSITIVITY_INTERPRETATION.md).
> Osobny, autoryzowany test dziewięciu wirtualnych profili na czterech WAV,
> bez zmiany statusu `not_qualified` źródła fizycznego. Zarówno stała
> kalibracja przewidywań, jak i znajomość profilu dały 0/9 przejść obu
> bramek. Profil 60/treble odzyskiwał NMM 89–96/100, ale fałszywie wskazywał
> go 48–52/100 dla prostych źródeł. Jedna miara 40 Hz daje bardzo podobne
> czyste krzywe NMM i obwiedni po dopasowaniu skali/przesunięcia; przed
> kolejnymi symulacjami potrzebny jest audyt pomiaru i identyfikowalności.
> Brak rzeczywistej kalibracji pozostaje osobnym ograniczeniem.
> 1296 symulacji z replay, 720 identycznych przebiegów, 264 testy Python
> i trzy Rust, 258 wcześniejszych artefaktów bez zmian. Bez nowych EEG,
> strojenia neuronów, normalizacji WAV, wybierania korzystnego profilu
> lub promocji. Progi ≥80/100 oraz ≤20/100 pozostają takie jak w planie.

> **Audyt odczytu Lenaig2026, 2026-09-22:** [interpretacja](benchmarks/p12/LENAIG_READOUT_AUDIT_INTERPRETATION.md).
> W pełnych czystych przebiegach liniowe przybliżenie obecnego WC ma błąd
> względny 0,012–5,9%, bez dopasowania skali/czasu, po usunięciu średnich.
> Samo dodanie 80 Hz nie rozwiązało identyfikowalności: 0/9 profili przeszło
> dla 40 Hz i 0/9 dla 40+80. Przy SD 0,3 czysty NMM rozpoznawano 26–47/100
> i 17–25/100, a najgorsze fałszywe wskazania wyniosły 35–51/100 i 26–34/100.
> Moc po diagnostycznej korekcie o szum czterech replik nie była dodatnia
> w 25/72 przypadkach przy 40 Hz i 36/72 przy 80 Hz; nie jest to test
> istotności ani dowód braku odpowiedzi. 286 testów Python, 271 poprzednich
> artefaktów zachowanych, pełne odtworzenie. Zero nowych symulacji NMM/EEG.
> Następny krok: prześledzić skalę pobudzenia od WAV przez frontend do
> neuronów i jej uzasadnienie, przed strojeniem. Nie podnosić wzmocnienia
> tylko w celu rozróżnienia modeli. Kalibracja fizyczna nadal nieznana;
> `not_qualified`, brak promocji, holdout zamknięty.

> **Kontrakt wejścia, wdrożony 2026-09-23:**
> [wynik](benchmarks/p12/input_drive_contract_v1/INTERPRETATION.md).
> `fixed_pressure_mean_v1`, schema 9, jawne jednostki i diagnostyka obu uszu;
> identyczne odpowiedzi i score względem schema 8 w tym samym build profile.
> 46 warunków, 920 symulacji z replay, 1472 identyczne pary przebiegów.
> Największy błąd poziomu 0,011 dB; kompresja do 12,43%; około 47 s obliczeń.
> To kontrola implementacji, bez strojenia i walidacji biologicznej.
> Następny warunek strojenia: zewnętrzny cel fizjologiczny i odłożone bodźce
> sprawdzające. Lenaig nadal `not_qualified`; holdout pozostaje zamknięty.

> **Cel pierwszej kalibracji, 2026-09-23:**
> [protokół](P12_PHYSIOLOGICAL_CALIBRATION_PROTOCOL.md),
> [źródła](benchmarks/p12/calibration_target_v1/SOURCE_REVIEW.md).
> Wybrano krzywą odpowiedzi na poziom tonu AM około 40 Hz; preferowane
> badanie Van Eeckhoutte et al. 2018, kohorta 1 kHz. Dostęp do danych
> indywidualnych niepotwierdzony: `target_selected_data_pending`.
> Przygotowano podział osób i poziomów, pilot 3 osób, porównanie ze
> statycznym kompresorem oraz limit 864 trajektorii z replay (cap 1000).
> Najpierw sprawdzamy identyfikowalność gain bez EEG; jedna częstotliwość
> nie identyfikuje dynamiki E/I. Protokół gotowy, kalibracja niewykonana;
> żadnych nowych wyników EEG, zmian neuronów, promocji ani otwarcia testu.

> **Aktualny kierunek, 2026-09-23: bez korespondencji z autorami.**
> [Dodatek](P12_PUBLIC_DATA_ROUTE_ADDENDUM.md) odkłada empiryczny etap Leuven
> (`deferred_source_unavailable`). Najpierw 162 czyste trajektorie z replay
> z istniejącego budżetu, by sprawdzić identyfikowalność gain. Kontakt
> z autorami nie blokuje prac. KV2TM S1–S3 to znane dane rozwojowe;
> względne porównanie nie usuwa niepewności poziomu wejścia i nie stanowi
> nowego niezależnego testu. Nowe źródła muszą być dostępne samodzielnie.

> **Syntetyczny test krzywej poziomu, wykonany 2026-09-23:**
> [wynik](benchmarks/p12/level_growth_preflight_v1/INTERPRETATION.md).
> Największa różnica kształtu mocy po usunięciu skali: 8,782% (gain 1/16),
> powyżej progu 1%; przeprowadzono dalsze zamrożone kontrole. Łącznie
> 866 trajektorii z replay i 2 kontrolami produkcyjnymi, limit 1000;
> 1374 identyczne pary przebiegów, około 27,5 s bez kompilacji.
> Steady state i kontrola poziomu przeszły. Sąsiedzi gain=4 różnią się
> tylko o około 0,79–1,08%; nie jest to identyfikowalność w EEG ani
> przewaga nad prostym modelem. Bez zmiany gain produkcyjnego, strojenia,
> nowych danych lub otwarcia holdoutów. Następny warunek strojenia:
> sprawdzić czułość na gain i prosty kompresor przy faktycznych warunkach
> dostępnego KV2TM, w osobnym ograniczonym projekcie.

> **Test gain na bodźcach KV2TM, wykonany 2026-09-23:**
> [wynik](benchmarks/p12/kv2tm_gain_screen_v1/INTERPRETATION.md),
> [kontrole](benchmarks/p12/KV2TM_GAIN_SCREEN_VALIDATION.md).
> 35/40 Hz × pięć głębokości, gain 1–16, wirtualne poziomy 77/80/83 dB.
> Największa różnica kształtu gain przy 80 dB to 2,209%, lecz prosty filtr
> przewiduje pominięte głębokości NMM gain=4 z błędem 0,639%; przy 77/83 dB
> 0,513%/0,823%. Wybór filtra i jednej skali korzystał tylko z pozostałych
> głębokości. Maksymalny błąd punktu przy 80 dB: 0,03145 dB.
> Zgodnie z ustaloną wcześniej regułą: **`do_not_fit_gain_on_kv2tm`**.
> Zachować gain=4; ta cecha KV2TM nie uzasadnia jego strojenia względem
> prostej alternatywy. Potrzebny osobny dobór pomiaru/bodźca rozróżniającego
> przewidywania przed następnym etapem empirycznym. Nie jest to dowód,
> że filtr lepiej wyjaśnia EEG człowieka ani że mózg działa jak filtr.
> 594 trajektorie z replay, 5,55 s bez kompilacji, 199 MiB cache;
> 891 identycznych par przebiegów i 33 dokładnie odtworzone stare odpowiedzi.
> 26 testów przeszło, niezależnie sprawdzono DFT i dopasowania, zachowano
> 414 wcześniejszych plików. Bez odczytu EEG, nowych danych, zmian produkcji,
> promocji i otwarcia holdoutów. P-12/P-05C pozostają otwarte naukowo.

> **Plan testu par szumów, następnie wykonany poniżej, 2026-09-23:**
> [plan par krótkich szumów](P12_PAIRED_BURST_IMPLEMENTATION_PLAN.md).
> Pełne przebiegi po drugim bodźcu, pięć przerw i trzy wirtualne poziomy;
> osobne warunki A, B, A+B i cisza oddzielają nakładanie odpowiedzi.
> Proste modele otrzymują ten sam rzeczywisty napęd po frontendzie.
> Po 80 trajektoriach development/kontroli/replay stop przy braku różnicy;
> przy przejściu drugi szum z zamrożonym dopasowaniem, razem maks. 152
> trajektorie, cap 200. Brak strojenia gain=4 lub utożsamiania E−I z P50/N100.
> [Publiczne źródło dla pełnej siatki nie jest jeszcze zakwalifikowane](benchmarks/p12/PAIRED_BURST_DATASET_REVIEW_2026-09-23.md).
> Plan zamrożono przed obliczeniami. Pozytywny wynik miał pozwolić dopiero
> na osobny test z szumem i kwalifikację źródła.

> **Pary krótkich szumów, wykonane 2026-09-23:**
> [wynik](benchmarks/p12/paired_burst_v1/INTERPRETATION.md),
> [kontrole](benchmarks/p12/PAIRED_BURST_VALIDATION.md).
> Wpływ historii dla pięciu przerw wynosi 0,142% / 0,200% / 0,286% przy
> 67/70/73 dB; poniżej uprzedniego progu 1%. Decyzja:
> **`not_informative_for_current_nmm`**. Zatrzymano po 80 trajektoriach,
> bez symulacji drugiej realizacji. Cała odpowiedź NMM różni się od
> najlepszego liniowego przybliżenia o 3,25% / 4,68% / 6,76%; nie należy
> mylić tej różnicy z małym wpływem wcześniejszego bodźca. Przy 70 dB
> błąd przewidywania wpływu historii wynosi 0,192% odpowiedzi izolowanej.
> 201 dokładnych par replay, 11 zgodności z kontraktem produkcyjnym,
> zerowa różnica po wydłużeniu ciszy początkowej. 67 testów Python
> przeszło; check/build release oraz niezależny odczyt i 75 dopasowań
> również. Zachowano 440 wcześniejszych plików. Około 11,05 s bez
> kompilacji i 149,3 MiB cache. Nie zmieniono gain=4, kernela, holdoutów
> ani nie analizowano EEG. Ten projekt bodźców jest zamknięty dla obecnej
> konfiguracji. Przed kolejnym eksperymentem potrzebny osobny audyt
> przewidywanego mechanizmu i równań modelu; kolejnej siatki nie uruchamiać
> automatycznie. P-12/P-05C pozostają otwarte naukowo, bez promocji.

> **Audyt skali wejścia, 2026-09-23:** [interpretacja](benchmarks/p12/LENAIG_INPUT_SCALE_INTERPRETATION.md).
> Niezależna rekonstrukcja całej ścieżki audio → średnia obwiedni zgadza
> się z 72 wejściami Rust (maks. różnica 3,61e-16); brak wykrytej niezgodności
> przeliczeń. Wszystkie 48 kontroli skali +10 dB zaliczone. Mały napęd
> obejmuje wpływ amplitud WAV, odniesienia 85 dB i globalnej średniej
> 32 kanałów. Obwiednia jest stosunkiem amplitud, nie częstością wyładowań.
> Przy g60_flat pliki dają wirtualnie około 28 dB dla mruczenia i 69–71 dB
> dla tonu; nie są to poziomy zmierzone w badaniu. Kompresja w [1,9) s
> redukuje szczyty najwyżej o 4,66%. Potrzebne są jawny kontrakt jednostek
> i niezależna walidacja mapowania dźwięku na pobudzenie, przed strojeniem.
> Nie zwiększać gain tylko w celu zwycięstwa NMM. 306 testów Python,
> pełne odtworzenie i 279 wcześniejszych artefaktów zachowanych; zero nowych
> symulacji NMM/EEG, parametry i Rust bez zmian. Fizyczne źródło pozostaje
> `not_qualified`, holdout zamknięty, brak promocji.

## Purpose

This document separates three different questions that are currently mixed together in the NMM:

1. Is the software internally correct and reproducible?
2. Is the mathematical model self-consistent?
3. Is the model scientifically valid for assessing noise presets in humans?

The current answer is:

- Software quality: relatively strong.
- Mathematical consistency: mixed.
- Scientific validity for preset assessment: not yet sufficient for strong claims.

The NMM is best understood today as a **hybrid research simulator**:

- physiologically inspired auditory preprocessing,
- a neural-mass dynamical core,
- several hand-authored physiological heuristics,
- and a product-oriented scoring layer.

That can be useful for iterative design, but it is not yet a validated surrogate for human EEG or human behavioral benefit.

## Highest-Priority Findings

### F1. The model conflates acoustic carrier frequency with cortical EEG rhythm

**Status:** scientifically incorrect architecture.

The current tonotopic design maps low acoustic bands to slow neural rhythms and high acoustic bands to beta/gamma-capable models. In code, low carrier-frequency groups are assigned JR parameters tuned toward theta/alpha while upper carrier-frequency groups are assigned Wilson-Cowan oscillators tuned to faster rhythms.

**Why this is a problem**

- In auditory neuroscience, **carrier frequency** and **amplitude-modulation frequency** are separate stimulus dimensions.
- Tonotopy represents acoustic frequency content.
- ASSR / envelope tracking represent temporal modulation rate.
- A brown carrier can be modulated at 40 Hz; a bright carrier can be unmodulated. The carrier color does not by itself imply theta versus beta cortical rhythms.

**Current code surfaces**

- `src/brain_type.rs`: `tonotopic_params()`
- `src/neural/jansen_rit.rs`: `simulate_tonotopic()`

**Consequence**

The model can manufacture a strong causal story that is not justified:

- dark / low-frequency noise -> slow EEG rhythms,
- bright / high-frequency noise -> fast EEG rhythms.

That may be a useful engineering prior for product tuning, but it is not a validated neural mechanism.

**Fix direction**

Decouple:

- spectral carrier features,
- temporal envelope features,
- and latent state / arousal variables.

Carrier color should affect:

- cochlear excitation pattern,
- loudness / comfort / masking,
- possibly arousal priors after calibration.

Temporal modulation should drive:

- ASSR,
- envelope PLV,
- rhythm-specific cortical entrainment.

Do not let carrier band alone choose the cortical EEG rhythm family.

---

### F2. The scoring layer uses hand-authored normalized band fractions as if they were validated brain-state targets

**Status:** mathematically convenient, scientifically under-validated.

The goals in `src/scoring.rs` define exact ideal normalized fractions for delta/theta/alpha/beta/gamma plus FHN targets. Those target vectors are useful optimizer objectives, but they are not direct literature-derived human biomarkers.

**Why this is a problem**

- Relative band power can change because of aperiodic 1/f slope changes, not because the oscillation of interest changed.
- Canonical fixed frequency bands ignore individual alpha peak frequency and age-related shifts.
- Many goal labels are cognitive constructs, not one-to-one EEG signatures.
- Some goals are product constructs (`shield`, `flow`, `ignition`) without direct ground-truth EEG definitions.

**Current code surfaces**

- `src/scoring.rs`

**Consequence**

The optimizer is rewarded for matching the simulator's preferred spectral composition, not a verified human state.

**Fix direction**

- Add periodic / aperiodic spectral decomposition.
- Distinguish oscillatory peaks from aperiodic background.
- Replace universal hand-authored targets with calibrated empirical targets once human EEG exists.
- Keep current target vectors as `legacy_v1` heuristics until calibration data supports replacement.

---

### F3. The disturbance test is not the same model as standard evaluation

**Status:** implementation / mathematical correctness defect.

`disturb` claims to run the standard auditory-neural pipeline, but it currently:

- renders dry audio rather than canonical ear signals,
- normalizes each tonotopic band independently instead of globally,
- bypasses CET,
- bypasses ASSR,
- bypasses thalamic gating,
- bypasses habituation,
- bypasses stochastic JR.

**Current code surface**

- `src/disturb.rs`

**Consequence**

Disturbance resilience is measured on a different model than the one used for preset scoring. It cannot be interpreted as resilience of the canonical NMM.

**Fix direction**

Refactor disturbance analysis to reuse the canonical pipeline up to an explicit spike-injection hook. If an ablated disturbance mode is still useful, name it separately and make the feature flags explicit in output metadata.

---

### F4. The thalamic gate implements a useful heuristic, not a validated acoustic-to-arousal mechanism

**Status:** plausible engineering heuristic, not established science.

The current gate converts brightness, reverb, modulation speed, and movement into a scalar arousal value, then maps that to JR offset shifts.

**Why this is a problem**

- Thalamocortical literature supports state-dependent neuromodulation and burst/tonic mode changes.
- It does **not** establish the specific linear mapping:
  - brightness -> arousal,
  - reverb -> arousal,
  - movement -> arousal,
  - then arousal -> fixed `[100%, 70%, 20%, 0%]` band-offset shifts.
- The physiological gate changes the shape of the response, but it still inherits the same hand-authored acoustic arousal estimate.

**Current code surfaces**

- `src/auditory/thalamic_gate.rs`
- `src/auditory/physiological_thalamic_gate.rs`

**Consequence**

Large score differences between presets may partly reflect the model's priors rather than evidence that those acoustic properties actually induce the claimed brain state.

**Fix direction**

- Treat arousal as a latent variable, not a hard-coded truth.
- Keep the current heuristic behind `legacy_v1`.
- Calibrate any future acoustic-to-arousal mapping against psychophysiology and EEG data.
- Report sensitivity to arousal assumptions, not only a single scalar score.

---

### F5. The ADHD mechanism is overcommitted to stochastic resonance

**Status:** incomplete and now scientifically questionable as a primary explanation.

The current ADHD profile is built around hypoarousal, weaker inhibition, and stochastic resonance-like responsiveness to noise.

**Why this is a problem**

- A recent primary EEG study found that both pink noise and a pure tone changed aperiodic slope in adults with elevated ADHD traits, challenging the claim that random noise and stochastic resonance are required.
- The current model has no explicit aperiodic EEG component, so it cannot represent that mechanism even diagnostically.

**Current code surfaces**

- `src/brain_type.rs`
- `src/pipeline.rs`
- `src/scoring.rs`

**Consequence**

The model may reward presets for the wrong ADHD mechanism.

**Fix direction**

- Add aperiodic exponent / offset metrics.
- Treat stochastic resonance as one hypothesis, not the only explanatory mechanism.
- Calibrate ADHD-specific scoring only after EEG and behavioral validation.

---

### F6. The ASSR model does not separate response amplitude from temporal consistency

**Status:** incomplete mechanism.

The ASSR path is currently a scalar frequency-response curve applied to modulation amplitude. Johnson et al. (2024) found an important contribution of temporal consistency to the 40 Hz response in rats. This motivates separate amplitude and timing measurements; it is not a calibrated human transfer function or a universal explanation for every ASSR protocol.

**P-05 audit update, 2026-09-21:** The current scope is defined in
[P05_RENDERED_AUDIO_ASSR_PLAN.md](P05_RENDERED_AUDIO_ASSR_PLAN.md): first a
waveform-based response analyzer and matched controls (P-05A), then dynamic
Candidate integration (P-04/P-05B), then empirical evaluation (P-12/P-05C).
The heuristic jitter formula is an assumption, not a measured latency.
The historical fix direction below does not authorize an additional cortical
resonance filter on top of a dynamic model already representing that resonance.

**Current code surfaces**

- `src/auditory/assr.rs`
- `src/neural/performance.rs`

**Consequence**

The model can mis-estimate PLV and phase-locking quality, especially for `ignition`-style goals.

**Fix direction**

- Keep amplitude transfer,
- add a phase-jitter / latency-consistency transfer,
- expose both amplitude and phase metrics in diagnostics,
- do not let a high-amplitude 40 Hz response stand in for true entrainment.

---

### F7. The callosal coupling mechanism is defensible as a net-effect approximation, but the wording is scientifically overstated

**Status:** implementation can remain, documentation should be corrected.

Callosal projections are glutamatergic / excitatory, but can recruit local inhibitory interneurons and yield net suppression in target principal cells. Modeling a delayed inhibitory **net effect** is reasonable as a low-order approximation. Saying the corpus callosum is simply or primarily inhibitory is inaccurate.

**Current code surface**

- `src/neural/jansen_rit.rs`

**Fix direction**

- Keep net inhibitory coupling if it fits calibration.
- Rewrite the claim as:
  - excitatory callosal projections can preferentially recruit inhibitory interneurons,
  - therefore the current term is a reduced net-effect approximation.

---

### F8. Some sleep claims are stronger than the open-loop model can support

**Status:** overclaim risk.

The strongest causal sleep evidence for enhancing slow oscillations and memory comes from **closed-loop phase-locked** auditory stimulation during sleep. A preset-level open-loop model can assess:

- masking,
- comfort,
- perhaps sleep-onset friendliness,

but it cannot by itself validate:

- slow-wave enhancement,
- spindle coupling,
- memory consolidation benefit.

**Fix direction**

- Split "sleep onset" from "slow-wave enhancement".
- Keep open-loop preset assessment for sleep onset / comfort.
- Treat slow-wave enhancement as a future closed-loop system goal, not a preset score.

---

### F9. Documentation is not yet internally consistent

**Status:** low-effort correctness issue.

Examples:

- `src/neural/jansen_rit.rs` still documents slow GABA_B subtraction from EEG, while the implementation now uses gain modulation.
- `BRAIN_MODEL_GUIDE.md` describes `disturb` as part of the same canonical stack even though it is not.
- CLI `evaluate` defaults and `SimulationConfig::default()` differ in ASSR behavior, which is intentional but easy to misread.

**Fix direction**

Documentation cleanup should happen before deeper validation work so the team stops reasoning from stale mechanisms.

## What Is Currently Defensible

These parts are reasonable to keep:

- Global rather than per-band normalization in the canonical evaluation pipeline.
- Gammatone-style auditory front end as a practical cochlear approximation.
- Separate treatment of slow envelope tracking and faster modulation pathways.
- Explicit distinction between carrier PLV and envelope PLV.
- Use of a bilateral model and alpha-asymmetry diagnostics, provided claims stay modest.
- FHN as a secondary probe of excitability, provided it is treated as a model readout rather than a direct biomarker.
- Acoustic comfort / masking metrics as a separate branch from neural scoring.

## Remediation Strategy

### Stage 0 - Freeze and version the current model

**Goal:** preserve reproducibility before changing science.

Actions:

1. Introduce explicit `model_version = legacy_v1`.
2. Export every feature flag and every model parameter with each evaluation result.
3. Create golden outputs for representative presets across:
   - all goals,
   - all brain types,
   - short and long durations,
   - canonical and ablation configurations.
4. Keep current scores reproducible forever under `legacy_v1`.

Regression guard:

- All current scores remain bit-identical for `legacy_v1`.

### Stage 1 - Fix implementation parity and documentation

**Goal:** make every command mean what it says.

Actions:

1. Refactor `disturb` to share the canonical auditory and neural path.
2. If legacy disturbance behavior is still useful, expose it as `disturb --legacy-ablated`.
3. Correct GABA_B documentation to gain modulation.
4. Correct callosal wording to net-effect inhibition.
5. Make CLI/config default differences explicit in emitted metadata and docs.

Regression guard:

- `legacy_v1 evaluate` unchanged.
- New `disturb canonical` gets its own golden snapshots.

### Stage 2 - Add missing measurements before changing the model

**Goal:** measure more honestly before scoring differently.

Actions:

1. Add periodic / aperiodic decomposition to diagnostics.
2. Export:
   - aperiodic exponent,
   - aperiodic offset,
   - detected oscillatory peaks,
   - individual alpha peak proxy where applicable.
3. Add ASSR phase-consistency diagnostics separate from amplitude.
4. Add sensitivity reports for arousal assumptions.

Regression guard:

- Diagnostics only.
- No score changes yet.

### Stage 3 - Build `candidate_v2` with decoupled auditory dimensions

**Goal:** remove the carrier-color -> EEG-rhythm conflation.

Actions:

1. Preserve cochlear tonotopy for spectral analysis.
2. Route modulation-frequency information separately into cortical entrainment modules.
3. Make carrier color affect:
   - cochlear energy,
   - comfort,
   - masking,
   - calibrated arousal priors,
   not the oscillator family by construction.
4. Replace hardwired high-band Wilson-Cowan rhythm assignment with an explicit modulation-response path.

Regression guard:

- `legacy_v1` remains untouched.
- `candidate_v2` runs beside it and is compared on the same fixtures.

### Stage 4 - Rebuild the scoring layer from measurable quantities

**Goal:** stop treating hand-authored spectral fractions as ground truth.

Actions:

1. Keep legacy goals unchanged for backward compatibility.
2. Define candidate metrics using:
   - periodic peaks,
   - aperiodic slope,
   - PLV / envelope PLV,
   - comfort,
   - masking,
   - instability / recovery.
3. Split product goals from biological claims:
   - `sleep_onset` versus `slow_wave_enhancement`,
   - `masking` versus `focus`,
   - `40hz_response` versus `cognitive_activation`.
4. Refit goal weights only after empirical data exists.

Regression guard:

- New scores are namespaced, e.g. `legacy_score`, `candidate_score`.
- No silent replacement.

### Stage 5 - Calibrate with human data

**Goal:** turn the simulator from plausible to validated.

Minimum dataset:

- balanced set of presets spanning color, modulation, movement, reverb, and SPL,
- repeated sessions,
- EEG plus behavioral and subjective outcomes,
- enough participants to estimate between-subject variance,
- ADHD and non-ADHD cohorts if ADHD claims remain in scope.

Measurements:

- periodic and aperiodic EEG parameters,
- entrainment PLV,
- subjective comfort / irritation,
- masking efficacy,
- task performance where relevant,
- sleep outcomes only with a protocol appropriate to sleep claims.

Deliverables:

- calibration curves,
- uncertainty intervals,
- model selection results,
- explicit failure cases.

Regression guard:

- keep held-out validation sets,
- require prospective validation before promoting `candidate_v2`.

### Stage 6 - Promote only validated components

**Goal:** make the production model scientifically honest.

Promotion rule:

- A component becomes default only if it improves held-out prediction of human data without degrading acoustic-safety constraints.

Possible outcomes:

- Some legacy heuristics survive because they work empirically.
- Some are removed because they only helped the simulator imitate itself.
- Some goals remain product scores rather than neuroscience scores, and should be labeled that way.

## Practical Fix Order

If engineering time is limited, do the work in this exact order:

1. Canonicalize `disturb`.
2. Fix documentation drift.
3. Add model-versioned outputs and golden fixtures.
4. Add aperiodic metrics.
5. Add ASSR phase-consistency metrics.
6. Build `candidate_v2` with decoupled carrier and modulation pathways.
7. Split unsupported goal semantics.
8. Collect human validation data.
9. Refit scoring.
10. Promote only validated pieces.

## Acceptance Criteria for "Works for Assessing Noise Presets"

The NMM should not be considered scientifically ready until it can do all of the following:

1. Reproduce itself exactly under frozen versioned configs.
2. Use one canonical pipeline across evaluation modes.
3. Separate carrier color, temporal modulation, and latent arousal instead of conflating them.
4. Report periodic and aperiodic EEG structure separately.
5. Distinguish product goals from biological claims.
6. Predict held-out human EEG / behavioral data better than simpler baselines.
7. Quantify uncertainty rather than outputting a single authoritative score.

## Bottom Line

The current NMM is already useful for:

- structured preset exploration,
- ablation studies,
- hypothesis generation,
- product-facing sound design constraints.

It is **not yet scientifically strong enough** to claim that a high preset score means the preset will induce the intended human brain state. The highest-value repairs are:

1. remove the carrier-frequency -> EEG-rhythm conflation,
2. stop treating hand-authored normalized band fractions as validated biomarkers,
3. make disturbance testing use the same model as scoring,
4. add missing aperiodic and phase-consistency measurements,
5. then calibrate against real human data before promoting a new default model.
