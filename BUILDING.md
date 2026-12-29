# Build the bundled tools

Use the source edition identified by **Help > Source for This Build** in your installed copy of ShellCrate. Download the repository at that tag and the accompanying tar files from its release page. Each tar file holds the original archives, patches, or build inputs named in the source index. The archives are grouped so a single shared dependency only needs one copy.

## Verify the download

Python 3.9 or newer is sufficient for the verifier. Point it at the directory holding the release assets. To retain the original inputs as ordinary files, supply a new directory with `--extract`.

```sh
python3 verify_sources.py --assets ~/Downloads/shellcrate-source-assets
python3 verify_sources.py --assets ~/Downloads/shellcrate-source-assets --extract ./materials
```

The verifier checks the recipes, notices, archives and their contents against the SHA-256 digests in the [source index](distribution/source-index.json). It checks the license ranges and compares the patches in the notices with the published diffs. It validates names and file types and writes only regular files during extraction.

The source editions also include Cargo crates and pinned Git sources, Go modules and runtime sources, and Cabal packages and GHC runtime sources used by the Haskell tools. The Cabal inventory identifies the package versions found in Pandoc and ShellCheck. [Cabal package inventory](distribution/build/Tools/haskell-sources.json)

## Build directly from the release

Use an Apple silicon Mac with the macOS SDK and Xcode command-line tools. Choose an empty working directory with no spaces in its full path. The builder prints the path to the resulting executable. Reuse the same work directory to pick up verified build outputs on subsequent runs.

### 7-Zip and libarchive

The builder applies the [dated archive patches](distribution/build/Tools/archive/patches) to the original source. Building any libarchive command also builds the other three. The commands share a single build directory.

```sh
python3 rebuild.py 7zz --sources ./materials --work ./work/7zz
python3 rebuild.py bsdtar --sources ./materials --work ./work/libarchive
python3 rebuild.py bsdcpio --sources ./materials --work ./work/libarchive
python3 rebuild.py bsdcat --sources ./materials --work ./work/libarchive
python3 rebuild.py bsdunzip --sources ./materials --work ./work/libarchive
```

The libarchive commands use the included LZ4, XZ and Zstandard headers and static libraries. To substitute your own builds, pass `--lz4-prefix`, `--xz-prefix` or `--zstd-prefix`. Each prefix must contain the corresponding headers in `include` and the archive in `lib`.

### Local models

Install CMake alongside the Xcode command-line tools. Use the extracted inputs from this edition. Each project builds its related commands together. You can reuse its work directory to print the path to another command.

```sh
python3 rebuild.py llama-simple --sources ./materials --work ./work/llama
python3 rebuild.py llama-simple-chat --sources ./materials --work ./work/llama
python3 rebuild.py llama-gguf-hash --sources ./materials --work ./work/llama
python3 rebuild.py whisper-cli --sources ./materials --work ./work/whisper
python3 rebuild.py whisper-bench --sources ./materials --work ./work/whisper
```

The [build recipe](distribution/build/script/local_ai_sources.py) configures CPU and Metal support and generates the headers used at compile time. It leaves out the network servers and dynamic backend loader. Model weights are separate and are unnecessary for a rebuild.

### Axel

The builder applies the [Axel patch](distribution/build/Tools/axel/patches/0001-local-download-name.patch) and links the supplied OpenSSL static libraries. It uses the [same CA certificates as the app](distribution/data/cacert.pem). To relink with a modified OpenSSL build, pass `--crypto-prefix` followed by a directory containing `include/openssl`, `lib/libssl.a` and `lib/libcrypto.a`.

```sh
python3 rebuild.py axel --sources ./materials --work ./work/axel
```

### Midnight Commander, zsh and OpenSSH

Midnight Commander also needs CMake, Ninja, pkg-config and gettext's build tools on PATH. The builder applies the [two Midnight Commander patches](distribution/build/Tools/mc/patches) in the order recorded in the lock. It builds zsh from its upstream source.

```sh
python3 rebuild.py mc --sources ./materials --work ./work/mc
python3 rebuild.py zsh --sources ./materials --work ./work/zsh
python3 rebuild.py rsync-ssh --sources ./materials --work ./work/ssh
```

The OpenSSH client uses the included OpenSSL headers and static library. You can supply your own build with `--crypto-prefix`. To extract just the inputs for one program, pass its name to the verifier.

```sh
python3 verify_sources.py --assets ~/Downloads/shellcrate-source-assets --for-build mc --extract ./mc-materials
```

To change a tool or a library, unpack its upstream source, edit your copy, and pass it to the builder. MC's original link inputs include two static archives and the libssh2 headers. You can replace them with libraries you build yourself. Each prefix uses the conventional `include` and `lib` directories. The same process runs independently of the installed app.

```sh
python3 rebuild.py mc --sources ./materials --work ./work/mc \
  --replace-source glib=/path/to/modified-glib \
  --ssh-prefix /path/to/libssh2-prefix --crypto-prefix /path/to/openssl-prefix
```

The GLib, PCRE2, S-Lang, gettext compatibility library, Meson, and GVDB inputs used by this build are included. The source index records the OpenSSL and libssh2 source and patch versions alongside the link inputs. [Build recipes](distribution/build/script) · [MC patches](distribution/build/Tools/mc/patches)

## Homebrew-built tools

Find the command in the catalog and open its recipe. Each Ruby file is the formula recovered from the actual bottle used for this edition. Its source, configuration options, resources, and patch order describe Homebrew's build. Tap-local patch files are present under their original paths. External patches are also provided as readable files. The private libraries listed for each command identify the components copied into its package. [Catalog](distribution/CATALOG.md) · [Per-command components](distribution/packages.json) · [Homebrew formulas and patches](distribution/homebrew)

To build a formula using Homebrew, create a local tap and copy this edition's formulas and patches into it. These commands build jq from source. Homebrew resolves dependencies for your own machine and can access upstream servers. For a historical dependency, use the matching recipe and source recorded in this edition. Upstream build systems can also be run directly using the options from the formula.

```sh
brew tap-new local/shellcrate
tap_dir="$(brew --repository local/shellcrate)"
mkdir -p "$tap_dir/Formula" "$tap_dir/Patches"
cp -R distribution/homebrew/Formula/. "$tap_dir/Formula/"
cp -R distribution/homebrew/Patches/. "$tap_dir/Patches/"
brew install --build-from-source local/shellcrate/jq
```

ShellCrate adjusts Mach-O library load paths to find the private libraries shipped with a tool. The packaging code and version lock record that step. Source builds can differ in compiler metadata, build paths and timestamps. To rebuild a tool for use outside ShellCrate, use its normal upstream installation instructions. [Packaging code](distribution/build/script/homebrew_tools.py) · [Version lock](distribution/build/Tools/index.json)
