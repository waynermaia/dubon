# Changelog

All notable changes to Dubon are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `AGENTS.md`: a step-by-step setup guide for AI coding agents, with a worked example for adding voices.

### Fixed

- The voice converter no longer opens a blank window called `voice-changer-native-client` on
  a fresh install. It now runs in the background. Run `scripts/setup-converter.sh` again to
  repair an existing install.
- Several requests arriving while the converter was down could each start a copy of it.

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

[Unreleased]: https://github.com/waynermaia/dubon/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/waynermaia/dubon/releases/tag/v0.1.0
