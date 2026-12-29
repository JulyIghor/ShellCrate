"""Build only the selected CPU and Metal command-line tools from pinned sources."""
import subprocess


LOCAL_AI_COMMANDS = {
    'llama.cpp': ('llama-simple', 'llama-simple-chat', 'llama-gguf-hash'),
    'whisper.cpp': ('whisper-cli', 'whisper-bench'),
}
LOCAL_AI_RECIPES = {name: recipe for recipe, names in LOCAL_AI_COMMANDS.items() for name in names}


def cmake_features(recipe):
    enabled = ['GGML_CPU', 'GGML_ACCELERATE', 'GGML_METAL', 'GGML_METAL_EMBED_LIBRARY']
    disabled = ['BUILD_SHARED_LIBS', 'GGML_BACKEND_DL', 'GGML_NATIVE', 'GGML_OPENMP', 'GGML_OPENMP_FETCH',
                'GGML_CPU_KLEIDIAI', 'GGML_RPC', 'GGML_CCACHE', 'GGML_LLAMAFILE']
    if recipe == 'llama.cpp':
        disabled += ['LLAMA_BUILD_IS_DEV', 'LLAMA_USE_SYSTEM_GGML', 'LLAMA_BUILD_COMMON', 'LLAMA_OPENSSL',
                     'LLAMA_BUILD_TOOLS', 'LLAMA_BUILD_SERVER', 'LLAMA_BUILD_APP', 'LLAMA_BUILD_UI',
                     'LLAMA_USE_PREBUILT_UI', 'LLAMA_SUBPROCESS', 'LLAMA_CONNECT', 'LLAMA_BUILD_EXAMPLES']
    elif recipe == 'whisper.cpp':
        enabled += ['WHISPER_BUILD_EXAMPLES']
        disabled += ['WHISPER_BUILD_IS_DEV', 'WHISPER_USE_SYSTEM_GGML', 'WHISPER_USE_SYSTEM_LLAMA',
                     'WHISPER_BUILD_SERVER', 'WHISPER_CURL', 'WHISPER_SDL2', 'WHISPER_COREML',
                     'WHISPER_OPENVINO', 'WHISPER_VITISAI']
    else:
        raise ValueError('Unsupported local AI recipe')
    return {**dict.fromkeys(enabled, 'ON'), **dict.fromkeys(disabled, 'OFF')}


def check_local_ai_binary(binary):
    imports = subprocess.check_output(['/usr/bin/nm', '-uj', binary], text=True)
    unexpected = set(imports.splitlines()) & {'_dlopen', '_dlsym', '_fork', '_execlp', '_posix_spawn', '_system',
                                              '_socket', '_connect', '_listen', '_getaddrinfo'}
    if unexpected:
        raise ValueError('Unexpected APIs in ' + str(binary) + ': ' + ', '.join(sorted(unexpected)))


