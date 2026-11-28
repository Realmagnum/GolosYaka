#ifndef GIGAAM4_H
#define GIGAAM4_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct gigaam4_context gigaam4_context;

// Loads encoder.onnx, weights, tokenisers and mel assets from model_dir.
// Returns NULL on failure.
gigaam4_context* gigaam4_init(const char* model_dir);
void gigaam4_free(gigaam4_context* ctx);

// Transcribes a 16 kHz mono (or any-rate) WAV file. head_name is "e2e" or
// "raw". Returns a malloc'd JSON object; free it with gigaam4_string_free().
char* gigaam4_transcribe_wav(gigaam4_context* ctx, const char* wav_path, const char* head_name,
                             int include_words);
void gigaam4_string_free(char* value);

// Runs the native GigaAM VAD over a WAV and returns a malloc'd JSON object:
// {"duration": seconds, "boundaries": [[start, end], ...]}.
// Free the result with gigaam4_string_free().
char* gigaam4_vad_boundaries(const char* model_dir, const char* wav_path);


#ifdef __cplusplus
}
#endif

#endif
