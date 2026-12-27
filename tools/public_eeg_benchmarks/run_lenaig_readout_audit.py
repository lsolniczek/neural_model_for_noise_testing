"""Audit archived Lenaig responses offline; never runs a neural simulator."""
from __future__ import annotations

import argparse
from pathlib import Path
import time

from tools.public_eeg_benchmarks import lenaig_readout_audit as audit
from tools.public_eeg_benchmarks import run_lenaig_sensitivity as archived
from tools.public_eeg_benchmarks import run_kv2tm_pilot as previous
from tools.public_eeg_benchmarks import run_assr2_qc as integrity
from tools.public_eeg_benchmarks.kv2tm_source import ROOT, sha256

SOURCE = ROOT/'benchmarks/p12/lenaig_calibration_sensitivity_v1'
DEFAULT_CACHE = Path.home()/'Library/Caches/nmm/p12_lenaig_calibration_sensitivity_v1'
CODE = ['P12_LENAIG_READOUT_AUDIT_PLAN.md',
        'tools/public_eeg_benchmarks/lenaig_readout_audit.py',
        'tools/public_eeg_benchmarks/run_lenaig_readout_audit.py',
        'tests/public_eeg_benchmarks/test_lenaig_readout_audit.py']
load, write = previous.load, audit.write_json


def fresh_output(output, model_cache, source_cache, header_cache):
    output = Path(output).resolve()
    if output.exists():
        raise ValueError('New output directory required; preserve prior results')
    for existing in (SOURCE, audit.old.SOURCE, model_cache, source_cache, header_cache):
        existing = Path(existing).resolve()
        if output == existing or output.is_relative_to(existing) or existing.is_relative_to(output):
            raise ValueError('Cannot overlap archived output or source/model caches')
    return output


def protected():
    frozen = dict(load(SOURCE/'design_seal.json')['protected_sha256'])
    frozen.update({str(p.relative_to(ROOT)): sha256(p) for p in SOURCE.iterdir() if p.is_file()})
    integrity.validate_hashes(ROOT, frozen)
    return frozen


def report(output, result):
    s = result['summary']
    table = []
    for row in s['rows']:
        table.append(f"| {row['readout']} | {row['profile_id']} | {row['NMM_correct_clean']} | "
            f"{row['NMM_correct_development']} / {row['NMM_correct_confirmation']} | "
            f"{row['worst_false_NMM']} ({row['worst_source']}) | {'TAK' if row['passed'] else 'NIE'} |")
    errors = s['waveform_error_range']
    text = f'''# Lenaig2026 — audyt odczytu i lokalnej liniowości

Wszystkie profile przeszły: 40 Hz **{s['all_profiles_passed']['power40']}**;
40+80 Hz **{s['all_profiles_passed']['power40_80']}**.
To eksploracyjny test komputerowy. Źródło nadal `not_qualified` do wiernego
porównania z EEG; brak strojenia neuronów, promocji lub nowych danych ludzi.

## Czy różnice giną już w przebiegu?

Błąd względny RMS całych czystych przebiegów po odjęciu osobnych średnich,
bez dopasowania skali lub przesunięcia czasu, w [1,9) s:

- Liniowe przybliżenie NMM: {100*errors['wc_tangent'][0]:.4f}–{100*errors['wc_tangent'][1]:.4f}%.
- Liniowa dynamika z oryginalną kompresją wejścia: {100*errors['wc_static_linear'][0]:.4f}–{100*errors['wc_static_linear'][1]:.4f}%.

To zakres dla 72 odpowiedzi (9 profili × 4 nośne × 2 uszu). Oba odniesienia
wyprowadzono z równań zamrożonego NMM wokół spoczynku, bez dopasowania do
przebiegów lub EEG. Drugi model zawiera statyczną nieliniowość. Podobieństwo
w tym zakresie nie oznacza równoważności przy wszystkich możliwych wejściach.
Szczegóły, błędy fazy 40/80 i przesunięcia średnich: `audit_features.json`.

## Czy druga częstotliwość pomaga rozpoznać NMM?

Każda liczba oznacza wskazania NMM na 100 eksperymentów przy SD szumu 0,3.
Wymagane ≥80 dla czystego NMM i dla obu zapisanych zaszumionych NMM oraz
≤20 fałszywych wskazań dla KAŻDEGO prostego źródła. Remisy nie są trafieniami.
Pełny wariant musi przejść we wszystkich dziewięciu profilach.

| Miara | Profil | Czysty NMM /100 | Zaszumiony NMM development / confirmation | Najwięcej fałszywych /100 (źródło) | Przeszedł |
| --- | --- | --- | --- | --- | --- |
{chr(10).join(table)}

Główna kontrola używa czystych źródeł wszystkich modeli z tym samym
mechanizmem dodawanego szumu pomiarowego. Kolumna zaszumiona wykorzystuje
wcześniej zapisane cztery repliki neuronalne na ucho i fazę, więc ocenia
również wpływ tej ograniczonej liczby replik. Wynik nie jest nowym testem
na ludziach; 80/100 nie oznacza 80% pewności prawdziwości modelu.

Trzy wirtualne osoby; trening wyklucza testowaną osobę i całą nośną wraz
z obiema częstotliwościami. Jeden wspólny wyraz wolny i nieujemna skala.
23 filtry liniowe (22 wcześniejsze i przybliżenie WC), model ze statyczną
kompresją, obwiednia, stała i NMM. Wariant filtra wybierany tylko na treningu.
Pełne wyniki 29 źródeł × 4 poziomów szumu, remisy, MAE i przedziały Wilsona
w `model_design.json`. Te same losowania między profilami/miarami; SD szumu
liczone względem SD całego wektora cech. Dodanie 80 Hz zmienia także ten
punkt odniesienia: nie są to dwie miary z identycznym absolutnym szumem w dB.
Dodano mocniejsze odniesienia i jawny model korelacji szumu, więc kolumna
40 Hz nie odtwarza liczników z wcześniejszego testu kalibracji.

## Wpływ szumu

Po odjęciu oszacowanej mocy szumu od mocy średniej z czterech replik wynik
nie był dodatni w {s['noise_nonpositive_debiased_power']['40']}/72 przypadkach
przy 40 Hz i {s['noise_nonpositive_debiased_power']['80']}/72 przy 80 Hz
(9 profili × 4 nośne × 2 zestawy seedów; uszy połączone mocą).
To diagnostyka ograniczeń pomiaru, bez testu istotności. Ujemne wartości
zachowano, nie logarytmowano ani nie usunięto. Cztery repliki nie są
dodatkowymi osobami. Statystyki szumu znajdują się w `audit_features.json`.

## Decyzja i odtworzenie

Kod decyzji: `{s['next_step']}`. Nie dobieramy następnych cech ani parametrów
po tym wyniku. Dalszy zakres wyznacza osobny plan; pomiary fizycznego toru
autorów nadal są potrzebne. Żaden wariant nie daje zgody na otwarcie holdoutu.

**0 nowych symulacji NMM, 0 nowych próbek EEG.** Odczytano istniejące wejścia
i odpowiedzi. `verification.json` potwierdza odtworzenie cech i porównań,
hashe źródeł, kodu, poprzednich artefaktów i cache. `result_seal.json` podaje
czas obliczeń (nie obejmuje osobnej weryfikacji po zapisie).

[Plan i źródła naukowe](../../../P12_LENAIG_READOUT_AUDIT_PLAN.md),
[instrukcja](../LENAIG_READOUT_AUDIT_REPRODUCTION.md),
[prosta interpretacja](../LENAIG_READOUT_AUDIT_INTERPRETATION.md).
'''
    (output/'README.md').write_text(text)


