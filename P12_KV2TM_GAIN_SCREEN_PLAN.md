# P-12: czułość na gain i proste alternatywy dla bodźców KV2TM

Data: 2026-09-23. Zakres: wyłącznie syntetyczny sprawdzian możliwości
rozróżnienia modeli na bodźcach już odtworzonych dla KV2TM.
Kontynuacja [testu krzywej poziomu](benchmarks/p12/level_growth_preflight_v1/INTERPRETATION.md).
Kod, protokół, wejścia i ten plan zamrażamy przed nowymi symulacjami.

## Pytania

1. Czy dziewięć gain 1…16 daje różne kształty odpowiedzi dla dwóch temp
   pulsowania 35/40 Hz i pięciu głębokości, po usunięciu jednej skali wyjścia?
2. Czy prosty filtr lub kompresor przewiduje te same krzywe, także dla
   głębokości pominiętej podczas dopasowania?
3. Czy odpowiedź na te pytania zależy od założenia poziomu 77/80/83 dB?

Nie dopasowujemy modelu do ludzi. Nie czytamy EEG, nie pobieramy nowych
danych, nie otwieramy S4–S12. S1–S3 pozostają wcześniej znanym development.
Nie zmieniamy gain=4, jąder neuronów, dawnych raportów ani progów po wyniku.

## Wejście, pomiar i koszt

Źródło: zamrożony `kv2tm_pilot_v1/model_manifest.json` oraz odpowiadające
mu zapisane wejścia 1 kHz. Każdy plik sprawdzamy SHA256 względem starego
manifestu. Weryfikujemy też jego powiązanie z protokołem, manifestem audio
i niezmienionymi źródłami kernela/frontendu. Kopiujemy tylko wejścia modeli
i stare czyste odpowiedzi; cache EEG nie jest otwierany.

Zachowujemy wcześniejszą rekonstrukcję: nośna 1 kHz, 11 s dźwięku + 3 s
ciszy, głębokości 0,0625/0,125/0,25/0,5/1; bez wyrównywania RMS między
głębokościami. 77/80/83 dB to wirtualny poziom nośnej, nie pomiar przy uchu.
Przy pełnej modulacji RMS całego dźwięku jest większy niż RMS samej nośnej.
Nie mylimy tych poziomów z siatką 40–80 dB poprzedniego testu.

Model Normal/median, arousal 0,5, noise_std=0, pozostałe parametry bez zmian.
Gain `4*2^(k/2)`, k=−4…4. Nowy bridge używa istniejącego kernela monauralnego
i zapisuje osobno bazowy snapshot oraz parametry offline. Seed 2026092304,
Direct/replica=0/left; przy zerowym szumie nie wpływa on na przebieg.

Jak w poprzednim pilocie: średnia dwóch niezależnych populacji, jednej
otrzymującej modulowany ton, drugiej niemodulowany. Brak centralnej
binauralności. Dla czystych przebiegów identyczne wejście niemodulowane
liczymy raz na gain i poziom i wykorzystujemy we wszystkich dziesięciu
warunkach. Weryfikujemy, że każde zapisane prawe wejście jest identyczne
z kontrolą niemodulowaną. Tego współdzielenia nie przenosimy na zaszumione
niezależne uszy.

**Budżet:** 9 gain × (10 modulowanych wejść + 1 niemodulowane) × 3 poziomy
× 2 wykonania = **594 trajektorie pojedynczego ucha**. Limit 1000 wraz
z nieudanymi wywołaniami; czas symulacji do 15 min bez kompilacji, nowy
cache do 512 MiB. To nowy eksperyment; wcześniejsze 866 trajektorii nie
znika z historii. Filtry i analizy tablic nie są symulacjami neuronów.

Mierzymy tę samą cechę co historyczny czysty model KV2TM: kwadrat modułu
współczynnika `FFT/N` na dokładnym 35 lub 40 Hz, w [1,11) s, bez taper
i detrendingu, po połączeniu obu uszu. Nie jest to wcześniejsza konwencja
amplitudy szczytowej `2*FFT/N`; różnica skali nie zmienia względnych błędów.
Kontrola niemodulowana jest diagnostyką, wyłączoną z dopasowania i decyzji.
Nowe odpowiedzi gain=4 muszą odtworzyć **wszystkie 33** historyczne czyste
przebiegi po połączeniu uszu, próbka po próbce, bez nowych symulacji wzorca.

