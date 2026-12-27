# Lenaig2026 — odtworzenie kwalifikacji źródła

To kontrola katalogu EEG i oryginalnych dźwięków. Nie uruchamia analizy
ludzkiego EEG, symulacji NMM ani strojenia. Wynik i dalsze braki opisuje
[raport](lenaig_audio_qualification_v1/README.md).

## Środowisko

Python 3.9, zależności z `requirements-assr2.txt` oraz dodatkowo `rarfile==4.2`.
Parser sprawdza wyłącznie nagłówki archiwum, bez zewnętrznego programu
rozpakowującego i bez odczytu GDF. Nie uruchamiać adaptera MOABB: pobiera
on całe archiwum i otwiera EEG, co przekracza zakres tego etapu.

```sh
/tmp/nmm-p12-venv/bin/python -m pip install -r tools/public_eeg_benchmarks/requirements-source-inspection.txt
/tmp/nmm-p12-venv/bin/python -m unittest discover -s tests
```

## Sprawdzenie istniejącego wyniku, bez sieci

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.lenaig_stimuli verify \
  --output benchmarks/p12/lenaig_audio_qualification_v1 \
  --cache /Users/lukasz/Library/Caches/nmm/p12_lenaig_audio_v1 \
  --source-cache /Users/lukasz/Library/Caches/nmm/p12_lenaig_source_v1
```

Weryfikator ponownie czyta zapisane nagłówki RAR, kontroluje oryginalne
WAV przez SHA-256 i Git blob SHA-1, przelicza diagnostykę, odtwarza decyzję
na podstawie jawnych bramek oraz sprawdza wcześniejsze artefakty i kod.
Potrzebuje również lokalnych kopii publikacji/metadanych wymienionych
w `qualification_evidence.json`. Są w cache `p12_lenaig_source_research_v1`.
Nie przenosimy tych plików do repozytorium; receipt zawiera URL i hash.
Brak lokalnej kopii lub zmieniona zawartość powodują błąd, nie pobranie EEG.

## Ponowne pobranie wyłącznie audio

Użyć nowych katalogów; zachować ukończony wynik i kod, z którym go uzyskano.
Komenda najpierw weryfikuje istniejącą kwalifikację nagłówków, potem pobiera
przypięte drzewo Git, README i cztery WAV. Limit audio z README wynosi 8 MiB.

```sh
/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.lenaig_stimuli run \
  --output /tmp/lenaig_audio_replay \
  --cache /tmp/lenaig_audio_replay_cache \
  --source-cache /Users/lukasz/Library/Caches/nmm/p12_lenaig_source_v1

/tmp/nmm-p12-venv/bin/python -m tools.public_eeg_benchmarks.lenaig_stimuli report \
  --output /tmp/lenaig_audio_replay \
  --cache /tmp/lenaig_audio_replay_cache \
  --source-cache /Users/lukasz/Library/Caches/nmm/p12_lenaig_source_v1 \
  --evidence benchmarks/p12/lenaig_audio_qualification_v1/qualification_evidence.json
```

## Interpretacja i historia

Pierwotne porównanie dosłownych ścieżek oczekiwało dodatkowego katalogu
`EEG_24Chan_AudioStim/`. Nowszy audyt rozpoznaje faktyczne ścieżki
`EXP1/...` i `EXP2/...`: wszystkie 96 GDF są obecne. Nie należy uruchamiać
starej komendy `run_lenaig_qualification report` jako aktualnego raportu:
jej bramka dotyczy starszej konwencji ścieżek, nie logicznego kompletu.

Zachowano dwie nieudane próby przygotowania wraz z kodem i opisem błędu:
`lenaig_source_preparation_attempt_1` (odmowa HTTP przed nagłówkami) oraz
`lenaig_audio_preparation_attempt_1` (API drzewa Git odpytywane przez commit
zwróciło identyfikator commitu zamiast drzewa). W drugiej próbie nie pobrano
WAV. Poprawione pobranie rozwiązuje commit do drzewa i odpytuje jego SHA.
Te błędy techniczne nie zmieniły danych, modelu ani progów akceptacji.

Przyszła poprawka zamrożonego kodu powinna mieć osobną rewizję i zachowany
poprzedni snapshot; nie aktualizować hashów tylko po to, by kontrola przeszła.
