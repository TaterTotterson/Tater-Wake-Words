<div align="center">
  <a href="https://taterassistant.com">
    <img src="images/tater-wake-words-logo.png" alt="Tater Wake Words" width="460"/>
  </a>
</div>

<p align="center">
  <a href="https://taterassistant.com">
    <img alt="Visit Tater Assistant" src="https://img.shields.io/badge/Tater%20Assistant-Visit%20Website-F28C28?style=for-the-badge&logo=googlechrome&logoColor=white" />
  </a>
  <a href="https://taterwakewords.com/">
    <img alt="Tater Wake Words: browse or request a wake word" src="https://img.shields.io/badge/Tater%20Wake%20Words-Browse%20and%20Request-F28C28?style=for-the-badge&amp;logo=googlechrome&amp;logoColor=white" />
  </a>
</p>

# Tater Wake Words

Ready-to-use wake words for Tater voice satellites, with packages for Tater,
the Home Assistant bridge, and ESPHome.

## Choose Your Setup

| Use with | What it does |
| --- | --- |
| [Tater Assistant](https://github.com/TaterTotterson/Tater) | Pair satellites with the main Tater app for voice conversations, tools, music, and room playback. |
| [Home Assistant bridge](https://github.com/TaterTotterson/Tater-Home-Assistant-Satellites) | Connect compatible satellites directly to Home Assistant. Use HA Assist or optional Mini-Tater without the main Tater app. |

## Satellite Firmware

Choose the firmware or runtime for your device. Each project lists supported
hardware and installation instructions.

| Your hardware | Firmware or runtime |
| --- | --- |
| Voice PE, Satellite1, ReSpeaker XVF3800 or ESP32-S3-BOX-3 | [Tater Native Firmware](https://github.com/TaterTotterson/Tater-Native-Firmware) |
| Satellite1 HAT + Raspberry Pi | [Tater SAT1 RPi](https://github.com/TaterTotterson/Tater-SAT1-RPi) — ready-to-flash satellite-only or Tater Embedded images |
| Supported, unlocked Amazon Echo, Dot, Show or Spot | [Tater Echo Firmware](https://github.com/TaterTotterson/Tater-Echo-Firmware) |
| Linux computer or Raspberry Pi with a microphone and speaker | [Tater Linux Satellite](https://github.com/TaterTotterson/Tater-Linux-Satellite) |
| ThirdReality Voice & Music Assistant (S420) | [Tater ThirdReality Voice Firmware](https://github.com/TaterTotterson/Tater-ThirdReality-Voice-Firmware) |

## Use A Wake Word

Choose a word from the catalog in Tater's wake-word settings or the bridge's
**Voice defaults**. You can also paste a V9 `.wake-bundle.json` URL directly.
[Browse the latest V9 packages](microWakeWordsV9).

For example, this package uses **Hey Tater**:

```text
https://raw.githubusercontent.com/TaterTotterson/Tater-Wake-Words/main/microWakeWordsV9/hey_tater.wake-bundle.json
```

The same bundle works with Tater and the bridge. Only the models supported by
each satellite are sent to it, including the wake-boundary model that helps
preserve speech immediately after the wake word.

**Using ESPHome?** Use the matching `.esphome.json` URL with its
`micro_wake_word` component.

## Request A Wake Word

Open a [wake-word request](https://github.com/TaterTotterson/Tater-Wake-Words/issues/new)
with a title in this format:

```text
mww: hey potato
```

Only issues whose title starts with `mww:` are handled by automation.

When the Apple trainer watcher completes successfully, it adds the canonical
bundle, ESPHome MWW JSON, MWW TFLite, OWW ONNX, NWW CNN ONNX, NWW GRU ONNX,
and wake-boundary TFLite to `microWakeWordsV11`. It then updates the catalog
manifest, comments with all artifact links, and closes the issue. Issue
processing is handled by the independent watcher on the training Mac.

New jobs default to **Qwen + Pocket + Piper** TTS (`MWW_TTS_MODE=hybrid`)
and a balanced English voice mix of **50% children, 10% teenagers, and 40% adults**.
Qwen contributes designed and cloned voices, Pocket contributes reference clones,
and Piper adds adult voices. Use `MWW_TTS_MODE=piper_pocket` for lightweight
Piper + Pocket cloning without Qwen, or `piper` for the legacy adult-only
route. `MWW_CHILD_VOICE_MIX` remains configurable for comparison runs. Running
watchers pick up a changed mode after they are restarted; in-flight jobs keep
their existing mode.
Stopping a job preserves its workspace and leaves the request eligible for
recovery, without reporting an intentional cancellation as a training failure.

Temporary GitHub issue-lookup errors (including HTTP 504) retry up to four times
with backoff. If GitHub remains unavailable, the job is deferred to a later poll
without adding `mww-failed`. Trainer checkout/update failures also preserve the
request and local files. Actual request-validation and training failures retain
their existing handling.

The standalone watchers refresh this catalog checkout before each new word, so
updates to its job scripts apply on the next job without restarting the watcher.
Changes to the already-running watcher process or its environment still require
a restart; an in-flight training job continues using its loaded code.

Pocket reference cloning requires accepting the conditions for
[`kyutai/pocket-tts`](https://huggingface.co/kyutai/pocket-tts) and logging in to
Hugging Face on each training Mac. The trainer's **Start → Open Pocket agreement**
setup dialog handles browser sign-in and downloads; headless users can also run
`tts-envs/pocket/bin/hf auth login` from the trainer data folder.
The runner preserves the login location when moving
model caches to external storage. Explicit `HF_TOKEN` and `HF_TOKEN_PATH`
settings remain supported.

## Package Details

V9 through V11 packages contain:

- `.wake-bundle.json` schema-v4 Tater metadata for MWW, OWW, NWW-CNN, NWW-GRU, and wake-boundary models
- `.esphome.json` ESPHome-compatible microWakeWord metadata
- `.tflite` microWakeWord models
- `.oww.onnx` openWakeWord models
- `.nww.cnn.onnx` NanoWakeWord CNN models
- `.nww.gru.onnx` NanoWakeWord GRU models
- `.boundary.tflite` per-word wake-end boundary models shared by every Tater detector mode
- `wake_word_manifest.json` for bundle and engine catalog discovery

V11 packages also include the optional `.verifier.json` profile when the bundle
references one. The catalog verifies the profile against the detector checksum.

The same bundle supplies MWW, OWW, NWW-CNN, NWW-GRU, MWW+OWW, or MWW+NWW
according to the selected detector mode and satellite support.

The catalog manifest exposes verified views for **microWakeWord**,
**openWakeWord**, **NanoWakeWord** (CNN and GRU), **Dual Wake Word**,
**Wake Boundary**, and **Wake Word Bundle**. V9 through V11 entries are listed only after
the bundle and all five model files pass filename, size, and SHA-256 validation.

New issue-generated wake words are added to `microWakeWordsV11`. Versions 1–10
remain available in their original formats for existing installations; V8 keeps
the earlier schema-v3 bundle layout without a wake-boundary model. The V1–V3
folders come from the original Tater wake-word collection.

## License

Original code, metadata, and model artifacts produced and published by this
project are available under the [MIT License](LICENSE).

Historical model assets and third-party components remain subject to any
applicable source licenses and are not relicensed where the project does not
hold those rights. Wake-word phrases may contain third-party names or
trademarks; inclusion in this catalog does not grant rights to use them.

## Trademarks

The Tater name and logo are governed by the [Tater Trademark Policy](TRADEMARKS.md).
