# Contributing to Dubon

Thanks for wanting to help. Dubon is a small project and every kind of contribution counts:
reporting a bug, fixing a typo, testing on a Mac that is not the maintainer's, or building a
whole feature.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Report a bug.** [Open an issue](https://github.com/waynermaia/dubon/issues/new/choose) with the bug template. Logs from `~/Library/Logs/Dubon/` help a lot.
- **Suggest something.** Open a feature request, or start a [discussion](https://github.com/waynermaia/dubon/discussions) if it is still an idea.
- **Send code or docs.** See below. Issues labelled `good first issue` are deliberately small.
- **Tell us it works (or not)** on your Mac model and macOS version. Dubon has been tested on very few machines.

For anything larger than a small fix, please open an issue first so we can agree on the
approach before you spend time on it.

## Project layout

| Path | What | Language |
| --- | --- | --- |
| `app/` | Menu bar app | Swift (AppKit) |
| `engine/` | Live pipeline, watchdog, local HTTP API | Python 3, standard library only |
| `audio/` | `dubon-audio`: capture and playback by device name | Swift (CoreAudio) |
| `driver/` | "Dubon Microphone" AudioServerPlugIn | C++17 on libASPL |
| `scripts/` | Build, install, converter setup, add a voice, site animations | zsh, Python |
| `docs/` | The website (GitHub Pages). Its animations are Lottie files written by `scripts/make-site-animations.py`; edit the script, not the JSON | HTML |
| `third_party/libASPL` | git submodule | |

## Set up

You need an Apple Silicon Mac, macOS 13+, and the Xcode Command Line Tools.

```sh
git clone --recurse-submodules https://github.com/<you>/dubon.git
cd dubon
scripts/setup-converter.sh   # once: downloads the voice converter
scripts/build.sh             # builds build/Dubon.app and build/Dubon.driver
scripts/install.sh           # installs them (sudo for the driver)
```

### Working on the engine

You do not need to rebuild the app for engine changes. Quit Dubon and run the engine from
the repo; it uses `build/dubon-audio`:

```sh
python3 engine/dubon_engine.py
curl http://127.0.0.1:18990/api/status
curl -X POST -H 'X-Dubon: 1' 'http://127.0.0.1:18990/api/start?voice=1&tran=0&monitor=0'
```

`/api/status` is the first place to look when something is wrong: `in_peak` is the level
coming from the microphone, `out_peak` the level coming back from the converter and
`vmic_peak` what actually arrives at the virtual microphone.

### Working on the audio helper

```sh
build/dubon-audio list                                   # devices
build/dubon-audio in default > /tmp/mic.raw              # capture (Ctrl-C to stop)
build/dubon-audio out default < /tmp/mic.raw             # play it back
build/dubon-audio tail < in.raw > out.raw                # run the natural-tail filter offline
```

All streams are 16-bit signed little-endian, mono, 48 kHz.

### Working on the driver

`driver/build.sh` builds it; `scripts/install.sh` installs it and restarts `coreaudiod`.
A crashing driver takes its helper process down, not the whole audio system, but test
carefully: call apps cache device lists and may need a restart to see changes.

### Microphone permission keeps coming back?

macOS ties the microphone permission to the app's code signature. Ad hoc signatures change
on every build, so macOS asks again each time. To avoid that while developing, create a
self-signed code signing certificate in Keychain Access and build with it:

```sh
CODESIGN_ID="My Dev Cert" scripts/build.sh
```

## Making changes

- **Keep it small and focused.** One logical change per pull request.
- **Match the code around you.** Comments explain *why*, not *what*. Everything is in English.
- **No new dependencies in the engine.** It runs on the Python that ships with the Command Line Tools; keep it standard-library only.
- **Never use device indexes.** macOS renumbers devices when something is plugged in. Address devices by name or UID.
- **No voice models, and no lists of them.** See "Responsible use" in the README.
- **No personal data.** No absolute paths from your machine, device names, tokens or IPs in code, tests or fixtures.

### Testing

There is no automated audio test yet (that would be a great contribution). Before opening a
pull request:

1. `scripts/build.sh` succeeds with no new warnings.
2. `python3 -m py_compile engine/dubon_engine.py scripts/add-voice.py` passes.
3. You ran Dubon with your change and talked through it for a few minutes. Say in the pull request what you tested and on which Mac and macOS version.

CI builds everything on macOS for each pull request.

### Commits

Commits follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):

```
<type>(<scope>): <what changes, in lower case, no period>
```

- Types: `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`.
- Scopes: `app`, `engine`, `audio`, `driver`, `scripts`, `site`. Leave the scope out when none fits.
- One logical change per commit. Do not mix a refactor with a feature or a fix with formatting.

Examples:

```
fix(engine): keep the monitor off when the output device is virtual
feat(app): import a voice model from the menu
docs: explain how to pick a pitch
```

### Pull requests

1. Fork the repo and create a branch from `main` (`fix/monitor-on-wake`, `feat/import-voice`).
2. Make your change, with commits as described above.
3. Update `CHANGELOG.md` under "Unreleased" if users would notice the change.
4. Open the pull request and fill in the template. Link the issue it closes.

A maintainer will review it. Small, well-described pull requests get merged fastest.

## Releases

Versions follow [Semantic Versioning](https://semver.org/). The version lives in `VERSION`;
releases are tagged `vX.Y.Z` and described in `CHANGELOG.md`.

## License

Dubon is licensed under the [GNU General Public License v3.0 or later](LICENSE). By contributing
you agree that your contribution is licensed under the same terms. There is no CLA.
