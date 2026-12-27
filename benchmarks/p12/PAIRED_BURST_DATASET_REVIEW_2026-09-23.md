# Pary dźwięków — naukowe uzasadnienie i przegląd dostępności

Data: 2026-09-23. Zakres: strony publikacji i publiczne metadane; bez
pobierania/dekodowania EEG, bez kontaktu z autorami. To przegląd celowany,
nie systematyczny dowód braku odpowiedniego zbioru w całej literaturze.

## Co wspiera pytanie

[Boutros i in. 2011, Mapping repetition suppression of the N100 evoked
response to the human cerebral cortex](https://pmc.ncbi.nlm.nih.gov/articles/PMC3079011/)
opisują odpowiedzi na pary identycznych dźwięków i osłabienie N100 przy
powtórzeniu. Praca uzasadnia badanie wpływu poprzedniego bodźca.
Nie potwierdza działania naszego kernela, przyjętej miary E−I ani
wartości progów testu komputerowego. Dostępny opis publikacji nie jest
zweryfikowanym pakietem surowych danych do samodzielnego pobrania.

Sama mniejsza druga odpowiedź nie wystarcza: ogon pierwszej może nakładać
się na drugą. W naszym planie są rzeczywiste warunki A-only, B-only,
A+B i cisza, pełne przebiegi oraz odniesienia liniowe na identycznych
wejściach po frontendzie. Progi i siatka są decyzjami inżynierskimi.

## Sprawdzone ścieżki do danych

| Źródło pierwotne | Co potwierdzono | Przydatność / ograniczenie |
| --- | --- | --- |
| [NIMH NDA, eksperyment EEG 536, kolekcja 2126](https://nda.nih.gov/experiment.html?collectionId=2126&id=536) | Publiczny opis par klików; wymienione pliki bodźca i kalibracji | Same metadane nie potwierdzają anonimowego dostępu do surowego EEG. Nie zakwalifikowano otwartego źródła dla naszych przerw. |
| [Blacker i McHail 2022, Effects of Acute Hypoxia on Early Visual and Auditory Evoked Potentials](https://www.frontiersin.org/journals/neuroscience/articles/10.3389/fnins.2022.846001/full) | Pary krótkich tonów, odstęp 500 ms; sekcja dostępności odsyła do autorów, bez wskazanego publicznego archiwum | Nie opieramy planu na korespondencji. Inna długość bodźca i jeden odstęp; nie odtwarza naszej krzywej przerw. |
| [Kozhemiako i in. 2022, NREM sleep and wake neurophysiology](https://elifesciences.org/articles/76211) oraz [deklarowane archiwum Dryad](https://doi.org/10.5061/dryad.j0zpc86h4) | Autorzy wskazują indywidualne pochodne miary EEG/ERP i dane demograficzne; w eksperymencie są pary klików przy 500 ms | Deklaracja dotyczy miar pochodnych, nie potwierdza pełnych przebiegów potrzebnych tutaj. Bez surowego EEG i siatki przerw nie kwalifikujemy do tego planu. |
| [A human EEG dataset to study cognitive flexibility during auditory discrimination under real-world distractors, Scientific Data 2026](https://www.nature.com/articles/s41597-026-07041-5), [wskazane OSF](https://osf.io/zx2up/) | Publikacja deklaruje EEG, bodźce i kod dla 27 osób; pary dźwięków 300–550 ms, cała para z przerwą 1200 ms | Potencjalne sąsiednie źródło. Długość przerwy współzmienna z czasami dźwięków, zadanie aktywne i dodatkowe dystraktory. Nie jest testem identycznych 50 ms szumów z niezależnie zmienianą przerwą. |

NDA opisuje formalną procedurę dostępu w
[instrukcji dostępu do współdzielonych danych](https://s3.amazonaws.com/nda.nih.gov/cms/prod/Accessing%2BShared%2BData%2BApr2024.pdf).
Nie wnioskujemy o dostępie do konkretnego pliku tylko z istnienia opisu
eksperymentu i nie rozpoczynamy procedury dostępu w imieniu użytkownika.

Ograniczenia odczytu: bezpośredni odczyt stron OSF/Dryad oraz niektórych
stron eLife nie powiódł się w narzędziu przeglądania. Informacje o tych
archiwach pochodzą z deklaracji publikacji. Dla eLife potwierdzono sekcję
dostępności także w indeksowanym
[PDF autorów](https://cdn.elifesciences.org/articles/76211/elife-76211-v1.pdf).
Nie twierdzimy, że zawartość wskazanych archiwów została pobrana, sprawdzona
hashami albo zakwalifikowana. Bezpośrednio odczytano m.in. stronę NDA
i sekcję dostępności Frontiers.

## Decyzja i następna bramka

Status: **`no_matching_open_raw_eeg_qualified`**.
Ograniczony test syntetyczny można wykonać niezależnie od źródła EEG.
Nie obiecujemy, że jego pozytywny wynik od razu pozwoli kalibrować na ludziach.

Przed testem empirycznym potrzebne są: samodzielnie dostępne przebiegi,
bodźce lub jednoznaczny generator, czasy A/B i definicja odstępu, poziom
i tor odtwarzania, znaczniki oraz dane pozwalające odróżnić warunki.
Należy również określić wspólny pomiar dla EEG i modelu, bez nazywania
E−I bezpośrednio P50/N100. Dopiero potem zamrażamy nowy protokół QC,
podział osób i test rozróżnialności faktycznych bodźców tego źródła.

Nie otwieramy istniejących holdoutów i nie używamy grupowych wykresów
publikacji jako zamiennika indywidualnych zapisów do walidacji.

[Plan implementacji i testów](../../P12_PAIRED_BURST_IMPLEMENTATION_PLAN.md).
