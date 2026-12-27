# P-12 / P-05C — poszukiwanie lepszych danych EEG

Data sprawdzenia: 2026-09-21. Status: kwalifikacja na podstawie dokumentacji,
metadanych i kodu autorów; bez analizy nowych sygnałów EEG.

Późniejszy krok: [wykonany pilotaż fp05–fp07](assr2_pilot/README.md).
Poniższy przegląd zachowuje ustalenia sprzed pilotażu; jego wyniki i dalsze
ograniczenia opisano w osobnym raporcie.

**Rekomendacja: ASSR2 jako pierwszy pilotaż techniczny.** Ma trzy tempa,
surowe nagrania i kod bodźców. Nie jest jednak kompletnym sprawdzianem P-12:
trzecie tempo wykracza poza obecny zakres analizy, a projekt nie obejmuje
wszystkich potrzebnych kontroli. SFARI może uzupełnić sprawdzian powtarzalności.
Curtin pozostaje obiecującym tropem dotyczącym głośności, z niepotwierdzonymi
szczegółami i dostępem do plików podczas tego przeglądu.

## Co oznacza „lepszy” dla naszego zadania

W [dotychczasowym raporcie](results/development.md) obecność odpowiedzi 40 Hz
nie rozróżniła Candidate, akustyki i filtra liniowego. Potrzebujemy warunków,
w których te modele przewidują różne wyniki, oraz danych pozwalających te
przewidywania sprawdzić. Sama większa liczba osób nie rozwiązuje tego problemu.

Oceniamy: różnorodność temp, poziomów i głębokości modulacji; dostęp do
bodźca; synchronizację audio–EEG; rzeczywiste powtórzenia; dopasowaną kontrolę
niemodulowaną; populację; dostępność i koszt pobrania. Cisza nie zastępuje
niemodulowanej nośnej, a częstotliwość nośna nie jest tempem modulacji.

## Krótka lista

