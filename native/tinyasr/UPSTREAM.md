# Vendored TinyASR runtime

Source: <https://github.com/dkaraush/tinyasr>

Pinned commit: `82df8aaa266baacd80f54f80459028dd24e55b31`

License: Apache License 2.0 (see `LICENSE`).

Ground Control vendors only the Rust source, C headers, crate manifest, lockfile, and upstream documentation needed to build the native library. Upstream model weights and training artifacts are not stored here. Model packs are downloaded on demand from the pinned Hugging Face revision.

Local modification: `[lib] crate-type` includes `cdylib` in addition to upstream `rlib` and `staticlib`, so the isolated Python worker can load the exported C API with `ctypes`.
