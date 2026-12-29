"""Check reviewed Darwin SPI and SDK library paths in shipping Mach-O images."""
from functools import lru_cache
from pathlib import Path
import re
import subprocess

from precompiled_tools import macho_sections


# Apple labels the process-query interfaces in libproc.h private. The other
# names are private launchd, libSystem and IOKit entry points seen in packages.
# C names here exclude the single leading underscore added by Mach-O.
PRIVATE_SYMBOLS = frozenset("""
    proc_listpidspath proc_listpids proc_listallpids proc_listpgrppids proc_listchildpids
    proc_pidinfo proc_pidfdinfo proc_pidfileportinfo proc_name proc_regionfilename
    proc_kmsgbuf proc_pidpath proc_pidpath_audittoken proc_libversion proc_pid_rusage
    proc_setpcontrol proc_track_dirty proc_set_dirty proc_get_dirty proc_clear_dirty
    proc_terminate proc_terminate_all_rsr proc_signal_with_audittoken proc_terminate_with_audittoken
    proc_signal_delegate proc_terminate_delegate proc_set_no_smt proc_setthread_no_smt
    proc_set_csm proc_setthread_csm proc_udata_info
    _vprocmgr_detach_from_console __ulock_wait __ulock_wait2 __ulock_wake
    __getdirentries64 __progname _mktemp
    IOHIDEventGetFloatValue IOHIDEventSystemClientCreate IOHIDEventSystemClientSetMatching
    IOHIDServiceClientCopyEvent
""".split())
PRIVATE_NAMES = {name.encode() for name in PRIVATE_SYMBOLS}
# The package inventory is arm64. Darwin's svc #0x80 enters the kernel
# directly, bypassing the supported interfaces provided by libSystem.
DARWIN_SYSCALL = bytes.fromhex('01 10 00 d4')
IMPORT = re.compile(r'\s*(?:0x[\da-fA-F]+\s+)?(\S+)(?:\s+\[[^\]]+\])*\s+\(from ([^)]+)\)\s*')


@lru_cache(maxsize=1)
def macos_sdk():
    return Path(subprocess.check_output(['/usr/bin/xcrun', '--sdk', 'macosx', '--show-sdk-path'], text=True).strip())


@lru_cache(maxsize=None)
def public_system_library(name):
    path = Path(name)
    # Homebrew's Swift tools use the OS runtime and public framework overlays.
    # Restrict this nested library directory to reviewed, SDK-backed imports.
    swift_runtime = re.fullmatch(
        r'/usr/lib/swift/libswift(?:Core|CoreFoundation|Darwin|Dispatch|Foundation|IOKit|'
        r'ObjectiveC|RegexBuilder|XPC|_Concurrency|_StringProcessing|os)\.dylib', name)
    if ('..' in path.parts or 'PrivateFrameworks' in path.parts or 'PrivateHeaders' in path.parts
            or not (name.startswith('/System/Library/Frameworks/') or path.parent == Path('/usr/lib') or swift_runtime)):
        return False
    stub = macos_sdk() / name.lstrip('/')
    stub = stub.with_suffix('.tbd') if path.suffix == '.dylib' else Path(str(stub) + '.tbd')
    return stub.is_file()


@lru_cache(maxsize=1)
def dyld_info():
    return subprocess.check_output(['/usr/bin/xcrun', '--find', 'dyld_info'], text=True).strip()


def check_imports(binary):
    report = subprocess.check_output([dyld_info(), '-imports', str(binary)], text=True)
    lines = report.splitlines()
    if len(lines) < 2 or lines[1].strip() != '-imports:':
        raise ValueError('Missing dyld import table for ' + str(binary))
    imports = set()
    for line in lines[2:]:
        if not line.strip():
            continue
        item = IMPORT.fullmatch(line)
        if not item:
            raise ValueError('Unknown dyld import record in ' + str(binary) + ' - ' + line)
        symbol, library = item.groups()
        # Go images can use flat lookup or report <this-image> for an actual
        # system import. Weak coalescing describes definitions in the binary.
        if library in {'libSystem', 'libproc', 'IOKit', '<flat-namespace>', '<this-image>'}:
            imports.add(symbol.removeprefix('_'))
    findings = imports & PRIVATE_SYMBOLS
    sections = macho_sections(binary)
    strings = bytes(sections.get(('__TEXT', '__cstring'), b''))
    instructions = bytes(sections[('__TEXT', '__text')])
    if any(m.start() % 4 == 0 for m in re.finditer(re.escape(DARWIN_SYSCALL), instructions)):
        findings.add('direct Darwin system call instruction')
    if b'/PrivateFrameworks/' in strings:
        findings.add('private framework path in loadable code')
    if 'dlsym' in imports:
        findings.update(s.decode() for s in PRIVATE_NAMES.intersection(strings.split(b'\0')))
    if findings:
        raise ValueError(f'{binary} references non-public macOS APIs: ' + ', '.join(sorted(findings)))


def audit_app(app):
    """Check every installed package slot, including extra files from a stale build."""
    import json
    from tool_packages import allowed_profiles, check_binary, check_embedded_package, check_private_library
    contents = app / 'Contents'
    catalog = json.loads((contents / 'Resources/Tools/index.json').read_bytes())
    packages = [t for t in catalog['tools'] if 'system' not in t] + list(catalog['transports'].values())
    seen = set()
    count = 0
    for profile in ('Offline', 'Outgoing', 'Incoming', 'Bidirectional'):
        root = contents / 'XPCServices' / (profile + 'Worker.xpc') / 'Contents/Helpers/Packages'
        placed = {t['id']: t for t in packages if profile in allowed_profiles(t)}
        slots = list(root.iterdir()) if root.exists() else []
        if {p.name for p in slots} != placed.keys():
            raise ValueError('Unexpected or missing package in ' + str(root))
        for slot in slots:
            tool = placed[slot.name]
            expected = {tool['executable'], *tool['libraries']}
            check_embedded_package(slot, tool)
            libraries = tuple(sorted(Path(p).name for p in tool['libraries']))
            for name in sorted(expected):
                path = slot / name
                if path.is_symlink():
                    raise ValueError('Symlinked package code in ' + str(path))
                stat = path.stat()
                key = (stat.st_dev, stat.st_ino, name, libraries)
                count += 1
                if key in seen:
                    continue
                if name == tool['executable']:
                    check_binary(path, private_libraries=libraries, private_rpath=('@executable_path/../lib', '@loader_path/../lib'))
                else:
                    check_private_library(path, libraries)
                seen.add(key)
    if not packages or not count:
        raise ValueError('Empty package inventory in ' + str(app))
    return len(packages), count


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path, help='ShellCrate.app from a build, archive or installation')
    packages, paths = audit_app(parser.parse_args().app)
    print(f'Checked {packages} package entries and {paths} Mach-O file placements across four XPC services.')
