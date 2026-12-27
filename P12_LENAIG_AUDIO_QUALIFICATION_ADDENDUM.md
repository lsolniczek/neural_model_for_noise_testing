# Lenaig2026 — uzupełnienie kwalifikacji oryginalnego audio

2026-09-22. Podczas czytania publikacji, przed analizą WAV i bez odczytu EEG,
znaleziono przypis prowadzący do
[repozytorium autorki](https://github.com/lenaiggueho/Supplementary-material-BIOSIGNALS).
Zamrażamy commit `017d44e63bab649d66768fdd145123328cb8b940`.
To uzupełnienie [planu źródłowego](P12_LENAIG_SOURCE_QUALIFICATION_PLAN.md),
nie zmiana progów ani zgoda na pominięcie kalibracji.

**Korekta metadanych przed WAV:** publikacja wskazuje pięć osób obecnych
w obu poziomach. Wstępne określenie „48 osób, dwie odrębne grupy” w zamrożonym
planie jest zbyt mocne: mamy 48 identyfikatorów pomiarowych, a do podziału
między grupami potrzebna jest mapa tych samych ludzi. Tekst pracy podaje
50/56 phon i omawia dodatkowy efekt dwuuszny, rekord Zenodo 60/66 phon;
nie rozstrzygamy tej różnicy przez automatyczne dodanie 10 dB SPL.

Nagłówki wykazały także brak dodatkowego korzenia katalogu oczekiwanego
przez adapter MOABB. Nowy audyt sprawdzi komplet 48 × 2 logicznych zapisów,
oddzielając faktyczną ścieżkę od kompletności danych. Zachowujemy pierwotny
katalog z wynikiem dopasowania dosłownych ścieżek. Drzewo Git przypiętego
commitu ma SHA `f1a7dc5de70b5fe975b403225cbd03691c420410`.

Wykonujemy teraz:

1. Pobranie drzewa tego commitu, README i czterech WAV, łącznie poniżej 8 MiB.
   Każdy plik sprawdzamy przez rozmiar oraz Git blob SHA-1 z przypiętego drzewa,
   dodatkowo zapisujemy SHA-256. Pliki zostają w lokalnym cache.
2. Audyt bez modyfikacji dźwięku: format, próbkowanie, długość, liczba kanałów,
   RMS/peak w skali cyfrowej, przesterowanie, zgodność kanałów i udział energii
   w zakresie wejściowym modelu 50–8000 Hz. Diagnostycznie mierzymy 40 Hz
   w obwiedni Hilberta w oknie [1,9) s; nie jest to wynik NMM lub EEG.
3. Sprawdzenie deklaracji autorów: README opisuje wyrównanie głośności zależne
   od Shure SE215-K. Sam cyfrowy WAV nie wyznacza ciśnienia akustycznego przy
   uchu. Jeśli brak pomiarów/przekształcenia toru, nie przypisujemy plikom
   umownego SPL i nie nazywamy symulacji wierną rekonstrukcją badania.
4. Oddzielny, odtwarzalny raport audio i jego hashe. Sprawdzenie nie analizuje
   próbek EEG; brak nowych symulacji NMM, nowych osób i strojenia.

Testy: rozmiary/Git hash, zmienione dane, niebezpieczne ścieżki, limit pobrania,
niekompletna lista WAV, format PCM, rozróżnienie mono/stereo, cyfrowe RMS,
znany sygnał AM40 i wykrycie istotnej energii poza pasmem modelu.

Jeśli kwalifikację zatrzyma tor odtwarzania lub mapowanie źródła, przygotujemy
konkretną listę brakujących informacji dla autorów. Nie wyślemy wiadomości
bez osobnego polecenia użytkownika. Opublikowane wyniki zbiorcze przeczytanej
pracy są już znane; przyszły pilotaż nie będzie deklarowany jako całkowicie ślepy.
