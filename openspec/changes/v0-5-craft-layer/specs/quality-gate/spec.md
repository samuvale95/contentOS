## ADDED Requirements

### Requirement: Numeric pre-filtering upstream of editorial selection
The system SHALL evaluate every detected scene against numeric quality metrics computed on the downsampled analysis proxy, and SHALL discard scenes that fail thresholds before any scene reaches editorial (Claude) selection.

#### Scenario: Failing scene never reaches the director stage
- **WHEN** a scene's computed metrics fail one or more quality gate thresholds
- **THEN** the scene is excluded from the candidate set passed to editorial selection, with the failure reason recorded

### Requirement: Motion jerk detection
The system SHALL compute the second derivative (jerk) of the global optical flow signal for each scene and SHALL flag scenes where jerk exceeds a configurable threshold, indicating abrupt/uncorrected camera movement rather than a clean pan or orbit.

#### Scenario: Clean pan passes
- **WHEN** a scene's optical flow shows near-constant acceleration (smooth pan/orbit)
- **THEN** the jerk metric stays under threshold and the scene is not discarded on this criterion

#### Scenario: Abrupt correction fails
- **WHEN** a scene's optical flow shows a sharp acceleration spike (e.g. a corrective stick input on a drone)
- **THEN** the jerk metric exceeds threshold and the scene is discarded

### Requirement: Oscillation detection via FFT on flow signal
The system SHALL apply an FFT to the optical flow signal of each scene and SHALL flag scenes with dominant frequency content in the 0.5–2Hz band, since this range is characteristic of manual drone stick corrections rather than intentional movement.

#### Scenario: Oscillating correction detected
- **WHEN** a scene's flow signal has significant energy concentrated in the 0.5–2Hz band
- **THEN** the scene is discarded as containing uncorrected pendulum/oscillation movement

### Requirement: Unintentional horizon roll detection
The system SHALL estimate frame-to-frame rotation using feature tracking (e.g. `goodFeaturesToTrack`) and homography estimation, and SHALL flag scenes with unintentional roll (horizon rotation not attributable to deliberate camera work).

#### Scenario: Rotating horizon fails
- **WHEN** feature-tracking-based homography estimation shows the horizon rotating across a scene without a corresponding intentional camera maneuver
- **THEN** the scene is discarded

### Requirement: Automatic movement trim
The system SHALL automatically trim approximately the first and last 500ms of each detected camera movement within a scene, corresponding to acceleration/deceleration transients that are typically unusable.

#### Scenario: Movement start and end trimmed
- **WHEN** a scene contains a detected camera movement (e.g. a drone pass)
- **THEN** the system trims roughly 500ms from the movement's start and end before the scene's usable frame range is finalized

### Requirement: Baseline image and motion metrics
The system SHALL compute sharpness, brightness, motion_score, and stability (variance of optical flow) for every scene, in addition to the drone-specific checks, and SHALL apply configurable thresholds to each.

#### Scenario: Shaky handheld footage fails on stability
- **WHEN** a scene's optical flow variance indicates chaotic (non-coherent) motion characteristic of camera shake
- **THEN** the stability metric exceeds threshold and the scene is discarded

#### Scenario: Clean coherent pan passes stability
- **WHEN** a scene's optical flow is coherent across frames (consistent direction/magnitude, characteristic of a clean pan)
- **THEN** the stability metric stays under threshold
