"""Seal, run and independently verify the 920-ear-simulation contract experiment."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tools.public_eeg_benchmarks import input_drive_contract as c

DEFAULT_OUTPUT=c.ROOT/'benchmarks/p12/input_drive_contract_v1'
DEFAULT_CACHE=Path.home()/'Library/Caches/nmm/p12_input_drive_contract_v1'
OLD=c.ROOT/'benchmarks/p12/lenaig_input_scale_audit_v1'


def validate_hashes(root, values):
    for name, expected in values.items():
        if c.sha(root/name)!=expected:
            raise ValueError('Sealed file changed: '+name)


def code_hashes():
    files=[c.ROOT/name for name in [
        'src/input_drive.rs','src/bin/p12_input_drive_bridge.rs','src/lib.rs',
        'src/pipeline.rs','src/model_signature.rs','src/export.rs','src/main.rs','src/disturb.rs'
    ]]+[
        c.ROOT/'Cargo.toml',c.ROOT/'Cargo.lock',c.ROOT/'rust-toolchain.toml',
        c.ROOT/'P12_INPUT_DRIVE_CONTRACT_IMPLEMENTATION_PLAN.md',
        c.ROOT/'tools/public_eeg_benchmarks/input_drive_contract.py',Path(__file__),
        c.ROOT/'tests/public_eeg_benchmarks/test_input_drive_contract.py',
        c.ROOT/'tests/input_drive_contract.rs',c.ROOT/'tests/p04_dynamic.rs']
    files+=list((c.ROOT/'baselines/compatibility/p12_schema8_input_drive').iterdir())
    return {str(p.relative_to(c.ROOT)):c.sha(p) for p in sorted(set(files))}


def protected():
    old=c.load(OLD/'design_seal.json')
    result=dict(old['protected_sha256'])
    # Old audit code is preserved too. Key names follow the earlier seal format.
    for key in ['code_sha256','source_code_sha256']:
        result.update(old.get(key,{}))
    result.update({str(p.relative_to(c.ROOT)):c.sha(p) for p in OLD.iterdir() if p.is_file()})
    validate_hashes(c.ROOT,result)
    return result


def validate_locations(output,cache):
    output=output.resolve(); cache=cache.resolve()
    if output==cache or output in cache.parents or cache in output.parents:
        raise ValueError('Output and raw cache must be separate')
    if c.ROOT==cache or c.ROOT in cache.parents:
        raise ValueError('Large trace cache must be outside the repository')
    for p in [output,cache]:
        if p.exists():
            raise ValueError('Refusing to overwrite existing experiment: '+str(p))
    return output,cache


def report(output,features,summary):
    rows=[]
    for f in features:
        if f['replica']==0 and f['ear']=='left':
            s=f['condition']
            rows.append(f"| {s['carrier']} | {s['level_db']} | {s['rate_hz']} | {s['depth']} | "
                f"{f['input']['peak']:.6g} | {100*f['max_compression_fraction']:.3f}% | "
                f"{f['response_amplitude_40']:.6g} | {f['response_amplitude_80']:.6g} |")
    text=f'''# Kontrola wejścia do NMM

Wynik: **kontrole inżynierskie przeszły**. {summary['conditions']} warunków,
{summary['ear_simulations']} symulacji uszu z pełnym powtórzeniem,
{summary['full_replay_trace_pairs']} par przebiegów identycznych próbka po próbce.
Niezależna kontrola obejmuje {summary['diagnostic_ear_checks']} opisów wejścia.

Sprawdziliśmy ciszę, ton oraz biały i różowy szum, na trzech wirtualnych
poziomach głośności, bez pulsowania oraz z pulsowaniem 40/80 razy na sekundę.
Ten sam dźwięk trafia do dwóch niezależnych populacji neuronów. Każdy warunek
ma wersję bez szumu wewnętrznego i cztery wersje z takim szumem.

Największy błąd wirtualnego poziomu: {summary['max_virtual_level_error_db']:.6g} dB
(limit 0,1 dB). Zakres szczytu uśrednionego wejścia: {summary['input_peak_range']}.
Maksymalne zmniejszenie sygnału przez kompresję w oknie [1,9) s:
{100*summary['max_compression_fraction']:.3f}%.
Dwa przebiegi eksperymentu zajęły {summary['model_seconds']+summary['replay_seconds']:.1f} s
(bez kompilacji i weryfikacji plików).

Skala wejścia i dodawany szum mają teraz jawnie zapisane znaczenie.
To pomaga wykrywać błędne przeliczenia i odtwarzać wyniki. Nie dowodzi,
że model odtwarza EEG człowieka, ani że wirtualne dB odpowiadają rzeczywistemu
odsłuchowi. Nie stroiliśmy wzmocnienia ani nie wymagaliśmy przewagi 40 Hz.

Poniżej czyste odpowiedzi lewego ucha; pełne wyniki obu uszu i wszystkich
powtórzeń są w features.json. Amplituda oznacza moduł współczynnika Fouriera
na dokładnej częstotliwości w oknie [1,9) s, bez dopasowania modelu.

| Nośnik | Wirtualne dB | AM Hz | Głębokość | Szczyt wejścia | Kompresja | Odpowiedź 40 Hz | Odpowiedź 80 Hz |
|---|---:|---:|---:|---:|---:|---:|---:|
'''+ '\n'.join(rows)+'\n'
    (output/'INTERPRETATION.md').write_text(text)


def verify(output,cache):
    validate_hashes(output,c.load(output/'result_seal.json')['artifacts_sha256'])
    seal=c.load(output/'design_seal.json')
    validate_hashes(c.ROOT,seal['code_sha256']); validate_hashes(c.ROOT,seal['protected_sha256'])
    if seal['protocol_sha256']!=c.sha(output/'protocol.json'):
        raise ValueError('Protocol seal changed')
    for source,dest in [('audio','audio_manifest.json'),('model','model_manifest.json'),('replay','replay_manifest.json')]:
        if c.sha(cache/source/'manifest.json')!=c.sha(output/dest):
            raise ValueError('Manifest archive/cache mismatch')
    features,summary=c.analyze(cache/'model',cache/'replay',cache/'audio',output/'protocol.json')
    if features!=c.load(output/'features.json') or summary!=c.load(output/'summary.json'):
        raise ValueError('Independent analysis does not reproduce saved results')
    return summary


def run(output,cache):
    output,cache=validate_locations(output,cache)
    frozen=protected()
    output.mkdir(parents=True); cache.mkdir(parents=True)
    c.write(output/'protocol.json',c.protocol())
    c.write(output/'design_seal.json',dict(protocol_sha256=c.sha(output/'protocol.json'),
        code_sha256=code_hashes(),protected_sha256=frozen,sealed_before_simulation=True,
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        runtime=dict(python=sys.version,platform=platform.platform())))
    c.prepare_audio(cache/'audio',output/'protocol.json')
    with (output/'build.log').open('w') as log:
        subprocess.run(['cargo','build','--offline','--locked','--release','--bin','p12_input_drive_bridge'],
                       cwd=c.ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    validate_hashes(c.ROOT,c.load(output/'design_seal.json')['code_sha256'])
    start=time.monotonic()
    for phase in ['model','replay']:
        print('Running '+phase+' (460 ear simulations)',flush=True)
        subprocess.run([str(c.ROOT/'target/release/p12_input_drive_bridge'),'--protocol',str(output/'protocol.json'),
            '--audio',str(cache/'audio'),'--output-dir',str(cache/phase)],cwd=c.ROOT,check=True)
    features,summary=c.analyze(cache/'model',cache/'replay',cache/'audio',output/'protocol.json')
    for source,dest in [('audio','audio_manifest.json'),('model','model_manifest.json'),('replay','replay_manifest.json')]:
        shutil.copyfile(cache/source/'manifest.json',output/dest)
    c.write(output/'features.json',features); c.write(output/'summary.json',summary)
    report(output,features,summary)
    c.write(output/'result_seal.json',dict(artifacts_sha256={p.name:c.sha(p) for p in output.iterdir() if p.is_file()},
        elapsed_run_and_analysis_seconds=time.monotonic()-start))
    return verify(output,cache)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['run','verify'])
    parser.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    parser.add_argument('--cache',type=Path,default=DEFAULT_CACHE)
    args=parser.parse_args()
    print((run if args.command=='run' else verify)(args.output,args.cache),flush=True)

if __name__=='__main__':
    main()
