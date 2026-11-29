// Self-contained GigaAM-v4 (RNN-T, e2e/raw dual head) transcription helper.
//
// The heavy encoder runs from a quantized ONNX graph; log-mel features are
// computed with Accelerate/vDSP; the RNN-T greedy loop, tokeniser and word
// timings are implemented locally so the output carries token timestamps.
//
// Build (CLI):
//   clang++ -std=c++17 -O2 -I/opt/homebrew/include \
//     gigaam4.cpp gigaam4_cli.cpp -o gigaam4-cli \
//     -L/opt/homebrew/lib -lonnxruntime -framework Accelerate
#include "gigaam4.h"

#include <Accelerate/Accelerate.h>
#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace {

constexpr int kSampleRate = 16000;
constexpr int kNFft = 320;
constexpr int kHop = 160;
constexpr int kNMels = 64;
constexpr int kNBins = kNFft / 2 + 1;  // 161
constexpr float kLogFloor = 1e-9f;
constexpr float kLogCeil = 1e9f;
const std::string kMarker = "\xE2\x96\x81";  // SentencePiece U+2581

struct HeadWeights {
    int vocab = 0;   // number of text pieces
    int blank = 0;   // blank id == vocab
    int hidden = 0;
    std::vector<float> embed;    // [V, H]
    std::vector<float> lstmWih;  // [4H, H]
    std::vector<float> lstmWhh;  // [4H, H]
    std::vector<float> lstmBih;  // [4H]
    std::vector<float> lstmBhh;  // [4H]
    std::vector<float> predW;    // [H, H]
    std::vector<float> predB;    // [H]
    std::vector<float> jointW;   // [V, H]
    std::vector<float> jointB;   // [V]
    std::vector<std::string> pieces;
};

struct Transcript {
    struct Word {
        std::string text;
        float start;
        float end;
    };
    struct Token {
        std::string piece;
        int id;
        int frame;
    };
    std::string text;
    std::vector<Word> words;
    std::vector<Token> tokens;
    int encFrames = 0;
    double duration = 0.0;
    double runtimeMs = 0.0;
};

// ------------------------------- files -----------------------------------

std::string readFile(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + path);
    return std::string((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

std::vector<std::string> readLines(const std::string& path) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("cannot open " + path);
    std::vector<std::string> lines;
    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
    }
    return lines;
}

std::vector<float> readFloats(const std::string& path) {
    auto raw = readFile(path);
    if (raw.size() % sizeof(float) != 0) throw std::runtime_error("bad float file " + path);
    std::vector<float> out(raw.size() / sizeof(float));
    std::memcpy(out.data(), raw.data(), raw.size());
    return out;
}

void loadHead(HeadWeights& w, const std::string& dir, const std::string& name) {
    auto blob = readFloats(dir + "/weights_" + name + ".bin");
    for (const auto& line : readLines(dir + "/weights_" + name + ".txt")) {
        std::istringstream ss(line);
        std::string key;
        size_t offset = 0, count = 0;
        if (!(ss >> key >> offset >> count)) continue;
        if (offset % sizeof(float) != 0 || offset / sizeof(float) + count > blob.size())
            throw std::runtime_error("bad manifest entry " + key);
        std::vector<float> values(blob.begin() + offset / sizeof(float),
                                  blob.begin() + offset / sizeof(float) + count);
        if (key == "embed") w.embed = std::move(values);
        else if (key == "lstm_w_ih") w.lstmWih = std::move(values);
        else if (key == "lstm_w_hh") w.lstmWhh = std::move(values);
        else if (key == "lstm_b_ih") w.lstmBih = std::move(values);
        else if (key == "lstm_b_hh") w.lstmBhh = std::move(values);
        else if (key == "pred_w") w.predW = std::move(values);
        else if (key == "pred_b") w.predB = std::move(values);
        else if (key == "joint_w") w.jointW = std::move(values);
        else if (key == "joint_b") w.jointB = std::move(values);
    }
    w.pieces = readLines(dir + "/tokens_" + name + ".txt");
    while (!w.pieces.empty() && w.pieces.back().empty()) w.pieces.pop_back();
    w.vocab = static_cast<int>(w.pieces.size());
    w.blank = static_cast<int>(w.jointB.size()) - 1;
    w.hidden = static_cast<int>(w.predB.size());
    if (w.vocab <= 0 || w.hidden <= 0 || w.blank != w.vocab ||
        w.jointW.size() != size_t(w.blank + 1) * w.hidden ||
        w.embed.size() != size_t(w.blank + 1) * w.hidden ||
        w.lstmWih.size() != size_t(4) * w.hidden * w.hidden ||
        w.lstmWhh.size() != size_t(4) * w.hidden * w.hidden ||
        w.lstmBih.size() != size_t(4) * w.hidden ||
        w.lstmBhh.size() != size_t(4) * w.hidden ||
        w.predW.size() != size_t(w.hidden) * w.hidden)
        throw std::runtime_error("incomplete weights for head " + name);
}