| Zbiór | Co wnosi | Ograniczenie dla P-12/P-05C | Decyzja |
| --- | --- | --- | --- |
| [ASSR2, Stockholm](https://doi.org/10.17045/sthlmuni.12582002.v1) | 33 osoby; 20,48 / 40,96 / 81,92 Hz; surowe BDF, logi i kod bodźca; CC BY 4.0 | Brak zaplanowanej serii poziomów/głębokości i kontroli niemodulowanej; tylko dwa bloki na kombinację tempa i obciążenia wzrokowego | Pierwszy pilotaż, warunkowo |
| [SFARI / ds006780](https://github.com/OpenNeuroDatasets/ds006780) | 27 i 40 Hz, liczne krótkie prezentacje, surowe BDF; CC0 | Dzieci 8–13 lat, tylko dwa tempa, bodźce 500 ms; synchronizacja akustyczna niepotwierdzona | Uzupełniająca ocena powtarzalności po adaptacji protokołu |
| [Curtin EEG–fNIRS](https://doi.org/10.25917/TVW4-AM97) | 39 prawidłowo słyszących dorosłych; trzy indywidualne poziomy intensywności; EEG w BIDS | Rekord podaje nośne 0,5/1/2/4 kHz, ale nie tempa modulacji; pliki nie odpowiedziały podczas sprawdzania | Kandydat do dalszej kwalifikacji |
| [PARDIP, NDA 2126, eksperyment 538](https://nda.nih.gov/experiment.html?collectionId=2126&id=538) | Opis eksperymentu obejmuje 20/40/80 Hz i bodziec niemodulowany | Dostęp do danych indywidualnych wymaga uprawnień NDA; liczebność kompletnego EEG i parametry kontroli niezweryfikowane | Alternatywa z dostępem kontrolowanym |

## ASSR2 — sprawdzone szczegóły i konsekwencje

Źródła: [depozyt i README](https://su.figshare.com/articles/dataset/Open_data_Visual_load_effects_on_the_auditory_steady-state_responses_to_20-_40-_and_80-Hz_amplitude-modulated_tones/12582002),
[manifest API](https://api.figshare.com/v2/articles/12582002),
[kod eksperymentu](https://ndownloader.figshare.com/files/24814451),
[kod przetwarzania EEG](https://ndownloader.figshare.com/files/24814448),
[publikacja](https://doi.org/10.1016/j.physbeh.2020.113240).

README rozróżnia pełną próbę 33 osób i 25 osób po wyłączeniu ośmiu pilotażowych.
Manifest podaje 3 082 011 105 bajtów dla `ASSR2_rawdata.zip`. Odczyt katalogów
ZIP przez HTTP Range wykazał dwa zagnieżdżone archiwa; wewnętrzne EEG zawiera
35 BDF, razem 5 661 736 448 bajtów, dla identyfikatorów fp05–fp37. fp18 i fp26
mają nagrania podzielone na dwa pliki. Liczba plików nie oznacza liczby osób.
To weryfikacja katalogu archiwum, nie integralności ani jakości całych BDF.

Statyczny przegląd `ASSR_2.py` potwierdza nośną 500 Hz, audio 44,1 kHz,
pełną modulację amplitudy, fazę początkową obwiedni i odwrócenie polaryzacji
nośnej między powtórzeniami. Kod zawiera tabelę gain–SPL zależną od progu
uczestnika. Nie daje to serii różnych poziomów u tej samej osoby.
Kod analizy wykorzystuje około 120 s z każdego bloku i osobne bity początku
audio w kanale zdarzeń. Obciążenie wzrokowe `no/low/high` oznacza zadanie
wzrokowe; `no` nie oznacza ciszy.

Wymagane decyzje przed analizą wyników:

1. **Dokładne tempa.** [Analizator](../../src/auditory/assr_analysis.rs) odrzuca
   cele powyżej 80 Hz; [filtr P-15](../../src/auditory/decimation.rs) ma
   zweryfikowaną granicę pasma 80 Hz. Nie wolno zaokrąglić 81,92 do 80.
   Pełne wykorzystanie trzeciego tempa wymaga osobnej, wersjonowanej zmiany
   zakresu i testów amplitudy/fazy filtra oraz estymatora. Samo podniesienie
   warunku w kodzie jest niewystarczające.
2. **Zakres biologiczny.** Źródła korowe i podkorowe zmieniają udział wraz
   z tempem. 81,92 Hz nie może automatycznie stać się testem prawdziwości
   czysto korowego modelu WC. Podstawę tego zastrzeżenia opisuje
   [Farahani i in., 2021](https://doi.org/10.1002/hbm.25262).
3. **Jednostka obserwacji.** Krótkie odcinki jednego ciągłego bloku są oknami,
   nie nowymi niezależnymi prezentacjami. Dwa bloki na warunek nie spełniają
   obecnego minimum ośmiu niezależnych prób dla statystyk między próbami.
   Można oceniać moc i stabilność wewnątrz bloku, z niepewnością po osobach.
4. **Timing.** Bity początku audio są lepszą podstawą audytu niż sam moment
   wywołania odtwarzacza, ale nie potwierdzają jeszcze opóźnienia słuchawek,
   fazy akustycznej ani braku dryfu zegarów. Nowy czytnik musi jawnie wykrywać
   brak markera; kopiowanie wyszukiwania przez `argmax` z kodu autorów może
   zamienić brak zdarzenia na pozornie poprawny indeks zero.
5. **Nowy protokół.** Obecny [most](../../src/bin/p12_assr_bridge.rs) celowo
   akceptuje tylko rekonstrukcję ds005048: 5 kHz, 40 Hz i duty 4%.
   ASSR2 wymaga osobnej rekonstrukcji/protokołu oraz czytnika BDF i logów.
6. **Rozróżnialność modeli.** Pozostawienie tylko 20,48 i 40,96 Hz przy
   elastycznej kalibracji może ponownie dać nierozstrzygający test.
   Trzeba sprawdzić to na przewidywaniach modeli przed oglądaniem EEG.
   Warunków wzrokowych nie można liczyć jako dodatkowych bodźców akustycznych.

Nie pobierano wyników statystycznych autorów ani nowych sygnałów do oceny
Candidate. Pobrane archiwa skryptów miały zgodne z manifestem MD5:
`6c671f52bc07bdfcd867d5f789d5fb90` (eksperyment) i
`90bf76f849ad790a50eb844e437e8bc9` (przetwarzanie EEG).

## SFARI — liczebność i pułapki metadanych

Sprawdzony [snapshot drzewa](https://github.com/OpenNeuroDatasets/ds006780/tree/799d1502296ba5f74033734e149160c3d333e470):
`799d1502296ba5f74033734e149160c3d333e470`. Znaleziono 129 odnośników BDF ASSR
dla 123 identyfikatorów uczestników. Jeden plik, `sub-11321` run-01,
nie ma odpowiadającego `events.tsv` w tym drzewie. Podawane w README 138 osób
dotyczy całego projektu; nie jest liczebnością gotowej kohorty ASSR.

[README](https://github.com/OpenNeuroDatasets/ds006780/blob/799d1502296ba5f74033734e149160c3d333e470/README)
opisuje cztery bloki po 100 prezentacji, 60 dB SPL i grupy TD/ASD/rodzeństwa.
Przykładowe sidecary potwierdzają 512 Hz i markery Status. Zdarzenia mają
`duration=0`, co opisuje impuls markera, nie zerową długość dźwięku.
Nazwy oddball należy uzgodnić z blokiem i kodami: przykładowa tabela zawiera
`40_Hz_Oddball` wewnątrz bloku `Block_40_Hz_Standard`, podczas gdy opis mówi
o przeciwnym tempie oddball. Nie zgadujemy częstotliwości z samej etykiety.

Przykładowy odnośnik annex deklaruje BDF 53 840 384 bajtów; nie jest to
oszacowanie wielkości całej kohorty. Nie znaleziono katalogu bodźców w drzewie.
Krótkie prezentacje wymagają nowej analizy początku i stanu ustalonego:
obecnych okien i odrzucania rozruchu nie można przenieść bez zmian.

## Pozostałe tropy

- **Curtin:** [rekord depozytu](https://researchdata.edu.au/bimodal-eegfnirs-dataset-auditory-paradigms/4067385)
  opisuje jednoczesne tony AM, Low/Medium/High i markery LSL.
  [Serwer plików](https://ddfe.curtin.edu.au/tvw4-am97/) nie odpowiedział
  na próby HTTP/HTTPS. Nie potwierdzono temp, długości/powtórzeń, fizycznych
  poziomów, pełnej licencji, rozmiaru i bodźców. LSL sam nie dowodzi
  synchronizacji akustycznej. Ten zbiór może zmienić ranking po audycie plików.
- **PARDIP:** [kolekcja 2126](https://nda.nih.gov/edit_collection.html?id=2126)
  dotyczy psychosis/affective research. Publiczny opis eksperymentu nie
  oznacza otwartego pobierania EEG. Należy sprawdzić grupę kontrolną,
  rzeczywiście udostępnione nagrania i uprawnienia, zanim zaplanujemy użycie.
- **Guérit i in. 2017:** [Zenodo](https://doi.org/10.5281/zenodo.852303)
  zawiera BDF i skalibrowane bodźce oraz markery co sekundę korygujące dryf.
  [Publikacja](https://doi.org/10.1121/1.5007757) dotyczy modulacji 88 Hz:
  interesujące dla synchronizacji i sumowania odpowiedzi, poza obecnym
  zakresem. Manifest API: 107 plików, około 49,24 GB; nie rekomendujemy
  pobierania całości jako następnego kroku.
- **ds003800:** [publikacja](https://pmc.ncbi.nlm.nih.gov/articles/PMC8800012/)
  opisuje ponownie 40 Hz. Może służyć replikacji, ale nie uzupełnia zakresu
  temp potrzebnego do rozstrzygnięcia obecnego problemu.

## Proponowany następny krok

1. Zamrozić zasady kwalifikacji i przeznaczenie osób pilotażowych przed
   odczytem EEG. Pilotażu użytego do zmian analizy nie włączamy do końcowego
   sprawdzianu. Osiem osób pilotażowych autorów nie jest automatycznie naszym
   podziałem development/holdout.
2. Sprawdzić 2–3 osoby ASSR2: kompletność BDF/logów, audio-markery,
   rekonstrukcję, poziom, segmentację i koszt obliczeń. Selektywne pobranie
   jest technicznie możliwe przez HTTP Range; zweryfikowano katalogi ZIP,
   ale nie zaimplementowano jeszcze pobierania i kontroli integralności BDF.
3. Przed pełną analizą ustalić, czy ASSR2 będzie ograniczonym testem mocy,
   czy uzasadniona jest osobna zmiana zakresu ponad 80 Hz. Sprawdzić
   rozróżnialność przewidywań i zamrozić metryki oraz kalibrację.
4. Uzupełnić brakujące kontrole/poziomy kolejnym zakwalifikowanym zbiorem.
   Nie łączyć różnych populacji i eksperymentów jak jednego losowego zbioru.

Wynik tego przeglądu nie zamyka P-12/P-05C. Dotychczasowy holdout pozostaje
zamknięty, a runtime, scoring, P-10 i kryteria promocji pozostają bez zmian.
