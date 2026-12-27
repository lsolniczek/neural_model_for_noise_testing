//! P-04: minimal rate-based E/I dynamics. Engineering priors, not calibrated EEG.
use super::{BandPowers, BilateralResult, JansenRitResult};
use crate::auditory::assr_analysis::signal_hash;
use crate::auditory::CochlearChannelInput;
use crate::brain_type::{BrainType, CandidatePriorDirection};
use crate::reproducibility::{EvaluationSeedPlan, Hemisphere};
use rand::{Rng, RngCore, SeedableRng};
use rand_chacha::ChaCha12Rng;
use rustfft::{num_complex::Complex, FftPlanner};
use serde::{Deserialize, Serialize};

pub const REVISION: &str = "candidate_wc_ei_v1";
pub const OUTPUT_UNIT: &str = "dimensionless_population_difference";
pub const FHN_READOUT_GAIN: f64 = 2.0;
pub const FHN_READOUT_INPUT_SCALE: f64 = 1.5;
pub const START_GUARD_SECS: f64 = 1.0;
pub const END_GUARD_SECS: f64 = 0.006;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CandidateDynamicsConfig {
    /// None selects prior medians. A seed selects one fixed virtual individual.
    pub parameter_seed: Option<u64>,
    pub integration_substeps: usize,
    /// Stationary SD of additive, OU-coloured excitatory drive, not EEG noise.
    pub noise_std: f64,
}
impl Default for CandidateDynamicsConfig {
    fn default() -> Self {
        Self {
            parameter_seed: None,
            integration_substeps: 4,
            noise_std: 0.015,
        }
    }
}
impl CandidateDynamicsConfig {
    pub fn validate(&self) -> Result<(), String> {
        if !(1..=64).contains(&self.integration_substeps)
            || !self.noise_std.is_finite()
            || !(0.0..=0.5).contains(&self.noise_std)
        {
            return Err("invalid candidate substeps (1..64) or noise SD (0..0.5)".into());
        }
        Ok(())
    }
    pub fn snapshot(&self, brain: BrainType) -> CandidateDynamicsSnapshot {
        let profile = brain.candidate_profile_v2();
        let factor = |d| match d {
            CandidatePriorDirection::Lower => 0.85,
            CandidatePriorDirection::Higher => 1.15,
            _ => 1.0,
        };
        let priors = CandidatePriors {
            tau_e_secs: UniformPrior::around(0.008),
            tau_i_secs: UniformPrior::around(0.012 * factor(profile.inhibitory_kinetics)),
            input_gain: UniformPrior::around(4.0 * factor(profile.response_gain)),
            baseline_excitation: UniformPrior::around(0.8 * factor(profile.baseline_excitation)),
            arousal_gain: UniformPrior::around(0.8 * factor(profile.arousal_sensitivity)),
        };
        let mut rng = self.parameter_seed.map(|seed| {
            ChaCha12Rng::from_seed(blake3::derive_key(
                "nmm.candidate_wc_ei_v1.parameters",
                &seed.to_le_bytes(),
            ))
        });
        let mut choose = |p: &UniformPrior| match &mut rng {
            Some(r) => p.low + (p.high - p.low) * r.gen::<f64>(),
            None => (p.low + p.high) * 0.5,
        };
        let parameters = CandidateParameters {
            tau_e_secs: choose(&priors.tau_e_secs),
            tau_i_secs: choose(&priors.tau_i_secs),
            input_gain: choose(&priors.input_gain),
            baseline_excitation: choose(&priors.baseline_excitation),
            arousal_gain: choose(&priors.arousal_gain),
        };
        CandidateDynamicsSnapshot {
            revision: REVISION.into(),
            config: self.clone(),
            priors,
            parameters,
            evidence: "engineering_prior_unvalidated".into(),
            integrator: "rk4_zero_order_hold_v1".into(),
            input_pooling: "equal_mean_channels_per_ear_then_x_over_1_plus_x".into(),
            output_unit: OUTPUT_UNIT.into(),
            weights_ee_ei_ie_ii: [8.0, 10.0, 10.0, 2.0],
            sigmoid_thresholds: [3.0, 3.0],
            noise_tau_secs: 0.02,
            neutral_arousal: 0.5,
            initial_e_i: [0.1, 0.1],
            start_guard_secs: START_GUARD_SECS,
            end_guard_secs: END_GUARD_SECS,
            fhn_readout_gain: FHN_READOUT_GAIN,
            fhn_readout_a_b_epsilon_timescale_inputscale: [
                0.7,
                0.8,
                0.08,
                300.0,
                FHN_READOUT_INPUT_SCALE,
            ],
            score_contract: "legacy_goal_formula_on_wc_response_and_fhn_readout_v1".into(),
        }
    }
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct UniformPrior {
    pub low: f64,
    pub high: f64,
}
impl UniformPrior {
    fn around(x: f64) -> Self {
        Self {
            low: x * 0.8,
            high: x * 1.2,
        }
    }
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidatePriors {
    pub tau_e_secs: UniformPrior,
    pub tau_i_secs: UniformPrior,
    pub input_gain: UniformPrior,
    pub baseline_excitation: UniformPrior,
    pub arousal_gain: UniformPrior,
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateParameters {
    pub tau_e_secs: f64,
    pub tau_i_secs: f64,
    pub input_gain: f64,
    pub baseline_excitation: f64,
    pub arousal_gain: f64,
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CandidateDynamicsSnapshot {
    pub revision: String,
    pub config: CandidateDynamicsConfig,
    pub priors: CandidatePriors,
    pub parameters: CandidateParameters,
    pub evidence: String,
    pub integrator: String,
    pub input_pooling: String,
    pub output_unit: String,
    pub weights_ee_ei_ie_ii: [f64; 4],
    pub sigmoid_thresholds: [f64; 2],
    pub noise_tau_secs: f64,
    pub neutral_arousal: f64,
    pub initial_e_i: [f64; 2],
    pub start_guard_secs: f64,
    pub end_guard_secs: f64,
    pub fhn_readout_gain: f64,
    pub fhn_readout_a_b_epsilon_timescale_inputscale: [f64; 5],
    pub score_contract: String,
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateEarResponse {
    pub input_blake3: String,
    pub response_blake3: String,
    pub excitation: Vec<f64>,
    pub inhibition: Vec<f64>,
    pub response: Vec<f64>,
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CandidateDynamicResponse {
    pub revision: String,
    pub output_unit: String,
    pub arousal: f64,
    pub sample_rate_hz: f64,
    pub time_origin_secs: f64,
    pub valid_start_sample: usize,
    pub valid_end_sample: usize,
    pub left: CandidateEarResponse,
    pub right: CandidateEarResponse,
    pub combined_response_blake3: String,
    pub scope: String,
}

/// Fixed pooling preserves scale; no normalization by the current stimulus.
/// Very small negative FIR ringing is clipped before pooling, not ear mixing.
pub fn pool_channels(channels: &CochlearChannelInput) -> Vec<f64> {
    assert!(!channels.envelopes.is_empty());
    let n = channels.envelopes[0].len();
    let mut pooled = vec![0.0; n];
    for channel in &channels.envelopes {
        assert_eq!(channel.len(), n);
        for (sum, x) in pooled.iter_mut().zip(channel) {
            *sum += x.max(0.0);
        }
    }
    for x in &mut pooled {
        *x /= channels.envelopes.len() as f64;
    }
    pooled
}
fn derivative(y: [f64; 2], drive: f64, p: &CandidateParameters) -> [f64; 2] {
    let sigmoid = |x: f64| 1.0 / (1.0 + (-x).exp());
    [
        (-y[0] + sigmoid(8.0 * y[0] - 10.0 * y[1] + drive - 3.0)) / p.tau_e_secs,
        (-y[1] + sigmoid(10.0 * y[0] - 2.0 * y[1] - 3.0)) / p.tau_i_secs,
    ]
}
fn rk4(y: [f64; 2], drive: f64, p: &CandidateParameters, dt: f64) -> [f64; 2] {
    let add = |a: [f64; 2], b: [f64; 2], k: f64| [a[0] + k * b[0], a[1] + k * b[1]];
    let k1 = derivative(y, drive, p);
    let k2 = derivative(add(y, k1, dt * 0.5), drive, p);
    let k3 = derivative(add(y, k2, dt * 0.5), drive, p);
    let k4 = derivative(add(y, k3, dt), drive, p);
    std::array::from_fn(|i| y[i] + dt / 6.0 * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]))
}
/// Box-Muller from open (0,1), with no cached variate; frozen v1 transform.
fn normal(rng: &mut ChaCha12Rng) -> f64 {
    let u = ((rng.next_u64() >> 11) as f64 + 0.5) / 9007199254740992.0;
    let v = ((rng.next_u64() >> 11) as f64 + 0.5) / 9007199254740992.0;
    (-2.0 * u.ln()).sqrt() * (std::f64::consts::TAU * v).cos()
}
/// Public kernel for synthetic verification/parameter recovery. Input at 1 kHz.
/// Records the state at t=n/fs BEFORE integrating the nth held input sample.
pub fn simulate_ear(
    input: &[f64],
    p: &CandidateParameters,
    arousal: f64,
    cfg: &CandidateDynamicsConfig,
    seed: [u8; 32],
) -> Result<CandidateEarResponse, String> {
    cfg.validate()?;
    if !arousal.is_finite()
        || !(0.0..=1.0).contains(&arousal)
        || input.is_empty()
        || input.iter().any(|x| !x.is_finite() || *x < 0.0)
        || ![p.tau_e_secs, p.tau_i_secs]
            .iter()
            .all(|x| x.is_finite() && (0.002..=0.1).contains(x))
        || ![p.input_gain, p.baseline_excitation, p.arousal_gain]
            .iter()
            .all(|x| x.is_finite() && (0.0..=20.0).contains(x))
    {
        return Err("invalid candidate parameters, arousal or envelope".into());
    }
    let mut rng = ChaCha12Rng::from_seed(seed);
    let mut state = [0.1, 0.1];
    let mut noise = 0.0;
    let decay = (-0.001_f64 / 0.02).exp();
    let innovation = cfg.noise_std * (1.0 - decay * decay).sqrt();
    let dt = 0.001 / cfg.integration_substeps as f64;
    let mut result = CandidateEarResponse {
        input_blake3: signal_hash(input),
        response_blake3: String::new(),
        excitation: Vec::with_capacity(input.len()),
        inhibition: Vec::with_capacity(input.len()),
        response: Vec::with_capacity(input.len()),
    };
    for x in input {
        result.excitation.push(state[0]);
        result.inhibition.push(state[1]);
        result.response.push(state[0] - state[1]);
        noise = decay * noise + innovation * normal(&mut rng);
        let drive = p.baseline_excitation
            + p.arousal_gain * (arousal - 0.5)
            + p.input_gain * x / (1.0 + x)
            + noise;
        for _ in 0..cfg.integration_substeps {
            state = rk4(state, drive, p, dt);
        }
        if state
            .iter()
            .any(|x| !x.is_finite() || !(0.0..=1.0).contains(x))
        {
            return Err("candidate state outside [0,1]; numerical integration failed".into());
        }
    }
    result.response_blake3 = signal_hash(&result.response);
    Ok(result)
}

pub fn simulate(
    left: &CochlearChannelInput,
    right: &CochlearChannelInput,
    snapshot: &CandidateDynamicsSnapshot,
    arousal: f64,
    seeds: EvaluationSeedPlan,
    time_origin_secs: f64,
) -> CandidateDynamicResponse {
    let l = pool_channels(left);
    let r = pool_channels(right);
    assert_eq!(l.len(), r.len());
    let left = simulate_ear(
        &l,
        &snapshot.parameters,
        arousal,
        &snapshot.config,
        seeds.candidate_neural_seed(Hemisphere::Left),
    )
    .expect("validated candidate dynamics");
    let right = simulate_ear(
        &r,
        &snapshot.parameters,
        arousal,
        &snapshot.config,
        seeds.candidate_neural_seed(Hemisphere::Right),
    )
    .expect("validated candidate dynamics");
    let combined: Vec<_> = left
        .response
        .iter()
        .zip(&right.response)
        .map(|(l, r)| (l + r) * 0.5)
        .collect();
    CandidateDynamicResponse {
        revision: REVISION.into(),
        output_unit: OUTPUT_UNIT.into(),
        arousal,
        sample_rate_hz: 1000.0,
        time_origin_secs,
        valid_start_sample: 1000.min(l.len()),
        valid_end_sample: l.len().saturating_sub(6).max(1000.min(l.len())),
        left,
        right,
        combined_response_blake3: signal_hash(&combined),
        scope: "two_independent_monaural_populations_no_central_binaural_beats_no_human_validation"
            .into(),
    }
}
/// Mean-removed, periodic Hann, one-sided integrated power, with guard removal.
/// Used as an adapter to the existing score data type; no JR dynamics run here.
pub fn spectrum(signal: &[f64]) -> (BandPowers, f64) {
    let mut bands = [0.0; 5];
    if signal.len() < 2 {
        return (
            BandPowers {
                delta: 0.0,
                theta: 0.0,
                alpha: 0.0,
                beta: 0.0,
                gamma: 0.0,
            },
            0.0,
        );
    }
    let n = signal.len();
    let mean = signal.iter().sum::<f64>() / n as f64;
    let len = n.next_power_of_two();
    let mut buffer = vec![Complex::new(0.0, 0.0); len];
    let mut window_energy = 0.0;
    for (i, x) in signal.iter().enumerate() {
        let w = 0.5 - 0.5 * (std::f64::consts::TAU * i as f64 / n as f64).cos();
        buffer[i].re = (x - mean) * w;
        window_energy += w * w;
    }
    FftPlanner::new().plan_fft_forward(len).process(&mut buffer);
    let mut peak = (0.0, 0.0);
    for (i, c) in buffer.iter().enumerate().take(len / 2).skip(1) {
        let f = i as f64 * 1000.0 / len as f64;
        let power = 2.0 * c.norm_sqr() / (len as f64 * window_energy);
        if (0.5..=80.0).contains(&f) && power > peak.1 {
            peak = (f, power);
        }
        for (j, (lo, hi)) in [
            (0.5, 4.0),
            (4.0, 8.0),
            (8.0, 13.0),
            (13.0, 30.0),
            (30.0, 50.0),
        ]
        .iter()
        .enumerate()
        {
            if f >= *lo && f < *hi {
                bands[j] += power;
            }
        }
    }
    (
        BandPowers {
            delta: bands[0],
            theta: bands[1],
            alpha: bands[2],
            beta: bands[3],
            gamma: bands[4],
        },
        if peak.1 > 1e-24 { peak.0 } else { 0.0 },
    )
}
impl CandidateDynamicResponse {
    pub fn bilateral_adapter(&self) -> BilateralResult {
        let valid = self.valid_start_sample..self.valid_end_sample;
        let eeg: Vec<_> = self
            .left
            .response
            .iter()
            .zip(&self.right.response)
            .map(|(l, r)| (l + r) * 0.5)
            .collect();
        let (bp, df) = spectrum(&eeg[valid.clone()]);
        let (lb, lf) = spectrum(&self.left.response[valid.clone()]);
        let (rb, rf) = spectrum(&self.right.response[valid]);
        let total_alpha = lb.alpha + rb.alpha;
        let asymmetry = if total_alpha > 1e-24 {
            (lb.alpha - rb.alpha) / total_alpha
        } else {
            0.0
        };
        BilateralResult {
            combined: JansenRitResult {
                eeg,
                band_powers: bp,
                dominant_freq: df,
                // WC inhibition is not a fast inhibitory PSP; do not relabel it.
                fast_inhib_trace: vec![],
            },
            left_dominant_freq: lf,
            right_dominant_freq: rf,
            left_band_powers: lb.normalized(),
            right_band_powers: rb.normalized(),
            alpha_asymmetry: asymmetry,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reproducibility::{SeedPanel, SeedTreeV1};
    fn setup() -> (CandidateDynamicsConfig, CandidateParameters) {
        let c = CandidateDynamicsConfig {
            noise_std: 0.0,
            ..Default::default()
        };
        let p = c.snapshot(BrainType::Normal).parameters;
        (c, p)
    }
    fn input(n: usize, rate: f64, level: f64) -> Vec<f64> {
        (0..n)
            .map(|i| level * (1.0 + 0.8 * (std::f64::consts::TAU * rate * i as f64 / 1000.0).sin()))
            .collect()
    }
    #[test]
    fn impulse_has_memory_and_returns_to_rest() {
        let (c, p) = setup();
        let base = vec![0.0; 4000];
        let mut impulse = base.clone();
        impulse[1500] = 1.0;
        let a = simulate_ear(&base, &p, 0.5, &c, [0; 32]).unwrap();
        let b = simulate_ear(&impulse, &p, 0.5, &c, [0; 32]).unwrap();
        assert_eq!(&a.response[..1501], &b.response[..1501]);
        assert!((a.response[1510] - b.response[1510]).abs() > 1e-5);
        assert!((a.response[3500] - b.response[3500]).abs() < 1e-12);
    }
    #[test]
    fn level_arousal_and_profile_change_response_without_carrier_labels() {
        let (c, p) = setup();
        let x = input(3000, 17.0, 0.2);
        let baseline = simulate_ear(&x, &p, 0.5, &c, [0; 32]).unwrap();
        for a in [0.0, 1.0] {
            assert_ne!(
                baseline.response,
                simulate_ear(&x, &p, a, &c, [0; 32]).unwrap().response
            );
        }
        assert_ne!(
            baseline.response,
            simulate_ear(&input(3000, 17.0, 0.4), &p, 0.5, &c, [0; 32])
                .unwrap()
                .response
        );
        for brain in &BrainType::all()[1..] {
            assert_ne!(
                baseline.response,
                simulate_ear(&x, &c.snapshot(*brain).parameters, 0.5, &c, [0; 32])
                    .unwrap()
                    .response
            );
        }
        let channels = CochlearChannelInput {
            center_frequencies_hz: vec![250.0, 4000.0],
            envelopes: vec![x.clone(), x],
        };
        let mut moved = channels.clone();
        moved.center_frequencies_hz = vec![800.0, 8000.0];
        assert_eq!(pool_channels(&channels), pool_channels(&moved));
    }
    #[test]
    fn priors_noise_and_existing_seed_domains_are_separate() {
        let c = CandidateDynamicsConfig {
            parameter_seed: Some(701),
            ..Default::default()
        };
        assert_eq!(c.snapshot(BrainType::Normal), c.snapshot(BrainType::Normal));
        assert_ne!(
            c.snapshot(BrainType::Normal),
            CandidateDynamicsConfig::default().snapshot(BrainType::Normal)
        );
        let plan = SeedTreeV1::new(9).evaluation(SeedPanel::Direct, 0);
        let l = plan.candidate_neural_seed(Hemisphere::Left);
        let r = plan.candidate_neural_seed(Hemisphere::Right);
        assert_ne!(l, r);
        assert_ne!(l, plan.neural_seed(Hemisphere::Left, 0));
        let x = input(3000, 40.0, 0.1);
        let p = c.snapshot(BrainType::Normal).parameters;
        let a = simulate_ear(&x, &p, 0.5, &c, l).unwrap();
        assert_eq!(a, simulate_ear(&x, &p, 0.5, &c, l).unwrap());
        assert_ne!(
            a.response,
            simulate_ear(&x, &p, 0.5, &c, r).unwrap().response
        );
    }
    #[test]
    fn parameter_panel_is_bounded_and_rk4_converges() {
        for brain in BrainType::all() {
            for seed in 0..8 {
                let c = CandidateDynamicsConfig {
                    parameter_seed: Some(seed),
                    ..Default::default()
                };
                let p = c.snapshot(*brain).parameters;
                let x = input(
                    2500,
                    [5.0, 10.0, 20.0, 40.0, 80.0][seed as usize % 5],
                    [0.0, 0.1, 1.0, 20.0][seed as usize % 4],
                );
                let a =
                    simulate_ear(&x, &p, (seed % 3) as f64 / 2.0, &c, [seed as u8; 32]).unwrap();
                let mut fine = c.clone();
                fine.integration_substeps = 8;
                let b =
                    simulate_ear(&x, &p, (seed % 3) as f64 / 2.0, &fine, [seed as u8; 32]).unwrap();
                let error = a
                    .response
                    .iter()
                    .zip(&b.response)
                    .map(|(a, b)| (a - b).powi(2))
                    .sum::<f64>();
                let energy = b.response.iter().map(|x| x * x).sum::<f64>();
                assert!((error / energy.max(1e-20)).sqrt() < 0.001);
            }
        }
    }
    #[test]
    fn ears_are_independent_and_swap_without_creating_beats() {
        let (cfg, _) = setup();
        let channels = |x| CochlearChannelInput {
            center_frequencies_hz: vec![1000.0],
            envelopes: vec![x],
        };
        let left = channels(input(4000, 13.0, 0.1));
        let right = channels(input(4000, 41.0, 0.3));
        let seed = SeedTreeV1::new(23).evaluation(SeedPanel::Direct, 0);
        let snapshot = cfg.snapshot(BrainType::Normal);
        let a = simulate(&left, &right, &snapshot, 0.5, seed, 0.0);
        let swapped = simulate(&right, &left, &snapshot, 0.5, seed, 0.0);
        assert_eq!(a.left.response, swapped.right.response);
        assert_eq!(a.right.response, swapped.left.response);
        let changed = simulate(&left, &channels(vec![0.0; 4000]), &snapshot, 0.5, seed, 0.0);
        assert_eq!(a.left.response, changed.left.response);
        assert_ne!(a.right.response, changed.right.response);
    }
    #[test]
    fn invalid_parameters_and_nonfinite_inputs_are_rejected() {
        let (c, mut p) = setup();
        assert!(simulate_ear(&[f64::NAN], &p, 0.5, &c, [0; 32]).is_err());
        assert!(simulate_ear(&[1.0], &p, 1.1, &c, [0; 32]).is_err());
        p.tau_i_secs = 0.0;
        assert!(simulate_ear(&[1.0], &p, 0.5, &c, [0; 32]).is_err());
    }
}