def verify(output, model_cache, source_cache, header_cache):
    design = previous.check_seal(output, 'design_seal.json')
    previous.check_seal(output, 'result_seal.json')
    original = archived.verify(SOURCE, model_cache, source_cache, header_cache)
    if protected() != design['protected_sha256'] or load(output/'protocol.json') != audit.protocol():
        raise ValueError('Archived artifacts or audit protocol changed')
    manifest = load(SOURCE/'model_manifest.json')
    features = audit.extract(model_cache/'model', manifest)
    if features != load(output/'audit_features.json'):
        raise ValueError('Audit feature replay changed')
    result = audit.design(features)
    if result != load(output/'model_design.json') or result['summary'] != load(output/'summary.json'):
        raise ValueError('Audit recovery replay changed')
    if (output/'verification.json').exists():
        integrity.validate_hashes(output, load(output/'verification.json')['artifacts_sha256'])
    return {'protected_files_unchanged':len(design['protected_sha256']),
        'archived_replayed_traces_verified':original['identical_replayed_traces'],
        'audit_features_replayed_identically':True,'recovery_replayed_identically':True,
        'new_NMM_simulations':0,'new_human_EEG_opened':False,
        'physical_calibration_qualified':False,'promotion_allowed':False}


def run(output, model_cache, source_cache, header_cache):
    output = fresh_output(output, model_cache, source_cache, header_cache)
    print('Verifying archived data, source qualification and previous results offline', flush=True)
    archived.verify(SOURCE, model_cache, source_cache, header_cache)
    code = dict(load(SOURCE/'design_seal.json')['code_sha256'])
    code.update({p:sha256(ROOT/p) for p in CODE})
    output.mkdir(parents=True)
    write(output/'protocol.json', audit.protocol())
    previous.seal(output, 'design_seal.json', ['protocol.json'], code_sha256=code,
        protected_sha256=protected(), versions=integrity.versions(), new_NMM_simulations=0,
        source_qualification_unchanged='not_qualified', prior_simulations_already_exposed=True)
    start = time.monotonic()
    print('Plan sealed; extracting linear approximations, two harmonics and noise diagnostics', flush=True)
    features = audit.extract(model_cache/'model', load(SOURCE/'model_manifest.json'))
    write(output/'audit_features.json', features)
    print('Comparing two fixed readouts across all nine profiles and 29 generating sources', flush=True)
    result = audit.design(features)
    write(output/'model_design.json', result)
    write(output/'summary.json', result['summary'])
    report(output, result)
    previous.check_seal(output, 'design_seal.json')
    previous.seal(output, 'result_seal.json', [p.name for p in output.iterdir() if p.is_file()],
                  execution=integrity.execution(start))
    print('Re-reading saved traces and reproducing the complete audit offline', flush=True)
    validation = verify(output, model_cache, source_cache, header_cache)
    validation['verified_at_utc'] = integrity.now()
    validation['artifacts_sha256'] = {p.name:sha256(p) for p in output.iterdir() if p.is_file()}
    write(output/'verification.json', validation)
    print({k:v for k,v in validation.items() if k!='artifacts_sha256'}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['run','verify'])
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--model-cache', default=DEFAULT_CACHE, type=Path)
    parser.add_argument('--source-cache', default=archived.DEFAULT_AUDIO, type=Path)
    parser.add_argument('--header-cache', default=archived.DEFAULT_HEADERS, type=Path)
    args = parser.parse_args()
    paths = [p.resolve() for p in (args.output,args.model_cache,args.source_cache,args.header_cache)]
    if args.command=='run':
        run(*paths)
    else:
        print(verify(*paths))


if __name__=='__main__':
    main()
