# P-12 — pilotaż KV2TM bez strojenia NMM

Uzgodniony zakres, 2026-09-22: S1/S2/S3 są development, pozostałe osoby
pozostają nieanalizowane. Nie zmieniamy parametrów neuronów, istniejących
protokołów, runtime ani scoringu presetów. Słaba rozróżnialność modeli
nie blokuje pilotażu opisowego, ale blokuje ogłaszanie zwycięzcy.

## Źródło i bodźce

[Baker i in.](https://www.nature.com/articles/s41598-020-60602-5),
[OSF KV2TM](https://osf.io/kv2tm/). Katalog i SHA-256 z wcześniejszego
`exploratory_screen_v1/dataset_inventory.json` są punktem odniesienia.
Najpierw weryfikujemy całe S1.tar i tabelę znaczników, potem zamrażamy
przewidywania przed analizą EEG. Pobranie S1–S3: 4 349 296 640 bajtów.
Brak wiarygodnego przypisania bodźców zatrzymuje analizę danej osoby.

Uzupełnienie z metadanych S1, przed analizą odpowiedzi: tabela ma 315
wierszy. W każdym bloku trzy początkowe znaczniki Condition=Level=0 są
synchronizacją, a kolejne 60 opisuje bodźce. Zachowujemy kolejność wszystkich
znaczników i pomijamy wyłącznie jawne wiersze synchronizacji. TargetSide
0/1 zostaje zachowane; nie zgadujemy jego fizycznego przypisania. Obecny
symetryczny model jest niezmienniczy na zamianę uszu. Audyt techniczny pierwszego
bloku, bez obliczania odpowiedzi EEG, ujawnił offset logu około −50 ms oraz
dryf −137.48 ppm. Zgodność stałej kolejności wszystkich 63 zdarzeń sprawdzamy
osobno dla trzech impulsów synchronizacji (2 ms), a dla bodźców przez liniowe
porównanie zegarów (nachylenie w granicach 1000 ppm, offset 250 ms, reszta 5 ms).
W S1/block1 reszta wynosi najwyżej 1.75 ms. Nie szukamy przypisań zdarzeń,
nie zmieniamy czasu ani próbek EEG. Pomiar używa zarejestrowanych znaczników.
To nie kwalifikuje absolutnej fazy akustycznej. Pierwsze przygotowanie z błędnym
założeniem wspólnego zegara zachowano jako `kv2tm_preparation_attempt_1`.

Główne warunki to mon (40 Hz) i cross-mon (35 Hz), każdy przy pięciu
głębokościach 0.0625, 0.125, 0.25, 0.5, 1. Drugie ucho otrzymuje
niemodulowaną nośną, nie ciszę. Nośna 1000 Hz, wzór autorów
`0.5 * (1 + m*cos(2*pi*f*t + pi)) * sin(2*pi*1000*t)`.
11 s bodźca i 3 s ciszy, bez nieopisanych ramp i bez normalizacji RMS.
44.1 kHz → resample_poly(160,147,Kaiser beta=8.6) → 48 kHz → obecny tor
słuchowy FIR i dynamika NMM 1 kHz. Kontrola niemodulowana jest tylko symulacją.

Poziom nominalny nośnej na ucho: 80 dB; wrażliwość: 77 i 83 dB.
Profil pozostaje virtual_reference: to założenia rekonstrukcji, nie pomiar
słuchawek. Obecne niezależne odpowiedzi obu uszu łączymy jako (L+R)/2.
Maksymalnie 1386 symulacji ucha: 3 poziomy × 11 warunków × 2 uszy ×
(1 bez szumu + 10 development + 10 confirmation). Limit 1500.
Seed główny 20260925, adresy obejmują warunek, poziom, ucho i powtórzenie.

## Pomiar, QC i porównanie

Okno [1,11) s: prostokątne FFT, bez dodatkowego filtra pomiarowego.
Najpierw średnia zespolonych współczynników po próbach, potem moc,
średnia mocy po ROI i 10*log10. ROI: Fz,Cz,F1,F2,C1,C2,FCz,FC1,FC2.
Osobno amplitudowy SNR według skryptu autorów: średnia po ROI ilorazów
amplitudy celu i średniej amplitudy dziesięciu sąsiednich koszyków ±0.1…0.5 Hz.
Nie porównujemy modelowego SNR bezpośrednio z EEG ani absolutnej fazy.

QC nie widzi etykiet: okna 1 s, krok 0.5 s, zakres amplitudy powyżej
mediany + 8*1.4826*MAD osobno dla kanału i bloku. Próbę wyklucza dowolny
nakładający się z pomiarem odcinek z flagą w ROI. Niekompletność, NaN/Inf
i dokładnie płaski sygnał ≥1 s są błędami technicznymi. Całe próby, bez
sklejania, interpolacji lub zerowania. Minimum 6/10 prób na warunek.
Pokazujemy także wariant tylko z kontrolą techniczną, zgodny z podejściem
autorów bez automatycznego odrzucania amplitudowego. Jednostek źródła nie
zamieniamy na µV bez dokumentacji. Detektor nie jest ekspercką oceną czystości EEG.

Modele: stała, obwiednia, dziesięć filtrów (1/2 sekcje, τ 2.5/5/10/20/40 ms),
obecny NMM Normal przy arousal=0.5. Predykcja NMM: średnia zespolona
dziesięciu development; kolejne dziesięć to niezależna kontrola losowości.
Jedno przesunięcie i nieujemna skala na rodzinę, wspólne dla warunków.
Wybór filtra tylko na treningu; remisujące warianty uśredniamy.
Leave-one-person-and-depth-out, z pominięciem obu częstotliwości danej
głębokości. MAE z równymi wagami osób i warunków. Pełna ocena wymaga
trzech osób z dziesięcioma kompletnymi warunkami; bez imputacji.

Przed EEG: 100 sztucznych eksperymentów na źródło i poziom szumu
0/0.1/0.3/0.6, trzy wirtualne osoby. Parametry zmienności jak w poprzednim
screenie: intercept SD .5, log-gain SD .15, wspólny szum warunku .1*SD.
Źródła obejmują stałą, obwiednię, wszystkie filtry i NMM development/confirmation.
Przy SD=.3: NMM co najmniej 80/100, błędne wskazanie NMM dla każdego
prostego źródła najwyżej 20/100. Remisy nie są sukcesem. Proste modele
mogą być nierozróżnialne między sobą. Próg jest inżynierski, nie pewność
na ludziach. Wyniki wszystkich poziomów publikujemy bez wyboru najlepszego.
Metoda sprawdzania projektu: [Wilson i Collins](https://elifesciences.org/articles/49547).

## Wdrożenie i odbiór

Osobny runner `run_kv2tm_pilot`: prepare, simulate, pilot, report, verify.
Most Rust `p12_kv2tm_bridge`. Cache poza repo, nowa rewizja wyników,
hashe wejść/kodu/przewidywań przed EEG, bez nadpisywania poprzednich etapów.
Testy: źródła i resume/hashe/TAR/gzip; znaczniki, czas i ROI; rekonstrukcja
audio i resampling; niezależne FFT i znoszenie faz; QC i zachowanie próbek;
brak wycieku osób/głębokości; remisy; powtarzalne seedy i replay; integralność
wcześniejszych artefaktów. Końcowy raport obejmuje krzywe EEG, predykcje,
błędy lub status opisowy, wykluczenia i wpływ poziomu nominalnego.
Brak przewagi NMM albo udokumentowana przeszkoda źródłowa są poprawnymi
wynikami etapu. Nie są końcową walidacją modelu ani skuteczności presetów.
