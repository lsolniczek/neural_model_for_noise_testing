# P-12 / P-05C — projekt walidacji po kontroli jakości ASSR2

Data: 2026-09-22. Rewizja: `assr2_validation_design_v1`.
Zakres: audyt projektu porównania modeli i przygotowanie niezależnej oceny QC.
Stan: infrastruktura audytu wdrożona; oceny ludzi i walidacja biologiczna otwarte.

## Cel i decyzja

Chcemy sprawdzić, czy NMM przewiduje reakcję mózgu na dźwięk lepiej od
prostych wyjaśnień akustycznych. Samo podobieństwo wykresów albo duża liczba
przeliczonych okien EEG nie wystarczają.

Obecne ASSR2 dostarcza modelowi tylko dwa odrębne wejścia w jego zwalidowanym
zakresie: 20,48 i 40,96 Hz. Po dopasowaniu przesunięcia i skali trzy rodziny
modeli mogą odtwarzać dokładnie te same dwie średnie. **Ranking z taką
kalibracją nie pozwoli ustalić przewagi NMM.** Kolejne osoby w identycznym
układzie zmniejszyłyby niepewność średnich, ale nie usunęły tego ograniczenia.

Dlatego bieżąca rewizja wykonuje audyt matematyczny, odzyskiwanie modeli na
danych sztucznych i przygotowuje ocenę QC przez ludzi. Nie otwiera nowych osób.
Następny projekt powinien obejmować bogatsze bodźce w obsługiwanym zakresie;
ich przydatność trzeba sprawdzić symulacjami przed rozszerzeniem badania.

## Co jest już zamrożone

- [Pilotaż ASSR2](benchmarks/p12/assr2_pilot/README.md) i jego implementacja.
- [QC v1](benchmarks/p12/assr2_qc_v1/README.md): wszystkie maski, progi,
  wyniki i kod zabezpieczone hashami. Nie dostrajamy ich do nowych ocen.
- `fp05`, `fp06`, `fp07` pozostają development i nigdy nie trafią do
  przyszłego holdoutu potwierdzającego. Holdout ds005048 również pozostaje zamknięty.

To dokument po zapoznaniu się z pilotażem, a nie retrospektywna deklaracja
prerejestracji. Zapisujemy procedurę przed wykonaniem tej nowej rewizji.
Oceny recenzentów będą osobnym artefaktem; poprawki QC wymagałyby kolejnej
rewizji i ponownej oceny, bez nadpisania v1.

## A. Sprawdzian rozróżnialności

Porównujemy stałą średnią, obwiednię akustyczną, liniową odpowiedź i Candidate.
Audyt korzysta wyłącznie z zamrożonych deskryptorów modelu, bez dopasowania
do wartości SNR ludzi. Akustyczna energia całego dźwięku jest dodatkową
diagnostyką; drobne różnice wynikające z skończonego sygnału nie są osobnymi
kontrolowanymi warunkami głośności.

Dla rodziny z przewidywaniami `x` dopuszczona kalibracja to `a + b*x`.
Macierz ma kolumnę stałą i kolumnę przewidywań. Przy dwóch różnych wartościach
ma rząd dwa i wypełnia całą przestrzeń dwóch średnich warunków. Porównanie
rzutów na przestrzenie predykcji wykrywa tę równoważność niezależnie od skali.
Normalizujemy kolumny wyłącznie dla stabilności numerycznej. Sprawdzamy
moc i logarytm mocy oraz powtórzenie każdego warunku 18 razy. Tolerancja
równoważności normy Frobeniusa rzutów: `1e-10`.

Wszystkie trzy zamrożone deskryptory maleją między 20,48 a 40,96 Hz.
Istnieją więc również dodatnie przekształcenia afiniczne między nimi.
Samo wymaganie dodatniego współczynnika `b` nie rozwiązuje problemu
równoważności. Znak i dopuszczalna elastyczność przyszłej funkcji obserwacji
muszą mieć uzasadnienie i zostać ustalone przed danymi potwierdzającymi.
Pokonanie modelu stałej średniej dowodziłoby jedynie zależności od bodźca.

