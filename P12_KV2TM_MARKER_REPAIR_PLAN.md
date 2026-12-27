# KV2TM: kwalifikacja znaczników S3 i domknięcie pilotażu

Zakres zatwierdzony przez użytkownika: wyjaśnić brakujące znaczniki, sprawdzić
poprawkę przez celowe uszkodzenie poprawnych danych, następnie dokończyć S3
i opisowe porównanie trzech osób, jeśli panel przejdzie dotychczasowe QC.

## Diagnoza źródła

S3/block3 ma 61 znaczników zamiast 63. Pozostałe cztery bloki tej osoby mają
trzy impulsy synchronizacji i 60 bodźców. SHA-256 całego archiwum odpowiada
zamrożonemu katalogowi. Wstępny audyt wyłącznie czasów daje offset względem
pozostałego impulsu −354.70/−203.26/−50.89 ms, zależnie od przypisania go
do pierwszego/drugiego/trzeciego impulsu w tabeli. Mediana czterech poprawnych
bloków wynosi −50.83 ms. Tylko trzeci impuls jest zgodny z tym odniesieniem.
Nie znamy przyczyny utraty dwóch impulsów w udostępnionym eksporcie.

## Jawna zmiana kontraktu

To poprawka po poznaniu wyników S1–S2 i po częściowym przetworzeniu S3 w v1,
nie nowe badanie ślepe. O kwalifikacji decydują wyłącznie czasy i znaczniki.
Reguła dotyczy tylko S3/block3 tego samego zweryfikowanego archiwum.
Nie tworzy brakujących próbek, znaczników ani prób bodźcowych.

1. Trzy pierwsze wiersze tabeli muszą być synchronizacją, kolejne 60 bodźcami.
2. Zachowany zapis musi mieć 61–63 pojedynczych, uporządkowanych impulsów.
   Zero zachowanych impulsów synchronizacji lub brak bodźca oznacza odmowę.
3. Rozpatrujemy wyłącznie podzbiory trzech impulsów synchronizacji. Wszystkie
   60 bodźców pozostaje w oryginalnej kolejności, bez przesuwania lub imputacji.
4. Minimum trzy inne poprawne bloki tej samej osoby ustalają medianę offsetu.
   Rozstęp ich offsetów musi wynosić najwyżej 5 ms. Nowy offset musi różnić
   się od mediany najwyżej o 5 ms. Próg jest oparty na dotychczasowej tolerancji
   reszt czasowych, nie na odpowiedzi EEG.
5. Nadal obowiązuje dryf najwyżej 1000 ppm, bezwzględny offset 250 ms,
   reszta dopasowania 5 ms, reszta synchronizacji 2 ms i odległość bodźców
   co najmniej 11 s. Czas i próbki EEG pozostają niezmienione.
6. Musi pozostać dokładnie jedno dopuszczalne przypisanie. Remis albo brak
   zgodnego przypisania zatrzymuje analizę. Nie wybieramy po prostu najlepszego.

## Testy przed ponowną analizą

- Syntetyczne przykłady wszystkich niepustych podzbiorów synchronizacji;
  nienaruszone próbki, etykiety i granice wszystkich 60 pomiarów.
- Usunięcie znacznika pierwszego, środkowego lub ostatniego bodźca, samego
  znacznika bodźca i mieszanego braku synchronizacji/bodźca: odmowa.
- Brak całej synchronizacji, dodatkowe/podwójne impulsy, błędny kod,
  niespójny zegar, niepewne odniesienie i wieloznaczne dopasowanie: odmowa.
- Na czterech poprawnych blokach S3: sześć wariantów usunięcia synchronizacji
  na blok (24 przypadki), wszystkie 60 pojedynczych usunięć bodźca i 60
  mieszanych usunięć na blok (480 odmów). Odniesienie wyliczane z pozostałych
  trzech bloków, bez testowanego bloku.
- Przypadek pełnej synchronizacji daje te same granice co czytnik v1.
- Integracja na małym sztucznym archiwum sprawdza rzeczywiste granice epok,
  niezmienione etykiety i zgodność cech po utracie impulsów synchronizacji.

## Wykonanie i odbiór

Nowe moduły i katalog `kv2tm_marker_repair_v1`, bez zmian zamrożonego kodu
ani artefaktów v1. Etapy: `audit`, `pilot`, `report`, `verify`.
Audyt zapisuje wszystkie hipotezy, odniesienie, celowe uszkodzenia danych
i pieczęć kodu oraz źródła przed nowym obliczaniem EEG.
S1–S2 i przewidywania modeli są kopiowane bitowo z v1; ponownie analizujemy S3.
Nie zmieniamy bodźców, seedów, parametrów NMM, miary, ROI, progów QC,
minimalnej liczby prób, wymagania trzech osób ani sposobu walidacji.
Nowy wynik ma nadal charakter development i opisowy: słaba rozróżnialność
modeli pozostaje ograniczeniem niezależnym od znaczników.

Weryfikacja obejmuje hashe starych i nowych artefaktów, wszystkie trzy źródła,
zgodność S1–S2 z v1, powtórną agregację EEG i porównania, oraz osobne ponowne
przetworzenie pełnego S3 od surowego archiwum. S4–S12 i holdouty pozostają
nieanalizowane. Jeśli mapowanie lub QC nie przejdą, zapisujemy ograniczenie
bez zmiany progów i bez dobierania innej osoby.
