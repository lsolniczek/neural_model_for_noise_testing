"""Run 648 virtual ear simulations plus exact replay, without human EEG access."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import time

from tools.public_eeg_benchmarks import lenaig_sensitivity as s
from tools.public_eeg_benchmarks import lenaig_stimuli as source
from tools.public_eeg_benchmarks import run_rich_stimulus_screen as old_runner
from tools.public_eeg_benchmarks import run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity
from tools.public_eeg_benchmarks.kv2tm_source import ROOT, sha256

load, write = previous.load, s.write_json
CODE = ['src/bin/p12_lenaig_sensitivity_bridge.rs', 'tools/public_eeg_benchmarks/lenaig_sensitivity.py',
        'tools/public_eeg_benchmarks/run_lenaig_sensitivity.py', 'tests/public_eeg_benchmarks/test_lenaig_sensitivity.py',
        'P12_LENAIG_CALIBRATION_SENSITIVITY_PLAN.md']
SOURCE_MAP = {**old_runner.SOURCE_MAP, 'bridge': CODE[0]}
DEFAULT_AUDIO = Path.home()/'Library/Caches/nmm/p12_lenaig_audio_v1'
DEFAULT_HEADERS = Path.home()/'Library/Caches/nmm/p12_lenaig_source_v1'


def protected(source_cache, header_cache):
    source.verify(s.SOURCE, source_cache, header_cache)
    frozen = dict(load(s.SOURCE/'preparation_seal.json')['protected_sha256'])
    frozen.update({str(p.relative_to(ROOT)): sha256(p) for p in s.SOURCE.iterdir() if p.is_file()})
    return frozen


def fresh_paths(output, cache, source_cache, header_cache):
    output, cache = old_runner.fresh_paths(output, cache)
    for new in (output, cache):
        for existing in (s.SOURCE, Path(source_cache).resolve(), Path(header_cache).resolve()):
            if new == existing or new.is_relative_to(existing) or existing.is_relative_to(new):
                raise ValueError('Cannot overlap qualified source or source cache')
    return output, cache


def check_manifest(manifest, protocol_hash):
    if manifest['source_sha256'] != {k: sha256(ROOT/p) for k, p in SOURCE_MAP.items()}:
        raise ValueError('Stale sensitivity bridge')
    if (manifest['revision'] != s.REVISION or manifest['protocol_sha256'] != protocol_hash or
            manifest['simulation'] != s.protocol()['simulation'] or manifest['ear_simulations'] != 648 or
            manifest['physical_SPL'] is not None or manifest['measured_calibration_available'] is not False):
        raise ValueError('Invalid bridge protocol, budget or calibration claim')


def bridge_run(bridge, output, cache, name):
    with (output/(name+'.log')).open('x') as log:
        subprocess.run([str(bridge), '--protocol', str(output/'protocol.json'), '--audio', str(cache/'audio'),
            '--output-dir', str(cache/name)], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
    manifest = load(cache/name/'manifest.json')
    check_manifest(manifest, sha256(output/'protocol.json'))
    shutil.copyfile(cache/name/'manifest.json', output/(name+'_manifest.json'))
    return manifest


def descriptors(manifest):
    for row in manifest['conditions']:
        yield row['input']
        yield row['candidate_zero_noise']
        yield from (r['trace'] for r in row['candidate_noisy'])


def check_replay(model, replay, cache):
    a, b = dict(model), dict(replay)
    a.pop('execution_seconds')
    b.pop('execution_seconds')
    if a != b:
        raise ValueError('Replay changed metadata or responses')
    count = 0
    for descriptor in descriptors(model):
        for stage in ('model', 'replay'):
            if s.rich.load_trace(cache/stage, descriptor).shape != (10000,):
                raise ValueError('Incomplete replay response')
        count += 1
    if count != 720:
        raise ValueError('Need 720 replayed input/response traces')
    return count


def report(output, result, model):
    summary = result['summary']
    write(output/'summary.json', summary)
    table = []
    for mode in s.MODES:
        for p in s.profiles():
            rows = [r for r in summary['rows'] if r['mode'] == mode and r['profile_id'] == p['id']]
            dev, confirm = rows
            table.append(f"| {mode} | {p['id']} | {dev['NMM_correct']} / {confirm['NMM_correct']} | "
                f"{dev['worst_false_NMM']} / {confirm['worst_false_NMM']} | {'TAK' if dev['passed'] else 'NIE'} |")
    if summary['robust_within_tested_grid']:
        decision = 'Porównanie przeszło robocze kryteria we wszystkich dziewięciu wariantach przy stałym profilu przewidywań.'
    elif summary['all_profiles_passed']['matched_profile']:
        decision = 'Znajomość profilu pozwala przejść kryteria, ale błędne założenie kalibracji je narusza. Wynik jest wrażliwy na kalibrację.'
    else:
        decision = 'Nie uzyskano odpornego rozpoznawania NMM. Nawet znajomość profilu nie zapewnia przejścia kryteriów w całej siatce.'
    text = f'''# Lenaig2026 — wrażliwość na założenia kalibracji

{decision}

**To wynik testu komputerowego. Fizyczna kalibracja i źródłowe porównanie
z EEG nadal nie są zakwalifikowane.** Użyto czterech oryginalnych WAV,
bez analizy ludzkiego EEG, zmian neuronów i dopasowywania toru do wyników EEG.

## Wyniki wszystkich zadanych wariantów

Każda liczba to wynik na 100 sztucznych eksperymentów przy SD szumu 0,3.
Kolejność w komórkach: development / confirmation. Wymagane ≥80 poprawnych
NMM i ≤20 fałszywych NMM z każdego prostego źródła, w obu fazach, bez
przekroczeń limitu napędu. `fixed_reference` używa zawsze przewidywań
60/flat, a `matched_profile` zakłada znajomość testowanego profilu.

| Tryb | Profil | Poprawne NMM /100 | Najwięcej fałszywych NMM /100 | Obie fazy przeszły |
| --- | --- | --- | --- | --- |
{chr(10).join(table)}

`g50/g60/g70` oznacza wirtualny poziom dla sygnału odniesienia −20 dBFS
przy 1 kHz. Nie oznacza poziomu każdego z plików ani poziomów eksperymentu.
`flat/bass/treble` to neutralna charakterystyka lub odchylenia ±6 dB na
krańcach 50/8000 Hz, zakotwiczone w 0 dB przy 1 kHz. To dziewięć założeń
testowych; nie znamy prawdopodobieństwa ich zgodności z torem autorów.

Pełne macierze pomyłek, remisy, wszystkie SD (0/0,1/0,3/0,6), przedziały
Wilsona 95% i podobieństwo czystego NMM do obwiedni są w `model_design.json`.
`model_features.json` zawiera cechy obu uszu, poziomy wirtualne i kontrolę
napędu. Remisy nie liczą się jako rozpoznanie NMM. 80/100 nie oznacza
80% pewności, że model opisuje człowieka.

## Co sprawdziliśmy

Zachowano cyfrowe proporcje czterech nagrań i kanały stereo. Każde ucho
symulowano osobno; uśredniano moc L/R po spójnym uśrednieniu replik przy
40 Hz w [1,9) s. To proxy modelowe, nie miara autorów odnoszona do ciszy.
Porównano stałą, obwiednię, 22 warianty filtrów i NMM. Dopasowanie skali,
przesunięcia i wybór filtra używają tylko treningowych osób/nośnych.

Jedna częstotliwość utrudnia odróżnienie filtrów od obwiedni: stałe
wzmocnienie filtra może zostać pochłonięte przez skalę pomiaru. Dziewięciu
profili nie łączono w dodatkowe bodźce jednej osoby. Confirmation zmienia
szum neuronalny, a nie nagrania lub ludzi. Profil odniesienia ustalono
przed obliczeniami. Nie wybierano najkorzystniejszego wariantu po wyniku.

648 symulacji + 648 pełnego powtórzenia = **1296**, limit 1500.
720 przebiegów wejścia/odpowiedzi porównanych z replay. Pierwszy przebieg
binarki trwał {model['execution_seconds']:.1f} s. Łączny czas i hashe
w `result_seal.json`; kontrola źródeł, audio, wcześniejszych artefaktów,
powtórzenie obliczeń cech i decyzji w `verification.json`.

## Następny krok

Kod decyzji: `{summary['next_step']}`. Pozytywny wynik wymagałby nadal
pomiarów odtwarzania przed wiernym testem źródła. Przy niepowodzeniu także
w trybie znanego profilu trzeba sprawdzić ograniczenia czterech bodźców
i miary 40 Hz przed kolejnymi symulacjami. Kalibracja nie gwarantuje
rozróżnialności modeli. Nie rozszerzamy automatycznie siatki ani nie stroimy NMM.

Rzeczywiste pomiary toru pozostają potrzebne: [przygotowane pytania do autorów](../lenaig_audio_qualification_v1/AUTHOR_REQUEST_DRAFT.md).
Wiadomości nie wysłano. [Plan i uzasadnienie](../../../P12_LENAIG_CALIBRATION_SENSITIVITY_PLAN.md),
[kwalifikacja źródła](../lenaig_audio_qualification_v1/README.md).
'''
    (output/'README.md').write_text(text)


def verify(output, cache, source_cache, header_cache):
    seal = previous.check_seal(output, 'design_seal.json')
    previous.check_seal(output, 'result_seal.json')
    protected(source_cache, header_cache)
    if load(output/'protocol.json') != s.protocol():
        raise ValueError('Frozen protocol changed')
    phash = sha256(output/'protocol.json')
    audio = load(output/'audio_manifest.json')
    if load(cache/'audio/manifest.json') != audio:
        raise ValueError('Prepared audio manifest changed')
    s.check_audio(cache/'audio', audio, source_cache, phash)
    model, replay = load(output/'model_manifest.json'), load(output/'replay_manifest.json')
    for name, manifest in (('model', model), ('replay', replay)):
        check_manifest(manifest, phash)
        if load(cache/name/'manifest.json') != manifest:
            raise ValueError('Model cache manifest changed')
    count = check_replay(model, replay, cache)
    features = s.extract(cache/'model', model, audio, phash)
    if features != load(output/'model_features.json'):
        raise ValueError('Feature replay changed')
    result = s.design(features)
    if result != load(output/'model_design.json') or result['summary'] != load(output/'summary.json'):
        raise ValueError('Recovery decision replay changed')
    if (output/'verification.json').exists():
        integrity.validate_hashes(output, load(output/'verification.json')['artifacts_sha256'])
    return {'protected_files_unchanged': len(seal['protected_sha256']), 'original_WAVs_verified': 4,
        'prepared_ear_waveforms_exact': 8, 'identical_replayed_traces': count,
        'features_replayed_identically': True, 'recovery_replayed_identically': True,
        'total_NMM_simulations_including_replay': 1296, 'new_human_EEG_opened': False,
        'physical_calibration_qualified': False, 'promotion_allowed': False}


def run(bridge, output, cache, source_cache, header_cache):
    output, cache = fresh_paths(output, cache, source_cache, header_cache)
    bridge = Path(bridge).resolve()
    if not bridge.is_file():
        raise ValueError('Build p12_lenaig_sensitivity_bridge first')
    old = protected(source_cache, header_cache)
    code = dict(load(s.SOURCE/'preparation_seal.json')['code_sha256'])
    code.update({p: sha256(ROOT/p) for p in (*CODE, *SOURCE_MAP.values())})
    output.mkdir(parents=True)
    cache.mkdir(parents=True)
    write(output/'protocol.json', s.protocol())
    previous.seal(output, 'design_seal.json', ['protocol.json'], code_sha256=code, protected_sha256=old,
        bridge_binary_sha256=sha256(bridge), versions=integrity.versions(),
        simulation_budget_including_replay=1296, scientific_hard_limit=1500,
        source_qualification_unchanged='not_qualified', scope='virtual_sensitivity_user_authorized')
    start = time.monotonic()
    audio = s.make_audio(cache/'audio', source_cache, sha256(output/'protocol.json'))
    write(output/'audio_manifest.json', audio)
    s.check_audio(cache/'audio', audio, source_cache, sha256(output/'protocol.json'))
    print('Plan sealed; original eight ear waveforms verified; running 648 simulations', flush=True)
    model = bridge_run(bridge, output, cache, 'model')
    features = s.extract(cache/'model', model, audio, sha256(output/'protocol.json'))
    write(output/'model_features.json', features)
    print('Responses extracted; evaluating all nine profiles in both modes', flush=True)
    result = s.design(features)
    write(output/'model_design.json', result)
    report(output, result, model)
    print('Recovery complete; replaying all 648 neural simulations', flush=True)
    replay = bridge_run(bridge, output, cache, 'replay')
    check_replay(model, replay, cache)
    previous.check_seal(output, 'design_seal.json')
    if sha256(bridge) != load(output/'design_seal.json')['bridge_binary_sha256']:
        raise ValueError('Executable changed')
    previous.seal(output, 'result_seal.json', [p.name for p in output.iterdir() if p.is_file()], execution=integrity.execution(start))
    validation = verify(output, cache, source_cache, header_cache)
    validation['verified_at_utc'] = integrity.now()
    validation['artifacts_sha256'] = {p.name: sha256(p) for p in output.iterdir() if p.is_file()}
    write(output/'verification.json', validation)
    print({k: v for k, v in validation.items() if k != 'artifacts_sha256'}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['run', 'verify'])
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--source-cache', default=DEFAULT_AUDIO, type=Path)
    parser.add_argument('--header-cache', default=DEFAULT_HEADERS, type=Path)
    parser.add_argument('--bridge', default=ROOT/'target/release/p12_lenaig_sensitivity_bridge', type=Path)
    args = parser.parse_args()
    paths = [p.resolve() for p in (args.output, args.cache, args.source_cache, args.header_cache)]
    if args.command == 'run':
        run(args.bridge, *paths)
    else:
        print(verify(*paths))


if __name__ == '__main__':
    main()
