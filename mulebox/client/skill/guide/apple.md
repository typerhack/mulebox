# Apple platforms, on a Mac node

- Pin Xcode in `toolchain:` (`xcode: "16.2"`). The node must have it; a job never installs it.
- `needs: [simulator]`, or a pinned `simulator:` runtime, gives the job a simulator of its own:
  `-destination "id=$MULEBOX_SIMULATOR"`.
- Never boot, erase, delete or name a simulator yourself.
- Pass `-derivedDataPath "$MULEBOX_DERIVED_DATA"` to xcodebuild: the job's own folder.
- With `needs: [cache-spm]`, pass `-packageCachePath "$MULEBOX_CACHE_SPM"` too (`swift build`:
  `--cache-path`).
- `cache-cocoapods` works by itself.
