# P-12 — audyt skali wejścia od WAV do neuronów

2026-09-23. Kontynuacja na polecenie użytkownika po audycie odczytu.
Plan zapisany przed nowymi obliczeniami. Znane są wcześniejsze wyniki:
lokalna liniowość i niepowodzenie rozpoznawania modeli. Obecny etap ma
wyjaśnić pochodzenie skali, bez dobierania jej do zwycięstwa NMM.

## Cel i zakres

Rozdzielić błąd implementacji od założeń modelowych i braku kalibracji
fizycznej. Prześledzić PCM → cyfrowa amplituda → wirtualne ciśnienie →
skalibrowane obwiednie 32 kanałów → ich średnia → `4*x/(1+x)` dodawane
do pobudzenia WC. To diagnostyka istniejącej implementacji, nie strojenie.

Używamy tych samych 4 oryginalnych WAV, obu uszu, 9 profili i 72 zapisanych
wejść. Zero nowych symulacji NMM, nowych osób EEG lub wyboru parametrów.
Ponownie obliczamy jedynie frontend słuchowy, niezależnie w Python/SciPy.
Zamrożone pliki Rust, zależności i stare wyniki pozostają bez zmian.

## Podstawa naukowa i granice

- [Osses Vecchi i in. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9625898/),
  DOI 10.1051/aacus/2022008 ([pełny tekst w repozytorium autorów](https://epub.oeaw.ac.at/0xc1aa5576_0x003d6d36.pdf), §3.1): porównanie ośmiu modeli wymaga uzgodnienia
  jednostek wejścia i kolejnych etapów. Nie zakładamy, że obwiednia
  ciśnienia jest już częstością wyładowań lub gotowym pobudzeniem kory.
- [Zulfiqar, Moerel i Formisano 2020](https://www.frontiersin.org/journals/computational-neuroscience/articles/10.3389/fncom.2019.00095/full):
  model słuchowy WC zachowuje strukturę tonotopową i osobno ustala
  połączenia oraz zakres pracy. Nie uzasadnia jednej średniej 32 kanałów
  ani naszych wartości 85 dB / gain 4. Nie kopiujemy parametrów między
  różnymi modelami i jednostkami.
- [Dokumentacja i kod AMT dbspl](https://amtoolbox.org/amt-1.6.0/doc/common/dbspl_code.php)
  i definicja SPL przypominają konieczność jawnej konwencji RMS/peak.
  W naszym kodzie punktem odniesienia jest RMS 20 µPa, a mianownikiem
  obwiedni amplituda szczytowa tonu 85 dB. Sprawdzamy czynnik sqrt(2).
- [Wilson i Collins 2019](https://elifesciences.org/articles/49547):
  rozpoznawanie modeli zależy od projektu eksperymentu i modeli odniesienia;
  nie jest celem kalibracji podniesienie wyłącznie wyniku odzyskiwania NMM.

Źródła sprawdzono 2026-09-23; metoda i progi niżej są naszym projektem
kontroli numerycznej. Oryginalna kwalifikacja Lenaig2026 nadal nie zawiera
pomiaru toru odtwarzania. Wartości dB wirtualnych nie stają się SPL ludzi.

## Niezależne odtworzenie frontendu

1. Zweryfikować łańcuch poprzednich wyników, PCM, cache i hashe kodu.
2. Z równań odtworzyć 32 częstotliwości ERB (50–8000 Hz), cztery zespolone
   sekcje gammatone, moduł i jednobiegunowe wygładzanie 80 Hz. SciPy
   `lfilter` realizuje równania niezależnie od pętli produkcyjnej Rust.
3. Wziąć dokładne, zamrożone 577 współczynników FIR z istniejącego kodu.
   Wykonać niezależną decymację `upfirdn`, z centrowaniem o 288 próbek
   wejścia, 48:1 i dopełnieniem zerami. Współczynniki nie są przeprojektowane.
4. Obwiednie jednostkowe obliczyć raz dla każdego z 8 uszu. Wzmocnienia
   profilu nakładać na kanały przy ich częstotliwościach środkowych.
   Liniowość względem dodatniej amplitudy pozwala współdzielić obliczenia.
   Jest to istniejące przybliżenie charakterystyki w środku kanału,
   nie dokładna filtracja ciśnienia na błonie bębenkowej.
5. Po dodatnim obcięciu jak w Rust zsumować kanały i podzielić raz przez 32.
   Porównać każdą próbkę z 72 zapisanymi wejściami: `rtol=1e-9, atol=1e-12`.
   Różnica poza tolerancją zatrzymuje analizę; nie stroimy tolerancji do wyniku.
6. Niezależnie obliczyć poziom wirtualny przez Welch (8192, symetryczne
   okno Hann, 50% overlap, bez detrendingu) i porównać z zapisanym Rust,
   tolerancja 1e-8 dB. Cała ta kontrola jest numeryczna, nie biologiczna.

## Raport etapów i diagnostyka

Pełny czas 10 s służy do RMS/peak audio i kontroli identyczności. Statystyki
obwiedni/napędu i współczynniki 40/80 liczymy w dotychczasowym [1,9) s.

- RMS dBFS każdego ucha, peak, udział energii 50–8000 Hz w estymacie Welch.
  Udział pasma to opis widma; gammatone nie jest idealną zaporą poza tym pasmem.
- Wirtualny poziom pasmowy i ciśnienie RMS; gain profilu oraz jawny
  mianownik szczytowy 85 dB. Jednostka wyjściowa jest stosunkiem amplitud.
- Średnia i maksymalna obwiednia każdego kanału, amplitudy 40/80.
  Iloraz średniej po kanałach do największej średniej kanałowej;
  efektywna liczba kanałów `sum(mean)/max(mean)`. To wskaźnik opisowy,
  nie liczba neuronów ani propozycja normalizacji aktywnymi kanałami.
- Stosunek modułu sumy zespolonych amplitud 40/80 do sumy ich modułów:
  diagnoza znoszenia faz podczas uśredniania. Zachować oba składniki.
- Obcięcia ujemnego dzwonienia FIR: liczba w całości i wewnątrz okna,
  zmiana średniej względem braku obcięcia. Nie zmieniać polityki obcięcia.
- Średnia/peak/AC RMS wejścia i przyrostu pobudzenia `gain*x/(1+x)`,
  maksymalna względna redukcja przez kompresję `x/(1+x)`.
  Iloraz AC RMS przyrostu do całkowitego SD OU 0,015 wyłącznie jako opis
  skali. Nie jest SNR w paśmie 40/80 ani testem wykrywalności odpowiedzi.
- Liniowość skali między profilami 50/60/70 o tej samej charakterystyce:
  oczekiwany czynnik sqrt(10) na każde +10 dB; brak normalizacji sygnałem.
- Tłumienie samego wygładzania 80 Hz i FIR przy 40/80, analitycznie;
  nie przypisywać mu całego tłumienia frontendu.

Nie wybieramy sumy zamiast średniej, najaktywniejszego kanału, nowego
poziomu odniesienia, dodatkowego wzmocnienia lub szumu na podstawie wyniku.
Wskazujemy w raporcie, które elementy są konwencją, które uproszczeniem,
a które mają potwierdzone przeliczenia. Odzyskiwania modeli nie powtarzamy.

## Testy i dalsza decyzja

Kontrole RMS/peak, 20 µPa, +6/+10 dB, interpolacji log-częstotliwości i
odrzucania nieważnego profilu; analityczny gammatone dla tonu w środku
kanału i bezpośrednia rekurencja; FIR względem splotu, opóźnienia i długości;
ujemne dzwonienie; średnia kontra suma, faza kanałów, kompresja i granice
okna; zmiana skali profilu; niekompletne i zmienione źródła/artefakty.
Cały zestaw Python oraz pełne powtórne obliczenie audytu offline.

Przed obliczeniami zamrażamy protokół, kod/plany i hashe poprzednich
artefaktów. Nowy katalog `lenaig_input_scale_audit_v1`; bez nowego cache.
Jeśli wystąpi niezgodność numeryczna, raportujemy ją przed propozycją
naprawy. Jeśli przeliczenia są zgodne, nie ogłaszamy potwierdzenia biologii:
zaproponujemy jawny kontrakt jednostek i oddzielny, mały plan walidacji
połączenia obwiedni z neuronami, nadal z potrzebą fizycznej kalibracji.
