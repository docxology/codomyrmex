# Compression Specification

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: August 2026

## 1. Functional Requirements

The `compression` module must:

- Provide robust implementations of Compression logic.
- Handle errors gracefully without crashing the host process.
- Expose a clean, type-hinted API.

The `compress` command appends `.gz` for `--format gzip` (the default) or
`.bz2` for `--format bz2`. The `decompress` command detects the codec from
the archive header and removes the final suffix. An input without a suffix
gets a `.decompressed` suffix. Both commands accept `--output` for a different
destination.

By default both commands require a new destination. Use `--overwrite` to
replace an existing regular file. The Python helpers accept the equivalent
keyword `overwrite=True`. Neither mode accepts symbolic links, files with
multiple hard links or the input itself as output.

Each operation writes to a private file in the destination directory,
closes the codec and streams, then publishes the result. Creation uses a
hard link so a file that appears during processing survives. Replacement
rechecks the existing file's identity before an atomic rename. Use a trusted
output directory. A copy, codec or flush error discards the staged bytes,
preserves previous output and makes the command exit with status 1.

## 2. API Surface

[compress_utils.py](compress_utils.py) provides `compress_file`,
`compress_gzip` and `decompress_gzip`. Each accepts a keyword-only
`overwrite` option that defaults to `False`. The compression helpers return
the output path, original and compressed sizes and their ratio. Decoding
returns the output path and decoded size.

## 3. Dependencies

The codecs and file operations use the standard library. The CLI uses PyYAML
to load configuration.

## 4. Constraints

- **Performance**: Operations should be non-blocking where possible.
- **Security**: Validate all inputs; sanity check paths.

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../README.md)
