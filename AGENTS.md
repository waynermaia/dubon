# Setting up Dubon with an AI agent

This guide is written for AI coding agents (and for people who like checklists) asked to
"get Dubon working on this Mac". Every command runs from the repository root. The
[README](README.md) explains what Dubon is; this file is the procedure.

## What you are setting up

| Piece | Where it ends up | How to tell it works |
| --- | --- | --- |
| Voice converter (w-okada) | `~/Library/Application Support/Dubon/converter` | answers on port 18888 |
| Dubon.app with its engine | `/Applications/Dubon.app` | engine answers on `127.0.0.1:18990` |
| Virtual microphone | `/Library/Audio/Plug-Ins/HAL/Dubon.driver` | "Dubon Microphone" shows up as an input |
| Voices | slots inside the converter | listed by `/api/voices` and in the menu |

## Check first

```sh
uname -m          # must print arm64
sw_vers           # macOS 13 or later
xcode-select -p   # must print a path; otherwise: xcode-select --install
df -h ~           # about 4 GB free
```

## Steps only the person can do

Ask for these instead of working around them:

- **Typing their password** for `scripts/install.sh`. The driver goes into a system folder.
- **Clicking Allow** on the macOS microphone prompt the first time Dubon opens.
- **Providing the voice models.** Dubon ships none and this guide points to none.
- **Choosing "Dubon Microphone"** as the microphone inside their call app.

## Install

```sh
git clone --recurse-submodules https://github.com/waynermaia/dubon.git
cd dubon

scripts/setup-converter.sh   # downloads the voice converter (~800 MB)
scripts/build.sh             # builds build/Dubon.app, build/dubon-audio and the driver
scripts/install.sh           # needs sudo; sound on the Mac pauses for a few seconds
open -a Dubon
```

Notes:

- `setup-converter.sh` downloads about 800 MB and unpacks it to about 2 GB. On its first
  start the converter downloads its base weights, and the folder grows to about 3.7 GB. If
  the script fails, show the person the output and open an issue with it.
- `INSTALL_DIR=~/Applications scripts/install.sh` installs the app without touching
  `/Applications`. The driver still needs sudo.
- The first start takes a few minutes while the converter downloads its base weights. The
  menu shows "Starting the voice converter…" meanwhile.

## Everything runs in the background

When the setup is done, the only thing the person should see is the Dubon icon in the menu
bar. No window, no terminal that has to stay open.

- **Start Dubon with `open -a Dubon` and nothing else.** It returns at once; the app starts
  the engine, and the engine starts the voice converter. Both keep running on their own.
- **Never start the voice converter yourself.** Do not run `startHttp.command` and do not
  open `MMVCServerSIO.app`. Started by hand, the converter takes over your shell and stops
  when that shell does, and Dubon may start a second copy next to it.
- **Never run the engine in the foreground** (`python3 engine/dubon_engine.py`) as part of an
  install. That is for developing Dubon, not for using it.
- **The converter has a window of its own, and Dubon removes it.** `scripts/setup-converter.sh`
  and the engine both swap the converter's window program for a stand-in that shows nothing.
  If a blank window called `voice-changer-native-client` shows up anyway, see the table
  below. Do not just close it and move on: the converter stops when that window closes.
- To check that it worked, use the commands under "Verify", not a window.

## Verify

The engine has a small local API. Use `--noproxy '*'` so a configured HTTP proxy does not
swallow the request.

```sh
curl -s --noproxy '*' http://127.0.0.1:18990/api/status    # "on": true once audio is flowing
curl -s --noproxy '*' http://127.0.0.1:18990/api/voices    # [{"id": "0", "name": "..."}, ...]
build/dubon-audio list | grep -i dubon                     # the virtual microphone is installed
```

A new converter comes with four sample voices of its own, so `/api/voices` is not empty and
Dubon starts on the first of them even before any voice is added.

`/api/status` also reports the microphone in use (`mic`), the current voice (`voice`, a slot
number), the pitch (`tran`) and whether a voice switch is in progress (`switching`).

## Add voices: a worked example

Say the person hands you three files: two models trained on the same voice and one of
another voice.