Wykonujemy 100 sztucznych zbiorów dla każdej z trzech rodzin: osiem
symulowanych osób, trzy powtórzone obciążenia, wspólne przesunięcie osoby,
przesunięcie obciążenia i szum. Dla każdej opuszczanej osoby dopasowanie
kalibracji odbywa się wyłącznie na pozostałych. Błąd to MAE z równą wagą
osób. Różnice do `1e-10` są remisami, nigdy zwycięstwem pierwszej pozycji.
To kontrprzykład pokazujący ograniczenie projektu, nie analiza mocy,
rekomendacja ośmiu uczestników ani estymacja szumu EEG.

Wniosek dotyczy tego zestawu bodźców, tych obserwacji i tej kalibracji.
Nie dowodzi nierozróżnialności modeli przy dowolnych dźwiękach, pomiarach
fazowych lub ograniczeniach ustalonych z niezależnej wiedzy.

## B. Niezależna ocena jakości EEG

Dwie osoby z doświadczeniem w EEG oceniają oddzielnie tę samą paczkę
72 fragmentów. Losujemy bez zwracania 12 pozostawionych i 12 odrzuconych
okien na osobę. Rama losowania obejmuje wszystkie 972 oryginalne okna,
również z bloków z niewystarczającą retencją. Seed: `20260922`.
Odpowiedzi SNR, warunki bodźca i powody odrzucenia nie uczestniczą w losowaniu.

Paczka zawiera wymieszaną kolejność, nieopisujące źródła identyfikatory,
obrazy sześciu surowych przebiegów i lokalny formularz HTML. Każdy obraz
pokazuje 6,25 s oraz sekundę kontekstu z każdej strony. Próbki nie są
filtrowane ani redukowane; odjęcie mediany służy wyłącznie prezentacji.
Osie mają osobne skale µV. Nie pokazujemy decyzji automatu, progów,
identyfikatorów osoby, warunku ani wyników modeli. Klucz koordynatora
pozostaje poza paczką ZIP. Nie jest to gwarancja niemożności domyślenia się
właściwości bodźca z samego zapisu; jest to ukrycie jego metadanych.

Oceny: `usable`, `unusable`, `uncertain`. Niepewności nie wymuszamy do jednej
z dwóch klas. Brak danych, oświadczenia o niezależności lub drugiej osoby
oznacza `awaiting_independent_review`, a nie ukończenie walidacji.
Program sprawdza deklaracje i różne identyfikatory; faktyczną niezależność
i kompetencje recenzentów musi zapewnić organizator.

Ze względu na celowy dobór obu klas każde okno dostaje wagę `N_warstwy/n_warstwy`.
Wyliczamy wyniki dla każdej osoby, następnie średnią z równą wagą osób.
Punktem odniesienia są wyłącznie zgodne, jednoznaczne oceny dwóch recenzentów.
Raport obejmuje ważoną zgodność etykiet (także wspólne „niepewne”), pełną
macierz decyzji dla pewnego konsensusu, udział nierozstrzygnięty oraz:

- odsetek zakłóconych wśród pozostawionych **z pewnym konsensusem**;
- odsetek użytecznych wśród odrzuconych **z pewnym konsensusem**.

Nie uogólniamy tych warunkowych odsetków na nierozstrzygnięte okna. Nie
liczymy przedziałów ufności ani istotności przy założeniu niezależności
72 fragmentów. Zgodność ekspertów jest roboczym odniesieniem, a nie nieomylną
prawdą. Nawet komplet odpowiedzi wymaga interpretacji błędów i rozbieżności;
narzędzie nie ustawia automatycznie `independent_qc_validated=true`.
Ta próbka jest audytem technicznym trzech znanych osób, nie certyfikacją
jakości na populacji. Obrazy mogą nie wystarczyć do rozstrzygnięcia części przypadków.

