# Third-Party Notices — GolosYaka

GolosYaka ships third-party executables and model weights inside `GolosYaka.app/Contents/Resources`.
This file lists them, their licenses, and where the exact source can be obtained.

GolosYaka itself is distributed under the MIT License (see `LICENSE`). It is a fork of
[Berliner187/Golosok](https://github.com/Berliner187/Golosok), also MIT.

| Component | File in bundle | Version | License | Upstream |
| :--- | :--- | :--- | :--- | :--- |
| FFmpeg | `ffmpeg` | 7.1 | LGPL-2.1-or-later | https://ffmpeg.org |
| whisper.cpp | `whisper-cli` | — | MIT | https://github.com/ggerganov/whisper.cpp |
| transcribe.cpp | `transcribe-cli` | 0.6.0 | MIT | https://github.com/handy-computer/transcribe.cpp |
| ggml (static, inside the binaries above) | — | — | MIT | https://github.com/ggerganov/ggml |
| GigaAM v3 RNN-T weights (GGUF Q8_0) | `gigaam.gguf` | v3 `e2e_rnnt` | MIT | https://huggingface.co/memoravox/gigaam-v3-e2e-rnnt-gguf, base: https://huggingface.co/ai-sage/GigaAM-v3 |
| GigaAM v4 RNN-T weights (ONNX QInt8) | `gigaam4/encoder.onnx` | v4 `rnnt` | MIT | https://huggingface.co/ai-sage/GigaAM-v4 |
| GigaAM-Dev RNN-T weights (GGUF Q8_0, downloadable) | `gigaam-dev.gguf` (download) | `dev` | MIT | https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF, base: https://huggingface.co/ai-sage/GigaAM-v4 |
| GigaAM v4 VAD (ONNX FP32) | `gigaam4/vad.onnx` | v4 `rnnt` assets | MIT | https://huggingface.co/ai-sage/GigaAM-v4 |
| ONNX Runtime | `libonnxruntime.1.dylib` | 1.32.0 | MIT | https://github.com/microsoft/onnxruntime |
| GigaAM v4 runtime helper (gigaam4-cli) | `gigaam4-cli` | — | MIT | this repository (`GolosYaka/gigaam4-src`) |

## FFmpeg (LGPL-2.1-or-later)

The bundled `ffmpeg` is a minimal **LGPL** build: no `--enable-gpl`, no `--enable-nonfree`,
no GPL-only codecs. Its build configuration (as reported by `ffmpeg -version`) is:

```
--disable-everything --disable-autodetect --disable-doc --disable-debug --disable-network
--enable-static --disable-shared
--enable-demuxer=matroska,webm,ogg,mov,wav,aiff,flac,mp3
--enable-decoder=opus,vorbis,flac,aac,mp3float,alac,pcm_s16le,pcm_s24le,pcm_s32le,pcm_f32le,pcm_u8,wavpack
--enable-encoder=pcm_s16le,pcm_f32le --enable-muxer=wav --enable-protocol=file
--enable-swresample --enable-filter=aresample
```

Because the binary is statically linked against LGPL libraries, the corresponding source
code is available from https://ffmpeg.org/download.html (release 7.1) and can be rebuilt
with the configuration above. Written offer: open an issue at
https://github.com/Realmagnum/GolosYaka/issues and the maintainers will provide the exact
sources used for a given release.

## GigaAM v4 weights

The bundled GigaAM v4 encoder is a dynamic int8 (QInt8, per-channel) quantization of
`ai-sage/GigaAM-v4` (revision `rnnt`), converted to ONNX and packaged with the model's
tokenizer pieces and RNN-T head weights. The base model is MIT-licensed:
https://huggingface.co/ai-sage/GigaAM-v4

## ONNX Runtime

`libonnxruntime.1.dylib` is an unmodified copy of the ONNX Runtime 1.32.0 macOS arm64
shared library, MIT-licensed: https://github.com/microsoft/onnxruntime

## GigaAM-Dev weights

GigaAM-Dev is an independent community MIT-licensed fine-tune of `ai-sage/GigaAM-v4`
published at https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF. It is not bundled in
the DMG: the app downloads `GigaAM-Dev-Q8_0.gguf` (~255 MB) only when the user selects
GigaAM-Dev, verifies its SHA-256 and falls back to `hf-mirror.com` if the primary host
is unavailable. Only 8 predictor/joint tensors differ from upstream GigaAM v4; the
model is not affiliated with or endorsed by the upstream authors.

## GigaAM v3 weights

The GGUF conversion of GigaAM v3 is distributed under the MIT license inherited from the
base model (`ai-sage/GigaAM-v3`). The model card and license text:
https://huggingface.co/ai-sage/GigaAM-v3

## MIT license text (whisper.cpp, transcribe.cpp, ggml, GigaAM, GigaAM-Dev)

```
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The release build script copies this file into the app bundle as
`Contents/Resources/THIRD-PARTY-NOTICES.md`, so every distributed DMG carries the notices.
