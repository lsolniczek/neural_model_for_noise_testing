# Niezależna ocena jakości EEG

Rozpakuj całą paczkę i otwórz `index.html` w przeglądarce. Działa bez internetu.
Ocena wymaga doświadczenia w rozpoznawaniu artefaktów EEG. Nie sprawdzaj
raportów tego repozytorium, progów automatu ani odpowiedzi innego recenzenta.
Każdy recenzent pracuje na osobnej kopii paczki i wpisuje własny identyfikator.

Oceniaj środkowe 6,25 s między pionowymi liniami; po bokach jest kontekst.
Przebiegi są surowe, bez filtrowania. Odjęto tylko medianę do wyświetlenia.
Każdy wykres ma własną, opisaną skalę µV. Fpz−Cheek to przybliżenie EOG,
pomocne w rozpoznawaniu mrugnięć; nie jest niezależnym pomiarem czystego EOG.

- **Użyteczny:** nie widać artefaktu uzasadniającego odrzucenie całego okna
  z analizy widmowej EEG Fz−Nz / FCz−Nz.
- **Zakłócony:** widoczny artefakt (np. mrugnięcie przeniesione do EEG,
  ruch, skok elektrody, spłaszczenie lub nasycenie) uzasadnia odrzucenie okna.
- **Niepewny:** na podstawie wykresu nie potrafisz tego rozstrzygnąć.

Samo wolne przesunięcie linii bazowej ani aktywność widoczna wyłącznie w
kanałach pomocniczych nie przesądzają o odrzuceniu EEG. Nie oceniaj siły
odpowiedzi na dźwięk. Przy wątpliwości wybierz „Niepewny” i opisz powód.

Wpisz identyfikator, oceniaj obrazy i dodawaj krótkie uzasadnienia. Możesz
pobrać częściowy plik JSON i później wczytać go przyciskiem „Wczytaj oceny”.
Przeglądarka nie zapisuje automatycznie postępu: pobierz JSON przed zamknięciem.
Po zakończeniu zaznacz oświadczenie o niezależnej ocenie i pobierz JSON.
Przekaż koordynatorowi plik, nie konsultując wcześniej ocen z drugą osobą.
Format `ratings_blank.json` służy również do ręcznej edycji poza przeglądarką.

Przykłady są próbką audytową. Ich proporcji nie należy interpretować jako
częstości zakłóceń w całym badaniu. Ta ocena nie jest diagnozą medyczną.