def build_local_ai(recipe, directory, env, jobs, log, run):
    # GGML_BACKEND_DL=OFF builds static backends but the CLIs can still scan
    # the working directory for plug-ins. Omit those calls at compile time
    # and check that dead stripping discarded the dynamic loader entirely.
    (directory / 'static-backends.h').write_text(
        '#include "ggml-backend.h"\n#define ggml_backend_load_all() ((void)0)\n')
    # These two opt-ins have no separate CMake switches. Keep the native
    # backtrace and the built-in Whisper encoder even in inherited sessions.
    (directory / 'static-runtime.h').write_text(
        '#include <stdlib.h>\n'
        '#define getenv(k) ((__builtin_strcmp(k, "GGML_BACKTRACE_LLDB") == 0 || '
        '__builtin_strcmp(k, "ANEFORGE_ENCODER") == 0) ? (char *)0 : (getenv)(k))\n')
    # The upstream hash example dereferences a missing GGUF or tensor.
    # Fail only that command on a failed load, preserving ggml's diagnostic.
    if recipe == 'llama.cpp':
        (directory / 'checked-gguf.h').write_text(r'''#include "ggml.h"
#include "gguf.h"
#include <cstdio>
#include <cstdlib>
template <typename T> static T * require_gguf_data(T * data) {
    if (!data) {
        std::fputs("Cannot read GGUF data. Check the model file and folder permissions.\n", stderr);
        std::exit(EXIT_FAILURE);
    }
    return data;
}
#define gguf_init_from_file(...) require_gguf_data((gguf_init_from_file)(__VA_ARGS__))
#define ggml_get_tensor(...) require_gguf_data((ggml_get_tensor)(__VA_ARGS__))
''')
    else:
        # The CLI passes parsed millisecond offsets to the same inference API
        # used by the upstream server. Check the typed values at that boundary.
        (directory / 'checked-whisper.h').write_text(r'''#include "whisper.h"
#include <climits>
#include <cstdio>
static int transcribe_checked(whisper_context * ctx, whisper_full_params params,
                              const float * samples, size_t count, int processors) {
    if (params.offset_ms < 0 || params.duration_ms < 0 || count > INT_MAX ||
        processors < 1 || (processors > 1 && (params.offset_ms > INT_MAX / WHISPER_SAMPLE_RATE ||
        (long long) params.offset_ms * WHISPER_SAMPLE_RATE / 1000 >= (long long) count))) {
        std::fputs("Check the audio length, time offset, duration and processor count.\n", stderr);
        return 1;
    }
    return whisper_full_parallel(ctx, params, samples, (int) count, processors);
}
#define whisper_full_parallel transcribe_checked
''')
    (directory / 'CMakeLists.txt').write_text('''\
cmake_minimum_required(VERSION 3.18)
project(ShellCrateLocalAI LANGUAGES C CXX)
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
add_subdirectory(source)
set_property(SOURCE source/ggml/src/ggml.c TARGET_DIRECTORY ggml-base APPEND PROPERTY
             COMPILE_OPTIONS -include "${CMAKE_CURRENT_SOURCE_DIR}/static-runtime.h")
if(TARGET llama)
    add_subdirectory(source/examples/simple)
    add_subdirectory(source/examples/simple-chat)
    add_subdirectory(source/examples/gguf-hash)
    target_compile_options(llama-gguf-hash PRIVATE -include "${CMAKE_CURRENT_SOURCE_DIR}/checked-gguf.h")
    set(consumers llama)
else()
    set_property(SOURCE source/src/whisper.cpp TARGET_DIRECTORY whisper APPEND PROPERTY
                 COMPILE_OPTIONS -include "${CMAKE_CURRENT_SOURCE_DIR}/static-runtime.h")
    set_property(SOURCE source/examples/cli/cli.cpp TARGET_DIRECTORY whisper-cli APPEND PROPERTY
                 COMPILE_OPTIONS -include "${CMAKE_CURRENT_SOURCE_DIR}/checked-whisper.h")
    set(consumers whisper-cli whisper-bench)
endif()
foreach(consumer IN LISTS consumers)
    target_compile_options(${consumer} PRIVATE -include "${CMAKE_CURRENT_SOURCE_DIR}/static-backends.h")
endforeach()
''')
    features = cmake_features(recipe)
    options = ['-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_OSX_ARCHITECTURES=arm64',
               '-DCMAKE_OSX_DEPLOYMENT_TARGET=' + env['MACOSX_DEPLOYMENT_TARGET'],
               '-DCMAKE_OSX_SYSROOT=' + env['SDKROOT'], '-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local',
               '-DCMAKE_EXE_LINKER_FLAGS=-Wl,-dead_strip', '-DGGML_BLAS_VENDOR=Apple',
               *(f'-D{key}={value}' for key, value in features.items())]
    names = LOCAL_AI_COMMANDS[recipe]
    run(['cmake', '-S', directory, '-B', directory / 'cmake', *options], directory, env, log)
    # A renamed or ignored upstream option must fail a version refresh.
    cache = set((directory / 'cmake/CMakeCache.txt').read_text().splitlines())
    for key, value in features.items():
        if f'{key}:BOOL={value}' not in cache:
            raise ValueError(f'Expected CMake option {key}={value} in {recipe}')
    run(['cmake', '--build', directory / 'cmake', '--target', *names, '--parallel', jobs], directory, env, log)
    outputs = ['cmake/bin/' + name for name in names]
    for path in outputs:
        check_local_ai_binary(directory / path)
    return outputs
