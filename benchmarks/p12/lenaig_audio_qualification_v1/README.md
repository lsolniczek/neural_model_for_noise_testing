# Lenaig2026 — kwalifikacja źródła i oryginalnego audio

Status: **not_qualified** dla wiernego testu modeli. Kwalifikacja dostępności
plików i audyt audio zakończone; nie jest to walidacja NMM na EEG.

## Bramki

| Warunek | Spełniony | Dowód / brak |
| --- | --- | --- |
| EEG_paths_complete | TAK | 96 GDF dla 48 identyfikatorów × 2 runy w nagłówkach; poprawny układ EXP1/EXP2 bez dodatkowego korzenia. Nie oznacza QC EEG ani 48 różnych ludzi. |
| exact_audio_available | TAK | Cztery oryginalne WAV autorów, wskazane w przypisie pracy BIOSIGNALS, zweryfikowane względem przypiętego drzewa Git. Potwierdza dostępność plików, nie ich fizyczne odtworzenie. |
| stimulus_condition_mapping_verified | NIE | Znamy nazwy nośnych i opis zdarzeń w adapterze. Brak potwierdzonego manifestu łączącego te wersje WAV, zyski odtwarzania i powtórzenia z EXP1/EXP2 w wydaniu Zenodo; publikacja opisuje też eksport EDF, a archiwum zawiera GDF. |
| presentation_levels_reconstructable | NIE | Brak liczbowej kalibracji WAV → ciśnienie przy uchu oraz toru/wzmocnień dla poziomów. README wskazuje wyrównanie pod Shure SE215-K; 50/56 phon w pracy i 60/66 w rekordzie nie zastępują fizycznych dB SPL. |
| measurement_protocol_defined | NIE | Własny wspólny pomiar i podział dla dokładnie czterech nośnych wymagają osobnego zamrożenia. SNR autorów używa ciszy jako odniesienia; nie jest to automatycznie nasza spójna moc 40 Hz ani SNR z sąsiednich pasm. To praca metodyczna po naszej stronie. |

## Diagnostyka oryginalnych WAV

Wszystkie mają 10 s. Wartości poniżej dotyczą pierwszego kanału; pełne dane
są w `audio_audit.json`. dBFS opisuje plik cyfrowy, nie fizyczne dB SPL.
Udział energii i obwiednia dotyczą okna [1,9) s. Iloraz Hilberta jest
diagnostyką gotowego dźwięku, nie estymatorem indeksu AM dla dowolnej nośnej.

| Plik | Hz próbkowania | Kanały | RMS dBFS | Energia >8 kHz | Obwiednia 40 Hz / DC |
| --- | --- | --- | --- | --- | --- |
| stimulus_brownnoise.wav | 48000 | 2 | -45.403 | 2.6029% | 0.0803 |
| stimulus_catspurring.wav | 48000 | 2 | -52.062 | 0.1619% | 0.1006 |
| stimulus_cicadas.wav | 48000 | 2 | -35.579 | 5.0033% | 0.3213 |
| stimulus_sinusoid.wav | 48000 | 2 | -9.091 | 0.0000% | 1.0495 |

## Wynik i dalsze kroki

Wynik audytu WAV: cztery pliki PCM16, 48 kHz, stereo, po 10 s.
W każdym kanały L/R różnią się; dla cykad różnica cyfrowego RMS wynosi
około 4,15 dB. Może to odzwierciedlać osobną korekcję torów, a nie błąd
nagrania — wymaga wyjaśnienia przed zamianą stereo na wspólne wejście modelu.
Maksymalnie około 5,00% cyfrowej energii badanego okna leży powyżej 8 kHz
(cykady, kanał lewy); to nie jest jeszcze udział energii przy uchu.
Ton zawiera jedną próbkę równą dolnej granicy PCM16. Sam ten fakt nie
potwierdza przesterowania; nie poprawiano ani nie normalizowano plików.
Diagnostyka obwiedni gotowych nagrań nie zastępuje deklarowanego indeksu
modulacji, szczególnie dla szerokopasmowych nośnych po korekcji.

**Wniosek:** znaleźliśmy rzeczywiste EEG oraz oryginalne bodźce, w tym szum.
Brakuje informacji pozwalających przejść od pliku cyfrowego do dźwięku,
który docierał do ucha. Dostępny WAV zawiera korekcję pod konkretne słuchawki;
nie jest sam w sobie skalibrowanym zapisem ciśnienia. Nie znaleziono potrzebnych
liczb w sprawdzonym archiwum, repozytorium audio, publikacji BIOSIGNALS ani
metadanych HAL. Pełny tekst powiązanej pracy IEEE/HAL nie był dostępny przez
sprawdzony endpoint (strona ochronna); braków nie przedstawiamy jako dowodu,
że autorzy nigdy ich nie udostępnili.

