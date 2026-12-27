# Co dał test tonów i szumów

2026-09-22. Interpretacja po ukończeniu zamrożonego
[eksperymentu v1](rich_stimulus_screen_v1/README.md).

**Znaleźliśmy roboczy test komputerowy, który odróżnia obecny NMM od
porównywanych prostych modeli. Nie wykazaliśmy jeszcze przewagi na EEG.**

Przygotowaliśmy 36 warunków: ton, szum biały i różowy, każdy pulsujący
w sześciu tempach i na dwóch głębokościach. Najpierw znamy źródło odpowiedzi
— NMM albo prosty model — a potem sprawdzamy, czy procedura porównania
potrafi je rozpoznać mimo dodanych zakłóceń. Nie szukamy najlepszego presetu
i nie zmieniamy parametrów neuronów.

| Zestaw bodźców | Rozpoznanie NMM: development / confirmation | Najgorsze fałszywe wskazanie NMM | Roboczy próg |
| --- | --- | --- | --- |
| Same tony, 12 warunków | 96/100 / 95/100 | 27/100 / 25/100 | Niespełniony |
| Same szumy, 24 warunki | 95/100 / 93/100 | 22/100 / 17/100 | Niespełniony |
| Tony i szumy, 36 warunków | 92/100 / 94/100 | 19/100 / 20/100 | Spełniony |

Ustalony wcześniej próg wymagał co najmniej 80 poprawnych rozpoznań NMM
i najwyżej 20 fałszywych wskazań na każde 100 sztucznych eksperymentów,
w obu zbiorach losowań i dla każdego prostego źródła. Sam wysoki wynik
pierwszej kolumny nie wystarczał. W drugiej serii użyliśmy nowych szumów
nośnych i neuronalnych, zachowując przewidywania wyznaczone w pierwszej.

Najtrudniejszym przypadkiem okazała się stała odpowiedź z dodanym szumem,
czyli sytuacja bez rzeczywistych różnic między bodźcami. W pełnym panelu
fałszywe wskazanie NMM dla niestałych prostych źródeł sięgało 7/100 i 14/100.
Filtry obejmują teraz także rezonans: sam szczyt odpowiedzi przy pewnym
tempie nie jest traktowany jako dowód konieczności NMM.

**Sukces jest graniczny.** Wynik 20/100 leży dokładnie na dopuszczonym progu.
95% przedział Wilsona dla tej częstości wynosi około 13–29%; nie mamy więc
95% potwierdzenia, że rzeczywista częstość pomyłek jest najwyżej 20%.
Dla rozpoznania NMM 92/100 i 94/100 przedziały wynoszą około 85–96% oraz
88–97%. Dotyczą powtarzanych sztucznych eksperymentów przy naszych założeniach,
nie biologicznej prawdziwości NMM. Nie obniżano progów po wyniku.

Pełne wykonanie z powtórzeniem trwało około 101 s: 650 symulacji i 650 replay.
Wszystkie 780 zapisanych przebiegów wejść/wyjść odtworzyło się identycznie.
Przeszło 220 testów Python i dwa testy nowego mostu Rust. Potwierdzono
niezmienność 209 wcześniejszych artefaktów. Surowe audio i przebiegi to
około 541 MiB lokalnego cache; nie dodano ich do repozytorium.

Wyniku nie należy porównywać liczbowo jeden do jednego z wcześniejszym KV2TM.
Zmienił się projekt bodźców, poziom wirtualny, pomiar i zestaw filtrów;
nie był to kontrolowany test wpływu samego dodania szumu. Model NMM pozostał
ten sam. Nowy test dotyczy jednej miary i jednego poziomu wirtualnego.

Następny etap ma osobny warunek: trzeba znaleźć lub uzyskać EEG, dla którego
możemy odtworzyć faktyczne bodźce i użyć odpowiedniej wspólnej miary.
[Sprawdzone źródła](RICH_STIMULUS_DATASET_REVIEW_2026-09-22.md) nie pokrywają
jeszcze całej tej siatki. Jeżeli rzeczywisty zbiór ma inną siatkę, najpierw
sprawdzamy rozróżnialność właśnie jej, przed otwarciem kolejnych osób.
Nie przenosimy wyniku 36 warunków automatycznie na dowolne publiczne EEG.
Promocja modelu i oceny presetów na potrzeby człowieka pozostają otwarte.