## C. Wspólny cel pomiaru — kontrakt do następnej implementacji

Pierwotny cel EEG: SNR na Fz−Nz przy częstotliwości modulacji. FCz−Nz stanowi
analizę pomocniczą. Pozostają oryginalne okna 6,25 s, liniowe usunięcie trendu,
periodyczne okno Hann i jednostronne PSD. Szum jest średnią z 16 koszyków
o przesunięciach `[-10..-3, 3..10]`. Najpierw uśredniamy PSD okien, potem
równo dwóch bloków i dopiero liczymy stosunek w dB. Wariant podstawowy QC
wymaga co najmniej 9/18 okien w każdym z obu bloków warunku.

Model powinien eksportować przebieg do tego samego estymatora i układu
okien; jego logarytm mocy docelowej może być predyktorem SNR EEG poprzez
kalibrację wyłącznie na osobach treningowych. Nie zakładamy, że sztuczny szum
modelu jest fizycznym szumem pomiaru EEG. Obecna moc modelu z 16 s i osobny
wskaźnik P-05 z okien 0,5 s nie są numerycznie wymienne z EEG SNR z 6,25 s.
Ich użycie w bieżącym audycie ogranicza się do geometrii dwóch przewidywań.

Nie znamy indywidualnego SPL ani bezwzględnej fazy akustycznej ASSR2.
81,92 Hz pozostaje opisem EEG poza zwalidowanym zakresem modelu. Zmiana
samego limitu częstotliwości wymagałaby dodatkowego uzasadnienia biologicznego
i testów numerycznych. Brak zadania wzrokowego (`no`) nie oznacza ciszy.

## D. Warunki przejścia do danych nowych osób

Najrozsądniejszy dalszy kierunek to więcej różniących się wejść akustycznych
w zwalidowanym zakresie. Samo dodanie trzeciej częstotliwości nie gwarantuje
rozróżnialności: badamy całe przewidywania po dopuszczonej kalibracji,
odzyskiwanie rodzin przy realistycznym szumie, zmienności osób i mocnych
prostych modelach odniesienia. Dobór konkretnego panelu i odpowiedniego
zbioru EEG pozostaje zadaniem następnej rewizji; nie ogłaszamy dostępności
niezbadanych danych ani właściwej liczebności.

Przed protokołem potwierdzającym potrzebne są łącznie:

1. Przejście testu rozróżnialności i odzyskiwania modeli.
2. Interpretacja niezależnego audytu QC oraz obsługa niepewności.
3. Wdrożony wspólny estymator i prawidłowy zakres bodźców.
4. Praktycznie istotna różnica błędu oparta na powtarzalności pomiaru.
5. Liczba osób uzasadniona symulacją mocy / precyzji dla tej różnicy.
6. Podział wyłącznie po osobach i zamrożenie modelu, kalibracji, metryk,
   reguł brakujących warunków, analiz wrażliwości i kryteriów odbioru.

Proponowaną główną metryką jest MAE w dB z równą wagą osób. Próg praktycznej
poprawy i liczebność są obecnie `null`, nie arbitralną liczbą. Analizy
strict/primary/lenient pozostają kontrolą wrażliwości bez wyboru najlepszego
progu po wyniku. Bez spełnienia tych warunków ranking, otwarcie kolejnego
holdoutu i promocja Candidate są zablokowane.

## Podstawa naukowa i zakres wniosków

