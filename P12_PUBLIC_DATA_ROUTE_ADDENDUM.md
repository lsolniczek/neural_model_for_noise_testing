# P-12: praca bez kontaktu z autorami

Data: 2026-09-23. Powód: użytkownik nie może wysłać prośby o dane.
Kontakt z autorami nie jest warunkiem kontynuowania projektu.

Ten dodatek określa aktualną kolejność prac. Zachowuje historyczny
[protokół kalibracji](P12_PHYSIOLOGICAL_CALIBRATION_PROTOCOL.md) i jego
pieczęć; nie zmienia brakujących danych w spełnione wymagania.

## Decyzja

Empiryczna kalibracja z kohorty Van Eeckhoutte 2018 przechodzi do
`deferred_source_unavailable`. Nie czekamy na wysłanie wiadomości i nie
wysyłamy jej w imieniu użytkownika. Projekt prośby pozostaje archiwalny.
Badanie nadal może być odniesieniem do projektowania eksperymentu.
Wykresy i średnie z publikacji nie zastąpią niezależnych danych osób.

Najbliższa praca to część syntetyczna protokołu: czy zmiana siły pobudzenia
NMM wpływa na kształt zależności od poziomu, czy tylko mnoży wynik.
To test możliwości kalibracji, bez dopasowania do człowieka. Wynik nie
zmienia automatycznie gain ani produkcyjnych ustawień.

## Kolejność i koszt

1. Wykonać najpierw czyste przebiegi dziewięciu gain i dziewięciu wirtualnych
   poziomów, z replay: **162 trajektorie jednego ucha**. Ta część jest już
   zawarta w dotychczasowym budżecie, a nie dodawana do niego.
2. Jeśli wszystkie krzywe po dopasowaniu skali różnią się o mniej niż 1%,
   zakończyć na `gain_not_identifiable`. Nie dokładać osób EEG ani zwiększać
   gain tylko po to, żeby NMM wyglądał inaczej niż filtr.
3. Jeśli test daje rozróżnialne kształty, wykonać pozostałe zaplanowane
   kontrole stabilności, szumu i poziomu. Nadal łącznie najwyżej **864**
   trajektorie planowane i twardy limit **1000** z ponownymi próbami.
4. Na podstawie wyniku zdecydować, czy dostępne dane mogą ograniczyć
   sprawdzany parametr. Sama rozróżnialność na siatce poziomów nie oznacza
   rozróżnialności na siatce głębokości modulacji KV2TM.

Oryginalny podział 12/7 osób, poziomy odłożone i kryteria empiryczne należą
do odłożonego badania Leuven. Nie przenosimy ich na inną kohortę.

## Co daje już dostępne EEG

Mamy lokalnie pobrane i sprawdzone dane trzech osób KV2TM oraz naprawione
przypisanie zdarzeń S3. Są dostępne wyniki dla różnych głębokości modulacji
i dwóch temp pulsowania. Mogą służyć do dalszej analizy rozwojowej tego,
jak zmienia się odpowiedź między warunkami.

To nie jest nowy test niezależny: znamy już wyniki S1–S3. Dotychczasowe
porównanie dało bardzo podobne błędy NMM i filtra; test odróżniania modeli
również nie przeszedł. [Zapisany wynik](benchmarks/p12/kv2tm_marker_repair_v1/INTERPRETATION.md).
Nie powtarzamy tego samego eksperymentu pod inną nazwą i nie otwieramy
S4–S12 bez nowego uzasadnionego projektu i zamrożonych predykcji.

Analiza względnych zmian może ograniczyć zależność od nieznanej skali
pomiaru EEG. **Nie usuwa niepewności poziomu dźwięku:** w modelu nieliniowym
poziom może zmieniać również kształt odpowiedzi. Dlatego nie nazywamy
takiej analizy dokładną kalibracją fizjologiczną siły wejścia.

## Dalsze źródła

Do aktywnego planu empirycznego dopuszczamy dane możliwe do pozyskania
samodzielnie, z wystarczającymi metadanymi. Nie wymagamy korespondencji.
Jeśli takich danych brakuje, wynik pozostaje ograniczeniem walidacji,
a rozwój części obliczeniowej może trwać dalej.

Nie zastępujemy badania korowego około 40 Hz łatwiej dostępnym pomiarem
innego zjawiska tylko ze względu na dostępność. Nie obniżamy kryteriów
po zobaczeniu wyników i nie deklarujemy przewagi NMM bez dowodów.
Lenaig2026 nadal `not_qualified`; P-12/P-05C otwarte naukowo.

W chwili zapisania tego dodatku: zero nowych symulacji, zero nowych
wyników EEG, brak zmiany parametrów modelu i otwarcia holdoutów.
