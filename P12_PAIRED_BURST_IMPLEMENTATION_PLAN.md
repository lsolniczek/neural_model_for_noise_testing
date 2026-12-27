# P-12 — plan testu odpowiedzi na pary krótkich szumów

Data: 2026-09-23. Status: `planned`, implementacja i eksperyment niewykonane.
Rewizja wykonawcza: `p12_paired_burst_v1`.

## 1. Cel i granice wniosku

Sprawdzić, czy obecny NMM przewiduje wpływ pierwszego dźwięku na odpowiedź
na drugi w sposób wyraźnie różny od zadanych prostych modeli. Mierzymy
przebieg w czasie, zamiast sprowadzać reakcję do mocy jednego rytmu.

Punkt wyjścia: [ostatni wynik KV2TM](benchmarks/p12/kv2tm_gain_screen_v1/INTERPRETATION.md).
Filtr odtworzył mierzoną odpowiedź gain=4 z błędem 0,51–0,82% przy trzech
poziomach. [Wcześniejszy audyt](benchmarks/p12/LENAIG_READOUT_AUDIT_INTERPRETATION.md)
pokazał też, że samo dodanie harmonicznej 80 Hz nie rozwiązuje problemu.

To test projektu bodźca, nie kalibracja fizjologiczna. Parametry Normal/median,
gain=4, arousal=0,5, obecny kernel, frontend i kontrakt wejścia pozostają
niezmienione. `noise_std=0` wyłącznie w narzędziu offline. Brak nowych danych
EEG, otwierania S4–S12, strojenia presetów i promocji modelu.

Model ma dynamikę pobudzenia i hamowania, ale nie ma osobnego mechanizmu
wielosekundowej adaptacji ani zwalidowanego mapowania E−I na P50/N100.
Nie zakładamy z góry osłabienia drugiej reakcji. Wzmocnienie, brak efektu
i podobieństwo do filtra są pełnoprawnymi wynikami. Szum akustyczny jako
bodziec nie oznacza tutaj dodawania szumu neuronalnego lub pomiarowego.

## 2. Podstawa naukowa i dostępność EEG

