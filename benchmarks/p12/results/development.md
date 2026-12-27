# P-12 / P-05C — ds005048

Evaluation: `development_cv`.

Source participants: 35; evaluated: 26; holdout: `closed`.

Primary endpoint: Fz 40 Hz SNR (dB); equal weight per participant.

| Model | MAE dB | 95% CI |
|---|---:|---|
| training_mean | 1.2117 | [1.0793, 1.3551] |
| acoustic_only | 1.1941 | [1.0809, 1.3177] |
| linear_response | 1.1941 | [1.0809, 1.3177] |
| candidate_dynamic | 1.1941 | [1.0809, 1.3177] |

Stimulus minus silence SNR: 0.8490 dB (95% CI [0.3741, 1.3534]).

| Baseline | Candidate MAE improvement (dB) | Paired 95% CI |
|---|---:|---|
| training_mean | 0.017625 | [-0.039885, 0.061889] |
| acoustic_only | -0.000000 | [-0.000000, 0.000000] |
| linear_response | -0.000000 | [-0.000000, 0.000000] |

Promotion: **not permitted**. Detecting 40 Hz in human EEG is not evidence of an advantage of WC.

## Limits

- Only 40 Hz, one carrier, unknown physical level, no depth sweep or level-matched unmodulated control.
- Reconstructed stimulus; absolute audio timing and latency unavailable. Phase is marker-locked only.
- SET/TSV markers differ by up to one sample (4 ms); observed phase metrics are unavailable on this source.
- Author-preprocessed EEG; source units unspecified; QC detects invalid/flat/incomplete epochs only.
- Two conditions with train-calibrated readouts cannot distinguish the competing response mechanisms.
- Sequential physical blocks are repeated measurements, not independent people; CI resamples people.
- Development CV is exploratory evidence; conditional bootstrap omits model-retraining uncertainty.
- No validation of clinical profiles, cognitive benefit, final preset score, or runtime promotion.
- This retrospective protocol is frozen for this run, not a prospective preregistration or a claim of no historical data access.

Cz is sensitivity analysis, not a second opportunity to pass the primary endpoint.
Full predictions, model coefficients, phase statuses, exclusions and provenance are in the JSON artifacts.
