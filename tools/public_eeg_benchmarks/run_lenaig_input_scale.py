"""Trace the frozen Lenaig audio-to-neural input scale without running NMM."""
from __future__ import annotations

import argparse
from pathlib import Path
import time

from tools.public_eeg_benchmarks import lenaig_input_scale as audit
from tools.public_eeg_benchmarks import run_lenaig_readout_audit as archived
from tools.public_eeg_benchmarks import run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity
from tools.public_eeg_benchmarks.kv2tm_source import ROOT, sha256

SOURCE = ROOT/'benchmarks/p12/lenaig_readout_audit_v1'
CODE = ['P12_LENAIG_INPUT_SCALE_AUDIT_PLAN.md',
        'tools/public_eeg_benchmarks/lenaig_input_scale.py',
        'tools/public_eeg_benchmarks/run_lenaig_input_scale.py',
        'tests/public_eeg_benchmarks/test_lenaig_input_scale.py']
load, write = previous.load, audit.old.write_json


def fresh_output(output, model_cache, source_cache, header_cache):
    output=archived.fresh_output(output,model_cache,source_cache,header_cache)
    if output==SOURCE or output.is_relative_to(SOURCE) or SOURCE.is_relative_to(output):
        raise ValueError('Cannot overlap archived readout audit')
    return output


def protected():
    frozen=dict(load(SOURCE/'design_seal.json')['protected_sha256'])
    frozen.update({str(p.relative_to(ROOT)):sha256(p) for p in SOURCE.iterdir() if p.is_file()})
    integrity.validate_hashes(ROOT,frozen)
    return frozen


def extract(model_cache,progress=None):
    return audit.extract(model_cache,load(archived.SOURCE/'model_manifest.json'),
                         load(archived.SOURCE/'audio_manifest.json'),progress)


