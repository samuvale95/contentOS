## ADDED Requirements

### Requirement: Per-clip histogram normalization
The system SHALL analyze the luma/chroma histogram of each clip and apply exposure/contrast normalization (e.g. via `eq`, `colorbalance`, `colortemperature`) so that clips shot at different times or in different light have consistent exposure when assembled together.

#### Scenario: Clips shot in different light are normalized
- **WHEN** two clips selected for the same timeline were shot with different exposure or color temperature
- **THEN** the system applies histogram-based normalization to each clip so their luma/chroma levels are consistent relative to each other before further grading

### Requirement: Normalization runs unconditionally
The system SHALL apply per-clip normalization to every clip in an assembled timeline regardless of whether a creative LUT is also applied.

#### Scenario: No LUT selected
- **WHEN** a project has no creative LUT configured in the Channel Profile
- **THEN** per-clip histogram normalization still runs on every clip in the timeline

### Requirement: Creative LUT application from Channel Profile
The system SHALL support applying a creative 3D LUT (`lut3d`) selected from the project's Channel Profile as an optional grading pass on top of normalization, choosing from a small set of predefined looks.

#### Scenario: LUT selected in Channel Profile
- **WHEN** a Channel Profile specifies a LUT (e.g. `teal_orange_outdoor`)
- **THEN** the system applies that LUT file to the assembled timeline after per-clip normalization

#### Scenario: No LUT configured
- **WHEN** a Channel Profile has no LUT configured
- **THEN** the system skips the LUT pass and outputs the normalized-only result
