# Draft only — not sent

Subject: Audio calibration and stimulus mapping for Zenodo 21156618

Dear Dr Guého and co-authors,

We are preparing a reproducible comparison of an auditory neural-mass model
with simpler linear models using your public EEG dataset (Zenodo 21156618).
We found the four WAVs linked from your BIOSIGNALS paper in
lenaiggueho/Supplementary-material-BIOSIGNALS, commit
017d44e63bab649d66768fdd145123328cb8b940.

Before modelling the acoustic input, could you clarify the following?

1. Are these exact WAVs the stimuli used in both EXP1 and EXP2 of the Zenodo
   release? Were the same waveforms replayed on every repetition, and were
   any gains, normalization, filters or channel transformations applied by
   OpenViBE/the audio output? A playback scenario or stimulus/gain manifest
   would be very helpful. The released WAVs have different left/right
   channels; please also confirm whether these reflect separate earphone
   compensation for the diotic presentation.
2. Can you share calibrated HATS pressure recordings for each stimulus and
   level, or the measured playback transfer function and numerical scaling
   needed to convert the released digital WAVs to acoustic pressure? We
   understand that the files were equalized for Shure SE215-K. We also want
   to confirm how the paper's 50/56-phon levels relate to the dataset's
   60/66-phon description, and which level corresponds to each EXP folder.
3. The BIOSIGNALS paper mentions five people participating at both levels.
   Does that apply to this release? If so, could you provide only the
   anonymous correspondence between the relevant EXP1 and EXP2 IDs, so
   that the same person cannot enter both training and testing?

We have inspected the archive directory and audio only, not individual EEG
signals. This information would let us define the model inputs and splits
before looking at EEG outcomes. Thank you for making these materials available.

[Sender name and affiliation to be added before sending]