def report(output,features,summary):
    table=[]
    span=lambda x:f'{x[0]:.3g}–{x[1]:.3g}'
    for r in summary['reference_rows']:
        table.append(f"| {r['carrier']} | {span(r['digital_RMS_dBFS_range'])} | "
            f"{span(r['virtual_band_level_db_range'])} | {span([100*x for x in r['mean_pool_to_strongest_channel_range']])}% | "
            f"{span(r['pooled_peak_range'])} | {span(r['drive_AC_RMS_over_total_OU_SD_range'])} |")
    filters='\n'.join(f"- {r['rate_hz']:.0f} Hz: wygładzanie {r['smoother_db']:.4f} dB, FIR {r['FIR_db']:.6f} dB."
                      for r in features['filter_responses'])
    text=f'''# Lenaig2026 — skąd bierze się siła wejścia do NMM

**Niezależne odtworzenie zgadza się z zapisanymi 72 wejściami Rust.**
Nie znaleziono niezgodności przeliczeń w badanej ścieżce. Nie jest to
potwierdzenie, że obwiednie pobudzają wirtualne neurony tak jak u człowieka.
Źródło nadal `not_qualified`, bez fizycznej kalibracji odtwarzania.

## Droga sygnału i jednostki

1. Oryginalny PCM16 / 32768 daje cyfrowe próbki, bez normalizacji WAV.
2. RMS tonu odniesienia −20 dBFS to 0,1. Profil określa jego wirtualne
   ciśnienie RMS; +10 dB zwiększa amplitudę o sqrt(10), nie 10 razy.
3. Każdy z 32 filtrów gammatone odzyskuje w przybliżeniu amplitudę
   szczytową tonu w swoim środku. Następują moduł, wygładzanie 80 Hz
   oraz kalibrowane wzmocnienie w częstotliwości środka kanału.
4. Mianownik to szczytowe ciśnienie tonu 85 dB: około 0,503 Pa.
   Wynik jest bezwymiarowym stosunkiem amplitud. **Nie jest spikes/s.**
5. FIR zmniejsza częstotliwość próbkowania do 1 kHz. Drobne wartości
   ujemne są obcinane przed sumą; suma jest dzielona raz przez 32.
6. Do tła pobudzenia 0,8 dochodzi `4*x/(1+x)` i szum OU o SD 0,015.
   Parametry te są niezwalidowanymi założeniami modelowymi.

W szczególności 85 dB jest stałym odniesieniem amplitudy kanału. Nie oznacza,
że ton 85 dB po uśrednieniu wszystkich kanałów da wejście `x=1`, ani że
u człowieka przy tej głośności występuje połowa maksymalnego pobudzenia.
Historyczne komentarze „firing rate” przy obwiedniach nie nadają im jednostki
częstości wyładowań. Ścieżka realizuje moduł zespolonego filtra, nie literalne
prostowanie jednopołówkowe rzeczywistego przebiegu i nie pełny model nerwu.

## Cztery nagrania przy g60_flat

Zakresy w tabeli oznaczają lewe/prawe ucho. g60_flat oznacza 60 dB dla
tonu odniesienia −20 dBFS. Nie oznacza 60 dB dla każdego oryginalnego WAV.
Poziom pasmowy dotyczy 50–8000 Hz i jest wirtualny.

| Dźwięk | Cyfrowy RMS dBFS | Wirtualny poziom pasmowy dB | Średnia kanałów / największa średnia kanału | Peak wejścia x | AC RMS przyrostu / SD OU |
| --- | --- | --- | --- | --- | --- |
{chr(10).join(table)}

Ostatnia kolumna porównuje skale o różnych pasmach; nie jest SNR przy
40/80 Hz ani testem wykrywalności. Średnia kanałów uwzględnia także kanały
słabiej pobudzone. To świadomie przyjęta reguła, a nie wykryte dodatkowe
dzielenie w kodzie. Nie zastępujemy jej sumą, maksimum ani średnią tylko
aktywnych kanałów na podstawie tego wyniku. Cyfrowe proporcje WAV nie
określają rzeczywistych proporcji ciśnienia bez toru i ustawień odtwarzania.

W całych 9 profilach peak wejścia w oknie [1,9) s wyniósł
{span(summary['pooled_peak_range'])}. Kompresja zmniejszała największe
wartości o {span([100*x for x in summary['compression_fraction_range']])}%.
To opis obecnego zakresu; nie wyznacza właściwego wzmocnienia neuronów.

## Czy winny jest filtr wygładzający lub decymacja?

Analityczne tłumienie poszczególnych etapów:

{filters}

To odpowiedź samego wygładzania i FIR, bez wpływu szerokości gammatone,
rozkładu kanałów i ich faz. Całość jest w `input_scale_features.json`:
statystyki wszystkich 2304 kanałów warunków, 40/80, znoszenie faz,
udział energii pasma, obcięcia FIR i wartości przed/po kompresji.

## Kontrola numeryczna i dalsza decyzja

- 72 wejścia odtworzone: maksymalna różnica próbki {summary['max_abs_input_error']:.3g};
  największy względny RMS błędu {summary['max_relative_RMS_input_error']:.3g}.
- Poziomy z niezależnego Welcha: największy błąd {summary['max_virtual_level_error_db']:.3g} dB.
- Wszystkie 48 kontroli +10 dB przeszło bez normalizacji sygnałem.
- Ujemne próbki kanałowe FIR wewnątrz okna: {summary['negative_FIR_samples_in_window']}.
- 0 nowych symulacji NMM; 0 nowych próbek ludzkiego EEG; stare wyniki zachowane.

Kod decyzji: `{summary['next_step']}`. Potrzebne są jawne, wersjonowane
jednostki połączenia frontendu z neuronami oraz osobny mały test jego
zakresu, odniesiony do zewnętrznego celu fizjologicznego. Nie można wybrać
gain tylko dlatego, że wtedy NMM wygrywa z filtrem. Rzeczywista kalibracja
toru pozostaje osobnym wymaganiem. Nie zmieniono progów ani holdoutu.

[Plan i źródła naukowe](../../../P12_LENAIG_INPUT_SCALE_AUDIT_PLAN.md),
[prosta interpretacja](../LENAIG_INPUT_SCALE_INTERPRETATION.md),
[odtworzenie](../LENAIG_INPUT_SCALE_REPRODUCTION.md).
'''
    (output/'README.md').write_text(text)