## Porównania przed zobaczeniem wyników

Osobno dla każdego poziomu, główny poziom 80 dB:

- Macierz 9×9 różnic kształtu mocy, jak w poprzednim teście. Jedna
  nieujemna skala wspólna dla dziesięciu warunków; żadnych przesunięć,
  skal dla konkretnego tempa ani logarytmicznego rozciągania krzywych.
  Raportujemy również osobne macierze dla 35 i 40 Hz jako diagnostykę.
- Skala i wariant prostego modelu są dopasowywane **do syntetycznego NMM**,
  nigdy do EEG. Walidacja leave-one-depth-out: obie częstotliwości jednej
  głębokości są odkładane jednocześnie; pozostaje osiem punktów uczących.
  Powtarzamy dla pięciu głębokości, a błąd obliczamy tylko z pominiętych
  punktów, jako `norm(prediction-target)/norm(target)`.
- Dla każdego folda skala `a=max(0, dot(x,y)/dot(x,x))` i wybór wariantu
  korzystają tylko z ośmiu punktów uczących. Zerowy mianownik daje a=0;
  remis rozstrzyga pierwszy wariant w zapisanej siatce.
- Dodatkowo: logarytmiczny błąd każdego punktu i maksimum bezwzględnego
  błędu dB dla dodatnich predykcji, aby małe moce nie znikały w samym
  globalnym RMS. Brak dodatniej predykcji jest jawny, bez podłogi mocy.

Konkurenci, wszyscy mierzeni tym samym operatorem:

| Rodzina | Warianty kształtu przed skalą |
| --- | --- |
| Stała odpowiedź | Jeden |
| Średnia obwiedni obu uszu | Jeden |
| LTI | 1/2 kaskadowe filtry; tau 2,5/5/10/20/40 ms, 10 wariantów |
| Statyczny kompresor | `c*x/(c+x)` osobno na każde ucho; c=0,001/0,003/0,01/0,03/0,1/0,3/1/3/10, 9 wariantów |
| Kompresor + LTI | Te same siatki, 90 wariantów; diagnostyka mocniejszej prostej alternatywy |

Kompresor + LTI ma więcej dobieranych parametrów niż sam gain NMM.
Nie przedstawiamy go jako porównania modeli o identycznej liczbie
parametrów. Sprawdza, czy krzywe można wyjaśnić prostym przetwarzaniem;
wybór wariantu tylko na uczących głębokościach ogranicza dopasowanie po fakcie.
Wszystkie rodziny i liczby wariantów pozostają widoczne w raporcie.

## Reguła decyzji

Próg 1% pozostaje technicznym progiem różnicy kształtu, nie błędem EEG,
progiem klinicznym ani prawdopodobieństwem prawdziwości modelu.
Nie stroimy gain na KV2TM w następnym kroku, jeżeli przy którymkolwiek
z trzech wirtualnych poziomów:

1. nawet największa różnica między gain jest <1%, albo
2. dowolna prosta rodzina przewiduje pominięte warunki bieżącego NMM
   (gain=4) z błędem ≤1%.

Jeżeli ta reguła zatrzymuje dalsze strojenie, raportujemy konkretny powód
i zakres, bez twierdzenia o równoważności biologicznych mechanizmów.
Jeżeli obie przeszkody nie wystąpią przy żadnym poziomie, wynik jedynie
uzasadnia osobny test odzyskiwania modeli przy realistycznym szumie.
Nie uruchamia automatycznie dopasowania EEG ani otwarcia holdoutu.

## Weryfikacja

Testy: dokładny operator FFT i niezależny DFT; niezmieniony mnożnik 1/N;
parowanie głębokości w foldach; brak wpływu pominiętych odpowiedzi na
skalę i wybór wariantu; tożsamość skali dla proporcjonalnych krzywych;
zera, NaN, niewłaściwe wymiary; kolejność kompresji przed łączeniem uszu;
LTI i kompresja o znanym działaniu; odrzucenie błędnego budżetu/biletu/
protokołu i hasha przed symulacją. Pełny replay obejmuje E, I i E−I.
Weryfikacja ponownie oblicza cechy, porównania i decyzję z cache bez
uruchamiania nowych trajektorii. Dotychczasowe pieczęcie są zachowane.
