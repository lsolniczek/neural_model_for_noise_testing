"""Timing-only qualification of missing KV2TM synchronization impulses.

This is a separate revision: the sealed v1 reader remains unchanged. No EEG
amplitudes, condition outcomes or model predictions enter the qualification.
"""
from __future__ import annotations

import itertools
import numpy as np

from tools.public_eeg_benchmarks import kv2tm_source as source


def _validate(found, mapping):
    found = np.asarray(found)
    if found.ndim != 1 or not np.isfinite(found).all() or np.any(found < 0) or np.any(found != np.floor(found)) or np.any(np.diff(found) <= 1):
        raise source.SourceError("Invalid, repeated or adjacent marker samples")
    if len(mapping) != 63 or [r["synchronization"] for r in mapping] != [True]*3 + [False]*60:
        raise source.SourceError("Expected three sync rows and sixty stimulus rows")
    logged = np.asarray([r["log_time_seconds"] for r in mapping], float)
    if not np.isfinite(logged).all() or logged[0] != 0 or np.any(np.diff(logged) <= 0):
        raise source.SourceError("Invalid ordered source clock")
    if len(found) not in (61, 62, 63):
        raise source.SourceError("Need all sixty stimuli and at least one sync impulse")
    return found.astype(np.int64), logged


def _candidate(found, logged, retained_sync, reference_ms=None):
    k = len(retained_sync)
    observed = (found - found[0]) / 1000.
    t = logged - logged[retained_sync[0]]
    slope, offset = np.polyfit(t[3:], observed[k:], 1)
    residual = (observed[k:] - (slope*t[3:] + offset))*1000
    sync_residual = (observed[:k] - slope*t[list(retained_sync)])*1000
    offset_ms = float(offset * 1000)
    checks = {
        "drift": abs(slope-1) <= .001,
        "absolute_offset": abs(offset_ms) <= 250.,
        "stimulus_residual": bool(np.max(abs(residual)) <= 5.),
        "sync_residual": bool(np.max(abs(sync_residual)) <= 2.),
        "stimulus_spacing": bool(np.all(np.diff(found[k:]) >= 11000)),
        "reference_offset": reference_ms is None or abs(offset_ms-reference_ms) <= 5.,
    }
    return {"retained_sync_indices": list(retained_sync),
        "missing_sync_indices": [i for i in range(3) if i not in retained_sync],
        "mapped_row_indices": list(retained_sync) + list(range(3, 63)),
        "clock_scale": float(slope), "clock_drift_ppm": float((slope-1)*1e6),
        "software_timestamp_offset_ms": offset_ms,
        "reference_offset_difference_ms": None if reference_ms is None else offset_ms-reference_ms,
        "max_affine_clock_residual_ms": float(np.max(abs(residual))),
        "max_sync_residual_ms": float(np.max(abs(sync_residual))),
        "checks": {k: bool(v) for k,v in checks.items()}, "admissible": all(checks.values())}


def reference(blocks):
    """Use independent complete blocks; each entry has block, markers, mapping."""
    if len(blocks) < 3 or len({b["block"] for b in blocks}) != len(blocks):
        raise source.SourceError("Need at least three independent reference blocks")
    offsets, audits = [], []
    for block in blocks:
        found, logged = _validate(block["markers"], block["mapping"])
        if len(found) != 63:
            raise source.SourceError("Reference must have complete synchronization")
        audit = _candidate(found, logged, (0, 1, 2))
        if not audit["admissible"]:
            raise source.SourceError("Reference clock is inconsistent")
        offsets.append(audit["software_timestamp_offset_ms"])
        audits.append({"block": block["block"], **audit})
    if np.ptp(offsets) > 5.:
        raise source.SourceError("Reference clock offsets disagree by more than 5 ms")
    return {"blocks": audits, "offset_median_ms": float(np.median(offsets)),
            "offset_range_ms": float(np.ptp(offsets)), "tolerance_ms": 5.}


def hypotheses(found, mapping, ref):
    found, logged = _validate(found, mapping)
    if not np.isfinite(ref["offset_median_ms"]) or abs(ref["offset_median_ms"]) > 250 or ref["tolerance_ms"] != 5. or not 0 <= ref["offset_range_ms"] <= 5. or len(ref["blocks"]) < 3:
        raise source.SourceError("Invalid qualified clock reference")
    return [_candidate(found, logged, subset, ref["offset_median_ms"])
            for subset in itertools.combinations(range(3), len(found)-60)]


def qualify(found, mapping, ref):
    candidates = hypotheses(found, mapping, ref)
    valid = [c for c in candidates if c["admissible"]]
    if len(valid) != 1:
        raise source.SourceError(f"Expected unique timing mapping; found {len(valid)} admissible assignments")
    return {**valid[0], "candidate_assignments": candidates,
        "observed_markers": len(found), "stimulus_markers": 60,
        "marker_reconstruction_performed": False, "stimulus_reassignment_search_performed": False,
        "EEG_time_or_samples_modified": False,
        "sample_boundaries": "stored_EEG_marker_plus_1000_to_plus_11000_zero_based"}


def match_qualified(data, mapping, ref, expected):
    found = source.trigger_samples(data, expected["observed_markers"])
    if found.tolist() != expected["marker_samples"]:
        raise source.SourceError("Source marker samples differ from frozen qualification")
    audit = qualify(found, mapping, ref)
    if audit != expected["qualification"]:
        raise source.SourceError("Timing qualification does not reproduce exactly")
    return found, [mapping[i] for i in audit["mapped_row_indices"]], audit


def corruption_checks(blocks):
    """Real-source positive and negative checks, no EEG response extraction."""
    positives, negatives = [], []
    for block in blocks:
        ref = reference([b for b in blocks if b["block"] != block["block"]])
        original = np.asarray(block["markers"])
        for size in (1, 2):
            for deleted in itertools.combinations(range(3), size):
                found = np.delete(original, deleted)
                audit = qualify(found, block["mapping"], ref)
                assert audit["missing_sync_indices"] == list(deleted)
                recovered = {row: int(marker) for row, marker in zip(audit["mapped_row_indices"], found)}
                assert all(recovered[i] == original[i] for i in range(3, 63))
                positives.append({"block": block["block"], "deleted_sync": list(deleted), "all_60_stimulus_boundaries_preserved": True})
        for row in range(3, 63):
            for deleted in ([row], [0, row]):
                try:
                    qualify(np.delete(original, deleted), block["mapping"], ref)
                except source.SourceError:
                    negatives.append({"block": block["block"], "deleted_rows": deleted, "rejected": True})
                else:
                    raise source.SourceError("Marker repair accepted a missing stimulus in source-injection test")
    return {"positive_cases": len(positives), "negative_cases": len(negatives),
            "all_passed": True, "reference_excludes_tested_block": True,
            "positive_details": positives, "negative_details": negatives}
