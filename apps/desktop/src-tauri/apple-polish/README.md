# Apple Foundation Models helper

`scripts/macos/build-apple-polish.sh` compiles the native helper into this directory during a macOS build. The generated executable is not committed. On systems without the macOS 26 SDK the helper is omitted and Ground Control reports Apple Foundation Models as unavailable while keeping Qwen Local Polish fully available.
