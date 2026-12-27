# EEG dla małego testu użyteczności — aktualizacja 2026-09-22

Zakres: publikacje, dokumentacja i publiczne katalogi plików. Nie pobierano
nowych sygnałów EEG ani wyników indywidualnych. Przeczytane publikacje
zawierają także znane wyniki zbiorcze, więc nie deklarujemy niewiedzy o nich.

## Najbardziej obiecujący nowy trop: OSF KV2TM

[Baker i in., 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7044261/)
opisują EEG 12 dorosłych: nośna 1 kHz, modulacja 35/40 Hz, pięć głębokości
6,25–100%, sześć konfiguracji między uszami, 11 s prezentacji i 10 powtórzeń.
Podają 80 dB SPL. Autorzy nie wyrównywali energii przy zmianie modulacji.
Ich pomiar wykorzystuje 10 s po usunięciu pierwszej sekundy, uśrednianie
zespolone i amplitudowy SNR. Nie można utożsamić go z naszym PSD/SNR.

Publikacja odsyła do [projektu OSF](https://osf.io/kv2tm/).
API projektu odpowiada i deklaruje CC BY 4.0. Zweryfikowano publiczny
[katalog surowego EEG](https://api.osf.io/v2/nodes/rcv4w/files/osfstorage/)
z archiwami TAR poszczególnych osób oraz komponent
[skryptów EEG](https://osf.io/2xb65/). Pusta lista plików w głównym węźle
nie oznacza braku danych: znajdują się w komponentach. Przeglądarka serwera
OSF odrzuciła odczyt narzędzia web, ale publiczne API działało przez HTTPS.

**Decyzja:** priorytet do kwalifikacji małego testu krzywej odpowiedzi na
głębokość modulacji. Przydatność wymaga sprawdzenia archiwów, markerów,
rekonstrukcji audio i wyboru warunków. Interakcje między uszami wymagają
osobnego uzasadnienia; model jednego ucha nie waliduje ich automatycznie.

### Zgodność z obecnym panelem symulacji — nasza ocena

| Element | Obecny ekran komputerowy | Konsekwencja dla OSF |
| --- | --- | --- |
| Głębokość | 25%, 100% | Zbiór zawiera te wartości i dodatkowe punkty |
| Tempo | sześć wartości na siatce 6,25 s | Potrzebna rekonstrukcja dokładnych 35/40 Hz |
| Nośna | 500 Hz | Trzeba użyć 1000 Hz |
| Poziom | stały RMS, wirtualna kalibracja | Trzeba odtworzyć rzeczywistą zasadę generowania |
| Czas i estymator | 15 s; dwa okna 6,25 s | Potrzebna nowa jawna rewizja okien dla krótszego bodźca |
| Uszy | jedna ścieżka modelu | Najpierw kwalifikacja najprostszych warunków |

To nie jest gotowy odpowiednik 12 obecnych bodźców. Przed analizą osób
trzeba ponownie wykonać mały test modeli dla dokładnych warunków źródła.
Nie wolno zaokrąglać częstotliwości ani łączyć wyników tego badania z ASSR2
jako jednego eksperymentu. Nazwy plików nie potwierdzają kompletności EEG.

## Pozostałe sprawdzone źródła

| Źródło pierwotne | Ustalenie | Decyzja |
| --- | --- | --- |
| [ASSR2](https://doi.org/10.17045/sthlmuni.12582002.v1) | Dwa tempa w obecnym zakresie modelu, jedna głębokość; audyt i pilotaż już w repo | Zachować jako test techniczny; nie rozszerzać kohorty dla tego samego rankingu |
| [Curtin](https://doi.org/10.25917/TVW4-AM97) | Rekord opisuje zróżnicowane poziomy; serwer plików ponownie nie odpowiedział w limicie czasu | Dostęp i dokładne tempa nadal niepotwierdzone |
| [Network resonance, 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11263589/) | Bogatsze tempa, ale dane szczurów; dostęp na prośbę | Nie zastępuje walidacji na ludziach |
| [Wang i in., 2021](https://www.nature.com/articles/s41598-021-81232-5) | Złożone bodźce i wiele składowych; deklaracja dostępności odsyła do skryptów metody | Nie potwierdzono gotowego otwartego EEG odpowiadającego panelowi |
| [Guérit i in., Zenodo](https://zenodo.org/records/852303) | Nagrania i skalibrowane bodźce; 88 Hz według publikacji powiązanej | Poza obecnym zakresem; duże archiwum nie rozwiązuje bieżącego problemu |

Nie znaleziono i nie potwierdzono otwartego zbioru dokładnie odpowiadającego
całemu panelowi sześciu temp × dwie głębokości. To ograniczony przegląd,
nie twierdzenie, że taki zbiór nigdzie nie istnieje. Najbardziej praktyczny
kierunek to dopasowanie kolejnej rewizji symulacji do warunków OSF po
sprawdzeniu siły rozróżniania modeli w bieżącym eksperymencie.

Rekomendacja nie upoważnia narzędzia do kontaktowania autorów, otwierania
zamrożonego holdoutu ani uznania danych za zwalidowane. Niezależna ocena
przygotowanej paczki QC ASSR2 pozostaje osobnym, otwartym zadaniem.
