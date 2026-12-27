# Co daje zmiana gain przy bodźcach KV2TM

**Nie ma uzasadnienia do strojenia gain NMM na tej cesze KV2TM według zamrożonej reguły.**

Status: `do_not_fit_gain_on_kv2tm`.

To eksperyment komputerowy na bodźcach odtworzonych dla publicznego badania.
Nie dopasowywaliśmy się do EEG. Proste modele uczą się tu przewidywać
symulowany NMM, a następnie przewidują pominiętą głębokość pulsowania.
Oba tempa tej głębokości są pomijane razem.

| Wirtualny poziom nośnej | Największa różnica gain | Najbliższa prosta rodzina dla gain=4 | Błąd na pominiętych głębokościach |
| --- | ---: | --- | ---: |
| 77 dB | 1.55773% | linear | 0.51324% |
| 80 dB | 2.20915% | linear | 0.63904% |
| 83 dB | 2.93173% | linear | 0.823014% |

Próg 1% jest techniczną regułą decyzji, nie procentem trafności EEG.
Błąd dotyczy wektora mocy; pojedyncze słabe odpowiedzi mają mniejszy
wpływ na tę miarę. Dlatego JSON zawiera również błędy dB każdego
punktu, parametry każdego folda i wszystkie pary gain.

## Porównanie prostych rodzin przy głównym poziomie 80 dB i gain=4

| Rodzina | Liczba wariantów | Błąd CV | Maksymalny błąd pojedynczego punktu |
| --- | ---: | ---: | ---: |
| constant | 1 | 100.938% | 19.6335 dB |
| envelope | 1 | 12.7515% | 0.684213 dB |
| linear | 10 | 0.63904% | 0.0314487 dB |
| compressor | 9 | 81.7485% | 3.04032 dB |
| compressor_linear | 90 | 0.703925% | 0.0347518 dB |

Gain=4 względem 2,828 i 5,657: odpowiednio 0.151587% i 0.228713% różnicy kształtu.

![Różnice gain i proste alternatywy](screen.png)

## Jak interpretować wynik

Filtr ma 10 wariantów, kompresor 9, a ich połączenie 90. Połączenie
ma więcej dobieranych parametrów kształtu niż sam gain. To silniejszy
sprawdzian prostej alternatywy, nie konkurs o identycznej złożoności.
Wybór wariantu i jednej skali zawsze wykorzystuje tylko uczące głębokości.

Nawet bardzo podobne krzywe nie dowodzą, że mózg działa jak filtr.
Ograniczają wnioski możliwe z tej cechy i tego zestawu bodźców.
Nie wybraliśmy zwycięskiego mechanizmu człowieka ani najlepszego presetu.
Nie zmieniliśmy gain produkcyjnego; pozostaje 4. S4–S12 są zamknięte.

## Kontrole wykonania

594 trajektorie z replay; limit 1000. 891 identycznych par E/I/E−I.
33 historyczne czyste odpowiedzi gain=4 odtworzone dokładnie.
Wywołania symulacji: 5.55 s bez kompilacji; cache 199.0 MiB.
Zachowano stare wejścia, odpowiedzi, kod i pieczęcie. Żadnych nowych lub ponownie analizowanych próbek EEG.

[Liczby i decyzja](comparison.json) · [protokół](protocol.json) · [odtworzenie](../KV2TM_GAIN_SCREEN_REPRODUCTION.md).
