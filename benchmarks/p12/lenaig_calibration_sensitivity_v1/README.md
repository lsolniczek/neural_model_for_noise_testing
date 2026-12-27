# Lenaig2026 — wrażliwość na założenia kalibracji

Nie uzyskano odpornego rozpoznawania NMM. Nawet znajomość profilu nie zapewnia przejścia kryteriów w całej siatce.

**To wynik testu komputerowego. Fizyczna kalibracja i źródłowe porównanie
z EEG nadal nie są zakwalifikowane.** Użyto czterech oryginalnych WAV,
bez analizy ludzkiego EEG, zmian neuronów i dopasowywania toru do wyników EEG.

## Wyniki wszystkich zadanych wariantów

Każda liczba to wynik na 100 sztucznych eksperymentów przy SD szumu 0,3.
Kolejność w komórkach: development / confirmation. Wymagane ≥80 poprawnych
NMM i ≤20 fałszywych NMM z każdego prostego źródła, w obu fazach, bez
przekroczeń limitu napędu. `fixed_reference` używa zawsze przewidywań
60/flat, a `matched_profile` zakłada znajomość testowanego profilu.

| Tryb | Profil | Poprawne NMM /100 | Najwięcej fałszywych NMM /100 | Obie fazy przeszły |
| --- | --- | --- | --- | --- |
| fixed_reference | g50_flat | 55 / 14 | 46 / 47 | NIE |
| fixed_reference | g50_bass | 55 / 2 | 70 / 75 | NIE |
| fixed_reference | g50_treble | 55 / 47 | 20 / 20 | NIE |
| fixed_reference | g60_flat | 64 / 60 | 46 / 47 | NIE |
| fixed_reference | g60_bass | 42 / 34 | 70 / 75 | NIE |
| fixed_reference | g60_treble | 62 / 72 | 20 / 20 | NIE |
| fixed_reference | g70_flat | 58 / 70 | 46 / 47 | NIE |
| fixed_reference | g70_bass | 63 / 74 | 70 / 75 | NIE |
| fixed_reference | g70_treble | 31 / 47 | 20 / 20 | NIE |
| matched_profile | g50_flat | 26 / 1 | 38 / 38 | NIE |
| matched_profile | g50_bass | 24 / 0 | 42 / 38 | NIE |
| matched_profile | g50_treble | 27 / 13 | 41 / 41 | NIE |
| matched_profile | g60_flat | 64 / 60 | 46 / 47 | NIE |
| matched_profile | g60_bass | 54 / 40 | 48 / 48 | NIE |
| matched_profile | g60_treble | 89 / 96 | 48 / 52 | NIE |
| matched_profile | g70_flat | 67 / 83 | 46 / 51 | NIE |
| matched_profile | g70_bass | 69 / 83 | 50 / 48 | NIE |
| matched_profile | g70_treble | 70 / 83 | 47 / 52 | NIE |

`g50/g60/g70` oznacza wirtualny poziom dla sygnału odniesienia −20 dBFS
przy 1 kHz. Nie oznacza poziomu każdego z plików ani poziomów eksperymentu.
`flat/bass/treble` to neutralna charakterystyka lub odchylenia ±6 dB na
krańcach 50/8000 Hz, zakotwiczone w 0 dB przy 1 kHz. To dziewięć założeń
testowych; nie znamy prawdopodobieństwa ich zgodności z torem autorów.

Pełne macierze pomyłek, remisy, wszystkie SD (0/0,1/0,3/0,6), przedziały
Wilsona 95% i podobieństwo czystego NMM do obwiedni są w `model_design.json`.
`model_features.json` zawiera cechy obu uszu, poziomy wirtualne i kontrolę
napędu. Remisy nie liczą się jako rozpoznanie NMM. 80/100 nie oznacza
80% pewności, że model opisuje człowieka.

## Co sprawdziliśmy

Zachowano cyfrowe proporcje czterech nagrań i kanały stereo. Każde ucho
symulowano osobno; uśredniano moc L/R po spójnym uśrednieniu replik przy
40 Hz w [1,9) s. To proxy modelowe, nie miara autorów odnoszona do ciszy.
Porównano stałą, obwiednię, 22 warianty filtrów i NMM. Dopasowanie skali,
przesunięcia i wybór filtra używają tylko treningowych osób/nośnych.

Jedna częstotliwość utrudnia odróżnienie filtrów od obwiedni: stałe
wzmocnienie filtra może zostać pochłonięte przez skalę pomiaru. Dziewięciu
profili nie łączono w dodatkowe bodźce jednej osoby. Confirmation zmienia
szum neuronalny, a nie nagrania lub ludzi. Profil odniesienia ustalono
przed obliczeniami. Nie wybierano najkorzystniejszego wariantu po wyniku.

648 symulacji + 648 pełnego powtórzenia = **1296**, limit 1500.
720 przebiegów wejścia/odpowiedzi porównanych z replay. Pierwszy przebieg
binarki trwał 19.0 s. Łączny czas i hashe
w `result_seal.json`; kontrola źródeł, audio, wcześniejszych artefaktów,
powtórzenie obliczeń cech i decyzji w `verification.json`.

## Następny krok

Kod decyzji: `audit_four_carrier_readout_before_more_simulations`. Pozytywny wynik wymagałby nadal
pomiarów odtwarzania przed wiernym testem źródła. Przy niepowodzeniu także
w trybie znanego profilu trzeba sprawdzić ograniczenia czterech bodźców
i miary 40 Hz przed kolejnymi symulacjami. Kalibracja nie gwarantuje
rozróżnialności modeli. Nie rozszerzamy automatycznie siatki ani nie stroimy NMM.

Rzeczywiste pomiary toru pozostają potrzebne: [przygotowane pytania do autorów](../lenaig_audio_qualification_v1/AUTHOR_REQUEST_DRAFT.md).
Wiadomości nie wysłano. [Plan i uzasadnienie](../../../P12_LENAIG_CALIBRATION_SENSITIVITY_PLAN.md),
[kwalifikacja źródła](../lenaig_audio_qualification_v1/README.md).
