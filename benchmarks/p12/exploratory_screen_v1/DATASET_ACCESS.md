# Sprawdzenie dostępu do OSF KV2TM

2026-09-22. Uzupełnienie wcześniejszej [kwalifikacji publikacji](../EXPLORATORY_DATASET_REVIEW_2026-09-22.md).
Sprawdzono metadane i kod, bez pobierania nowych zapisów EEG lub wyników osób.

Publiczne API projektu [KV2TM](https://api.osf.io/v2/nodes/kv2tm/)
oraz jego komponentów działa. Odczytano wszystkie strony
[katalogu EEG](https://api.osf.io/v2/nodes/rcv4w/files/osfstorage/):
12 archiwów `S1.tar`–`S12.tar`, łącznie 17 432 586 240 bajtów, czyli
17,43 GB (16,24 GiB). Każde archiwum ma około 1,39–1,51 GB.
Katalog zawiera także skrypty konwersji i nagłówek metadanych. API deklaruje
[CC BY 4.0](https://api.osf.io/v2/licenses/563c1cf88c5e4a3877f9e96a/).
Pełna lista nazw, rozmiarów, adresów i sum kontrolnych zwróconych przez API
jest w [dataset_inventory.json](dataset_inventory.json).

Pobrano trzy niewielkie skrypty i porównano ich SHA-256 z API; nie uruchamiano
ich. Odczyt kodu wskazuje następujący kontrakt do sprawdzenia na plikach:

| Skrypt autorów | Ustalenie z kodu |
| --- | --- |
| [d_EEG2CSV.m](https://osf.io/download/5ncqr/) | Konwersja ANT EEProbe `.cnt` do `.csv.gz`; kolumny czasu, znacznika i elektrod |
| [d_EEGheader.m](https://osf.io/download/47xvw/) | Metadane 1000 Hz i 64 elektrod; same znaczniki binarne nie wystarczają do przypisania warunku |
| [Fig45analyseEEG.R](https://osf.io/download/z5vwy/) | Kod wymaga dodatkowego `S<n>triggertimes.csv`, wiąże warunek i poziom z blokiem; pobiera 10 s po pierwszej sekundzie i uśrednia zespolone widma |

To ustalenia z kodu, a nie potwierdzenie zawartości archiwów. Nie zweryfikowano
jeszcze obecności i kompletności tabel znaczników ani zgodności jednostek
czasu i amplitudy z eksportem. W skrypcie konwersji warto sprawdzić
porównanie `EEG.times` z `EEG.event.latency`, zamiast zakładać zgodność
znaczników bez kontroli. Analiza bloków wymaga także jawnej kolejności plików.
Nie pobrano `SNRdata.csv`, `binauralSSVEPdata.RData` ani archiwów uczestników.

## Warunki przed użyciem EEG — nasza ocena

1. Ustalić, gdzie w archiwach są tabele warunków, i sprawdzić ich zgodność
   z blokami, znacznikami oraz czasem. Zarejestrować sprawdzenie jednostek.
2. Odtworzyć dokładne bodźce i pomiar źródłowy w osobnej rewizji symulacji.
   Nie przenosić normalizacji RMS ani siatki częstotliwości obecnego panelu.
3. Uzasadnić, które warunki NMM potrafi opisać. Warunek określany w publikacji
   jako monauralny zawiera niemodulowaną nośną w drugim uchu; nie jest to
   cisza w drugim uchu. Nasza ścieżka jednego ucha nie zapewnia automatycznie
   modelu całej odpowiedzi obu uszu. [Baker i in., 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7044261/).
4. Przed odczytem indywidualnych odpowiedzi ustalić osoby development,
   mierzoną cechę, kontrolę jakości i podział danych. Wykonać mały sprawdzian
   rozróżnialności modeli dla dokładnych warunków. Jeśli ich nie rozróżnia,
   nie rozszerzać pobierania dla takiego rankingu.

**Status: dostęp do metadanych i kodu potwierdzony; przydatność EEG warunkowa.**
To obecnie praktyczny trop do sprawdzenia krzywej głębokości modulacji,
nie gotowy zamiennik całego panelu 12 dźwięków. Czytane publikacje ujawniają
wyniki zbiorcze; nie deklarujemy ślepoty wobec opublikowanych efektów.

Strona OSF odrzucała narzędzie web, natomiast odczyt publicznego API przez
HTTPS działał bez logowania. Serwer alternatywnego zbioru Curtin ponownie
nie odpowiedział w przyjętym limicie 12 s; nie przesądza to o braku danych.
