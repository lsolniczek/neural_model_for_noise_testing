pub mod assr;
pub mod assr_analysis;
pub mod candidate_features_v1;
pub mod crossover;
pub mod decimation;
pub mod features;
pub mod gammatone;
pub mod physiological_thalamic_gate;
pub mod room_impulse;
pub mod thalamic_gate;

pub use assr::{diagnostics_for_modulation, AssrDiagnostics, AssrModulationSummary, AssrTransfer};
pub use candidate_features_v1::{
    extract_candidate_stimulus_features_v1, route_candidate_modulation_v1,
    CandidateAuditoryFeatureRevision, CandidateModulationRoutingV1, CandidateStimulusFeaturesV1,
    CochlearChannelInput, LevelFeatureView, MAX_PEAKS, MIN_RELIABLE_CYCLES,
    MIN_RELIABLE_PROMINENCE_DB, MODULATION_MAX_HZ, MODULATION_MIN_HZ, WELCH_MAX_SEGMENT_SAMPLES,
    WELCH_OVERLAP_DENOMINATOR, WELCH_OVERLAP_NUMERATOR,
};
pub use crossover::{ButterworthCrossover, DEFAULT_CET_CUTOFF_HZ};
pub use decimation::{
    legacy_block_average, linear_phase_fir_decimate, AuditoryDecimationRevision, FirDecimator48,
};
pub use features::{
    extract_candidate_auditory_features, CandidateAuditoryFeatures, CochlearFeatures,
    LatentStateEstimate, ModulationBandPowers, ModulationPsdPoint, TemporalModulationFeatures,
};
pub use gammatone::{
    BandGroupOutput, CalibratedChannelEnvelopeOutput, GammatoneFilterbank, BAND_LABELS,
};
pub use physiological_thalamic_gate::PhysiologicalThalamicGate;
pub use room_impulse::{apply_rir, generate_rir, generate_rir_seeded, EnvironmentParams};
pub use thalamic_gate::{
    estimate_arousal, ArousalEstimate, ArousalModel, ArousalSource, ThalamicGate,
};
