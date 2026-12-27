# P-12 / P-05C — walidacja komponentu ASSR

Data protokołu: 2026-09-21. Status: infrastruktura i audyt development wdrożone;
końcowy holdout i szersza walidacja pozostają otwarte.

## Zakres i kolejność

Wdrażamy fazy A/C rejestru: poprawne statystyki kalibracji, audyt źródła,
porównanie komponentu z prostymi modelami i raport rozwojowy. Zamknięty holdout
pozostaje do fazy D, po zamrożeniu modelu, scoringu i profili. Samo wdrożenie
narzędzi nie zamyka całego P-12 ani nie promuje Candidate.

1. Zamrozić protokół i podział uczestników **przed odczytaniem wyników EEG**.
2. Naprawić stare raporty: jedna agregacja wszystkich predykcji poza próbą,
   CI dla dokładnie tego samego estymatora i obserwacji, wspólne dane
   treningowe/testowe przy porównywaniu rodzin, walidacja podziałów.
3. Zastąpić średnią różnych cech wielowymiarową regresją ridge. Skalowanie
   wyłącznie na treningu; dobór kary w wewnętrznym CV po uczestnikach.
4. Zweryfikować pełne pliki ds005048 v1.0.1: hash annex, semantykę SET,
   rozmiar FDT, kolejność kanałów, częstotliwość próbkowania i zdarzenia.
   Analizować tylko część rozwojową; holdout można hashować bez analizy sygnału.
5. Odtworzyć opisany bodziec 5 kHz, 40 Hz, duty 4%, z jawną nieznaną skalą
   fizyczną i synchronizacją. Przepuścić rzeczywiste próbki przez frontend
   P-03/P-15 oraz WC z P-04. Dodać akustyczny i liniowy punkt odniesienia.
6. Ocenić te same próby EEG: primary SNR wokół 40 Hz, pomocnicza moc,
   faza względem markerów (nie absolutna latencja), pary bodziec–cisza.
   Jednostką niepewności jest uczestnik. Okna nie są niezależnymi próbami.
7. Zapisać predykcje poza próbą, błędy i sparowane CI różnic błędu między
   modelami. Dwa warunki mogą nie identyfikować mechanizmu: raportować tę
   nierozróżnialność, zamiast uznawać obecność 40 Hz za przewagę WC.
8. Dodać zamrożenie artefaktu i jednorazową ocenę holdoutu, ale nie uruchamiać
   jej w tej fazie. Nie zmieniać runtime, scoringu ani zamrożonego P-10.

## Protokół

Szczegóły maszynowe: [protocol.json](benchmarks/p12/protocol.json).
Fz wybrany z publikacji, przed oglądaniem wyników; Cz jest analizą pomocniczą.
Oba warunki mają to samo okno 2–18 s po markerze. Dane są już przetworzone
przez autorów; nie nakładamy drugiego ASR/ICA ani ręcznych progów w mikrovoltach,
bo TSV nie deklaruje jednostek. Odrzucamy wyłącznie niepoprawne/niekompletne
lub płaskie odcinki, z zapisem przyczyny. To ograniczona kontrola jakości.
Niepełne metadane grupy wykluczają sub-06 i sub-13 zgodnie z populacją analizy;
pozostałe 33 osoby dzielimy deterministycznie na 26 development i 7 holdout.

Poziom w rekonstrukcji jest referencją modelową, nie pomiarem głośności badania.
Parametry WC, arousal, poziom i filtr liniowy są stałe, nie dopasowane do EEG.
Kalibracja readoutu na treningu jest jawna, z osobnym modelem stałej średniej.
Nie przewidujemy indywidualnego efektu klinicznego z etykiety diagnozy.

Audyt metadanych przed analizą wyników ujawnił różnicę 0–1 próbki między
markerami SET i TSV u wszystkich 35 osób. W protokole zapisano tolerancję
1 próbki (4 ms) wyłącznie dla pomiaru mocy; okna wybiera TSV. Pomiary fazy
są niedostępne przy tej rozbieżności. Nie korygujemy jej dobieraniem opóźnienia
do EEG. To poprawka wynikająca z kontraktu źródła, przed odczytem outcome.

