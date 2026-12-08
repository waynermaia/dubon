# Third-party notices

Dubon is released under the [GNU General Public License v3.0 or later](LICENSE). It builds on the projects below.

## Compiled into Dubon

| Project | Used for | License |
| --- | --- | --- |
| [libASPL](https://github.com/gavv/libASPL) | Linked statically into the virtual microphone driver. Included as a git submodule in `third_party/libASPL`. | MIT |

## Downloaded separately, not distributed with Dubon

| Project | Used for | License |
| --- | --- | --- |
| [w-okada/voice-changer](https://github.com/w-okada/voice-changer) | The voice converter Dubon drives over HTTP. `scripts/setup-converter.sh` downloads the official build. | MIT |
| [RVC](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) | The voice model format and inference the converter implements. | MIT |

The converter downloads its own base weights (such as ContentVec and RMVPE) and sample voices
on first start. Those files carry their own licenses and terms of use; check them before
redistributing anything that includes them.

## Optional, never included or linked

| Project | Note | License |
| --- | --- | --- |
| [BlackHole](https://github.com/ExistentialAudio/BlackHole) | If it happens to be installed, Dubon also plays the converted voice on it. Dubon contains no BlackHole code. | GPL-3.0 |

## Voice models

Dubon ships no voice models. Models you add are yours to license and to use responsibly.
