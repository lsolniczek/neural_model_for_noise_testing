# Pre-P-05A schema 6 compatibility fixture

Captured with the existing macOS ARM64 release executable at `64ba207`, before
changing pipeline/signature code for P-05A. Input: `isolation_normal_clean`,
isolation goal, normal profile, duration 3 s, run seed 42, one replicate,
candidate-v2, virtual-reference-v1, default evaluate flags.

Replay with a release binary (debug and release floating-point results may differ):

```sh
cargo run --locked --release --bin neural_preset_optimizer -- replay-export baselines/compatibility/p05_schema6_fir/schema6_release_export.json
```
