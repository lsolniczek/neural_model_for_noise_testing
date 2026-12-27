"""Explicit v2 extraction: original estimator/QC, one qualified source exception."""
from pathlib import Path
import tarfile

import numpy as np

from tools.public_eeg_benchmarks import kv2tm as analysis, kv2tm_eeg as original
from tools.public_eeg_benchmarks import kv2tm_source as source, kv2tm_markers as markers


def analyze_person(archive_path, participant, cache, qualification):
    if participant != qualification["participant"] or participant != "S3" or qualification["block"] != 3:
        raise source.SourceError("This qualified repair applies only to S3 block 3")
    meta = source.metadata(archive_path, participant)
    if meta["trial_table_sha256"] != qualification["trial_table_sha256"]:
        raise source.SourceError("Source trial table changed")
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    trials, blocks, spectra = [], [], []
    with tarfile.open(archive_path, "r:") as archive:
        entries = source.members(archive, participant)
        for block_index, name in enumerate(meta["blocks"], 1):
            print(f"Reading qualified {participant} block {block_index}/5", flush=True)
            temporary = cache / f"{participant}_block{block_index}.f64"
            info = source.read_block(archive.extractfile(entries[name]), temporary)
            data = np.memmap(temporary, dtype="<f8", mode="r", shape=(info["samples"], 11))
            mapping = [r for r in meta["trials"] if r["block"] == block_index]
            if block_index == qualification["block"]:
                triggers, selected, alignment = markers.match_qualified(data, mapping, qualification["reference"], qualification)
            else:
                triggers, alignment = source.align_triggers(data, mapping)
                selected = mapping
            eeg = data[:, 2:]
            qc = source.qc_intervals(eeg)
            counts = {"technical_rejected": 0, "amplitude_rejected": 0}
            for trigger, row in zip(triggers, selected):
                if row["synchronization"]:
                    continue
                start, stop = int(trigger)+1000, int(trigger)+11000
                complete = start >= 0 and stop <= len(eeg)
                technical = not complete or source.overlaps(start, stop, qc, "technical")
                if complete and not np.isfinite(eeg[start:stop]).all():
                    technical = True
                amplitude = source.overlaps(start, stop, qc, "amplitude")
                z = None if technical else analysis.coefficients(eeg[start:stop].T)
                trials.append({**row, "ordinal_in_block": mapping.index(row),
                    "trigger_sample_zero_based": int(trigger), "measurement_start": start,
                    "measurement_stop": stop, "technical_valid": not technical,
                    "primary_valid": not technical and not amplitude,
                    "amplitude_flag": amplitude, "incomplete": not complete})
                spectra.append(np.full((9,22), np.nan+1j*np.nan) if z is None else z)
                counts["technical_rejected"] += int(technical)
                counts["amplitude_rejected"] += int(not technical and amplitude)
            blocks.append({"name": name, **info, "triggers": len(triggers), "alignment": alignment,
                **counts, "ptp_threshold": original.finite_list(qc["threshold"]),
                "ptp_median": original.finite_list(qc["median"]),
                "ptp_scaled_mad": original.finite_list(qc["scaled_mad"]),
                "raw_measurement_samples_unchanged": True})
            del eeg, data
            temporary.unlink()
    z = np.asarray(spectra)
    np.savez_compressed(cache / f"{participant}_coefficients.npz", coefficients=z)
    return {"participant": participant, "role": "development", "metadata": meta,
        "source_integrity": source.verify_file(archive_path, source.record(f"{participant}.tar")),
        "blocks": blocks, "trials": trials, "measurements": original.aggregate(trials, z),
        "coefficients_sha256": source.sha256(cache / f"{participant}_coefficients.npz"),
        "expert_QC_validated": False, "source_amplitude_units": meta["amplitude_unit"],
        "absolute_audio_phase_available": False, "marker_revision": "kv2tm_missing_sync_v1"}
