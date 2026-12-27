pub mod aperiodic;
pub mod candidate_v2;
pub mod candidate_dynamics;
pub mod fhn;
pub mod jansen_rit;
pub mod performance;
mod tests;
pub mod wilson_cowan;

pub use aperiodic::SpectralParameterization;
pub use candidate_v2::{
    simulate_candidate_v2, CandidateCorticalResponse, CandidateRhythmModule,
    CandidateRhythmModuleResponse,
};
pub use fhn::{FhnModel, FhnResult};
pub use jansen_rit::{
    simulate_bilateral, simulate_tonotopic, BandPowers, BilateralResult, FastInhibParams,
    JansenRitModel, JansenRitResult,
};
pub(crate) use jansen_rit::{simulate_bilateral_with_seed_plan, CorticalAmplitudeMode};
pub use performance::PerformanceVector;
pub use wilson_cowan::{WilsonCowanModel, WilsonCowanResult};
