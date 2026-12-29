# ShellCrate

ShellCrate is a native macOS app for learning command-line tools and using them from your own terminal. Try a command on practice files in the Playground, read its manual, then enable it in a terminal workspace. Each workspace can give the same tool a different version, HOME folder, set of folder permissions, and network profile.

The main app runs in App Sandbox without a network entitlement. ShellCrate starts each managed tool invocation in a separate process and applies the access configured for that call. The Gallery includes tools shipped with ShellCrate and selected commands supplied by macOS. [ShellCrate website](https://shellcrate.app)

## Get the source for your copy

In ShellCrate, choose **Help > Source for This Build**, or open a bundled tool's **Licenses** tab. The link identifies the source edition for that installation. Download the repository source and the accompanying archive files from that same release. You can get the sources without purchasing ShellCrate or signing in. [Source editions](https://github.com/julyighor/ShellCrate/releases)

The catalog lists each command, version, provider, and build recipe. The source index records the original archive names, checksums, patches, and dependency versions. The notices include the copyright and license text used by the app. Commands supplied by macOS are maintained by Apple. [Bundled commands](distribution/CATALOG.md) · [Source index](distribution/source-index.json) · [License notices](distribution/licenses/ThirdPartyNotices.txt) · [Apple Open Source](https://opensource.apple.com/)

## Build or modify a tool

Follow the [build instructions](BUILDING.md) to rebuild Axel, 7-Zip, the four libarchive commands, Midnight Commander, zsh, the OpenSSH transport and the local llama.cpp and whisper.cpp commands independently of ShellCrate. The release includes the original sources, build scripts and static link inputs. For tools built by Homebrew, the [recipes](distribution/homebrew) come from the bottles used in this edition.

The [Axel patch](distribution/build/Tools/axel/patches/0001-local-download-name.patch) restricts automatic downloads to a local filename and keeps the explicit output option available. It rejects final symbolic links for the download and resume files.

The [archive patches](distribution/build/Tools/archive/patches) remove traditional ZIP encryption from 7-Zip and libarchive, remove RAR 2 encryption support from 7-Zip and make AES-256 the default for password-protected ZIP files created by 7-Zip. The [Midnight Commander patches](distribution/build/Tools/mc/patches) locate bundled resources and use the configured home folder for SFTP. Each patch records the change and its date.

The covered components and ShellCrate's changes to them remain available under their respective licenses. The repository also contains the MIT-licensed libvterm terminal library. ShellCrate uses the 7-Zip command, licensed primarily under the GNU LGPL with additional file-specific terms including the unRAR restriction. The included FFmpeg build enables GPL and version 3 features. The full upstream notices describe these terms. [Licensing details](LICENSES.md) · [7-Zip](https://www.7-zip.org/) · [FFmpeg](https://ffmpeg.org/)

To request a tool or report a missing source file, open an issue with the command name and the source edition shown by your copy of ShellCrate. [ShellCrate issues](https://github.com/julyighor/ShellCrate/issues)
