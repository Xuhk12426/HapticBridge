# Optional local profiler dependencies

HapticBridge does not distribute the optional runtime archives or model weights. The explicit optional installer downloads the pinned CPU or Vulkan llama.cpp build and one shared quantized model from the upstream distribution, validates SHA-256, and preserves this information and the upstream archive's OpenMP notice.

- llama.cpp b13368, MIT, [upstream license](https://github.com/ggml-org/llama.cpp/blob/b13368/LICENSE), CPU and Vulkan Windows x64 archives pinned in Install-SpatialProfiler.ps1. The upstream LLVM/OpenMP notice in each archive is retained.
- Qwen3.5-4B Q4_K_M, quantized by Unsloth, [exact model card revision](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/e87f176479d0855a907a41277aca2f8ee7a09523). The card identifies Apache-2.0, and [the original model](https://huggingface.co/Qwen/Qwen3.5-4B) supplies the upstream license. This file records provenance, not model selection, throughput or GPU suitability validation.
- OpenAL Soft used dynamically on the Linux controlled source/loopback tests, [upstream source and license](https://github.com/kcat/openal-soft). No library, headers or proprietary SDK binaries are distributed here. FMOD and Wwise headers in this repository are HapticBridge adapter code only, dependent on a legitimately obtained matched developer SDK.