- [Wilson i Collins, 2019](https://elifesciences.org/articles/49547),
  DOI: 10.7554/eLife.49547: projekt eksperymentu ogranicza możliwość
  rozróżnienia modeli; symulacje i odzyskiwanie modeli powinny poprzedzać
  interpretację dopasowania. Stąd sprawdzian projektu przed większą kohortą.
  Dowód dla dwóch bodźców powyżej jest naszym zastosowaniem algebry liniowej.
- [Jas i in., 2017, Autoreject](https://arxiv.org/abs/1612.08194),
  DOI: 10.1016/j.neuroimage.2017.06.030: automatyczne odrzucanie artefaktów
  wymaga oceny na rzeczywistych zapisach, w tym porównań z ocenami ludzi.
  Publikacja nie zatwierdza naszych konkretnych progów ani ich przenoszenia
  bez walidacji. Nie wdrażamy tu automatycznego strojenia progów.
- [Farahani i in., 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC7814770/),
  DOI: 10.1002/hbm.25262: źródła korowe i podkorowe ASSR zależą od częstości
  modulacji. To uzasadnia ostrożność w traktowaniu odpowiedzi około 80 Hz
  jako bezpośredniej walidacji wyłącznie dynamiki korowej.
- [Varoquaux, 2018](https://arxiv.org/abs/1706.07581),
  DOI: 10.1016/j.neuroimage.2017.06.061: małe próby mogą dawać bardzo
  niepewne oszacowania błędu walidacji. Trzy osoby służą tutaj do rozwoju
  procedury, a nie dowodu przewagi w populacji.
- [Pernet i in., 2020, COBIDAS-MEEG](https://pubmed.ncbi.nlm.nih.gov/32958924/),
  DOI: 10.1038/s41593-020-00709-0: odtwarzalność analizy EEG wymaga jawnego
  opisu przetwarzania i decyzji analitycznych. Dlatego zachowujemy maski,
  wersje, wejścia, osobne rewizje i ślad zmian.

## Uruchomienie i odbiór techniczny

W katalogu repozytorium, w środowisku z
`tools/public_eeg_benchmarks/requirements-assr2.txt` i `requirements-p12.txt`:

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
python -m tools.public_eeg_benchmarks.run_assr2_validation_design audit \
  --data-dir "$HOME/Library/Caches/nmm/assr2_pilot_v1" \
  --output benchmarks/p12/assr2_validation_design_v1
```

Audyt wymaga nowego pustego katalogu. Dostarczona rewizja jest zapieczętowana:
powtórzenie należy zapisać pod inną nazwą, np. `/tmp/assr2_design_reproduction`.
Surowe nagrania pozostają w istniejącym cache; polecenie niczego nie pobiera.

Po otrzymaniu dwóch plików od niezależnych recenzentów:

```bash
python -m tools.public_eeg_benchmarks.run_assr2_validation_design evaluate \
  --design benchmarks/p12/assr2_validation_design_v1 \
  --first-review /sciezka/do/oceny_A.json \
  --second-review /sciezka/do/oceny_B.json \
  --output benchmarks/p12/assr2_independent_review_results_v1
```

Recenzenci otrzymują wyłącznie `independent_review.zip` i nie czytają
protokołu z opisem decyzji automatu ani klucza. Organizator zachowuje oryginalne
JSON-y poza zapieczętowaną paczką. Wynik oceny zapisujemy do nowego katalogu.
Sprawdzenie hashy poprzedza ocenę. W przypadku zmiany wejść nie powstaje wynik.

Testy obejmują równoważność dwóch wejść, brak równoważności dla odpowiednio
różnych trzech wejść, stałą średnią, powtarzanie obserwacji, remisy,
powtarzalność losowania, ukrycie klucza, wagi, braki i rozbieżności ocen,
nieprawidłowe identyfikatory, ochronę artefaktów i zapis obrazów.
Pełny zestaw offline obejmuje też wcześniejsze testy pilotażu, QC i kalibracji.
Logikę formularza (nawigację, zachowanie ocen, eksport i import JSON) można
sprawdzić bez dodatkowych pakietów przez Node.js:

```bash
node tests/public_eeg_benchmarks/check_assr2_review_ui.cjs \
  benchmarks/p12/assr2_validation_design_v1/reviewer/index.html
```

Ten test korzysta z minimalnego zastępnika DOM, nie z prawdziwej przeglądarki.
Nie zapisuje ocen ekspertów i nie zastępuje wizualnej kontroli formularza.
