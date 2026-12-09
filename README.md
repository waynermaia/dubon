<h1 align="center">Dubon</h1>

<p align="center">
  <strong>Talk in another voice, live, on any call.</strong><br>
  A free, open source real-time voice changer for macOS: a menu bar app that converts your<br>
  microphone with RVC voice models and hands the result to Meet, Slack, Zoom, WhatsApp<br>
  or anything else as a virtual microphone.
</p>

<p align="center">
  <a href="https://github.com/waynermaia/dubon/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/waynermaia/dubon/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg"></a>
  <img alt="macOS 13+" src="https://img.shields.io/badge/macOS-13%2B-black.svg">
  <img alt="Apple Silicon" src="https://img.shields.io/badge/Apple%20Silicon-arm64-black.svg">
  <a href="https://github.com/waynermaia/dubon/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/waynermaia/dubon?style=flat"></a>
</p>

> [!NOTE]
> Dubon is young (v0.1). It is installed by building from source, it has been used daily on
> one Apple Silicon Mac, and the converted voice comes out about one second after you speak.
> See [Limitations](#limitations) and the [Roadmap](#roadmap).

## What it does

- **Live voice conversion.** Speak normally; the people on the call hear the voice model you picked.
- **Works with every call app.** Dubon installs its own virtual microphone, "Dubon Microphone". Select it in the app and you are done. No routing, no extra tools.
- **Lives in the menu bar.** Switch voice, change pitch, pick the microphone, turn the monitor on or off.
- **Hear yourself.** An optional monitor plays the converted voice in your headphones.
- **Stays up.** A watchdog restarts whatever dies or stalls and checks that audio is really reaching the virtual microphone.
- **Natural endings.** Voice models cut the end of words short; Dubon restores a natural decay.
- **Voice Isolation (beta).** Optionally captures through Apple's native noise reduction.
- **Local and private.** Everything runs on your Mac. No account, no telemetry, no audio leaves the machine.

Dubon does not ship any voice. You bring your own [RVC](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) models.

## How it works

```mermaid
flowchart LR
    mic[Your microphone] --> audio1[dubon-audio<br>capture]
    audio1 -->|0.4 s chunks| engine[Dubon engine]
    engine <-->|HTTP| conv[Voice converter<br>RVC model]
    engine --> audio2[dubon-audio<br>playback]
    audio2 --> sink[Dubon Sink<br>hidden output]
    sink --> vmic[Dubon Microphone]
    vmic --> apps[Meet, Slack, Zoom, …]
    audio2 -.->|optional| phones[Your headphones]
    app[Menu bar app] -.->|local API| engine
```

| Part | What it is | Code |
| --- | --- | --- |
| Menu bar app | Swift/AppKit. Starts the engine and controls it. | [`app/`](app) |
| Engine | Python, standard library only. Chunks the audio, calls the converter, keeps everything alive. | [`engine/`](engine) |
| Audio helper | Swift, CoreAudio IOProcs. Captures and plays by device name. | [`audio/`](audio) |
| Virtual microphone | C++ AudioServerPlugIn built on [libASPL](https://github.com/gavv/libASPL). | [`driver/`](driver) |
| Voice converter | [w-okada's voice changer](https://github.com/w-okada/voice-changer), downloaded separately. Runs the RVC models. | not in this repo |

## Requirements

- A Mac with Apple Silicon, macOS 13 or later
- Xcode Command Line Tools (`xcode-select --install`), which also provide Python 3
- About 3 GB of free disk space for the voice converter and its base weights
- Headphones, if you want to use the monitor

## Install

```sh
git clone --recurse-submodules https://github.com/waynermaia/dubon.git
cd dubon

scripts/setup-converter.sh   # downloads the voice converter (~800 MB)
scripts/build.sh             # builds Dubon.app and the virtual microphone
scripts/install.sh           # installs both; asks for your password for the driver
```

`install.sh` restarts the macOS audio service, so sound on the Mac pauses for a few seconds.

Then open **Dubon** from Applications. The first time, macOS asks whether Dubon may use the
microphone: allow it. The first start also takes a few minutes while the converter downloads
its base weights; the menu shows "Starting the voice converter…" meanwhile.

### Let an AI agent do it

Using Claude Code, Codex or another coding agent? Point it at [AGENTS.md](AGENTS.md): it has the
whole procedure with checks, a worked example for adding voices and a troubleshooting table. You
still type your password, allow the microphone and bring the voice files.

### Add a voice

Dubon lists every model loaded in the converter. Add yours with:

```sh
scripts/add-voice.py ~/Downloads/my-voice.pth --index ~/Downloads/my-voice.index --name "My voice"
```

Add as many as you like. A common habit is to keep two models of the same voice and pick by ear:

```sh
scripts/add-voice.py ~/Downloads/narrator.pth --index ~/Downloads/narrator.index --name "Narrator"
scripts/add-voice.py ~/Downloads/narrator-v2.pth --name "Narrator (alt)"
scripts/add-voice.py ~/Downloads/singer.pth --index ~/Downloads/singer.index --name "Singer"
```

`--index` is optional: it makes the result closer to the target voice, but a very large index
makes switching to that voice slower. Dubon ships no voices; see [Responsible use](#responsible-use)
for which ones to add.

> [!WARNING]
> A `.pth` model is a Python pickle and can run code when it is loaded. Only add models you trust.

### Known voices

Dubon ships no model. Most voices people ask for already exist as RVC models that other people
trained and published, so this list points at them. The steps are the same for every voice, and
an agent can run them:

1. **Open the two links** for the voice: they are searches for that name on
   [voice-models.com](https://voice-models.com) and [Hugging Face](https://huggingface.co/models).
2. **Download the model.** Most model pages give a `.zip` with a `.pth` (the model) and often an
   `.index`. Extract it wherever you like.
3. **Run the command** shown under the voice, with the real path to the `.pth`. Drop `--index` if
   there is no `.index`. The voice appears in the menu a few seconds later; tune **Pitch** until
   it sounds like that voice and not like you.

<a id="voice-zeze"></a>
#### Zezé de Camargo

sertanejo, the duo years. [voice-models.com](https://voice-models.com/?search=zeze+de+camargo) ·
[Hugging Face](https://huggingface.co/models?search=zeze+de+camargo+rvc)

```sh
scripts/add-voice.py ~/Downloads/zeze-de-camargo.pth --index ~/Downloads/zeze-de-camargo.index --name "Zezé de Camargo"
```

<a id="voice-goku"></a>
#### Goku

anime, the loud one. [voice-models.com](https://voice-models.com/?search=goku) ·
[Hugging Face](https://huggingface.co/models?search=goku+rvc)

```sh
scripts/add-voice.py ~/Downloads/goku.pth --index ~/Downloads/goku.index --name "Goku"
```

<a id="voice-lula"></a>
#### Lula

a speech, not a call. [voice-models.com](https://voice-models.com/?search=lula) ·
[Hugging Face](https://huggingface.co/models?search=lula+rvc)

```sh
scripts/add-voice.py ~/Downloads/lula.pth --index ~/Downloads/lula.index --name "Lula"
```

<a id="voice-gusttavo"></a>
#### Gusttavo Lima

sertanejo, the festival one. [voice-models.com](https://voice-models.com/?search=gusttavo+lima) ·
[Hugging Face](https://huggingface.co/models?search=gusttavo+lima+rvc)

```sh
scripts/add-voice.py ~/Downloads/gusttavo-lima.pth --index ~/Downloads/gusttavo-lima.index --name "Gusttavo Lima"
```

<a id="voice-galvao"></a>
#### Galvão Bueno

the last lap of a Grand Prix. [voice-models.com](https://voice-models.com/?search=galvao+bueno) ·
[Hugging Face](https://huggingface.co/models?search=galvao+bueno+rvc)

```sh
scripts/add-voice.py ~/Downloads/galvao-bueno.pth --index ~/Downloads/galvao-bueno.index --name "Galvão Bueno"
```

<a id="voice-chaves"></a>
#### Chaves

the TV series. [voice-models.com](https://voice-models.com/?search=chaves) ·
[Hugging Face](https://huggingface.co/models?search=chaves+rvc)

```sh
scripts/add-voice.py ~/Downloads/chaves.pth --index ~/Downloads/chaves.index --name "Chaves"
```

<a id="voice-silvio"></a>
#### Silvio Santos

Sunday television. [voice-models.com](https://voice-models.com/?search=silvio+santos) ·
[Hugging Face](https://huggingface.co/models?search=silvio+santos+rvc)

```sh
scripts/add-voice.py ~/Downloads/silvio-santos.pth --index ~/Downloads/silvio-santos.index --name "Silvio Santos"
```

<a id="voice-morgan"></a>
#### Morgan Freeman

every documentary. [voice-models.com](https://voice-models.com/?search=morgan+freeman) ·
[Hugging Face](https://huggingface.co/models?search=morgan+freeman+rvc)

```sh
scripts/add-voice.py ~/Downloads/morgan-freeman.pth --index ~/Downloads/morgan-freeman.index --name "Morgan Freeman"
```

<a id="voice-mj"></a>
#### Michael Jackson

the high voice, not the low one. [voice-models.com](https://voice-models.com/?search=michael+jackson) ·
[Hugging Face](https://huggingface.co/models?search=michael+jackson+rvc)

```sh
scripts/add-voice.py ~/Downloads/michael-jackson.pth --index ~/Downloads/michael-jackson.index --name "Michael Jackson"
```

The names point at models made by other people, not endorsed copies: none of these people
trained or approved them. Check the model page before downloading, and only use voices you have
the right to use (see [Responsible use](#responsible-use)).

### Use it

1. Click the Dubon icon in the menu bar and pick a voice.
2. In your call app, choose **Dubon Microphone** as the microphone.
3. Talk.

If the voice sounds too low or too high, change **Pitch** (each voice remembers its own).
To uninstall everything: `scripts/uninstall.sh` (add `--all` to also remove settings and the converter).

## Configuration

Most things are in the menu. The rest lives in `~/Library/Application Support/Dubon/config.json`:

| Key | Default | Meaning |
| --- | --- | --- |
| `mic` | `""` | Regex on the microphone name. Empty uses the system default input. |
| `monitor` | `""` | Regex on the output used for the monitor. Empty uses the system default output. |
| `voice_names` | `{}` | Display names by converter slot, e.g. `{"3": "My voice"}`. |
| `converter_dir` | `~/Library/Application Support/Dubon/converter` | Where the voice converter is installed. |
| `converter_url` | `""` | Converter address. Empty finds it on this machine. |
| `index_ratio`, `protect`, `f0_detector` | `0.5`, `0.33`, `rmvpe` | RVC conversion settings. |

Logs are in `~/Library/Logs/Dubon/` (menu: **Show Logs**).

Dubon starts the voice converter itself and runs it in the background. The converter normally
opens a window of its own; Dubon swaps that window program for a stand-in that shows nothing
and keeps the original next to it, with `.window` added to its name. Do not start the
converter by hand.

## Limitations

- **Latency is about one second.** Audio is converted in 0.4 s chunks and each chunk takes around 0.3 s on an M-series Mac. Fine for talking, noticeable in fast back-and-forth.
- **Apple Silicon only** for now, and built from source: there is no signed installer yet.
- **Tested on one machine.** Expect rough edges on setups that differ from it; please [open an issue](https://github.com/waynermaia/dubon/issues).
- **Switching voice takes 2 to 10 seconds** while the converter loads the model. Large `.index` files are the slow part.
- The virtual microphone is fixed at 48 kHz stereo.

## Responsible use

A voice is part of a person's identity. Use Dubon for fun, creative work, privacy and
accessibility, with voices you have the right to use.

- Do not use it to impersonate someone in order to deceive, defraud or harass.
- Do not use someone's voice without their consent.
- Tell people when it matters that the voice they hear is not yours.

This repository contains no voice models. The [known voices](#known-voices) list only points at
models other people published; contributions that add model files are still not accepted.

## Roadmap

- [ ] Signed and notarized installer, no build step
- [ ] Native engine (no Python) with the converter embedded
- [ ] Lower latency
- [ ] Import a voice model from the menu
- [ ] Intel Macs
- [ ] Lock-free queue in the driver

Ideas and help are welcome. Issues marked [`good first issue`](https://github.com/waynermaia/dubon/labels/good%20first%20issue) are a good place to start.

## Contributing

Contributions of every size are welcome: bug reports, fixes, docs, new features.
Read [CONTRIBUTING.md](CONTRIBUTING.md) for how to build, test and send a pull request, and the
[Code of Conduct](CODE_OF_CONDUCT.md) for how we treat each other. To report a vulnerability,
see [SECURITY.md](SECURITY.md).

## Star history

<a href="https://star-history.com/#waynermaia/dubon&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=waynermaia/dubon&type=Date&theme=dark">
    <img alt="Star history chart" src="https://api.star-history.com/svg?repos=waynermaia/dubon&type=Date">
  </picture>
</a>

## Acknowledgements

- [w-okada/voice-changer](https://github.com/w-okada/voice-changer) does the actual voice conversion.
- [RVC](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) is the model family.
- [libASPL](https://github.com/gavv/libASPL) makes writing a macOS audio driver bearable.

Licenses of the pieces Dubon builds on are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

Copyright © 2026 Wayner Maia and Dubon contributors.

Dubon is free software: you can redistribute it and/or modify it under the terms of the
[GNU General Public License](LICENSE) as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. It is distributed in the
hope that it will be useful, but without any warranty. If you distribute Dubon or something
built from it, you must make the source available under the same license.