def verify(output,model_cache,source_cache,header_cache):
    design=previous.check_seal(output,'design_seal.json')
    previous.check_seal(output,'result_seal.json')
    old=archived.verify(SOURCE,model_cache,source_cache,header_cache)
    if protected()!=design['protected_sha256'] or load(output/'protocol.json')!=audit.protocol():
        raise ValueError('Input scale protocol or protected artifacts changed')
    features=extract(model_cache)
    if features!=load(output/'input_scale_features.json'):
        raise ValueError('Independent frontend replay changed')
    if audit.summarize(features)!=load(output/'summary.json') or audit.unit_contract()!=load(output/'unit_contract.json'):
        raise ValueError('Scale summary or units changed')
    if (output/'verification.json').exists():
        integrity.validate_hashes(output,load(output/'verification.json')['artifacts_sha256'])
    return {'protected_files_unchanged':len(design['protected_sha256']),
        'archived_replayed_traces_verified':old['archived_replayed_traces_verified'],
        'Rust_inputs_independently_reconstructed':72,'profile_scale_checks_passed':48,
        'features_replayed_identically':True,'new_neural_simulations':0,'new_human_EEG_samples':0,
        'physical_calibration_qualified':False,'promotion_allowed':False}


def run(output,model_cache,source_cache,header_cache):
    output=fresh_output(output,model_cache,source_cache,header_cache)
    print('Verifying previous audits and source audio offline',flush=True)
    archived.verify(SOURCE,model_cache,source_cache,header_cache)
    code=dict(load(SOURCE/'design_seal.json')['code_sha256'])
    code.update({p:sha256(ROOT/p) for p in (*CODE,*audit.SOURCE_CODE)})
    output.mkdir(parents=True)
    write(output/'protocol.json',audit.protocol())
    previous.seal(output,'design_seal.json',['protocol.json'],code_sha256=code,
        protected_sha256=protected(),versions=integrity.versions(),new_neural_simulations=0)
    start=time.monotonic()
    features=extract(model_cache,lambda text:print(text,flush=True))
    summary=audit.summarize(features)
    write(output/'input_scale_features.json',features)
    write(output/'summary.json',summary)
    write(output/'unit_contract.json',audit.unit_contract())
    report(output,features,summary)
    previous.check_seal(output,'design_seal.json')
    previous.seal(output,'result_seal.json',[p.name for p in output.iterdir() if p.is_file()],execution=integrity.execution(start))
    print('Reconstructing the full frontend again and verifying the complete result',flush=True)
    validation=verify(output,model_cache,source_cache,header_cache)
    validation['verified_at_utc']=integrity.now()
    validation['artifacts_sha256']={p.name:sha256(p) for p in output.iterdir() if p.is_file()}
    write(output/'verification.json',validation)
    print({k:v for k,v in validation.items() if k!='artifacts_sha256'},flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['run','verify'])
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--model-cache',type=Path,default=archived.DEFAULT_CACHE)
    parser.add_argument('--source-cache',type=Path,default=archived.archived.DEFAULT_AUDIO)
    parser.add_argument('--header-cache',type=Path,default=archived.archived.DEFAULT_HEADERS)
    args=parser.parse_args()
    paths=[p.resolve() for p in (args.output,args.model_cache,args.source_cache,args.header_cache)]
    if args.command=='run':
        run(*paths)
    else:
        print(verify(*paths))


if __name__=='__main__':
    main()
