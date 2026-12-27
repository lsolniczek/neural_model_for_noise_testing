# Wybór pierwszego celu fizjologicznego — 2026-09-23

**Decyzja:** krzywa odpowiedzi EEG w zależności od poziomu tonu AM około
40 Hz. Preferowane źródło: Van Eeckhoutte et al. 2018, kohorta 1 kHz.
Status `target_selected_data_pending`: publikacja jest dostępna,
dostęp do danych indywidualnych nie został potwierdzony. Żadne nowe EEG
ani tabele wyników indywidualnych nie zostały pobrane. Nie rozpoczęto
kalibracji. [Protokół](../../../P12_PHYSIOLOGICAL_CALIBRATION_PROTOCOL.md).

## Dlaczego ten cel

Dotychczas sprawdziliśmy poprawność obliczeń i powtarzalność. Nie mamy
jeszcze pomiaru, który uzasadniałby zmianę siły pobudzenia modelu.
Zależność od poziomu jednego bodźca ogranicza liczbę równocześnie zmienianych
rzeczy. Pozwala sprawdzić skalę i nasycenie, choć nie identyfikuje dynamiki
neuronów. Dlatego do porównania dodajemy statyczny kompresor z taką samą
liczbą dopasowywanych parametrów kształtu jak NMM.

## Źródła i kwalifikacja

| Źródło pierwotne | Przydatność | Decyzja na dziś |
| --- | --- | --- |
| [Van Eeckhoutte et al. 2018, Part I](https://pmc.ncbi.nlm.nih.gov/articles/PMC6196616/) | Dziewięć poziomów jednego tonu AM, skalibrowane słuchawki; zakres bliski modelowi korowemu | Preferowany cel. Brak potwierdzonego depozytu danych. Potrzebne epoki lub ich zespolone współczynniki, również dla odpowiedzi niewykrytych. |
| [Curtin, DOI 10.25917/TVW4-AM97](https://researchdata.edu.au/bimodal-eegfnirs-dataset-auditory-paradigms/4067385) | Metadane opisują 39 osób, cztery jednoczesne nośne i trzy poziomy intensywności | Obiecujący rezerwowy trop. Endpoint plików ponownie przekroczył timeout; nie potwierdzono częstości AM ani liczbowej kalibracji. `access_unverified`, nie „brak danych”. |
| [Guérit et al. 2017](https://doi.org/10.1121/1.5007757), [dane](https://zenodo.org/records/852303) | Dostępny rekord raw EEG i bodźców, lecz AM 88 Hz i zmiana faz nośnych | Nie wybieramy na pierwszy cel korowy. Przydatne potencjalnie dla osobnego testu odpowiedzi wysokoczęstotliwościowej. |
| [Encina-Llamas et al. 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC7997911/), [dane](https://zenodo.org/records/844834) | Udostępnione przetworzone EFR i DPOAE, badanie kompresji obwodowej słuchu | Dostępność tabel nie czyni ich kalibracją naszego modelu korowego. Nie pobierano tabel indywidualnych. |
| [Baker et al. 2020 / KV2TM](https://pmc.ncbi.nlm.nih.gov/articles/PMC7044261/), [repozytorium](https://osf.io/kv2tm/) | Istniejący pilot S1–S3 i różne głębokości AM | Zachowujemy jako wcześniejszy eksperyment. Brak przewagi NMM oraz ograniczenia odtwarzania poziomu już opisano; nie nazywamy ponownej analizy nowym niezależnym testem. |
| [Lenaig2026](https://zenodo.org/records/21156618) | Ton i złożone dźwięki; pożądany późniejszy test generalizacji | Nadal `not_qualified`: nieznane przypisanie poziomów/gainów odtwarzania i nakładanie uczestników. |

Nowy cel nie zastępuje Lenaig2026 wynikiem na prostym tonie. Po udanej
kalibracji potrzebny będzie oddzielny sprawdzian nowych nośnych, częstotliwości
modulacji i szumów. Tych wniosków nie wyprowadzimy z jednej krzywej poziomu.

## Zakres sprawdzenia dostępu

Przeczytano opis metod i odnośniki publikacji Leuven przez pełny tekst
Europe PMC. Sprawdzono wyszukiwanie po tytule/autorach, dane dodatkowe
oraz indeksowane zasoby KU Leuven RDR. Nie znaleziono potwierdzonego
publicznego pliku z danymi tej kohorty; jest to wynik ograniczonego
wyszukiwania, nie dowód nieistnienia danych. Dostępność liczb na wykresie
nie wystarcza do podziału osób, analizy szumu ani wiarygodnego testu.

Pobrano wyłącznie metadane rekordów i teksty metod. Surowe odpowiedzi
HTTP są w lokalnym cache `~/Library/Caches/nmm/p12_calibration_target_v1/`.
[source_receipts.json](source_receipts.json) zawiera URL, datę, liczbę
bajtów i SHA256; nie kopiuje całych publikacji do repozytorium.
Próba dostępu do `https://ddfe.curtin.edu.au/tvw4-am97/` zakończyła się
timeoutem po 20 s; sam rekord instytucji i metadane DOI były dostępne.

## Co można zrobić bez oczekiwania

Przygotować nowy mały test syntetyczny z protokołu: sprawdzić, czy zmiana
gain wpływa na kształt krzywej, czy tylko na jej skalę. Jeżeli tylko na skalę,
EEG w tym układzie nie wyznaczy gain i nie będziemy go na siłę stroić.
Ten test ma jasno oznaczone wirtualne poziomy i nie zastępuje danych ludzi.

[Projekt prośby do autorów](DATA_REQUEST_DRAFT.md) jest gotowy i niewysłany.
Otrzymanie kompletnych danych, a potem zamrożenie podziału uczestników,
jest warunkiem uruchomienia części empirycznej.
