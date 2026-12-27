# Co pokazały pary krótkich szumów

**Ten projekt nie przeszedł ustalonego sprawdzianu rozróżnialności obecnego NMM.**

Status: `not_informative_for_current_nmm`.

Sprawdziliśmy dwa szumy po 50 ms, pięć przerw i trzy wirtualne poziomy.
Dla każdej pary policzyliśmy też oba szumy osobno oraz ciszę. Filtry
dostały te same wejścia po symulacji ucha. Nie analizowaliśmy EEG.

## Pierwsza realizacja szumu

| Wirtualny poziom | Wpływ historii I | Najmniejszy błąd odpowiedzi | Rodzina |
| --- | ---: | ---: | --- |
| 67 dB | 0.141845% | 3.25454% | linear |
| 70 dB | 0.200186% | 4.67523% | linear |
| 73 dB | 0.286397% | 6.75981% | linear |

Wpływ historii oznacza różnicę między reakcją na drugi szum po
pierwszym a reakcją na ten sam szum osobno. Obejmuje też działanie
frontendu. Niezerowy wynik sam nie dowodzi szczególnego mechanizmu NMM.

## Wszystkie proste rodziny przy 70 dB

| Rodzina | Warianty | Błąd odpowiedzi | Błąd wpływu historii |
| --- | ---: | ---: | ---: |
| zero | 1 | 100.043% | 0.200186% |
| envelope | 1 | 45.5899% | 0.196876% |
| linear | 23 | 4.67523% | 0.191678% |
| compressor | 9 | 45.5971% | 0.19686% |
| compressor_linear | 207 | 4.68393% | 0.191635% |

Oba błędy odnosimy do normy odpowiedzi izolowanej, nie do małej
różnicy między modelami. 1% jest progiem technicznym, nie pewnością
biologiczną. Wariant i skala korzystają tylko z uczących przerw;
drugiej realizacji nie używamy do ponownego dopasowania.

Zgodnie z planem zakończono po development i kontrolach.
**Drugiej realizacji nie symulowano**, bo pierwsza nie przeszła bramki.

![Przebiegi i błędy modeli](screen.png)

## Kontrole i zakres

80 trajektorii z pełnym replay; 201 identycznych par śladów.
11 dokładnych porównań z produkcyjnym kontraktem wejścia.
Kontrola dłuższej ciszy początkowej przeszła. Parametry produkcyjne
i gain=4 pozostały bez zmian. Nie utożsamiamy E−I z ludzkim P50/N100.
Nie wykazano przewagi nad EEG, poprawy snu, uwagi ani jakości presetów.
Żadne holdouty nie zostały otwarte. Publiczne EEG dla tej siatki nadal
nie jest zakwalifikowane. Wynik dotyczy zadanych parametrów i bodźców.

[Development](development.json) · [decyzja](decision.json) · [budżet](resource_usage.json) ·
[odtworzenie](../PAIRED_BURST_REPRODUCTION.md).
