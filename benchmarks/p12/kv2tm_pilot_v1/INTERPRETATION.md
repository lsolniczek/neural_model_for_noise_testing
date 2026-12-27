# Co dał nam pilotaż KV2TM

Uruchomiliśmy cały zaplanowany proces i uzyskaliśmy komplet pomiarów dla
dwóch osób. Trzecią zatrzymał problem ze znacznikami w źródle. Wynik tego
etapu jest opisowy; nie wykonaliśmy wymaganego porównania modeli na trzech
osobach i nie dostrajaliśmy parametrów neuronów NMM.

## Co działa

Pobraliśmy i sprawdziliśmy pełne archiwa S1–S3, odtworzyliśmy dźwięki autorów
i zapisaliśmy przewidywania modeli przed obliczaniem odpowiedzi EEG.
S1 i S2 mają po dziesięć kompletnych głównych warunków: dwa tempa pulsowania
razy pięć głębokości modulacji. Po dodatkowej kontroli jakości zostało
266/300 prób u S1 i 280/300 u S2. Wszystkie 600 prób tych osób przeszło
podstawową kontrolę techniczną; nie oznacza to braku wszystkich artefaktów.

![Opisowe pomiary EEG](EEG_descriptive.png)

Silniej pulsujący dźwięk często daje większą zmierzoną odpowiedź, ale krzywe
różnią się pomiędzy osobami i nie rosną równo w każdym punkcie. Dodatkowe
odrzucanie skoków amplitudy zmienia główną cechę najwyżej o około 1,92 dB
w tych dwudziestu warunkach. To opis wrażliwości pomiaru, nie dowód, że jedna
wersja kontroli jakości jest naukowo poprawna.

## Dwa osobne ograniczenia

**Same bodźce słabo rozróżniają NMM od prostszych modeli.** Najpierw sprawdziliśmy
to na sztucznych danych, których pochodzenie znamy. Wynik przy ustalonym szumie
0,3 i stu eksperymentach na każde źródło:

| Założony poziom | Rozpoznany NMM: pierwsze / niezależne losowania | Najwięcej błędnych wskazań NMM dla prostego źródła |
| --- | ---: | ---: |
| 77 dB | 38 / 45 na 100 | 50 na 100 |
| 80 dB — główny | 39 / 45 na 100 | 46 na 100 |
| 83 dB | 43 / 44 na 100 | 49 na 100 |

Wymagaliśmy przynajmniej 80 poprawnych rozpoznań NMM i najwyżej 20 błędnych
wskazań NMM dla każdego prostego źródła. Żaden poziom nie spełnia obu zasad.
Nie obniżyliśmy progu po zobaczeniu wyniku. Te liczby nie są procentem
wiarygodności modelu na ludziach.

**S3 ma niezgodność znaczników.** W trzecim bloku zapis EEG zawiera 61
znaczników, a tabela bodźców 63 zdarzenia. Pełny plik ma prawidłowy SHA-256,
więc nie jest to ucięte pobranie. Odstępy sugerują brak dwóch początkowych
impulsów synchronizacji, lecz w tej rewizji nie odtwarzamy brakujących zdarzeń
ani nie przesuwamy przypisań. Zamrożony kontrakt wymaga zgodności wszystkich
znaczników. [Audyt źródła](S3_source_failure_audit.json) zachowuje dowody.
Nie zastąpiliśmy tej osoby inną i nie obniżyliśmy wymaganej liczby osób.

## Co dalej

Najbliższy mały krok techniczny to rozstrzygnąć mapowanie brakujących
znaczników S3 wyłącznie na podstawie czasów i dokumentacji źródła, bez użycia
siły odpowiedzi EEG. Ewentualna poprawka wymaga nowej, jawnie opisanej rewizji;
wyniki tej pozostają zachowane. Nie zakładamy, że źródło jest nienaprawialne.

Jednocześnie samo odzyskanie S3 nie naprawi słabej rozróżnialności modeli.
Przed strojeniem NMM potrzebujemy zestawu bodźców, przy którym jego przewidywania
wyraźniej różnią się od prostego filtra. Weryfikujemy to najpierw komputerowo.
Ten pilotaż nie uzasadnia jeszcze wyboru NMM, filtra ani zmiany scoringu presetów.
Pozostałe osoby S4–S12 i wcześniejsze dane odłożone do końcowego testu pozostają
nieanalizowane. P-12/P-05C nadal nie mają końcowego odbioru naukowego.

## Sprawdzenie wykonania

190 testów Python, w tym 27 nowych, oraz trzy testy mostu Rust przeszły.
Osobne wykonanie odtworzyło bitowo 759 przebiegów modeli, ich cechy i wyniki
sprawdzianu rozróżnialności. Zachowano 150 wcześniejszych artefaktów.
Pomiary EEG i status porównania są odtwarzane z zapisanych współczynników,
a źródła, kod i wszystkie etapy sprawdzane sumami kontrolnymi.

[Weryfikacja](verification.json) · [testy](test_validation.json) ·
[powtórzenie symulacji](replay_verification.json) · [protokół](protocol.json) ·
[instrukcja odtworzenia](../KV2TM_REPRODUCTION.md) · [pierwotny raport](README.md).

Korekta prezentacji: wykres powyżej pokazuje wyłącznie EEG. Pierwotny,
zachowany raport ma ogólny nagłówek o predykcjach, mimo braku pełnego panelu.
Ten dodatek poprawia opis wykresu, bez zmiany pomiarów, zasad ani wyników.