```sh
scripts/add-voice.py ~/Downloads/narrator.pth --index ~/Downloads/narrator.index --name "Narrator"
scripts/add-voice.py ~/Downloads/narrator-v2.pth --name "Narrator (alt)"
scripts/add-voice.py ~/Downloads/singer.pth --index ~/Downloads/singer.index --name "Singer"
```

Each call copies the model into the first free slot of the converter and saves the display
name. The voice appears in the menu a few seconds later.

- **"(alt)" is just a naming habit** for a second model of the same voice. Models of one
  voice differ a lot in quality, so keep both and let the person pick by ear.
- **`--index` is optional.** It makes the result closer to the target voice. A very large
  index (hundreds of MB) makes switching to that voice take up to ten seconds; leaving it
  out is a fair trade.
- **A `.pth` file is a Python pickle** and can run code when loaded. Only add files the
  person trusts.
- **Only voices the person has the right to use**: their own, a voice of someone who
  agreed, or a model whose license allows it. See [Responsible use](README.md#responsible-use).

Select a voice and set its pitch from the menu, or over the API (POST requests need the
`X-Dubon: 1` header):

```sh
# voice = slot id from /api/voices, tran = pitch in semitones (-12 to 12), monitor = hear yourself
curl -s --noproxy '*' -X POST -H 'X-Dubon: 1' \
  'http://127.0.0.1:18990/api/start?voice=1&tran=0&monitor=1'
```

Pitch is the setting that matters most. If the target voice is higher than the person's
own, raise it (try +3 to +5); if it is lower, go negative. The menu remembers the pitch of
each voice.

To rename a voice later, edit `voice_names` in
`~/Library/Application Support/Dubon/config.json`, for example `{"1": "Narrator"}`.

## Microphone and monitor

By default Dubon uses the system's default input and output. To pin them, pick them in the
menu (**Microphone**, **Monitor Output**) or:

```sh
curl -s --noproxy '*' http://127.0.0.1:18990/api/devices     # what the Mac has
curl -s --noproxy '*' -X POST -H 'X-Dubon: 1' \
  'http://127.0.0.1:18990/api/devices?mic=MacBook%20Pro%20Microphone&monitor='
```

An empty value means "system default". Use headphones for the monitor, or the microphone
will pick up the converted voice.

## When it does not work

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| Menu shows "no audio from the microphone" | The macOS microphone prompt was not answered. While it is pending, no capture works. | Ask the person to allow Dubon in System Settings > Privacy & Security > Microphone. |
| Asked for microphone access again after a rebuild | The app is signed ad hoc, so each new build counts as a new app. | Allow it again. |
| "Dubon Microphone" is not in the call app | Driver not installed, or the call app was already open when it was. | Run `scripts/install.sh` again, then restart the call app. |
| Stuck on "Starting the voice converter…" | First start is still downloading weights, or the converter failed. | Read `~/Library/Application Support/Dubon/converter.log`. |
| A blank window called `voice-changer-native-client` opens | The converter was started by hand, or set up by a version of Dubon that did not remove its window yet. | Update Dubon (`git pull`, `scripts/build.sh`, `scripts/install.sh`) and run `scripts/setup-converter.sh` again (it downloads nothing the second time). Then close that window: Dubon notices the converter stopped and starts it again within a minute, this time with no window. |
| The Mac gets slow and Activity Monitor shows many `MMVCServerSIO` processes | An older version of Dubon started a copy of the converter per request while the first was still loading. | Update Dubon (`git pull`, `scripts/build.sh`, `scripts/install.sh`) and reopen it: the engine stops the extra copies when it starts and keeps one. To clear them by hand first: quit Dubon, then `pkill -f MMVCServerSIO`. |
| The menu only has four voices with Japanese names | Those are the sample voices that come with the converter. No voice was added yet. | See "Add voices" above. Added voices come after the samples. |
| Voice sounds too low, too high or robotic | Pitch does not match the person's own voice. | Change **Pitch**, one or two steps at a time. |
| Switching voice takes many seconds | That voice has a very large `.index`. | Add it again without `--index`. |
| The icon is not in the menu bar | On a Mac with a notch, a full menu bar hides extra icons. | Quit another menu bar app, then reopen Dubon. |

The engine log is `~/Library/Logs/Dubon/engine.log`.

## Remove it

```sh
scripts/uninstall.sh         # the app and the virtual microphone
scripts/uninstall.sh --all   # also settings and the converter
```