// ------------------------------- WAV I/O ---------------------------------

struct Audio {
    std::vector<float> samples;
    double duration = 0.0;
};

uint32_t le32(const unsigned char* p) {
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
uint16_t le16(const unsigned char* p) { return uint16_t(p[0] | (p[1] << 8)); }

Audio readWav(const std::string& path) {
    auto raw = readFile(path);
    if (raw.size() < 44 || raw.compare(0, 4, "RIFF") != 0 || raw.compare(8, 4, "WAVE") != 0)
        throw std::runtime_error("not a RIFF/WAVE file: " + path);
    const unsigned char* p = reinterpret_cast<const unsigned char*>(raw.data());
    size_t pos = 12, dataOff = 0, dataLen = 0;
    int channels = 1, bits = 16, format = 1, sampleRate = kSampleRate;
    while (pos + 8 <= raw.size()) {
        std::string id(raw.data() + pos, 4);
        uint32_t size = le32(p + pos + 4);
        size_t body = pos + 8;
        if (id == "fmt " && body + 16 <= raw.size()) {
            format = le16(p + body);
            channels = le16(p + body + 2);
            sampleRate = static_cast<int>(le32(p + body + 4));
            bits = le16(p + body + 14);
        } else if (id == "data") {
            dataOff = body;
            dataLen = std::min<size_t>(size, raw.size() - body);
        }
        pos = body + size + (size & 1);
    }
    if (!dataOff || !dataLen) throw std::runtime_error("missing data chunk: " + path);
    if (format != 1 && format != 3 && format != 0xFFFE)
        throw std::runtime_error("unsupported wav format");
    int bytes = bits / 8;
    if (bytes <= 0 || channels <= 0) throw std::runtime_error("bad wav header");
    size_t frames = dataLen / (bytes * channels);
    if (!frames) throw std::runtime_error("empty wav");
    Audio audio;
    audio.samples.resize(frames);
    const unsigned char* d = p + dataOff;
    const bool isFloat = format == 3 || (format == 0xFFFE && bits == 32);
    for (size_t i = 0; i < frames; ++i) {
        double acc = 0.0;
        for (int c = 0; c < channels; ++c) {
            const unsigned char* s = d + (i * channels + c) * bytes;
            float v = 0.0f;
            if (isFloat && bits == 32) {
                std::memcpy(&v, s, 4);
            } else if (bits == 16) {
                v = int16_t(le16(s)) / 32768.0f;
            } else if (bits == 32) {
                v = float(int32_t(le32(s)) / 2147483648.0);
            } else if (bits == 24) {
                int32_t t = (int32_t(s[2]) << 16) | (int32_t(s[1]) << 8) | int32_t(s[0]);
                if (t & 0x800000) t |= ~0xFFFFFF;
                v = float(t / 8388608.0);
            } else if (bits == 8) {
                v = (int(s[0]) - 128) / 128.0f;
            }
            acc += v;
        }
        audio.samples[i] = static_cast<float>(acc / channels);
    }
    if (sampleRate != kSampleRate) {
        double ratio = double(kSampleRate) / sampleRate;
        size_t outN = size_t(frames * ratio);
        std::vector<float> out(outN);
        for (size_t i = 0; i < outN; ++i) {
            double src = i / ratio;
            size_t i0 = std::min<size_t>(size_t(src), frames - 1);
            size_t i1 = std::min(i0 + 1, frames - 1);
            double frac = src - i0;
            out[i] = float(audio.samples[i0] * (1 - frac) + audio.samples[i1] * frac);
        }
        audio.samples.swap(out);
    }
    audio.duration = double(audio.samples.size()) / kSampleRate;
    return audio;
}

// ------------------------------ log-mel ----------------------------------

struct MelAssets {
    std::vector<float> fb;    // [161, 64]
    std::vector<float> hann;  // [320]
};

std::vector<float> logMel(const MelAssets& assets, const std::vector<float>& samples,
                          int& framesOut) {
    int frames = samples.size() >= kNFft ? 1 + (int(samples.size()) - kNFft) / kHop : 0;
    framesOut = frames;
    std::vector<float> out(static_cast<size_t>(kNMels) * std::max(frames, 0), kLogFloor);
    if (!frames) return out;

    static vDSP_DFT_Setup setup = nullptr;
    if (!setup) {
        setup = vDSP_DFT_zop_CreateSetup(nullptr, kNFft, vDSP_DFT_FORWARD);
        if (!setup) throw std::runtime_error("vDSP DFT setup failed");
    }
    std::vector<float> inR(kNFft), inI(kNFft, 0.0f), outR(kNFft), outI(kNFft);
    std::vector<float> power(kNBins);
    for (int t = 0; t < frames; ++t) {
        vDSP_vmul(samples.data() + static_cast<size_t>(t) * kHop, 1, assets.hann.data(), 1,
                  inR.data(), 1, kNFft);
        vDSP_DFT_Execute(setup, inR.data(), inI.data(), outR.data(), outI.data());
        for (int f = 0; f < kNBins; ++f) power[f] = outR[f] * outR[f] + outI[f] * outI[f];
        for (int m = 0; m < kNMels; ++m) {
            float acc = 0.0f;
            // fb is [161, 64] row-major: stride 64 between frequency bins.
            vDSP_dotpr(power.data(), 1, assets.fb.data() + m, kNMels, &acc, kNBins);
            acc = std::min(std::max(acc, kLogFloor), kLogCeil);
            out[static_cast<size_t>(m) * frames + t] = std::log(acc);
        }
    }
    return out;
}

// --------------------------- RNN-T greedy loop ---------------------------

inline float sigmoidf(float x) { return 1.0f / (1.0f + std::exp(-x)); }

void matvec(const std::vector<float>& w, const float* x, int rows, int cols, const float* bias,
            std::vector<float>& out) {
    out.resize(rows);
    for (int r = 0; r < rows; ++r) {
        const float* row = w.data() + static_cast<size_t>(r) * cols;
        float acc = bias ? bias[r] : 0.0f;
        for (int c = 0; c < cols; ++c) acc += row[c] * x[c];
        out[r] = acc;
    }
}

void lstmStep(const HeadWeights& w, const float* x, std::vector<float>& h,
              std::vector<float>& c) {
    const int H = w.hidden;
    std::vector<float> gates(4 * H);
    for (int g = 0; g < 4 * H; ++g) {
        const float* wi = w.lstmWih.data() + static_cast<size_t>(g) * H;
        const float* wh = w.lstmWhh.data() + static_cast<size_t>(g) * H;
        float acc = w.lstmBih[g] + w.lstmBhh[g];
        for (int i = 0; i < H; ++i) acc += wi[i] * x[i];
        for (int i = 0; i < H; ++i) acc += wh[i] * h[i];
        gates[g] = acc;
    }
    for (int i = 0; i < H; ++i) {
        float ig = sigmoidf(gates[i]);
        float fg = sigmoidf(gates[H + i]);
        float gg = std::tanh(gates[2 * H + i]);
        float og = sigmoidf(gates[3 * H + i]);
        c[i] = fg * c[i] + ig * gg;
        h[i] = og * std::tanh(c[i]);
    }
}

std::string decodePieces(const HeadWeights& w, const std::vector<int>& ids) {
    std::string out;
    for (int id : ids) {
        if (id < 0 || id >= w.vocab) continue;
        const std::string& p = w.pieces[id];
        if (p == "<unk>" || p == "<s>" || p == "</s>") continue;
        out += p;
    }
    size_t pos = 0;
    while ((pos = out.find(kMarker, pos)) != std::string::npos) {
        out.replace(pos, kMarker.size(), 1, ' ');
        ++pos;
    }
    size_t first = out.find_first_not_of(' ');
    return first == std::string::npos ? "" : out.substr(first);
}

std::vector<Transcript::Word> groupWords(const std::vector<Transcript::Token>& tokens,
                                         float frameShift) {
    std::vector<Transcript::Word> words;
    std::string cur;
    int firstFrame = -1, lastFrame = -1;
    auto commit = [&]() {
        std::string text = cur;
        size_t a = text.find_first_not_of(' ');
        size_t b = text.find_last_not_of(' ');
        if (a != std::string::npos) text = text.substr(a, b - a + 1);
        if (!text.empty() && firstFrame >= 0)
            words.push_back({text, firstFrame * frameShift, (lastFrame + 1) * frameShift});
        cur.clear();
        firstFrame = lastFrame = -1;
    };
    for (const auto& tok : tokens) {
        std::string piece = tok.piece;
        if (piece.compare(0, kMarker.size(), kMarker) == 0) {
            commit();
            piece = piece.substr(kMarker.size());
        } else if (piece == " ") {
            commit();
            continue;
        }
        if (piece.empty()) continue;
        if (firstFrame < 0) firstFrame = tok.frame;
        lastFrame = tok.frame;
        cur += piece;
    }
    commit();
    return words;
}

Transcript decodeHead(const HeadWeights& w, const float* projected, int frames, float frameShift,
                      double duration) {
    Transcript tr;
    const int H = w.hidden;
    const int classes = w.blank + 1;
    std::vector<float> h(H, 0.0f), c(H, 0.0f), pred(H), x(H, 0.0f);
    lstmStep(w, x.data(), h, c);
    matvec(w.predW, h.data(), H, H, w.predB.data(), pred);
    std::vector<int> ids;
    int repeats = 0;
    int t = 0;
    while (t < frames) {
        for (int i = 0; i < H; ++i)
            x[i] = std::max(0.0f, projected[static_cast<size_t>(t) * H + i] + pred[i]);
        int best = 0;
        float bestVal = -1e30f;
        for (int v = 0; v < classes; ++v) {
            const float* row = w.jointW.data() + static_cast<size_t>(v) * H;
            float acc = w.jointB[v];
            for (int i = 0; i < H; ++i) acc += row[i] * x[i];
            if (acc > bestVal) { bestVal = acc; best = v; }
        }
        if (best == w.blank) {  // blank
            ++t;
            repeats = 0;
            continue;
        }
        ids.push_back(best);
        tr.tokens.push_back({w.pieces[best], best, t});
        const float* emb = w.embed.data() + static_cast<size_t>(best) * H;
        lstmStep(w, emb, h, c);
        matvec(w.predW, h.data(), H, H, w.predB.data(), pred);
        if (++repeats >= 10) { ++t; repeats = 0; }
    }
    tr.text = decodePieces(w, ids);
    tr.words = groupWords(tr.tokens, frameShift);
    tr.encFrames = frames;
    tr.duration = duration;
    return tr;
}

std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char ch : s) {
        switch (ch) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (ch < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", ch);
                    out += buf;
                } else {
                    out += char(ch);
                }
        }
    }
    return out;
}


