"""Run/verify the gated, offline P-12 level-growth experiment."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
import numpy as np
from tools.public_eeg_benchmarks import level_growth as c
from tools.public_eeg_benchmarks import run_input_drive_contract as prior

DEFAULT_OUTPUT=c.ROOT/'benchmarks/p12/level_growth_preflight_v1'
DEFAULT_CACHE=Path.home()/'Library/Caches/nmm/p12_level_growth_preflight_v1'


def protected():
    result={}
    old=c.load(prior.DEFAULT_OUTPUT/'design_seal.json')
    for key in ['code_sha256','protected_sha256']:
        prior.validate_hashes(c.ROOT,old[key]); result.update(old[key])
    prior.validate_hashes(prior.DEFAULT_OUTPUT,c.load(prior.DEFAULT_OUTPUT/'result_seal.json')['artifacts_sha256'])
    root=c.ROOT/'benchmarks/p12/calibration_target_v1'
    calibration=c.load(root/'design_seal.json')
    prior.validate_hashes(c.ROOT,calibration['artifacts_sha256']);result.update(calibration['artifacts_sha256'])
    for directory in [prior.DEFAULT_OUTPUT,root]:
        result.update({str(p.relative_to(c.ROOT)):c.sha(p) for p in directory.iterdir() if p.is_file()})
    return result


def code_hashes():
    names=['src/bin/p12_level_growth_bridge.rs',
           'tools/public_eeg_benchmarks/level_growth.py',
           'tools/public_eeg_benchmarks/run_level_growth.py',
           'tests/public_eeg_benchmarks/test_level_growth.py',
           'P12_LEVEL_GROWTH_PREFLIGHT_IMPLEMENTATION.md',
           'P12_PUBLIC_DATA_ROUTE_ADDENDUM.md']
    return {name:c.sha(c.ROOT/name) for name in names}


def compatibility(cache):
    main=c.load(cache/'clean_model/manifest.json')
    compat=c.load(cache/'compat_model/manifest.json')
    row=next(r for r in main['conditions'] if r['condition']['level_db']==60)
    other=compat['conditions'][0]
    rr=next(v for v in row['runs'] if v['gain_index']==4)
    oo=next(v for v in other['runs'] if v['ear']=='left')
    checks=[(row['input'],other['input']),(row['channels'],other['channels'])]
    checks.extend((rr['traces'][k],oo['traces'][k]) for k in ['response','excitation','inhibition'])
    for first,second in checks:
        if not np.array_equal(c.trace(cache/'clean_model',first),c.trace(cache/'compat_model',second)):
            raise ValueError('Gain=4 does not reproduce production')
    if rr['production_snapshot']!=oo['production_snapshot'] or rr['seed_hex']!=oo['seed_hex']:
        raise ValueError('Compatibility snapshot/seed differs')
    return dict(status='sample_exact',trace_pairs=len(checks),extra_ear_trajectories=2)


def phase_audio(phase):
    return 'main' if phase in ['clean','ou','compat'] else phase


def analyze(output,cache):
    phase_list=c.load(output/'completed_phases.json')
    features=[]; phases=[]
    for phase in phase_list:
        replay=None if phase=='compat' else cache/(phase+'_replay')
        f,s=c.analyze_phase(cache/(phase+'_model'),replay,cache/('audio_'+phase_audio(phase)),output/'protocol.json',phase)
        features.extend(f);phases.append(s)
    clean=[f for f in features if f['phase']=='clean']
    shape=c.shape_comparison(c.clean_matrix(clean))
    expected=['clean','compat']; steady=None
    if shape['status']=='shape_gate_passed':
        expected.append('long')
        steady=c.steady_state(clean,[f for f in features if f['phase']=='long'])
        if steady['status']=='steady_state_passed':expected+=['ou','offsets']
    if phase_list!=expected:raise ValueError('Executed phases violate the stopping rule')
    comp=compatibility(cache)
    ledger=c.load(cache/'budget.json')
    planned=[(phase,suffix,c.COUNTS[phase]) for phase in expected for suffix in (['model'] if phase=='compat' else ['model','replay'])]
    reservations=ledger['reservations']
    if ledger['protocol_sha256']!=c.sha(output/'protocol.json') or ledger['hard_limit']!=1000 or len(reservations)!=len(planned):
        raise ValueError('Budget ledger identity/count')
    for index,(entry,(phase,suffix,cost)) in enumerate(zip(reservations,planned)):
        if entry!=dict(ticket=f't{index:03d}',phase=phase,output=str(cache/(phase+'_'+suffix)),trajectories=cost):
            raise ValueError('Budget reservation order/identity')
        if not (cache/(entry['ticket']+'.started')).is_file():raise ValueError('Unclaimed ticket')
    total=sum(v['trajectories'] for v in reservations)
    if total!=sum(v['trajectories'] for v in phases) or total>1000:
        raise ValueError('Reserved/completed count mismatch')
    seeds={}
    for f in features:
        key=(f['replica'],f['ear'])
        if key in seeds and seeds[key]!=f['seed_hex']:raise ValueError('Seed changed between phases')
        seeds[key]=f['seed_hex']
    if len(set(seeds.values()))!=len(seeds):raise ValueError('Duplicate stream between replicas/ears')
    status=shape['status']
    if steady is not None:status=steady['status']
    sensitivity={}
    if 'offsets' in phase_list:
        status='synthetic_controls_passed'
        for offset in [-3,3]:
            subset=[f for f in features if f['phase']=='offsets' and f['condition']['offset_db']==offset]
            q=np.array([[next(f['power'] for f in subset if f['gain_index']==i and f['condition']['level_db']==level)
                         for level in c.LEVELS] for i in range(9)])
            sensitivity[str(offset)]=c.shape_comparison(q)
    noisy=[f for f in features if f['phase']=='ou']
    noise_changes=[]
    for f in noisy:
        base=next(v['amplitude'] for v in clean if v['gain_index']==f['gain_index'] and v['condition']['level_db']==f['condition']['level_db'])
        if base>1e-12:noise_changes.append(abs(f['amplitude']-base)/base)
    runtime=c.load(output/'execution.json')
    if runtime['simulation_wall_seconds']>900:raise ValueError('Simulation time cap exceeded')
    size=c.cache_bytes(cache)
    if size>2**31:raise ValueError('Raw cache cap exceeded')
    summary=dict(status=status,biological_validation=False,physical_calibration=False,promotion_allowed=False,
        completed_phases=phase_list,completed_ear_trajectories=total,reserved_ear_trajectories=total,hard_limit=1000,
        full_replay_trace_pairs=sum(v['trace_pairs'] for v in phases),production_compatibility=comp,
        max_virtual_level_error_db=max(v['max_level_error_db'] for v in phases),
        shape=shape,steady_state=steady,offset_shape_sensitivity=sensitivity,
        noise_sensitivity=None if not noise_changes else dict(replicas=2,
            median_relative_amplitude_change=float(np.median(noise_changes)),
            p95_relative_amplitude_change=float(np.percentile(noise_changes,95)),
            max_relative_amplitude_change=float(max(noise_changes)),scope='diagnostic_only_not_an_EEG_noise_estimate'),
        model_and_replay_seconds=sum(v['model_seconds']+v['replay_seconds'] for v in phases),
        simulation_wall_seconds=runtime['simulation_wall_seconds'],cache_bytes=size)
    return features,summary


def report(output,features,summary):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    q=c.clean_matrix(features); shape=summary['shape']
    fig,axes=plt.subplots(1,2,figsize=(11,4.2),layout='constrained')
    for gain,row in zip(c.GAINS,q):
        axes[0].plot(c.LEVELS,row/row[-1] if row[-1]>0 else row,label=f'{gain:.3g}')
    axes[0].set(xlabel='Virtual level (dB)',ylabel='Power / power at 80 dB',title='Shape only; normalization for display')
    axes[0].legend(title='Input gain',fontsize=8,ncol=2);axes[0].grid(alpha=.2)
    im=axes[1].imshow(100*np.array(shape['relative_rms']),origin='lower',aspect='equal',vmin=0)
    axes[1].set(xticks=range(9),yticks=range(9),xticklabels=[f'{g:.2g}' for g in c.GAINS],
        yticklabels=[f'{g:.2g}' for g in c.GAINS],xlabel='Scaled source gain',ylabel='Target gain',title='Remaining shape difference (%)')
    fig.colorbar(im,ax=axes[1],shrink=.8)
    fig.savefig(output/'shape_comparison.png',dpi=160);fig.savefig(output/'shape_comparison.svg');plt.close(fig)
    rows=[]
    for i,gain in enumerate(c.GAINS):
        values=' | '.join(f'{x:.6g}' for x in q[i])
        rows.append(f'| {gain:.6g} | {values} |')
    conclusion=('Zmiana gain w tej siatce daje różnice kształtu poniżej 1%. Zatrzymaliśmy dalsze obliczenia.'
                if shape['status']=='gain_not_identifiable' else
                'Zmiana gain wpływa na kształt krzywej, nie tylko na jej wysokość. Próg techniczny 1% został przekroczony.')
    steady=summary['steady_state']; extra=''
    if steady is not None:
        extra+=f"\nKontrola dłuższego sygnału: `{steady['status']}`; największa zmiana amplitudy {100*steady['max_relative_amplitude_change']:.6g}% (limit 1%).\n"
    noise=summary['noise_sensitivity']
    if noise is not None:
        extra+=f"\nDwie repliki szumu modelu: mediana względnej zmiany amplitudy {100*noise['median_relative_amplitude_change']:.3g}%, 95. percentyl {100*noise['p95_relative_amplitude_change']:.3g}%. To diagnostyka krótkich przebiegów, nie szacowanie szumu EEG ani precyzji gain.\n"
    for offset,result in summary['offset_shape_sensitivity'].items():
        extra+=f"\nPrzesunięcie wirtualnego poziomu {int(offset):+d} dB: największa różnica kształtów {100*result['max_relative_rms']:.6g}%.\n"
    text=f'''# Co pokazał test siły pobudzenia NMM

**{conclusion}** Wynik całego etapu: `{summary['status']}`.

Największa różnica po dopasowaniu jednej skali wyjścia wynosi
**{100*shape['max_relative_rms']:.6g}%**, dla gain {shape['max_pair_gain']}.
Mierzymy różnicę kształtu krzywych mocy, nie procent zgodności z EEG.
Nawet duża różnica skrajnych gain nie dowodzi, że da się odróżnić sąsiednie
ustawienia w danych ludzi. Macierz poniżej pokazuje wszystkie pary.

Wykonano **{summary['completed_ear_trajectories']} trajektorii jednego ucha**,
w tym 2 dodatkowe kontrole ścieżki produkcyjnej; limit 1000.
{summary['full_replay_trace_pairs']} par przebiegów odtworzono identycznie.
Gain=4 odtwarza produkcję dokładnie w porównanym warunku 60 dB:
wejście, kanały, E, I i E−I. Maksymalny błąd wirtualnego poziomu:
{summary['max_virtual_level_error_db']:.6g} dB (limit 0,1).
Czas wywołań symulacji: {summary['simulation_wall_seconds']:.2f} s bez kompilacji.
{extra}
![Krzywe i różnice kształtu](shape_comparison.png)

## Co to daje i czego nie ustala

To kontrolowany eksperyment komputerowy na tonach z dziewięcioma poziomami.
Poziomy są wirtualne. Nie odtwarzaliśmy dźwięków człowiekowi, nie otwieraliśmy
nowego EEG i nie dobieraliśmy najlepszego gain. Parametry produkcyjne
pozostają niezmienione.

Zaliczenie testu oznacza jedynie, że przyszłe odpowiednie pomiary mogłyby
ograniczyć ustawienie wejścia. Dane KV2TM zmieniają głębokość pulsowania,
a nie tworzą takiej samej siatki poziomów. Ten wynik nie kwalifikuje ich
automatycznie do strojenia i nie wykazuje przewagi NMM nad filtrem lub
statycznym kompresorem. S4–S12 i pozostałe holdouty pozostają zamknięte.

## Czysta moc E−I przy 39,0625 Hz

Jednostki: kwadrat bezwymiarowej amplitudy szczytowej, nie µV².

| Gain | '''+' | '.join(str(v)+' dB' for v in c.LEVELS)+' |\n|---|'+'---:|'*9+'\n'+'\n'.join(rows)+'''\n
[Pełne liczby](summary.json) · [protokół](protocol.json) ·
[odtworzenie](../LEVEL_GROWTH_PREFLIGHT_REPRODUCTION.md).
'''
    (output/'INTERPRETATION.md').write_text(text)


def verify(output,cache):
    output=output.resolve();cache=cache.resolve()
    prior.validate_hashes(output,c.load(output/'result_seal.json')['artifacts_sha256'])
    seal=c.load(output/'design_seal.json')
    prior.validate_hashes(c.ROOT,seal['code_sha256']);prior.validate_hashes(c.ROOT,seal['protected_sha256'])
    if seal['protocol_sha256']!=c.sha(output/'protocol.json'):raise ValueError('Protocol seal mismatch')
    for phase in c.load(output/'completed_phases.json'):
        for suffix in (['model'] if phase=='compat' else ['model','replay']):
            if c.sha(cache/(phase+'_'+suffix)/'manifest.json')!=c.sha(output/(phase+'_'+suffix+'_manifest.json')):
                raise ValueError('Archived manifest changed')
    if c.sha(cache/'budget.json')!=c.sha(output/'budget.json'):raise ValueError('Ledger changed')
    for name in {phase_audio(v) for v in c.load(output/'completed_phases.json')}:
        if c.sha(cache/('audio_'+name)/'manifest.json')!=c.sha(output/('audio_'+name+'_manifest.json')):
            raise ValueError('Archived audio manifest changed')
    features,summary=analyze(output,cache)
    if features!=c.load(output/'features.json') or summary!=c.load(output/'summary.json'):
        raise ValueError('Independent analysis does not reproduce results')
    return summary


def run(output,cache):
    output,cache=prior.validate_locations(output,cache)
    # Exclusive runner lock; child tickets also use atomic create_new claims.
    frozen=protected();output.mkdir(parents=True);cache.mkdir(parents=True)
    with (cache/'runner.lock').open('x'):pass
    c.write(output/'protocol.json',c.protocol())
    c.write(output/'design_seal.json',dict(protocol_sha256=c.sha(output/'protocol.json'),code_sha256=code_hashes(),
        protected_sha256=frozen,sealed_before_simulation=True,created_at_utc=datetime.now(timezone.utc).isoformat(),
        runtime=dict(python=sys.version,platform=platform.platform())))
    c.write(cache/'budget.json',dict(protocol_sha256=c.sha(output/'protocol.json'),hard_limit=1000,reservations=[]))
    with (output/'build.log').open('w') as log:
        subprocess.run(['cargo','build','--offline','--locked','--release','--bin','p12_level_growth_bridge'],cwd=c.ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    binary=c.ROOT/'target/release/p12_level_growth_bridge'
    c.write(output/'environment.json',dict(binary_sha256=c.sha(binary),
        rustc=subprocess.check_output(['rustc','-Vv'],cwd=c.ROOT,text=True),numpy=np.__version__))
    completed=[]; simulation_seconds=0.; audio_ready=set()
    def phase_run(phase):
        nonlocal simulation_seconds
        validate=c.load(output/'design_seal.json');prior.validate_hashes(c.ROOT,validate['code_sha256']);prior.validate_hashes(c.ROOT,validate['protected_sha256'])
        name=phase_audio(phase)
        if name not in audio_ready:
            c.prepare_audio(cache/('audio_'+name),phase,output/'protocol.json');audio_ready.add(name)
        for suffix in (['model'] if phase=='compat' else ['model','replay']):
            dest=cache/(phase+'_'+suffix)
            remaining=900-simulation_seconds
            if remaining<=0:raise ValueError('Simulation time cap reached')
            ticket=c.reserve(cache/'budget.json',phase,dest,output/'protocol.json')
            print(f'Running {phase}/{suffix}: reserved {c.COUNTS[phase]} ear trajectories',flush=True)
            start=time.monotonic()
            try:
                subprocess.run([str(binary),'--protocol',str(output/'protocol.json'),'--audio',str(cache/('audio_'+name)),
                    '--output-dir',str(dest),'--phase',phase,'--ledger',str(cache/'budget.json'),'--ticket',ticket],cwd=c.ROOT,check=True,timeout=remaining)
            finally:
                simulation_seconds+=time.monotonic()-start
                c.write(output/'execution.json',dict(simulation_wall_seconds=simulation_seconds))
            if c.cache_bytes(cache)>2**31:raise ValueError('Raw cache cap exceeded')
        f,s=c.analyze_phase(cache/(phase+'_model'),None if phase=='compat' else cache/(phase+'_replay'),cache/('audio_'+name),output/'protocol.json',phase)
        completed.append(phase);c.write(output/'completed_phases.json',completed)
        return f,s
    try:
        clean,_=phase_run('clean');phase_run('compat');compatibility(cache)
        shape=c.shape_comparison(c.clean_matrix(clean));c.write(output/'shape_gate.json',shape)
        print(f'Shape gate: {shape["status"]}; max residual {shape["max_relative_rms"]:.9g}',flush=True)
        if shape['status']=='shape_gate_passed':
            long,_=phase_run('long');steady=c.steady_state(clean,long);c.write(output/'steady_gate.json',steady)
            print(f'Steady-state gate: {steady["status"]}',flush=True)
            if steady['status']=='steady_state_passed':
                phase_run('ou');phase_run('offsets')
        features,summary=analyze(output,cache)
        for phase in completed:
            for suffix in (['model'] if phase=='compat' else ['model','replay']):
                shutil.copyfile(cache/(phase+'_'+suffix)/'manifest.json',output/(phase+'_'+suffix+'_manifest.json'))
        for name in audio_ready:shutil.copyfile(cache/('audio_'+name)/'manifest.json',output/('audio_'+name+'_manifest.json'))
        shutil.copyfile(cache/'budget.json',output/'budget.json')
        c.write(output/'features.json',features);c.write(output/'summary.json',summary);report(output,features,summary)
        c.write(output/'result_seal.json',dict(artifacts_sha256={p.name:c.sha(p) for p in output.iterdir() if p.is_file()}))
        return verify(output,cache)
    except Exception as exc:
        c.write(output/'FAILURE.json',dict(error=str(exc),completed_phases=completed,
            budget=c.load(cache/'budget.json'),status='failed_not_a_completed_scientific_result'))
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['run','verify'])
    parser.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    parser.add_argument('--cache',type=Path,default=DEFAULT_CACHE)
    args=parser.parse_args()
    result=(run if args.command=='run' else verify)(args.output,args.cache)
    print({k:v for k,v in result.items() if k not in ['shape','steady_state','offset_shape_sensitivity']},flush=True)


if __name__=='__main__':main()
