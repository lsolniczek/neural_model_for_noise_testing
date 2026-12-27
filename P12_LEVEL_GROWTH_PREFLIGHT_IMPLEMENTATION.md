# Wykonanie syntetycznej części P-12 — 2026-09-23

Realizuje [ścieżkę bez kontaktu z autorami](P12_PUBLIC_DATA_ROUTE_ADDENDUM.md)
i część syntetyczną [protokołu](P12_PHYSIOLOGICAL_CALIBRATION_PROTOCOL.md).
Dokument, kod i dokładny protokół JSON zostaną zapieczętowane przed
pierwszą symulacją. Nie zmieniamy źródeł produkcyjnych ani wcześniejszych
pieczęci. Nie otwieramy EEG i nie wybieramy nowego gain produkcyjnego.

## Kolejność

1. Clean: 9 gain × 9 poziomów × 2 wykonania = 162 trajektorie.
2. Porównanie z produkcją: dla 60 dB, gain=4 i clean wywołanie istniejącego
   kontraktu obu uszu; lewy przebieg ma być identyczny z przebiegiem siatki.
   **Dwie dodatkowe trajektorie** z rezerwy limitu 1000. Nie ukrywamy
   kosztu drugiego ucha. Kontrolę wykonujemy raz i porównujemy z oboma
   już zapisanymi wykonaniami siatki.
3. Obliczyć moc na 39,0625 Hz i wszystkie uporządkowane pary krzywych gain,
   po analitycznym dopasowaniu jednej skali, według wzoru z protokołu.
   Maksymalna różnica <1% kończy eksperyment na `gain_not_identifiable`.
4. Przy przejściu: kontrola długości (54), OU (324), poziomu ±3 dB (324),
   wszystkie z replay. Niezgodność steady state >1% zatrzymuje dalsze kroki.
   Łącznie planowane do 864 trajektorii siatki + 2 kontrolne = **866**;
   twardy wspólny limit **1000** obejmuje nieudane próby.

Rezerwujemy koszt wywołania bridge przed uruchomieniem. Nieudane wywołanie
zachowuje cały zarezerwowany koszt; raport nie nazywa go ukończonym. Bilet
wywołania jest jednokrotny, przypisany do protokołu, fazy i katalogu wyniku.
Istniejących eksperymentów nie nadpisujemy. Limit 15 min dotyczy wszystkich
wywołań symulacji łącznie, bez kompilacji; cache do 2 GiB. Pełny ustalony
zestaw plików ma konserwatywny limit rozmiaru poniżej tej pojemności.

## Bodźce i pomiar

Nośna 1000 Hz, AM 100% przy 39,0625 Hz; 48 kHz; wirtualny profil 80 dB
dla −20 dBFS RMS, płaski w paśmie modelu. Dziewięć poziomów 40…80 co 5 dB.
Gain `4*2^(k/2)`, k=−4…4. Rampy raised-cosine po 10 ms. Skala syntetycznego
tonu ustalona z pełnego RMS nominalnego sygnału 10,24 s po rampach.
Sygnał 20,48 s używa tej samej amplitudy, bez nowej normalizacji: stały
fragment i początek są identyczne z krótkim sygnałem. Drobna różnica RMS
całego dłuższego pliku jest raportowana; tolerancja poziomu nadal 0,1 dB.
To definiowanie kontrolowanego bodźca, nie normalizacja wejścia neuronów.

Kanały FIR 1 kHz, dodatnia część i średnia 32 kanałów jak w produkcji.
Normal/median, arousal 0,5. Nowy bridge wywołuje publiczny kernel monauralny,
zmieniając wyłącznie input_gain w jawnych parametrach offline. Oryginalny
snapshot i faktycznie użyte parametry są zapisane osobno. Nigdy nie
przedstawiamy zmienionych parametrów jako ważnego snapshotu produkcyjnego.
Clean=0, OU=0,015; seed 2026092302 i domeny/replica/ucho jak w protokole.

Python niezależnie sprawdza audio, średnią kanałów, E−I, zakresy stanów,
parametry i strumienie seed, poziomy oraz każdy zapisany przebieg replay.
Pomiar podstawowy [1,024;9,216), późny [11,264;19,456), czyli 320 okresów.
Wszystkie decyzje o kształcie wykorzystują moc, nie amplitudę. Kontrola
steady state wykorzystuje amplitudę, zgodnie z protokołem.

## Testy i wynik

Testy jednostkowe niezależnie sprawdzają: skalowanie bez zmiany kształtu,
znaną różnicę krzywych, granicę 1%, zera/NaN i błędne wymiary; pomiar tonu
o znanej amplitudzie i zgodność z FFT; niezmieniony początek dłuższego
bodźca; koszty faz, blokadę nadpisania i limit budżetu; odrzucenie zmiany
protokołu lub hasha. Testy matematyki nie wykonują trajektorii neuronów.
Kontrola zgodności produkcyjnej jest częścią policzonego eksperymentu.

Wynik zawiera tabelę mocy, macierz różnic kształtu, wykres, decyzję o
zatrzymaniu/kontynuacji, kontrolę stabilności, czułość na OU/poziom,
liczbę faktycznie ukończonych i zarezerwowanych trajektorii, czas,
metadane środowiska, hashe źródeł i instrukcję odtworzenia. Próg przejścia
testu kształtu nie oznacza identyfikowalności parametru w EEG ani przewagi
NMM nad filtrem. Wynik może wskazać, że dostępny eksperyment EEG nadal
nie pozwala na kalibrację, nawet po zaliczeniu testu komputerowego.