// ------------------------------- VAD -------------------------------------

std::string vadBoundariesJson(const std::string& dir, const std::string& wavPath) {
    MelAssets mel;
    mel.fb = readFloats(dir + "/mel_fb.bin");
    mel.hann = readFloats(dir + "/hann.bin");
    if (mel.fb.size() != size_t(kNBins) * kNMels || mel.hann.size() != size_t(kNFft))
        throw std::runtime_error("invalid VAD mel assets");
    Audio audio = readWav(wavPath);
    int frames = 0;
    std::vector<float> features = logMel(mel, audio.samples, frames);
    if (!frames) return "{\"duration\":0,\"boundaries\":[]}";

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "gigaam4-vad");
    Ort::SessionOptions so;
    so.SetIntraOpNumThreads(4);
    so.SetInterOpNumThreads(1);
    so.SetGraphOptimizationLevel(ORT_ENABLE_ALL);
    so.SetLogSeverityLevel(3);
    std::string vadPath = dir + "/vad.onnx";
    Ort::Session session(env, vadPath.c_str(), so);
    Ort::AllocatorWithDefaultOptions alloc;
    auto in0 = session.GetInputNameAllocated(0, alloc);
    auto in1 = session.GetInputNameAllocated(1, alloc);
    auto out0 = session.GetOutputNameAllocated(0, alloc);
    const char* inNames[2] = {in0.get(), in1.get()};
    const char* outNames[1] = {out0.get()};
    Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);

    // The native VAD is trained on independent 10 s windows (1000 mel frames).
    constexpr int kWindowFrames = 1000;
    std::vector<float> probs;
    probs.reserve(frames / 4 + 1);
    for (int offset = 0; offset < frames; offset += kWindowFrames) {
        int count = std::min(kWindowFrames, frames - offset);
        std::vector<float> chunk(static_cast<size_t>(kNMels) * count);
        for (int m = 0; m < kNMels; ++m) {
            std::memcpy(chunk.data() + static_cast<size_t>(m) * count,
                        features.data() + static_cast<size_t>(m) * frames + offset,
                        sizeof(float) * count);
        }
        int64_t sigShape[3] = {1, kNMels, count};
        int64_t lenShape[1] = {1};
        int64_t length[1] = {count};
        std::vector<Ort::Value> inputs;
        inputs.push_back(Ort::Value::CreateTensor<float>(mem, chunk.data(), chunk.size(), sigShape, 3));
        inputs.push_back(Ort::Value::CreateTensor<int64_t>(mem, length, 1, lenShape, 1));
        auto outputs = session.Run(Ort::RunOptions{nullptr}, inNames, inputs.data(), 2, outNames, 1);
        const float* logits = outputs[0].GetTensorData<float>();
        auto shape = outputs[0].GetTensorTypeAndShapeInfo().GetShape();
        int steps = static_cast<int>(shape[1]);
        for (int i = 0; i < steps; ++i)
            probs.push_back(1.0f / (1.0f + std::exp(-logits[i])));
    }

    // speech_timestamps(): hysteresis, 40 ms grid, min speech/silence 0.1 s.
    constexpr float kStepSec = 0.04f;
    const int minSilenceSteps = std::max(1, static_cast<int>(std::ceil(0.1f / kStepSec - 1e-9f)));
    std::vector<std::pair<float, float>> boundaries;
    bool triggered = false;
    int start = 0, tempEnd = -1;
    for (int step = 0; step < static_cast<int>(probs.size()); ++step) {
        float p = probs[step];
        if (p >= 0.5f) {
            tempEnd = -1;
            if (!triggered) { triggered = true; start = step; }
            continue;
        }
        if (p < 0.35f && triggered) {
            if (tempEnd < 0) tempEnd = step;
            if (step - tempEnd + 1 < minSilenceSteps) continue;
            if ((tempEnd - start) * kStepSec > 0.1f)
                boundaries.emplace_back(start * kStepSec, tempEnd * kStepSec);
            tempEnd = -1;
            triggered = false;
        }
    }
    if (triggered && audio.duration - start * kStepSec > 0.1f)
        boundaries.emplace_back(start * kStepSec, static_cast<float>(audio.duration));

    std::ostringstream js;
    js << "{\"duration\":" << audio.duration << ",\"boundaries\":[";
    for (size_t i = 0; i < boundaries.size(); ++i) {
        if (i) js << ',';
        js << '[' << boundaries[i].first << ',' << boundaries[i].second << ']';
    }
    js << "]}";
    return js.str();
}

}  // namespace

