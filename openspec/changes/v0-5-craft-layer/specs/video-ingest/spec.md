## ADDED Requirements

### Requirement: Constant frame rate normalization
The system SHALL probe every ingested video file with FFmpeg and re-encode it to constant frame rate (CFR) before any downstream analysis, since variable frame rate breaks temporal continuity assumptions used by optical-flow-based analysis and beat-synced cutting.

#### Scenario: Variable frame rate source
- **WHEN** a raw footage file with variable frame rate is ingested
- **THEN** the system produces a CFR-normalized copy before any scene detection or metric extraction runs on it

### Requirement: Downsampled analysis proxy
The system SHALL generate a 320×180 grayscale proxy at 24fps for every ingested video, with no frame skipping, for use by all downstream optical-flow-based metrics.

#### Scenario: Proxy generation preserves frame continuity
- **WHEN** a CFR-normalized video is downsampled for analysis
- **THEN** the resulting proxy has no dropped or skipped frames, so that Farneback optical flow computed on it remains temporally continuous

### Requirement: Scene detection with multi-frame extraction
The system SHALL detect scene boundaries in ingested footage and extract exactly 3 frames per detected scene: start, middle, and end.

#### Scenario: Scene produces three frames
- **WHEN** scene detection identifies a scene boundary
- **THEN** the system extracts and stores a start frame, a middle frame, and an end frame for that scene, associated with a stable scene ID (not a raw timestamp)

#### Scenario: Scene IDs are stable identifiers, not timestamps
- **WHEN** a scene is registered by the ingest stage
- **THEN** it is assigned a scene ID that downstream components (quality gate, assembly) reference instead of raw timestamps, since real timestamps are only resolved later by the assembly stage