## Odbiór i testy

- Syntetyczne dane: odzyskanie wielowymiarowej zależności, skala z treningu,
  odporność na przeciek uczestników/duplikaty, poprawna agregacja nierównych
  foldów, CI oparte na uczestnikach i wspólnym zbiorze obserwacji.
- Syntetyczny SET/FDT: kanały, endian, liczba próbek, offset markera,
  błędny hash, brak pliku, rozbieżność metadanych i niepełna epoka.
- Znane sygnały: SNR, fazy zgodne/losowe, brak sztucznego mnożenia prób przez
  okna, różnica między kontrolą ciszy a niemodulowaną nośną.
- Prawdziwe dane: pełna kontrola integralności 35 zestawów źródłowych,
  raport development dla 26 zakwalifikowanych osób, zamknięty holdout 7 osób.
- Promocja wymaga osobnego, zamrożonego sprawdzianu i przewagi względem obu
  prostych modeli (sparowany 95% CI poprawy MAE w całości > 0), właściwego
  pokrycia bodźców i wiarygodnej synchronizacji. ds005048 sam tego nie spełnia.

## Podstawa metodyczna

- [Publikacja źródłowa ds005048](https://www.nature.com/articles/s41598-024-63727-z):
  wybór Fz, bodziec i ograniczenia populacji. Nie kopiujemy jej twierdzeń
  o korzyściach poznawczych do wyniku presetu.
- [Varoquaux 2018](https://pubmed.ncbi.nlm.nih.gov/28655633/): małe próby
  wymagają ostrożności i raportowania niepewności predykcji.
- [COBIDAS EEG/MEG](https://doi.org/10.1038/s41593-020-00709-0): jawne dane,
  preprocessing, protokół, provenance i granice wnioskowania.

## Wynik implementacji

Wykonano punkty 1–8 w zakresie faz A/C. Powstał [raport ds005048](benchmarks/p12/results/development.md)
na pełnych, zweryfikowanych źródłach, z analizą 26 osób development i bez
odczytywania wyników 7 osób holdoutu przez tę ścieżkę. Porównanie obejmuje
stałą średnią, akustykę, filtr liniowy i rzeczywistą dynamikę Candidate.
Wzrost 40 Hz względem ciszy nie przekłada się na przewagę Candidate: trzy
skalibrowane modele mają równoważne predykcje w tym dwuwarunkowym projekcie.
Faza jest niedostępna z powodu rozbieżności markerów.

Protokół zamrożono dla tego retrospektywnego przebiegu; nie oznacza to
prospektywnej prerejestracji. Pełny odbiór P-12, promocja i szersze pokrycie
P-05C wymagają dalszych danych oraz końcowego sprawdzianu fazy D.

## Uzupełnienie: pilotaż ASSR2

[Pilotaż trzech osób](benchmarks/p12/assr2_pilot/README.md) wykonano na osobnym,
zamrożonym protokole. Potwierdził możliwość odczytu 54 bloków, zgodność logów
i zboczy audio oraz opisową odpowiedź na różne tempa. Nie zamyka fazy odbioru:
brak indywidualnych poziomów, potrzeba kontroli artefaktów i niezweryfikowana
absolutna faza ograniczają wnioskowanie. Model sprawdzono tylko przy 20,48
i 40,96 Hz, w umownej skali; 81,92 Hz pozostaje poza jego zakresem.
fp05–fp07 przeznaczono na development, z wyłączeniem z przyszłego holdoutu.

[Plan kontroli jakości ASSR2](P12_ASSR2_QC_IMPLEMENTATION_PLAN.md) wdrożono
2026-09-22 na tych samych trzech osobach. [Raport QC](benchmarks/p12/assr2_qc_v1/README.md)
zawiera wspólne maski kanałów, przyczyny, trzy ustalone warianty progów,
pokrycie warunków i ponowny pomiar oryginalnych próbek. Wariant podstawowy
zachowuje 774/972 okna oraz 23/27 pełnych warunków; progi wpływają na pokrycie.
To odbiór narzędzia i opis danych development, bez zamknięcia P-12/P-05C.