Plan źródłowy był zapisany przed pełną lekturą. Jego określenie „48 osób,
dwie odrębne grupy” koryguje addendum: mamy 48 identyfikatorów, a publikacja
opisuje pięć osób w obu poziomach. Przed podziałem obejmującym oba eksperymenty
trzeba znać powiązania identyfikatorów. Alternatywa to kwalifikacja jednej grupy,
bez wniosków o zmianie poziomu u tej samej osoby.

Kolejność dalszej pracy:

1. Potwierdzić u autorów zgodność opublikowanych WAV z wydaniem Zenodo oraz
   uzyskać kalibrację odtwarzania. Preferowane są zmierzone przebiegi ciśnienia
   HATS dla każdego bodźca i poziomu lub charakterystyka toru wraz ze skalą
   amplitudy i rzeczywistymi ustawieniami. Projekt pytań jest gotowy.
2. Zamrozić wspólną miarę odpowiedzi i dokładne wejścia dla czterech nośnych
   AM40. Sprawdzić znaczenie energii poza 8 kHz po rekonstrukcji toru. Nie
   zmieniać modelu na podstawie samego cyfrowego widma. Gdy nie znamy mapy
   powtarzających się ludzi, ograniczyć projekt do jednej grupy. Dopasowywane
   miary/przekształcenia i wybór filtra wolno wyznaczać wyłącznie na treningu.
3. Przeprowadzić mały test rozróżnialności z replay, najwyżej 1500 symulacji,
   przy niezmienionych neuronach i progach ≥80/100 odzyskań oraz ≤20/100
   fałszywych wskazań NMM. Kryteria dotyczą sztucznego sprawdzianu, nie 80%
   pewności, że model opisuje człowieka. Siatka jednej częstotliwości może nie
   rozróżnić modeli; wynik wcześniejszych 36 warunków tego nie rozstrzyga.
4. Dopiero po przejściu testu zaplanować QC i pilotaż trzech osób development
   z tej kolekcji. Dla nieudanego testu zachować wynik i odrzucić ten projekt
   porównania; nie stroić NMM ani wybierać ludzi tak, żeby test zaczął przechodzić.

Nie potrzebujemy teraz nowych milionów symulacji. Najbardziej użytecznym
następnym działaniem jest uzupełnienie konkretnych metadanych dźwięku.

Źródła: [rekord EEG](https://zenodo.org/records/21156618),
[oryginalne audio i README](https://github.com/lenaiggueho/Supplementary-material-BIOSIGNALS/tree/017d44e63bab649d66768fdd145123328cb8b940),
[praca BIOSIGNALS](https://www.scitepress.org/Papers/2026/143375/143375.pdf),
[metadane pracy o kalibracji](https://hal.science/hal-05471975v1).
Instrukcja: [odtworzenie kwalifikacji](../LENAIG_QUALIFICATION_REPRODUCTION.md).


## Pochodzenie i granice kontroli

Z archiwum 2,273,362,229 B pobrano 397,621 B
w 98 zakresach HTTP. Sprawdzono CRC nagłówków,
SHA-256 zakresów i niezmienność opublikowanego rekordu przed/po odczycie.
Serwer nie podaje ETag. **Nie sprawdzono MD5 całego archiwum ani jakości EEG.**
WAV i README: 7,680,785 B, przypięty commit `017d44e63bab649d66768fdd145123328cb8b940`, Git blob SHA-1
i SHA-256 każdego pliku. Drzewo zawiera cztery WAV, README i dwa dokumenty
kwestionariuszy; brak w nim tabeli kalibracji lub kodu odtwarzania.

Początkowy katalog `lenaig_source_qualification_v1/archive_inventory.json`
ma `EEG_paths_complete=false`, ponieważ porównywał ścieżki z dodatkowym
korzeniem `EEG_24Chan_AudioStim/` oczekiwanym przez adapter. W rzeczywistym
archiwum ścieżki zaczynają się od `EXP1/` lub `EXP2/`. To różnica układu
katalogów, nie brak zapisów. Nowa ścisła normalizacja potwierdza komplet
96 GDF (48 identyfikatorów × 2 runy); oryginalny wynik pozostaje zachowany.

Ponowne odczytanie lokalnych nagłówków i WAV odtwarza katalog, diagnostykę
i decyzję. `verification.json` zapisuje wynik oraz hashe artefaktów.
Nie dekodowano EEG, nie wykonano symulacji NMM ani strojenia. Wcześniejsze
wyniki, modele i holdouty pozostają zachowane. Ocena nie jest w pełni ślepa:
przeczytano opublikowane wyniki zbiorcze autorów.

Plan: [kwalifikacja](../../../P12_LENAIG_SOURCE_QUALIFICATION_PLAN.md),
[uzupełnienie](../../../P12_LENAIG_AUDIO_QUALIFICATION_ADDENDUM.md).
Źródła i ich lokalne hashe: `qualification_evidence.json` oraz
`source_receipts.json`. Przygotowano [projekt pytań do autorów](AUTHOR_REQUEST_DRAFT.md);
wiadomość nie została wysłana.
