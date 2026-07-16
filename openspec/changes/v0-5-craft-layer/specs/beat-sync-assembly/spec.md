## ADDED Requirements

### Requirement: Music track beat analysis
The system SHALL analyze a chosen music track with `librosa` to extract a beat grid, downbeat positions, BPM, and an energy profile, independent of any footage.

#### Scenario: Track analyzed once
- **WHEN** a music track is selected for a project
- **THEN** the system extracts beat grid, downbeat positions, BPM, and energy profile for that track before assembly begins

### Requirement: Cut points quantized to the beat grid
The system SHALL treat the analyzed track's beat grid as the set of admissible cut points during assembly: every scene transition SHALL be quantized (snapped) to the nearest beat boundary rather than using the scene's raw/arbitrary duration.

#### Scenario: Scene duration snapped to nearest beat
- **WHEN** `assemble.py` places a cut between two scenes marked `snap_to_beat: true`
- **THEN** the cut timestamp is adjusted to align with a beat boundary from the track's beat grid, not the scene's original detected duration

### Requirement: Scene selection and cut timing are decoupled
The system SHALL keep "which scenes to use and in what order" (an editorial decision) separate from "when each cut lands" (a mechanical, beat-grid-driven decision), so that assembly timing does not depend on editorial input to function.

#### Scenario: Assembly runs against a fixed scene list
- **WHEN** a fixed, manually specified ordered list of scene IDs is provided to `assemble.py` along with an analyzed track
- **THEN** the system produces a beat-quantized cut timeline without requiring any editorial (Claude) call

### Requirement: Duration mismatch handling
The system SHALL handle cases where a scene's usable duration does not match the nearest beat interval by either stretching the clip's playback rate within a configurable tolerance or discarding the scene if the mismatch exceeds that tolerance.

#### Scenario: Small mismatch stretched
- **WHEN** a scene's usable duration differs from the nearest beat interval by an amount within the configured tolerance
- **THEN** the system adjusts playback speed (e.g. via `setpts`) to fit the scene to the beat interval

#### Scenario: Large mismatch discarded
- **WHEN** a scene's usable duration differs from the nearest beat interval by more than the configured tolerance
- **THEN** the scene is excluded from that cut position rather than being stretched
