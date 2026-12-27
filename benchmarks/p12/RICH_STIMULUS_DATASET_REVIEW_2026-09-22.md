# Bogatsze bodźce — kwalifikacja źródeł 2026-09-22

Przegląd dokumentacji i metadanych, bez otwierania nowych zapisów EEG.
Nie jest to przegląd systematyczny całej literatury. Status dostępności
dotyczy zweryfikowanych stron w dniu przeglądu.

| Źródło pierwotne | Co wnosi | Decyzja dla obecnego modelu |
| --- | --- | --- |
| [Popov i in., FieldTrip Made Easy, 2018](https://www.frontiersin.org/journals/neuroscience/articles/10.3389/fnins.2018.00711/full) | Otwarte dane/kod, 29 osób, ton 500 Hz, AM 40 Hz / 100%, 2 s, lewo, 120 prób | Jedno tempo/głębokość: nie dostarcza bogatszej siatki stacjonarnej. |
| [Petley i in., 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11000788/) | EEG przy zmianach białego szumu między AM 4 i 40 Hz; osobne zadanie behawioralne progów głębokości | Dobra motywacja dla szumu i zmian tempa; dane na prośbę. Nie mylić behawioralnej siatki głębokości z EEG. Brak gotowego otwartego źródła. |
| [Wang i in., 2025, frequency-tagged roving](https://onlinelibrary.wiley.com/doi/full/10.1111/ejn.70337) | Nośne 220/440 Hz i modulacja 40/80 Hz; zmiany i różne komponenty odpowiedzi | Dane na prośbę, umowa i zgoda komisji. Nośna i tempo współzmienne; FFR oraz ERP wykraczają poza obecny pomiar NMM. |
| [EEG Signatures of Auditory Distraction, materiały autorów](https://zenodo.org/records/15182196) | Faktycznie dostępne EEG, skrypty i złożone pejzaże dźwiękowe; paczki 5,7 GB EEG, 1,7 GB audio, 21,8 kB skrypty | Najbardziej bezpośrednio dostępna ścieżka do złożonych dźwięków, lecz zdarzenia/ERP wymagają nowej kwalifikacji; nie są odpowiednikiem poniższej siatki AM. Bez pobierania paczek. |

**Decyzja:** mały panel komputerowy ton/biały/różowy jest testem inżynierskim.
Żadne z powyższych źródeł nie kwalifikuje jeszcze pełnej siatki jako
porównania z EEG. Dokładne odtworzenie bodźców, poziomu, markerów i pomiaru
pozostaje warunkiem następnego kroku. Dostępność repozytorium nie jest
automatycznie dowodem przydatności dla tego konkretnego modelu.

Praca [Wilson i Collins 2019](https://elifesciences.org/articles/49547)
uzasadnia sprawdzenie odzyskiwania wszystkich porównywanych modeli i
ostrzeżenie, że najlepszy z rozpatrywanych modeli nie musi być prawdziwy.
Nie uzasadnia liczbowo progu 80%, liczby osób lub obecnych poziomów szumu.

Istniejące kwalifikacje ASSR2, KV2TM i pozostałych źródeł zachowujemy w
[wcześniejszym przeglądzie](EXPLORATORY_DATASET_REVIEW_2026-09-22.md).
