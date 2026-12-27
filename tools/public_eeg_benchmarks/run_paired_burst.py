"""Run the sealed paired-burst screen, stopping after development if it fails."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import numpy as np
import scipy
from tools.public_eeg_benchmarks import paired_burst as c
from tools.public_eeg_benchmarks.run_input_drive_contract import validate_hashes, validate_locations
from tools.public_eeg_benchmarks.level_growth import cache_bytes

DEFAULT_OUTPUT = c.ROOT/'benchmarks/p12/paired_burst_v1'
DEFAULT_CACHE = Path.home()/'Library/Caches/nmm/p12_paired_burst_v1'


def protected():
    old = c.ROOT/'benchmarks/p12/kv2tm_gain_screen_v1'
    seal = c.load(old/'design_seal.json')
    result = {}
    for key in ['code_sha256', 'protected_sha256']:
        validate_hashes(c.ROOT, seal[key])
        result.update(seal[key])
    validate_hashes(old, c.load(old/'result_seal.json')['artifacts_sha256'])
    result.update({str(p.relative_to(c.ROOT)):c.sha(p) for p in old.iterdir() if p.is_file()})
    for name in ['KV2TM_GAIN_SCREEN_REPRODUCTION.md', 'KV2TM_GAIN_SCREEN_VALIDATION.md', 'KV2TM_GAIN_SCREEN_VALIDATION.json']:
        p = c.ROOT/'benchmarks/p12'/name
        result[str(p.relative_to(c.ROOT))] = c.sha(p)
    return result


def code_hashes():
    names = ['src/bin/p12_paired_burst_bridge.rs', 'tools/public_eeg_benchmarks/paired_burst.py',
        'tools/public_eeg_benchmarks/run_paired_burst.py', 'tools/public_eeg_benchmarks/paired_burst_protocol_v1.json',
        'tests/public_eeg_benchmarks/test_paired_burst.py', 'P12_PAIRED_BURST_IMPLEMENTATION_PLAN.md',
        'benchmarks/p12/PAIRED_BURST_DATASET_REVIEW_2026-09-23.md', 'benchmarks/p12/PAIRED_BURST_REPRODUCTION.md']
    return {n:c.sha(c.ROOT/n) for n in names}


def reserve(path, phase, output, protocol_hash, audio_hash):
    ledger = c.load(path)
    if phase not in c.PHASES or ledger['protocol_sha256'] != protocol_hash or ledger['audio_manifest_sha256'] != audio_hash or ledger['hard_limit'] != 200:
        raise ValueError('Invalid budget identity')
    entries = ledger['reservations']
    counts = [r['trajectories'] for r in entries]
    if any(type(v) is not int or v <= 0 for v in counts) or sum(counts)+c.COUNTS[phase] > 200:
        raise ValueError('Invalid/exceeded budget')
    if output.exists() or any(r['output'] == str(output.resolve()) for r in entries):
        raise ValueError('Output already exists/reserved')
    ticket = f't{len(entries):03d}'
    entries.append(dict(ticket=ticket, phase=phase, trajectories=c.COUNTS[phase], output=str(output.resolve())))
    tmp = path.with_suffix('.tmp')
    c.write(tmp, ledger)
    tmp.replace(path)
    return ticket


def expected_phases(development):
    return c.PHASES if development['gate']['passed'] else c.PHASES[:3]


def validate_budget(output, cache, development):
    phases = expected_phases(development)
    entries = []
    for phase in phases:
        for name in [phase, phase+'_replay']:
            entries.append(dict(ticket=f't{len(entries):03d}', phase=phase, trajectories=c.COUNTS[phase], output=str(cache/name)))
    expected = dict(protocol_sha256=c.sha(output/'protocol.json'), audio_manifest_sha256=c.sha(cache/'audio/manifest.json'),
                    hard_limit=200, reservations=entries)
    if c.load(cache/'budget.json') != expected or c.load(output/'budget.json') != expected:
        raise ValueError('Unexpected reservation history')
    for e in entries:
        if not (cache/(e['ticket']+'.started')).is_file():
            raise ValueError('Unclaimed execution ticket')
    if set(cache.glob('*.started')) != {cache/(e['ticket']+'.started') for e in entries}:
        raise ValueError('Unexpected claimed ticket')
    for phase in set(c.PHASES)-set(phases):
        if (cache/phase).exists() or (cache/(phase+'_replay')).exists():
            raise ValueError('Confirmation ran after failed gate')
    resource = c.load(output/'resource_usage.json')
    count = sum(e['trajectories'] for e in entries)
    if resource['reserved_ear_trajectories'] != count or count not in [80, 152] or resource['hard_limit'] != 200:
        raise ValueError('Resource count mismatch')
    if resource['cache_bytes'] != cache_bytes(cache) or resource['cache_bytes'] > 512*2**20 or not 0 <= resource['compute_wall_seconds'] <= 300:
        raise ValueError('Resource limit or recorded size mismatch')
    return resource


def verification_summary(development, confirmation):
    rows = development['verification'] + (confirmation['verification'] if confirmation else [])
    return dict(completed_ear_trajectories=sum(r['completed_ear_trajectories'] for r in rows),
        replay_trace_pairs=sum(r['replay_trace_pairs'] for r in rows),
        bridge_seconds=sum(r['bridge_seconds'] for r in rows),
        production_trace_matches=development['controls']['production_matches'],
        confirmation_executed=confirmation is not None)


def plot_and_report(output, development, confirmation, decision):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    main = development['levels'][1]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), layout='constrained')
    t = np.arange(250)
    iso = np.array(main['target']['isolated'])
    cond = np.array(main['target']['conditional'])
    best = min(c.FAMILIES, key=lambda f:main['families'][f]['error_response'])
    pred = np.array(main['families'][best]['predictions']['conditional'])
    scale = np.max(abs(iso[0]))
    axes[0].plot(t, iso[0]/scale, label='B alone')
    axes[0].plot(t, cond[0]/scale, label='B after A (NMM)')
    axes[0].plot(t, pred[0]/scale, '--', label=best)
    axes[0].set(title='70 dB, 25 ms silent gap', xlabel='Time from B onset (ms)', ylabel='Response / isolated peak')
    axes[0].legend(fontsize=8)
    for row in development['levels']:
        history = np.array(row['target']['history'])
        isolated = np.array(row['target']['isolated'])
        ratios = 100*np.linalg.norm(history, axis=1)/np.linalg.norm(isolated, axis=1)
        axes[1].plot(c.GAPS, ratios, 'o-', label=f'{row["level_db"]} dB')
    axes[1].set(title='Effect of prior burst', xlabel='Silent gap (ms)', ylabel='History difference / isolated response (%)', xscale='log')
    axes[1].legend(fontsize=8)
    names = ['Zero', 'Envelope', 'LTI', 'Compression', 'Compression + LTI']
    for i, key in enumerate(['error_response', 'error_history']):
        values = [100*main['families'][f][key] for f in c.FAMILIES]
        axes[2].bar(np.arange(5)+(i-.5)*.35, np.maximum(values, 1e-12), width=.35, label=key.replace('error_', ''))
    axes[2].axhline(1, color='black', linestyle='--', label='1% screen threshold')
    axes[2].set(title='Held-gap errors, 70 dB', ylabel='Error / isolated response (%)', yscale='log', xticks=range(5), xticklabels=names)
    axes[2].tick_params(axis='x', rotation=30)
    axes[2].legend(fontsize=8)
    for ax in axes:
        ax.grid(alpha=.2)
    fig.savefig(output/'screen.png', dpi=160)
    fig.savefig(output/'screen.svg')
    plt.close(fig)
    status = decision['status']
    verdict = {'not_informative_for_current_nmm':'Ten projekt nie przeszedł ustalonego sprawdzianu rozróżnialności obecnego NMM.',
        'not_replicated':'Różnica z pierwszej realizacji nie została potwierdzona na drugiej.',
        'candidate_for_noise_recovery':'Projekt przeszedł test bez szumu; potrzebny osobny sprawdzian z zakłóceniami.'}[status]
    lines = ['# Co pokazały pary krótkich szumów', '', '**'+verdict+'**', '', f'Status: `{status}`.', '',
        'Sprawdziliśmy dwa szumy po 50 ms, pięć przerw i trzy wirtualne poziomy.',
        'Dla każdej pary policzyliśmy też oba szumy osobno oraz ciszę. Filtry',
        'dostały te same wejścia po symulacji ucha. Nie analizowaliśmy EEG.', '',
        '## Pierwsza realizacja szumu', '',
        '| Wirtualny poziom | Wpływ historii I | Najmniejszy błąd odpowiedzi | Rodzina |',
        '| --- | ---: | ---: | --- |']
    for row in development['levels']:
        f = min(c.FAMILIES, key=lambda n:row['families'][n]['error_response'])
        lines.append(f"| {row['level_db']} dB | {100*row['history_fraction']:.6g}% | {100*row['families'][f]['error_response']:.6g}% | {f} |")
    lines += ['', 'Wpływ historii oznacza różnicę między reakcją na drugi szum po',
        'pierwszym a reakcją na ten sam szum osobno. Obejmuje też działanie',
        'frontendu. Niezerowy wynik sam nie dowodzi szczególnego mechanizmu NMM.', '',
        '## Wszystkie proste rodziny przy 70 dB', '',
        '| Rodzina | Warianty | Błąd odpowiedzi | Błąd wpływu historii |', '| --- | ---: | ---: | ---: |']
    for f in c.FAMILIES:
        v = main['families'][f]
        lines.append(f"| {f} | {len(development['baseline_labels'][f])} | {100*v['error_response']:.6g}% | {100*v['error_history']:.6g}% |")
    lines += ['', 'Oba błędy odnosimy do normy odpowiedzi izolowanej, nie do małej',
        'różnicy między modelami. 1% jest progiem technicznym, nie pewnością',
        'biologiczną. Wariant i skala korzystają tylko z uczących przerw;',
        'drugiej realizacji nie używamy do ponownego dopasowania.', '']
    if confirmation is None:
        lines += ['Zgodnie z planem zakończono po development i kontrolach.',
                  '**Drugiej realizacji nie symulowano**, bo pierwsza nie przeszła bramki.']
    else:
        lines += ['Druga realizacja została oceniona z zamrożonymi dopasowaniami pierwszej.',
                  'Jej pełne wyniki: [confirmation.json](confirmation.json).']
    checks = verification_summary(development, confirmation)
    lines += ['', '![Przebiegi i błędy modeli](screen.png)', '', '## Kontrole i zakres', '',
        f"{checks['completed_ear_trajectories']} trajektorii z pełnym replay; {checks['replay_trace_pairs']} identycznych par śladów.",
        f"{checks['production_trace_matches']} dokładnych porównań z produkcyjnym kontraktem wejścia.",
        'Kontrola dłuższej ciszy początkowej przeszła. Parametry produkcyjne',
        'i gain=4 pozostały bez zmian. Nie utożsamiamy E−I z ludzkim P50/N100.',
        'Nie wykazano przewagi nad EEG, poprawy snu, uwagi ani jakości presetów.',
        'Żadne holdouty nie zostały otwarte. Publiczne EEG dla tej siatki nadal',
        'nie jest zakwalifikowane. Wynik dotyczy zadanych parametrów i bodźców.', '',
        '[Development](development.json) · [decyzja](decision.json) · [budżet](resource_usage.json) ·',
        '[odtworzenie](../PAIRED_BURST_REPRODUCTION.md).', '']
    (output/'INTERPRETATION.md').write_text('\n'.join(lines))


def verify(output, cache):
    output, cache = output.resolve(), cache.resolve()
    validate_hashes(output, c.load(output/'result_seal.json')['artifacts_sha256'])
    seal = c.load(output/'design_seal.json')
    for key in ['code_sha256', 'protected_sha256']:
        validate_hashes(c.ROOT, seal[key])
    validate_hashes(cache/'audio', seal['audio_sha256'])
    if seal['protocol_sha256'] != c.sha(output/'protocol.json'):
        raise ValueError('Protocol seal differs')
    c.validate_audio(cache/'audio', output/'protocol.json')
    dev = c.analyze_development(cache, output/'protocol.json')
    con = c.analyze_confirmation(cache, output/'protocol.json', dev) if dev['gate']['passed'] else None
    for name, value in [('development', dev), ('confirmation', con), ('decision', c.final_decision(dev['gate'], con['gate'] if con else None)),
                        ('verification', verification_summary(dev, con))]:
        if c.load(output/(name+'.json')) != value:
            raise ValueError('Analysis did not reproduce: '+name)
    for phase in expected_phases(dev):
        for name in [phase, phase+'_replay']:
            if c.sha(cache/name/'manifest.json') != c.sha(output/(name+'_manifest.json')):
                raise ValueError('Archived manifest differs')
    if c.sha(cache/'audio/manifest.json') != c.sha(output/'audio_manifest.json'):
        raise ValueError('Archived audio manifest differs')
    return dict(**verification_summary(dev, con), **validate_budget(output, cache, dev),
                decision=c.final_decision(dev['gate'], con['gate'] if con else None))


def run(output, cache):
    output, cache = validate_locations(output, cache)
    frozen = protected()
    output.mkdir(parents=True)
    cache.mkdir(parents=True)
    (cache/'runner.lock').touch(exist_ok=False)
    c.write(output/'protocol.json', c.protocol())
    start = time.monotonic()
    c.prepare_audio(cache/'audio', output/'protocol.json')
    seal = dict(protocol_sha256=c.sha(output/'protocol.json'), code_sha256=code_hashes(), protected_sha256=frozen,
        audio_sha256={p.name:c.sha(p) for p in (cache/'audio').iterdir()}, sealed_before_simulation=True,
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        runtime=dict(python=sys.version, numpy=np.__version__, scipy=scipy.__version__, platform=platform.platform()))
    c.write(output/'design_seal.json', seal)
    audio_hash = c.sha(cache/'audio/manifest.json')
    c.write(cache/'budget.json', dict(protocol_sha256=seal['protocol_sha256'], audio_manifest_sha256=audio_hash, hard_limit=200, reservations=[]))
    build_start = time.monotonic()
    with (output/'build.log').open('w') as log:
        subprocess.run(['cargo', 'build', '--offline', '--locked', '--release', '--bin', 'p12_paired_burst_bridge'], cwd=c.ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
    build_seconds = time.monotonic()-build_start
    binary = c.ROOT/'target/release/p12_paired_burst_bridge'
    c.write(output/'environment.json', dict(binary_sha256=c.sha(binary), rustc=subprocess.check_output(['rustc', '-Vv'], text=True)))
    elapsed = lambda: time.monotonic()-start-build_seconds
    def execute(phase):
        for name in [phase, phase+'_replay']:
            for key in ['code_sha256', 'protected_sha256']:
                validate_hashes(c.ROOT, seal[key])
            validate_hashes(cache/'audio', seal['audio_sha256'])
            left = 300-elapsed()
            if left <= 0:
                raise ValueError('Compute time exhausted')
            ticket = reserve(cache/'budget.json', phase, cache/name, seal['protocol_sha256'], audio_hash)
            print(f'Running {name}: {c.COUNTS[phase]} ear trajectories', flush=True)
            subprocess.run([str(binary), '--protocol', str(output/'protocol.json'), '--audio', str(cache/'audio'),
                '--output-dir', str(cache/name), '--ledger', str(cache/'budget.json'), '--ticket', ticket, '--phase', phase],
                cwd=c.ROOT, check=True, timeout=left)
            if cache_bytes(cache) > 512*2**20:
                raise ValueError('Cache limit exceeded')
    try:
        for phase in c.PHASES[:3]:
            execute(phase)
        dev = c.analyze_development(cache, output/'protocol.json')
        c.write(output/'development.json', dev)
        con = None
        if dev['gate']['passed']:
            for phase in c.PHASES[3:]:
                execute(phase)
            con = c.analyze_confirmation(cache, output/'protocol.json', dev)
        decision = c.final_decision(dev['gate'], con['gate'] if con else None)
        c.write(output/'confirmation.json', con)
        c.write(output/'decision.json', decision)
        c.write(output/'verification.json', verification_summary(dev, con))
        for phase in expected_phases(dev):
            for name in [phase, phase+'_replay']:
                shutil.copyfile(cache/name/'manifest.json', output/(name+'_manifest.json'))
        shutil.copyfile(cache/'audio/manifest.json', output/'audio_manifest.json')
        shutil.copyfile(cache/'budget.json', output/'budget.json')
        plot_and_report(output, dev, con, decision)
        duration = elapsed()
        if duration > 300:
            raise ValueError('Compute time exhausted')
        c.write(output/'resource_usage.json', dict(compute_wall_seconds=duration, cache_bytes=cache_bytes(cache),
            reserved_ear_trajectories=sum(r['trajectories'] for r in c.load(cache/'budget.json')['reservations']), hard_limit=200))
        validate_budget(output, cache, dev)
        for key in ['code_sha256', 'protected_sha256']:
            validate_hashes(c.ROOT, seal[key])
        c.write(output/'result_seal.json', dict(artifacts_sha256={p.name:c.sha(p) for p in output.iterdir() if p.is_file()}))
        return dict(**verification_summary(dev, con), **c.load(output/'resource_usage.json'), decision=decision)
    except Exception as exc:
        c.write(output/'FAILURE.json', dict(status='failed_not_a_scientific_result', error=str(exc),
            compute_wall_seconds=elapsed(), budget=c.load(cache/'budget.json')))
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['run', 'verify'])
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--cache', type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args()
    print((run if args.command == 'run' else verify)(args.output, args.cache), flush=True)


if __name__ == '__main__':
    main()
