# Changelog

All notable changes to Dubon are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-09

### Added

- `AGENTS.md`: a step-by-step setup guide for AI coding agents, with a worked example for adding voices.

### Removed

- BlackHole as an alternative virtual microphone. Dubon uses its own "Dubon Microphone" only,
  and the `vmic` field is gone from `/api/status`.

### Fixed

- The voice converter no longer opens a blank window called `voice-changer-native-client` on
  a fresh install. It now runs in the background. Run `scripts/setup-converter.sh` again to
  repair an existing install.
- The engine could start one copy of the voice converter per request while the first was still
  loading, most of all on a first start. Dozens of copies could pile up and use all the
  memory. It now runs one copy at most and stops leftover copies when it starts
  ([#1](https://github.com/waynermaia/dubon/issues/1)).

## [0.1.0] - 2026-12-08

First public release.

### Added

- Live voice conversion with RVC models through a local w-okada voice changer.
- "Dubon Microphone", a virtual microphone driver that works with any call app.
- Menu bar app: voice, pitch, microphone and monitor selection, open at login.
- Headphone monitor that can be switched on and off without interrupting the call.
- Watchdog that restarts stalled or dead parts of the pipeline.
- Natural tail: restores the decay voice models cut from the end of words.
- Voice Isolation (beta): capture through Apple's native voice processing.
- `scripts/add-voice.py` to load a model into the converter.

[Unreleased]: https://github.com/waynermaia/dubon/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/waynermaia/dubon/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/waynermaia/dubon/releases/tag/v0.1.0
