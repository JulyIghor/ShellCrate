# Licenses and copyright notices

ShellCrate packages independently licensed command-line programs and libraries. The catalog identifies the version and the components shipped with each provider. This includes helpers used for SSH and HTTPS. In the app, open a tool's **Licenses** tab to read the notices offline. **Help > Source for This Build** opens the corresponding source edition. [Per-provider inventory](distribution/packages.json) and [complete bundled notices](distribution/licenses/ThirdPartyNotices.txt)

## Programs, libraries, and patches

Each source archive contains its upstream licensing terms. The accompanying notice index lists the byte ranges for each component in the app's notices file. Some programs use different licenses for individual files or linked libraries. The identifier shown next to a command summarizes its primary license. [Notice index](distribution/licenses/ToolLicenses.json)

The source editions retain the original documentation sources. The 7-Zip manual comes from the matching macOS release and is included as editable HTML with its upstream license. [7-Zip manual sources](distribution/manuals/7zz)

Axel uses the GNU GPL version 2 or later. The [Axel patch](distribution/build/Tools/axel/patches/0001-local-download-name.patch) retains the OpenSSL linking exception stated in the headers of `src/axel.c` and `src/text.c` in the included upstream source archive. The OpenSSL library has its own [Apache 2.0 license](distribution/licenses/ThirdPartyNotices.txt).

Midnight Commander is distributed under the GNU GPL. The [Midnight Commander patches](distribution/build/Tools/mc/patches) and [archive patches](distribution/build/Tools/archive/patches) include the dates and descriptions of ShellCrate's changes. The source edition includes the library sources, recipes and link inputs used to [rebuild the programs with modified libraries](BUILDING.md).

7-Zip is primarily licensed under the GNU LGPL, with BSD licenses and the unRAR restriction applying to parts of the code. The [7-Zip distribution terms](distribution/manuals/7zz/License.txt) and the source license texts are included in this edition. The libarchive commands carry the BSD 2-Clause license and additional notices for their bundled libraries. The [FFmpeg recipe](distribution/homebrew/Formula/f/ffmpeg.rb) enables GPL and version 3 features. [FFmpeg licensing](https://ffmpeg.org/legal.html)

The Mozilla-derived certificate bundle ships as [editable PEM data](distribution/data/cacert.pem) under the [Mozilla Public License 2.0](https://www.mozilla.org/en-US/MPL/2.0/). The source edition includes the distributed PEM, upstream input and Homebrew's recipe.

libvterm retains its [MIT license](distribution/licenses/libvterm.txt). Homebrew's formula collection retains its [BSD 2-Clause license](distribution/homebrew/LICENSE.txt). Files included by an upstream patch or formula can carry their own copyright notices and terms.

## ShellCrate build utilities

Ihor July makes the original ShellCrate code in `rebuild.py`, `verify_sources.py`, and `distribution/build/script/` available under the MIT license. Changes to upstream tool sources are distributed under the applicable upstream terms. The ShellCrate application has separate terms. Commands marked **System** in the app use the macOS installation. [Build tools license](BUILD-TOOLS-LICENSE.txt) and [Apple Open Source](https://opensource.apple.com/)
