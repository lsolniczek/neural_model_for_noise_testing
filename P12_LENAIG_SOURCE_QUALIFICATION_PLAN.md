# P-12 — kwalifikacja Lenaig2026 przed następnym EEG

2026-09-22. Kontynuacja po teście 36 warunków. Wybrany trop:
[Guého / Orange, Zenodo 21156618](https://zenodo.org/records/21156618),
DOI 10.5281/zenodo.21156618. 48 osób, cztery nośne (ton, szum brązowy,
cykady, kot), AM 40 Hz / 100%, 10 s, cisza kontrolna, dwie odrębne grupy
po 24 osoby przy 60 i 66 phonach. To nowa kwalifikacja, nie odpowiednik
pełnego panelu 36 warunków ani potwierdzenie wyniku poprzedniego testu.

## Cel i kolejność bramek

1. **Dostęp do źródła.** Utrwalić rekord Zenodo, rozmiar i opublikowaną sumę
   kontrolną archiwum, wersję oraz opis licencji. Odczytać rzeczywistą listę
   plików z archiwum, dokumentację i kod bodźców; nie analizować próbek EEG.
2. **Rekonstrukcja bodźców.** Wymagane oryginalne audio lub kompletny
   generator, konkretne realizacje losowe/sygnatury plików, przypisanie
   czterech bodźców do eksperymentów, długość, modulacja, kanały i skalowanie.
   Inne nagranie kota lub podobny brązowy szum nie zastąpią oryginału.
3. **Poziomy i zgodność pomiaru.** Phon nie jest automatycznie dB SPL.
   Sprawdzić zasadę wyrównania głośności, wzmocnienia i kalibrację toru.
   Nie łączyć grup 60/66 phon jako warunków jednej osoby. Sprawdzić
   oryginalną definicję SNR; nie utożsamiać jej z naszym logarytmem mocy.
4. **Mały test dokładnych bodźców**, wyłącznie jeśli kroki 1–3 pozwalają
   jednoznacznie zdefiniować wejście modelu. Przed uruchomieniem zapisać
   osobny protokół z hashami audio, wspólną miarą i podziałem danych.
   Budżet najwyżej 1500 symulacji z replay, bez strojenia NMM. Używać
   faktycznej siatki źródła; nie przenosić 92–94/100 z wcześniejszej siatki.
5. **EEG dopiero po kwalifikacji.** Nowy plan QC i pilotażu trzech osób
   development zostanie zamrożony przed odczytem ich sygnałów. W tej
   kwalifikacji nie otwieramy sygnałów indywidualnych ani holdoutów.

## Wykonanie techniczne i budżet źródłowy

Archiwum zawiera około 2,27 GB. Najpierw czytamy tylko nagłówki RAR przez
żądania HTTP Range, z limitem 8 MiB i 512 żądań. Sprawdzamy odpowiedź 206,
dokładny zakres, rozmiar całego obiektu i brak kompresji HTTP. Jeżeli serwer
podaje ETag, wymagamy jego stałości. Próba dostępu do Zenodo pokazała brak
ETag: w takim przypadku jawnie raportujemy słabszą kontrolę, sprawdzamy
przypięty rekord pliku przed i po odczycie oraz CRC nagłówków, ale nie
deklarujemy weryfikacji niezmienności całego obiektu podczas transmisji.
Zapisujemy pobrane zakresy i ich SHA-256. To kwalifikacja nagłówków: nie
deklarujemy weryfikacji pełnego MD5 archiwum bez odczytania całego pliku.
Parser RAR pracuje w trybie ścisłym; nie rozpakowuje plików EEG.

Jeśli potrzebne audio/metadane istnieją, można pobrać archiwum w limicie
3 GB, zweryfikować opublikowane MD5 i lokalne SHA-256, po czym wyodrębnić
tylko jawnie dopuszczone audio, dokumentację i kod. Jeśli nagłówki pokazują
brak bodźców, nie pobieramy gigabajtów samych zapisów EEG. Dokumentacja
internetowa: ograniczone, zapisywane kopie rekordów/kodu/publikacji.
Nie uruchamiamy pobranego kodu ani nie kontaktujemy autorów automatycznie.

Raport rozdziela: dostępność EEG, dostępność bodźców, znajomość poziomów,
możliwość uczciwego pomiaru, rozróżnialność modeli. Brak informacji oznacza
`not_qualified`, nie zgodę na zgadywanie. Zatrzymanie na konkretnej brakującej
informacji jest zakończonym wynikiem kwalifikacji, nie walidacją biologiczną.

## Testy i zachowanie poprzednich wyników

- Syntetyczny serwer Range: zgodny odczyt, seek/EOF, powtórne użycie cache,
  przekroczony budżet, zły zakres, pełny plik zamiast zakresu, zmiana ETag,
  obcięte odpowiedzi i uszkodzony zapis cache muszą dawać właściwy wynik.
- Katalog źródła: odrzucenie niebezpiecznych i zdublowanych ścieżek;
  rozpoznanie audio/metadanych i EEG, nie utożsamiać nazwy `AudioStim`
  z obecnością audio; wymagany komplet osób/runów według źródła.
- Bramka: brak któregokolwiek wymaganego elementu bodźców/poziomu blokuje
  symulację dokładnego badania oraz nową analizę EEG.
- Weryfikacja zamrożonego poprzedniego eksperymentu i jego łańcucha hashów
  przed i po pracy; nowy katalog wyników i nowe pliki narzędzi.

Po zakończeniu zapisujemy konkretny wynik, brakujące elementy i następny
wykonalny krok. Progu 80/100 ani parametrów modelu nie zmieniamy.
