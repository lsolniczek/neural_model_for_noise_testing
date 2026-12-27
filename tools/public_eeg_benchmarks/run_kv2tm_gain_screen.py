"""Seal, execute and verify the 594-trajectory KV2TM gain screen."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import time
import numpy as np
from tools.public_eeg_benchmarks import kv2tm_gain_screen as c
from tools.public_eeg_benchmarks import run_level_growth as previous
from tools.public_eeg_benchmarks.run_input_drive_contract import validate_hashes,validate_locations

DEFAULT_OUTPUT=c.ROOT/'benchmarks/p12/kv2tm_gain_screen_v1'
DEFAULT_CACHE=Path.home()/'Library/Caches/nmm/p12_kv2tm_gain_screen_v1'


def protected():
    root=previous.DEFAULT_OUTPUT;s=c.load(root/'design_seal.json');result={}
    for key in ['code_sha256','protected_sha256']:
        validate_hashes(c.ROOT,s[key]);result.update(s[key])
    validate_hashes(root,c.load(root/'result_seal.json')['artifacts_sha256'])
    result.update({str(p.relative_to(c.ROOT)):c.sha(p) for p in root.iterdir() if p.is_file()})
    for name in ['LEVEL_GROWTH_PREFLIGHT_REPRODUCTION.md','LEVEL_GROWTH_PREFLIGHT_VALIDATION.md','LEVEL_GROWTH_PREFLIGHT_VALIDATION.json']:
        path=c.ROOT/'benchmarks/p12'/name;result[str(path.relative_to(c.ROOT))]=c.sha(path)
    return result


def code_hashes():
    return {name:c.sha(c.ROOT/name) for name in ['src/bin/p12_kv2tm_gain_bridge.rs',
        'tools/public_eeg_benchmarks/kv2tm_gain_screen.py','tools/public_eeg_benchmarks/run_kv2tm_gain_screen.py',
        'tests/public_eeg_benchmarks/test_kv2tm_gain_screen.py','P12_KV2TM_GAIN_SCREEN_PLAN.md']}


def reserve(ledger_path,output,protocol_hash,source_hash):
    ledger=c.load(ledger_path)
    if ledger['protocol_sha256']!=protocol_hash or ledger['source_manifest_sha256']!=source_hash or ledger['hard_limit']!=1000:
        raise ValueError('Ledger identity differs')
    if output.exists() or any(v['output']==str(output.resolve()) for v in ledger['reservations']):
        raise ValueError('Output already exists/reserved')
    counts=[v['trajectories'] for v in ledger['reservations']]
    if any(type(v) is not int or v<=0 for v in counts) or sum(counts)+297>1000:
        raise ValueError('Trajectory budget exceeded/invalid')
    ticket=f't{len(counts):03d}'
    ledger['reservations'].append(dict(ticket=ticket,output=str(output.resolve()),trajectories=297))
    temporary=ledger_path.with_suffix('.tmp');c.write(temporary,ledger);temporary.replace(ledger_path)
    return ticket


def budget_checks(output,cache):
    ledger=c.load(cache/'budget.json')
    expected=[dict(ticket=f't{i:03d}',output=str(cache/name),trajectories=297) for i,name in enumerate(['model','replay'])]
    if ledger!=dict(protocol_sha256=c.sha(output/'protocol.json'),source_manifest_sha256=c.sha(cache/'source/manifest.json'),hard_limit=1000,reservations=expected):
        raise ValueError('Incomplete/modified budget ledger')
    for row in expected:
        if not (cache/(row['ticket']+'.started')).is_file():raise ValueError('Unclaimed reservation')
    runtime=c.load(output/'execution.json');size=c.growth.cache_bytes(cache)
    if runtime['simulation_wall_seconds']>900 or size>512*2**20:
        raise ValueError('Time/cache limit exceeded')
    return dict(reserved_ear_trajectories=594,hard_limit=1000,cache_bytes=size,**runtime)


def plot_and_report(output,result,budget):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    comparison=result['comparison'];levels=comparison['levels'];main=levels[1]
    names=['constant','envelope','linear','compressor','compressor_linear']
    labels=['Constant','Envelope','LTI','Compressor','Compressor + LTI']
    fig,axes=plt.subplots(1,2,figsize=(11,4.3),layout='constrained')
    im=axes[0].imshow(100*np.array(main['gain_shape']['relative_rms']),origin='lower',vmin=0)
    axes[0].set(xticks=range(9),yticks=range(9),xticklabels=[f'{g:.2g}' for g in c.GAINS],
        yticklabels=[f'{g:.2g}' for g in c.GAINS],xlabel='Scaled source gain',ylabel='Target gain',title='Gain shape differences at virtual 80 dB (%)')
    fig.colorbar(im,ax=axes[0],shrink=.8)
    for i,row in enumerate(levels):
        values=[100*row['approximations'][4]['families'][name]['relative_rms'] for name in names]
        axes[1].bar(np.arange(5)+(i-1)*.25,np.maximum(values,1e-12),width=.25,label=f'{row["level_db"]:.0f} dB')
    axes[1].set(xticks=range(5),xticklabels=labels,yscale='log',ylabel='Error on omitted depths (%)',title='Simple models imitating NMM gain=4')
    axes[1].tick_params(axis='x',rotation=25);axes[1].axhline(1,color='black',linestyle='--',label='1% screen threshold')
    axes[1].legend(fontsize=8);axes[1].grid(axis='y',alpha=.2)
    fig.savefig(output/'screen.png',dpi=160);fig.savefig(output/'screen.svg');plt.close(fig)
    status=comparison['decision']['status']
    verdict=('Nie ma uzasadnienia do strojenia gain NMM na tej cesze KV2TM według zamrożonej reguły.'
        if status=='do_not_fit_gain_on_kv2tm' else 'Przeszedł test różnic bez szumu; przed EEG potrzebny osobny sprawdzian odzyskiwania modeli.')
    lines=[ '# Co daje zmiana gain przy bodźcach KV2TM', '',f'**{verdict}**', '',f'Status: `{status}`.', '',
        'To eksperyment komputerowy na bodźcach odtworzonych dla publicznego badania.',
        'Nie dopasowywaliśmy się do EEG. Proste modele uczą się tu przewidywać',
        'symulowany NMM, a następnie przewidują pominiętą głębokość pulsowania.',
        'Oba tempa tej głębokości są pomijane razem.', '',
        '| Wirtualny poziom nośnej | Największa różnica gain | Najbliższa prosta rodzina dla gain=4 | Błąd na pominiętych głębokościach |',
        '| --- | ---: | --- | ---: |']
    for row in levels:
        b=row['best_simple_gain4'];lines.append(f"| {row['level_db']:.0f} dB | {100*row['gain_shape']['max_relative_rms']:.6g}% | {b['family']} | {100*b['relative_rms']:.6g}% |")
    lines += ['', 'Próg 1% jest techniczną regułą decyzji, nie procentem trafności EEG.',
        'Błąd dotyczy wektora mocy; pojedyncze słabe odpowiedzi mają mniejszy',
        'wpływ na tę miarę. Dlatego JSON zawiera również błędy dB każdego',
        'punktu, parametry każdego folda i wszystkie pary gain.', '',
        '## Porównanie prostych rodzin przy głównym poziomie 80 dB i gain=4', '',
        '| Rodzina | Liczba wariantów | Błąd CV | Maksymalny błąd pojedynczego punktu |',
        '| --- | ---: | ---: | ---: |']
    for name in names:
        row=main['approximations'][4]['families'][name];db=row['max_abs_error_db']
        formatted='brak dodatniej predykcji' if db is None else f'{db:.6g} dB'
        lines.append(f"| {name} | {len(comparison['baseline_labels'][name])} | {100*row['relative_rms']:.6g}% | {formatted} |")
    low,high=main['gain4_neighbor_errors']
    lines += ['',f'Gain=4 względem 2,828 i 5,657: odpowiednio {100*low:.6g}% i {100*high:.6g}% różnicy kształtu.',
        '', '![Różnice gain i proste alternatywy](screen.png)', '', '## Jak interpretować wynik', '',
        'Filtr ma 10 wariantów, kompresor 9, a ich połączenie 90. Połączenie',
        'ma więcej dobieranych parametrów kształtu niż sam gain. To silniejszy',
        'sprawdzian prostej alternatywy, nie konkurs o identycznej złożoności.',
        'Wybór wariantu i jednej skali zawsze wykorzystuje tylko uczące głębokości.',
        '', 'Nawet bardzo podobne krzywe nie dowodzą, że mózg działa jak filtr.',
        'Ograniczają wnioski możliwe z tej cechy i tego zestawu bodźców.',
        'Nie wybraliśmy zwycięskiego mechanizmu człowieka ani najlepszego presetu.',
        'Nie zmieniliśmy gain produkcyjnego; pozostaje 4. S4–S12 są zamknięte.',
        '', '## Kontrole wykonania', '',
        f"{result['verification']['completed_ear_trajectories']} trajektorie z replay; limit 1000. "
        f"{result['verification']['replay_trace_pairs']} identycznych par E/I/E−I.",
        f"{result['verification']['historical_gain4_trace_matches']} historyczne czyste odpowiedzi gain=4 odtworzone dokładnie.",
        f"Wywołania symulacji: {budget['simulation_wall_seconds']:.2f} s bez kompilacji; cache {budget['cache_bytes']/2**20:.1f} MiB.",
        'Zachowano stare wejścia, odpowiedzi, kod i pieczęcie. Żadnych nowych lub ponownie analizowanych próbek EEG.',
        '', '[Liczby i decyzja](comparison.json) · [protokół](protocol.json) · [odtworzenie](../KV2TM_GAIN_SCREEN_REPRODUCTION.md).', '']
    (output/'INTERPRETATION.md').write_text('\n'.join(lines))


def verify(output,cache):
    output,cache=output.resolve(),cache.resolve()
    validate_hashes(output,c.load(output/'result_seal.json')['artifacts_sha256'])
    seal=c.load(output/'design_seal.json')
    validate_hashes(c.ROOT,seal['code_sha256']);validate_hashes(c.ROOT,seal['protected_sha256'])
    validate_hashes(cache/'source',seal['source_sha256'])
    if seal['protocol_sha256']!=c.sha(output/'protocol.json'):raise ValueError('Protocol identity changed')
    for name in ['model','replay','source']:
        if c.sha(cache/name/'manifest.json')!=c.sha(output/(name+'_manifest.json')):raise ValueError('Archived manifest differs')
    if c.sha(cache/'budget.json')!=c.sha(output/'budget.json'):raise ValueError('Budget changed')
    result=c.analyze(cache,output/'protocol.json');budget=budget_checks(output,cache)
    for key,value in result.items():
        if value!=c.load(output/(key+'.json')):raise ValueError('Analysis does not reproduce '+key)
    if budget!=c.load(output/'resource_usage.json'):raise ValueError('Resource record differs')
    return dict(**result['verification'],**budget,decision=result['comparison']['decision'])


def run(output,cache,source_cache):
    output,cache=validate_locations(output,cache);source_cache=source_cache.resolve()
    if any(p==source_cache or p in source_cache.parents or source_cache in p.parents for p in [output,cache]):
        raise ValueError('New paths overlap upstream cache')
    frozen=protected();output.mkdir(parents=True);cache.mkdir(parents=True)
    with (cache/'runner.lock').open('x'):pass
    c.write(output/'protocol.json',c.protocol());c.prepare_source(cache/'source',source_cache,output/'protocol.json')
    seal=dict(protocol_sha256=c.sha(output/'protocol.json'),code_sha256=code_hashes(),protected_sha256=frozen,
        source_sha256={p.name:c.sha(p) for p in (cache/'source').iterdir() if p.is_file()},
        sealed_before_simulation=True,created_at_utc=datetime.now(timezone.utc).isoformat(),
        runtime=dict(python=sys.version,numpy=np.__version__,platform=platform.platform()))
    c.write(output/'design_seal.json',seal)
    c.write(cache/'budget.json',dict(protocol_sha256=seal['protocol_sha256'],source_manifest_sha256=c.sha(cache/'source/manifest.json'),hard_limit=1000,reservations=[]))
    with (output/'build.log').open('w') as log:
        subprocess.run(['cargo','build','--offline','--locked','--release','--bin','p12_kv2tm_gain_bridge'],cwd=c.ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    binary=c.ROOT/'target/release/p12_kv2tm_gain_bridge'
    c.write(output/'environment.json',dict(binary_sha256=c.sha(binary),rustc=subprocess.check_output(['rustc','-Vv'],cwd=c.ROOT,text=True)))
    seconds=0.
    try:
        for name in ['model','replay']:
            validate_hashes(c.ROOT,seal['code_sha256']);validate_hashes(c.ROOT,frozen);validate_hashes(cache/'source',seal['source_sha256'])
            if seconds>=900:raise ValueError('Time budget exceeded')
            ticket=reserve(cache/'budget.json',cache/name,seal['protocol_sha256'],c.sha(cache/'source/manifest.json'))
            print(f'Running {name}: 297 ear trajectories',flush=True);start=time.monotonic()
            try:
                subprocess.run([str(binary),'--protocol',str(output/'protocol.json'),'--source',str(cache/'source'),
                    '--output-dir',str(cache/name),'--ledger',str(cache/'budget.json'),'--ticket',ticket],
                    cwd=c.ROOT,check=True,timeout=900-seconds)
            finally:
                seconds+=time.monotonic()-start;c.write(output/'execution.json',dict(simulation_wall_seconds=seconds))
            if c.growth.cache_bytes(cache)>512*2**20:raise ValueError('Cache budget exceeded')
        result=c.analyze(cache,output/'protocol.json');budget=budget_checks(output,cache)
        for key,value in result.items():c.write(output/(key+'.json'),value)
        c.write(output/'resource_usage.json',budget)
        for name in ['source','model','replay']:shutil.copyfile(cache/name/'manifest.json',output/(name+'_manifest.json'))
        shutil.copyfile(cache/'budget.json',output/'budget.json')
        plot_and_report(output,result,budget)
        c.write(output/'result_seal.json',dict(artifacts_sha256={p.name:c.sha(p) for p in output.iterdir() if p.is_file()}))
        return verify(output,cache)
    except Exception as exc:
        c.write(output/'FAILURE.json',dict(status='failed_not_a_scientific_result',error=str(exc),budget=c.load(cache/'budget.json')))
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['run','verify'])
    parser.add_argument('--output',type=Path,default=DEFAULT_OUTPUT);parser.add_argument('--cache',type=Path,default=DEFAULT_CACHE)
    parser.add_argument('--source-cache',type=Path,default=c.SOURCE_CACHE);args=parser.parse_args()
    result=run(args.output,args.cache,args.source_cache) if args.command=='run' else verify(args.output,args.cache)
    print(result,flush=True)


if __name__=='__main__':main()