[Boutros i in. 2011](https://pmc.ncbi.nlm.nih.gov/articles/PMC3079011/)
opisują osłabienie odpowiedzi N100 przy powtórzeniu identycznego bodźca.
Uzasadnia to pytanie o historię pobudzenia, ale nie naszą konkretną siatkę,
próg 1% ani utożsamienie wyjścia NMM z potencjałem rejestrowanym na skórze.

Przegląd dostępu zapisano w
[PAIRED_BURST_DATASET_REVIEW_2026-09-23.md](benchmarks/p12/PAIRED_BURST_DATASET_REVIEW_2026-09-23.md).
Nie zakwalifikowano publicznego surowego EEG z odtwarzalnym bodźcem,
kalibracją i pełną siatką przerw. Istnieją publikacje z parami klików,
dane pochodne oraz sąsiedni otwarty projekt par dłuższych dźwięków.
Nie zastępują one automatycznie tej siatki.

Nie uzależniamy testu komputerowego od kontaktu z autorami. Dalszy test
empiryczny wymaga osobnej kwalifikacji dostępnego źródła; nową rzeczywistą
siatkę trzeba sprawdzić przed odczytem nowych odpowiedzi ludzi.

## 3. Bodźce i kontrola poziomu

| Właściwość | Ustalona wartość |
| --- | --- |
| Bodziec | Biały szum ograniczony do 200–6000 Hz przed nałożeniem ramp |
| Długość jednego impulsu | 50 ms = 2400 próbek przy 48 kHz |
| Rampy | 5 ms na każdym końcu, półkosinus, 240 próbek |
| Przerwy od końca A do początku B | 25, 50, 100, 250, 500 ms |
| Odległości początków A/B | 75, 100, 150, 300, 550 ms |
| Poziom główny | Wirtualne 70 dB, RMS aktywnych 50 ms po rampach |
| Kontrole poziomu | Wirtualne 67 i 73 dB, bez fizycznego pomiaru przy uchu |
| Zapis | 4 s; impuls A zaczyna się przy 2 s |
| Model | Jedno ucho, 1 kHz, 4 podkroki RK4 na próbkę |
| Realizacje nośnej | Jedna development i jedna niezależna confirmation |

Generator: NumPy PCG64 z `SeedSequence([2026092305, phase_index])`,
`phase_index=0/1`; 2400 próbek standardowego rozkładu normalnego, rFFT,
wyzerowanie koszyków poza [200,6000] Hz, irFFT, rampy i jedna normalizacja
RMS. Rampy mają wartości `0.5*(1-cos(pi*n/239))`, n=0…239, druga odwrócona.
Po rampach raportujemy przeciek widma; nie zakładamy idealnego pasma
sygnału ograniczonego jednocześnie w czasie. Utrwalamy audio f32 LE i hashe.

Profil wirtualny flat: −20 dBFS RMS odpowiada 80 dB; dla poziomu L aktywny
RMS wynosi `10**((L-100)/20)`. Ten sam impuls kopiujemy do A i B oraz do
wszystkich przerw. Między poziomami zmienia się tylko mnożnik amplitudy.
Nie normalizujemy całego nagrania z ciszą ani każdej pary osobno.
Oba impulsy pary mają dokładnie ten sam poziom i próbki.

Przed frontendem: sprawdzić brak clippingu, skończoność, identyczność kopii,
RMS aktywnej części z tolerancją 0,01 dB, dokładne początki/końce i ciszę.
Raportować osobno RMS aktywny, RMS całego pliku i poziom pasmowy; nie
wymuszać równości tych różnych miar. Po frontendzie: 32 uporządkowane
kanały, 4000 próbek, obowiązujący limit wejścia, hash rzeczywistego napędu.

## 4. Warunki kontrolne i budżet

Dla każdej realizacji nośnej i każdego poziomu liczymy:

- A osobno w chwili 2 s — 1 warunek;
- B osobno w każdej z pięciu właściwych chwil — 5 warunków;
- parę A+B dla każdej przerwy — 5 warunków.

Raz liczymy ciszę przez 4 s, wspólną dla obu realizacji i wszystkich
poziomów. Pełne przebiegi B liczymy rzeczywiście: nie zakładamy idealnego
przesunięcia zapisanej reakcji na A. Każda para przechodzi przez frontend
jako całe nagranie, bez resetowania stanu między impulsami.

Dodatkowo dla każdego poziomu i obu realizacji: para z przerwą 25 ms
z 4 s ciszy początkowej i długością 6 s. Wspólna kontrola ciszy 6 s.
Porównanie po przesunięciu o 2 s sprawdza wpływ stanu początkowego.

Jedna kontrola zgodności z produkcyjnym kontraktem wejścia: para development,
70 dB, przerwa 100 ms, podana na lewe ucho; prawe otrzymuje ciszę. Kontrola
kosztuje dwa wywołania kernela i ma własne powtórzenie. Porównujemy offline
z produkcją: wejście, E, I i E−I każdego ucha, a także połączenie uszu.

| Etap | Jedno wykonanie | Z pełnym replay |
| --- | ---: | ---: |
| Development: 3 poziomy × 11 warunków + cisza | 34 | 68 |
| Development: dłuższy początek 3 par + cisza | 4 | 8 |
| Zgodność z produkcją: lewe + prawe ucho | 2 | 4 |
| Confirmation: 3 poziomy × 11 warunków | 33 | 66 |
| Confirmation: dłuższy początek 3 par | 3 | 6 |
| **Maksymalny planowany koszt** | **76** | **152** |

Najpierw development i jego kontrole/replay: **80 trajektorii**. Jeżeli
bramka opisana niżej nie przejdzie, nie liczymy confirmation. Przy przejściu
dochodzi **72**. Twardy limit **200 trajektorii**, wliczając rezerwacje
nieudanych wywołań i kontrole. Limit czasu wywołań obliczeniowych
(frontend, kernel, analizy; bez kompilacji) **300 s**, cache **512 MiB**.
Przekroczenie daje wynik technicznie niedokończony, nie wynik naukowy.

Każde uruchomienie rezerwuje koszt przed wywołaniem. Bilet jednorazowy;
brak automatycznych ponowień. Powtórzenie obejmuje rekonstrukcję frontendu,
wejścia, E, I i E−I. Seedy kernela zapisane przez istniejący plan Direct,
root 2026092305, replica=0, właściwe ucho; przy zerowym szumie nie wpływają
na wynik. Zmienne losowania nośnej są niezależne od seedów neuronów.

## 5. Pomiar odpowiedzi na drugi dźwięk

Oznaczenia pełnych przebiegów: y0 — cisza, yA — tylko A, yB — tylko B,
yAB — para. Wszystkie liczymy na tej samej osi czasu i przy tej samej
inicjalizacji. W oknie **[początek B, początek B + 250 ms)**:

```text
r_iso  = yB − y0                 # odpowiedź na B bez poprzedniego A
r_cond = yAB − yA                # zmiana po dodaniu B, gdy wcześniej było A
delta  = r_cond − r_iso          # wpływ historii ponad proste dodanie odpowiedzi
```

Nie odejmujemy lokalnej średniej przed B: może zawierać prawdziwy ogon A.
Nie wyszukujemy po wyniku okna, piku, najlepszego opóźnienia lub znaku.
Nie używamy automatycznie `START_GUARD_SECS` jako okna reakcji: 2 s rozbiegu
jest jawnie przed bodźcem. Zachowujemy oś czasu i konwencję odczytu stanu
przed integracją; nie przesuwamy modeli do maksimum korelacji.
Uwzględniamy zapisaną konwencję opóźnienia istniejącego FIR i osi czasu
frontendu. Ewentualne dzwonienie wokół początku dźwięku nie jest neuronalnym
przewidywaniem przyszłości; identyczny ślad wejściowy dostają odniesienia.

Główne miary dla pięciu przerw, osobno dla poziomu i realizacji:

```text
D = sqrt(sum_gap ||r_iso||²)
I = sqrt(sum_gap ||delta||²) / D
E_response(model) = sqrt(sum_gap ||pred_r_cond − r_cond||²) / D
E_history(model)  = sqrt(sum_gap ||pred_delta − delta||²) / D
```

Przy RMS r_iso ≤1e−10 w którymkolwiek warunku: `insufficient_response`,
bez dzielenia przez podłogę i bez usuwania niewygodnego warunku. Wartość
1e−10 jest kontrolą numeryczną jednostek modelu, nie progiem słyszalności.
Wszystkie warunki mają identyczną liczbę próbek; poziomy oceniamy osobno.

Diagnostyka: pełne krzywe i delta dla każdej przerwy; względne błędy
poszczególnych warunków; projekcja `dot(r_cond,r_iso)/dot(r_iso,r_iso)`
(1 oznacza brak zmiany tej składowej), reszta prostopadła oraz czasy
ekstremów. Nie nazywamy tej projekcji klinicznym wskaźnikiem P50 S2/S1.
Pik ani iloraz pików nie decydują o przejściu.

### Oddzielenie frontendu od neuronów

Takie same różnice liczymy dla zapisanych wejść x0/xA/xB/xAB.
Frontend zawiera nieliniowości, więc `xAB − xA − xB + x0` nie musi być
zerem. Filtr dostaje rzeczywiste wejście każdego pełnego nagrania.
Jego przewidywana interakcja obejmuje więc wpływ frontendu i pamięć filtra.
Sama niezerowa delta NMM nie jest dowodem dodatkowego działania neuronów.

Modele kompresji przetwarzają osobno pełne nieujemne xAB, xA, xB, x0,
a dopiero potem odejmujemy ich odpowiedzi. Nie podajemy podpisanej różnicy
wejść do kompresora przeznaczonego dla wartości nieujemnych.

## 6. Proste modele i przewidywanie pominiętej przerwy

Każdy model używa tych samych wejść 1 kHz. Odejmujemy jego własną odpowiedź
na ciszę. Biblioteka ustalona przed symulacjami:

| Rodzina | Warianty |
| --- | --- |
| Brak odpowiedzi wywołanej | 1, wektor zer |
| Obwiednia | 1, tożsamość wejścia |
| Filtr liniowy | 10 dolnoprzepustowych + 12 rezonansowych + `wc_tangent` = 23 |
| Kompresja statyczna | 9 wartości c |
| Kompresja + filtr | Te same 9 c × 23 filtry = 207 |

Dolnoprzepustowe: rząd 1/2 × tau 2,5/5/10/20/40 ms. Rezonansowe:
10/20/40/60 Hz × Q 0,5/1/2, zgodnie z wcześniej zamrożonym `filter_bank`.
`wc_tangent`: istniejąca liniaryzacja obecnego kernela wokół równowagi przy
zerowym wejściu, z tą samą dyskretyzacją; kontrola Jacobianu i stabilności.
Kompresja `c*x/(c+x)`, c = 0,001/0,003/0,01/0,03/0,1/0,3/1/3/10.
Wariant c=1 + `wc_tangent` zachowuje oryginalną kompresję wejścia NMM.
Nie zawężamy konkurencji do jednego filtra dolnoprzepustowego.

Wszystkie warianty są przyczynowe. Zachowujemy jawnie opisaną konwencję
czasu wcześniejszych filtrów; `wc_tangent` ma odczyt poprzedniego stanu
jak kernel. Nie dodajemy opóźnienia dopasowanego do odpowiedzi. Rodzina
kompresja + filtr jest bardziej elastyczna: raport pokazuje liczbę
wariantów i nie przedstawia tego jako konkursu identycznej złożoności.

Dla development, osobno przy każdym poziomie, pięć foldów:

1. Odkładamy całą jedną przerwę, wszystkie jej próbki i odpowiedź B-only.
2. Uczymy na r_cond czterech pozostałych przerw oraz odpowiedzi A-only
   w [początek A,początek A+250 ms). Każdy z pięciu bloków ma 250 próbek.
3. Dla każdego wariantu dopasowujemy jeden nieujemny mnożnik amplitudy
   `a=max(0,dot(x_train,y_train)/dot(x_train,x_train))`, bez przesunięcia
   poziomu, fazy lub osobnych skal dla przerw. Zerowy mianownik daje a=0.
4. Wybieramy najmniejszy SSE treningu, remis rozstrzyga pierwszy wariant
   w zamrożonej kolejności. Tym samym wariantem i a przewidujemy r_cond
   i delta dla odłożonej przerwy. Delta nie ma osobnego dopasowania.

Przy confirmation używamy dokładnie tych pięciu dopasowań development:
przewidujemy odpowiednią przerwę dla nowej nośnej, bez korzystania z jej
odpowiedzi NMM do wyboru wariantu lub skali. Zapisane odpowiedzi B-only
służą ocenie i diagnozie, nie dobieraniu modelu dla odłożonego warunku.
Confirmation to druga realizacja szumu, nie druga osoba i nie dowód
statystycznej pewności dla populacji ludzi.

## 7. Reguły decyzji zamrażane przed obliczeniami

Najpierw kontrole techniczne: audio/wejścia, stan E/I w [0,1], y=E−I,
replay, zgodność z produkcją, stabilność i budżet. Dla dłuższej ciszy
początkowej porównujemy baseline-subtracted odpowiedzi par po wyrównaniu
znanych czasów bodźca, [A,A+800 ms). Błąd normy ≤1e−6; zmiana samej
ciszy w ostatnich 500 ms przed A ≤1e−10. Nieprzejście to `invalid_preflight`.
Wynik przejściowy z inicjalizacji nie może zostać uznany za odpowiedź EEG.
Dokładnie: błąd rozbiegu to `||z_long−z_short||/||z_short||`, gdzie
`z=yAB−y0` w podanym oknie; zerowy mianownik jest błędem kwalifikacji.
Zmiana ciszy to `max(y0)−min(y0)` w ostatnich 500 ms przed A, sprawdzana
osobno dla obu długości. Są to kontrole numeryczne, bez porównań z EEG.

Development przechodzi tylko wtedy, gdy przy **każdym** poziomie 67/70/73 dB:

- I >1% — para wnosi mierzalny wpływ historii w zadanej skali technicznej;
- dla **każdej** prostej rodziny E_response >1% i E_history >1%.

Te same warunki muszą przejść na confirmation przy zamrożonych
dopasowaniach development. Próg 1% jest konserwatywną regułą dalszych prac,
nie granicą wykrywalności EEG, znaczeniem klinicznym lub pewnością 99%.
Nie zakładamy, że próg używany wcześniej dla mocy ma to samo znaczenie:
tutaj definiujemy go od nowa dla przebiegów względem odpowiedzi izolowanej.

| Wynik | Działanie |
| --- | --- |
| Błąd techniczny/za mała odpowiedź | Oznaczyć problem; nie oceniać rozróżnialności |
| Development nie przechodzi | `not_informative_for_current_nmm`; zakończyć po 80 trajektoriach, bez confirmation |
| Development przechodzi, confirmation nie | `not_replicated`; zakończyć, bez dobierania kolejnej nośnej |
| Oba przechodzą | `candidate_for_noise_recovery`; dopiero osobny plan szumu/recovery i kwalifikacji źródła EEG |

Raport pokazuje wszystkie poziomy, przerwy i rodziny, również sukces
ograniczony do pojedynczego warunku. Nie wybieramy po wyniku korzystnego
poziomu lub okna. Żaden status nie uruchamia automatycznie EEG, strojenia
gain, nowego mechanizmu adaptacji lub kolejnej siatki parametrów.

## 8. Implementacja i testy

Nowe pliki, bez zmian w zamrożonych narzędziach:

| Plik | Odpowiedzialność |
| --- | --- |
| `tools/public_eeg_benchmarks/paired_burst.py` | Protokół, audio, oś czasu, miary, baseline, foldy, decyzje |
| `tools/public_eeg_benchmarks/paired_burst_protocol_v1.json` | Wspólna ścisła specyfikacja Python/Rust, wkompilowana w bridge |
| `src/bin/p12_paired_burst_bridge.rs` | Walidacja, istniejący frontend i kernel, zapis wejść/E/I/wyjścia, rezerwacje |
| `tools/public_eeg_benchmarks/run_paired_burst.py` | Zamrożenie, etapy, budżet, replay, raport i `verify` |
| `tests/public_eeg_benchmarks/test_paired_burst.py` | Matematyka, bodźce, brak przecieku i odmowy prawdziwego bridge |
| `benchmarks/p12/paired_burst_v1/` | Nowy osobny wynik z pieczęcią projektu i wyniku |

Runner: fazy `development`, `long_development`, `compatibility`,
opcjonalnie `confirmation`, `long_confirmation`, każda z replay.
Kolejność technicznych kontroli przed bramką naukową. Jedna księga kosztu
obejmuje wszystkie fazy; przerwane rezerwacje nie są zwracane.
Surowy cache `~/Library/Caches/nmm/p12_paired_burst_v1`; odrzucenie
istniejących/nakładających się katalogów i równoczesnego uruchomienia.

Przed pierwszą trajektorią: hashe planu, protokołu, kodu, źródeł kernela,
kontraktu/frontendu, zależności i wygenerowanego audio obu realizacji.
Potwierdzić zachowanie wcześniejszej pieczęci KV2TM i całego odziedziczonego
łańcucha. Zamrozić również nowy przegląd źródeł i dokumenty odtworzenia
poprzedniego kroku. Nowy raport nie nadpisuje żadnego dawnego wyniku.

Testy muszą sprawdzać:

- rozkład czasów, definicję gap/SOA, rampy, kopie impulsów, RMS aktywny,
  niezależność nośnych i identyczność powtórzeń; cisza nie zmienia amplitudy;
- dokładne okna i odejmowanie czterech przebiegów; znany liniowy układ
  z długim ogonem ma delta=0 przy addytywnym wejściu, nawet gdy piki się
  nakładają; znany nieliniowy układ może mieć delta≠0;
- nieaddytywny frontend może dać delta≠0 przy całkowicie liniowym kernelu;
  poprawne odniesienie ma to przewidzieć, a nie zaliczać jako sukces NMM;
- kompresję przed odejmowaniem, własny przebieg ciszy każdego modelu,
  konwencję poprzedniego stanu i rozbieg; brak dowolnego wyrównania pików;
- brak przecieku pominiętej przerwy, B-only i confirmation do wyboru/skali;
  niezależne `lstsq` jako wzorzec oraz jawne remisy i zera;
- identyczne kryteria na obu nośnych i wszystkich poziomach, oba błędy
  oraz stop po development; brak zastępowania niepowodzeń pominięciami;
- uszkodzony hash, niepełną siatkę, NaN/Inf, clipping, błędny protokół,
  zbyt duży budżet, powtórny bilet i próbę nadpisania przed symulacją.

Walidacja wykonawcza: `cargo check/build --offline --locked` nowego bridge,
nowy suite Python, istniejące testy użytych helperów liniaryzacji/filtrów
i kontraktu. Nowy bridge musi być zbudowany przed testami jego odmów,
aby nie przeszły jako pominięte. Przy niezmienionym kernelu nie wymagamy
ponownego pełnego suite Rust. Testy jednostkowe używają wzorców analitycznych;
rzeczywiste trajektorie kontroli kompatybilności są już w budżecie 152.

CI: lekkie testy, build nowej binarki i odrzucanie błędnych żądań;
bez pełnego eksperymentu, sieci i EEG. Pełne `verify` z cache ponownie
sprawdza pieczęcie, przebiegi, wszystkie miary, foldy, decyzję i koszt
bez nowych trajektorii. Raport zawiera wykres przebiegów na wspólnej osi,
krzywe wpływu przerwy, błędy wszystkich rodzin i proste wyjaśnienie wyniku.

## 9. Kolejność pracy i warunek zakończenia

1. Zaimplementować protokół, generator i testy matematyczne.
2. Zaimplementować bridge, budżet i testy jego odmów.
3. Dokończyć runner, raport, ochronę historii i weryfikację; testy.
4. Zamrozić projekt i audio; wykonać development, replay i kontrole.
5. Wykonać confirmation tylko po przejściu ustalonej bramki.
6. Odtworzyć wynik niezależnym procesem, sprawdzić wykresy i dopasowania;
   zapisać walidację, odtworzenie oraz aktualizację rejestru i audytu.

Zadanie jest domknięte również przy poprawnie uzyskanym wyniku negatywnym.
Pozytywny wynik oznacza wyłącznie gotowy kandydat do testu z zakłóceniami.
Nie zmieniamy zakresu tak, aby NMM musiał wygrać.