struct gigaam4_context {
    std::string dir;
    Ort::Env env{ORT_LOGGING_LEVEL_WARNING, "gigaam4"};
    std::unique_ptr<Ort::Session> session;
    std::vector<std::string> inputNames;
    std::vector<std::string> outputNames;
    HeadWeights e2e, raw;
    MelAssets mel;
};

extern "C" {

gigaam4_context* gigaam4_init(const char* model_dir) {
    try {
        auto ctx = std::make_unique<gigaam4_context>();
        ctx->dir = model_dir;
        ctx->mel.fb = readFloats(ctx->dir + "/mel_fb.bin");
        ctx->mel.hann = readFloats(ctx->dir + "/hann.bin");
        if (ctx->mel.fb.size() != size_t(kNBins) * kNMels) throw std::runtime_error("bad mel_fb.bin");
        if (ctx->mel.hann.size() != size_t(kNFft)) throw std::runtime_error("bad hann.bin");
        loadHead(ctx->e2e, ctx->dir, "e2e");
        loadHead(ctx->raw, ctx->dir, "raw");

        Ort::SessionOptions so;
        unsigned hw = std::thread::hardware_concurrency();
        so.SetIntraOpNumThreads(static_cast<int>(hw ? std::min(hw, 8u) : 4u));
        so.SetInterOpNumThreads(1);
        so.SetGraphOptimizationLevel(ORT_ENABLE_ALL);
        so.SetLogSeverityLevel(3);
        std::string modelPath = ctx->dir + "/encoder.onnx";
        ctx->session = std::make_unique<Ort::Session>(ctx->env, modelPath.c_str(), so);
        Ort::AllocatorWithDefaultOptions alloc;
        for (size_t i = 0; i < ctx->session->GetInputCount(); ++i) {
            auto n = ctx->session->GetInputNameAllocated(i, alloc);
            ctx->inputNames.emplace_back(n.get());
        }
        for (size_t i = 0; i < ctx->session->GetOutputCount(); ++i) {
            auto n = ctx->session->GetOutputNameAllocated(i, alloc);
            ctx->outputNames.emplace_back(n.get());
        }
        return ctx.release();
    } catch (const std::exception& e) {
        std::fprintf(stderr, "gigaam4 init: %s\n", e.what());
        return nullptr;
    } catch (...) {
        std::fprintf(stderr, "gigaam4 init: unknown error\n");
        return nullptr;
    }
}

void gigaam4_free(gigaam4_context* ctx) { delete ctx; }

void gigaam4_string_free(char* value) { std::free(value); }

char* gigaam4_transcribe_wav(gigaam4_context* ctx, const char* wav_path, const char* head_name,
                             int include_words) {
    if (!ctx) return nullptr;
    try {
        auto started = std::chrono::steady_clock::now();
        Audio audio = readWav(wav_path);
        int frames = 0;
        std::vector<float> features = logMel(ctx->mel, audio.samples, frames);
        if (!frames) throw std::runtime_error("audio too short");

        int64_t signalShape[3] = {1, kNMels, frames};
        int64_t lengthShape[1] = {1};
        int64_t length[1] = {frames};
        Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
        std::vector<Ort::Value> inputs;
        inputs.push_back(
            Ort::Value::CreateTensor<float>(mem, features.data(), features.size(), signalShape, 3));
        inputs.push_back(Ort::Value::CreateTensor<int64_t>(mem, length, 1, lengthShape, 1));
        std::vector<const char*> inNames, outNames;
        for (auto& n : ctx->inputNames) inNames.push_back(n.c_str());
        for (auto& n : ctx->outputNames) outNames.push_back(n.c_str());
        auto outputs = ctx->session->Run(Ort::RunOptions{nullptr}, inNames.data(), inputs.data(),
                                         inputs.size(), outNames.data(), outNames.size());
        int64_t encLen = outputs[0].GetTensorData<int64_t>()[0];
        auto shape = outputs[1].GetTensorTypeAndShapeInfo().GetShape();
        const float* heads = outputs[1].GetTensorData<float>();
        int64_t headCount = shape[0];
        int64_t headFrames = shape[2];
        const int H = ctx->e2e.hidden;

        std::string which = head_name ? head_name : "e2e";
        int headIndex = which == "raw" ? 1 : 0;
        if (headIndex >= headCount) { headIndex = 0; which = "e2e"; }
        const HeadWeights& w = headIndex == 1 ? ctx->raw : ctx->e2e;
        int usableFrames = static_cast<int>(std::min<int64_t>(encLen, headFrames));
        float shift = (audio.duration > 0 && encLen > 0) ? float(audio.duration / encLen) : 0.04f;
        Transcript tr = decodeHead(w, heads + static_cast<size_t>(headIndex) * headFrames * H,
                                   usableFrames, shift, audio.duration);
        tr.runtimeMs = std::chrono::duration<double, std::milli>(
                           std::chrono::steady_clock::now() - started).count();

        std::ostringstream js;
        js << "{\"text\":\"" << jsonEscape(tr.text) << "\",\"head\":\"" << which
           << "\",\"duration\":" << audio.duration << ",\"runtime_ms\":" << tr.runtimeMs
           << ",\"enc_frames\":" << tr.encFrames << ",\"tokens\":[";
        for (size_t i = 0; i < tr.tokens.size(); ++i) {
            if (i) js << ',';
            js << "{\"id\":" << tr.tokens[i].id << ",\"frame\":" << tr.tokens[i].frame
               << ",\"piece\":\"" << jsonEscape(tr.tokens[i].piece) << "\"}";
        }
        js << "]";
        if (include_words) {
            js << ",\"words\":[";
            for (size_t i = 0; i < tr.words.size(); ++i) {
                if (i) js << ',';
                js << "{\"text\":\"" << jsonEscape(tr.words[i].text)
                   << "\",\"start\":" << tr.words[i].start << ",\"end\":" << tr.words[i].end
                   << "}";
            }
            js << "]";
        }
        js << "}";
        std::string text = js.str();
        char* out = static_cast<char*>(std::malloc(text.size() + 1));
        std::memcpy(out, text.c_str(), text.size() + 1);
        return out;
    } catch (...) {
        return nullptr;
    }
}

char* gigaam4_vad_boundaries(const char* model_dir, const char* wav_path) {
    if (!model_dir || !wav_path) return nullptr;
    try {
        std::string json = vadBoundariesJson(model_dir, wav_path);
        char* out = static_cast<char*>(std::malloc(json.size() + 1));
        std::memcpy(out, json.c_str(), json.size() + 1);
        return out;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "gigaam4 vad: %s\n", e.what());
        return nullptr;
    } catch (...) {
        return nullptr;
    }
}

}  // extern "C"
