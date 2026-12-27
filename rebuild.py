#!/usr/bin/env python3
"""Rebuild a ShellCrate source recipe from a verified source edition on macOS."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import sys

from verify_sources import BUILD_COMMANDS, ROOT, dependencies, hash_file, link_files, safe_path

PREFIXES = {'libssh2': 'ssh', 'openssl@4': 'crypto', 'lz4': 'lz4', 'xz': 'xz', 'zstd': 'zstd'}


def extract(entry, archive, sources, target):
    import precompiled_tools
    import source_tools
    recipe = entry.get('sourceBuild', {}).get('recipe')
    if recipe == '7zz':
        # The official source archive has no enclosing directory.
        precompiled_tools.unpack(archive, target)
    elif recipe == 'libarchive':
        # Match the normalized document-source directory used by the app.
        directory = 'libarchive-' + entry['version']
        source_tools.unpack_source(archive, sources, directory)
        if target.exists():
            source_tools.remove_generated_directory(target)
        (sources / directory).rename(target)
        for path in target.rglob('*'):
            if path.is_file() and not path.is_symlink():
                path.chmod(0o644)
    else:
        source_tools.unpack_source(archive, sources, entry['sourceDirectory'])


def link_inputs(tool, manifest, args, work, input_file):
    import source_tools
    bottles = {}
    for formula, option in PREFIXES.items():
        custom = getattr(args, option + '_prefix')
        if formula not in tool['sourceBuild'].get('staticBottles', []):
            if custom:
                raise ValueError('--' + option + '-prefix does not apply to ' + tool['id'])
            continue
        root = work / '.build/relink' / formula
        if custom and (root == custom.resolve() or root in custom.resolve().parents):
            raise ValueError('Choose a library prefix outside the relink directory')
        if root.exists():
            source_tools.remove_generated_directory(root)
        hashes = {}
        for name, sha in link_files(manifest, formula, tool['id']).items():
            relative = safe_path(name)
            src = custom / relative if custom else input_file(sha)
            dest = root / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            hashes[name] = hash_file(dest)
            if not custom and hashes[name] != sha:
                raise ValueError('Changed static link input ' + name)
        # Fingerprint the actual inputs, including any replacement libraries.
        digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
        bottles[formula] = {'root': root, 'sha256': digest}
    if tool['id'] == 'axel':
        # Recreate the layout of the certificate bottle using the exact PEM
        # also shipped in the distribution. No external download is needed.
        pem = 'data/cacert.pem'
        ca_root = work / '.build/relink/ca-certificates'
        if ca_root.exists():
            source_tools.remove_generated_directory(ca_root)
        path = ca_root / 'share/ca-certificates/cacert.pem'
        path.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / 'distribution' / pem, path)
        sha = hash_file(path)
        if sha != manifest['files'][pem]:
            raise ValueError('Certificate bundle differs from the source index')
        bottles['ca-certificates'] = {'root': ca_root, 'sha256': sha}
    return bottles


def rebuild(args, work):
    dist = ROOT / 'distribution'
    manifest = json.loads((dist / 'source-index.json').read_text())
    lock = json.loads((dist / 'build/Tools/index.json').read_text())
    rows = {r['sha256']: r for r in manifest['sources']}
    def input_file(sha):
        file = args.sources.resolve() / safe_path(rows[sha]['path'])
        if hash_file(file) != sha:
            raise ValueError('Changed source input ' + str(file))
        return file

    for name, sha in manifest['files'].items():
        if name.startswith('build/'):
            path = dist / safe_path(name)
            if hash_file(path) != sha:
                raise ValueError('Changed published recipe ' + name)
            target = work / safe_path(name[len('build/'):])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    sys.path.insert(0, str(work / 'script'))
    import source_tools
    tool = next(t for t in lock['tools'] if t['id'] == args.command)
    deps = dependencies(lock, tool)
    entries = {t['id']: t for t in [*deps, tool]}
    replacements = {}
    for assignment in args.replace_source:
        name, sep, path = assignment.partition('=')
        replacement = Path(path).resolve()
        if not sep or name not in entries or not replacement.is_dir() or name in replacements:
            raise ValueError('Expected an applicable component=source-directory pair')
        if work == replacement or work in replacement.parents or replacement in work.parents:
            raise ValueError('Choose replacement sources outside the build directory')
        replacements[name] = replacement
    sources = work / '.build/sources'
    sources.mkdir(parents=True, exist_ok=True)
    for name, entry in entries.items():
        target = sources / safe_path(entry['sourceDirectory'])
        if name in replacements:
            if target.exists():
                source_tools.remove_generated_directory(target)
            shutil.copytree(replacements[name], target, symlinks=True)
        else:
            extract(entry, input_file(entry['sha256']), sources, target)
    bottles = link_inputs(tool, manifest, args, work, input_file)
    index = {'tools': [tool], 'buildDependencies': deps, 'homebrewBottles': bottles}

    # Run the published recipe unchanged. Supply verified extracted libraries
    # wherever the app build would unpack a Homebrew bottle.
    import homebrew_tools
    original = homebrew_tools.unpack
    try:
        homebrew_tools.unpack = lambda record: record['root']
        for _, executable, _ in source_tools.build_sources(index):
            print(executable)
    finally:
        homebrew_tools.unpack = original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=BUILD_COMMANDS)
    parser.add_argument('--sources', type=Path, required=True, help='Directory created by verify_sources.py --extract')
    parser.add_argument('--work', type=Path, required=True, help='Dedicated build directory without spaces')
    parser.add_argument('--replace-source', action='append', default=[], metavar='NAME=DIR')
    for formula, option in PREFIXES.items():
        parser.add_argument('--' + option + '-prefix', type=Path, help='Use local ' + formula + ' headers and static library')
    args = parser.parse_args()
    work = args.work.resolve()
    if any(c.isspace() for c in str(work)):
        parser.error('Use a build directory without spaces for these upstream makefiles')
    work.mkdir(parents=True, exist_ok=True)
    marker = work / '.shellcrate-source-work'
    if any(work.iterdir()) and not marker.is_file():
        parser.error('Choose an empty working directory or an existing ShellCrate source build')
    with marker.open('a+') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        rebuild(args, work)


if __name__ == '__main__':
    main()
