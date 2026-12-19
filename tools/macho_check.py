"""Check a macOS binary built on Linux before it reaches a release (binaries.yml).

A Mac binary cannot run on the Linux machine that cross-builds it (cargo-zigbuild), so its
headers are read instead: a 64-bit Mach-O executable for the expected chip, built for macOS
no newer than the minimum mulebox supports, linked only to libraries every Mac has (never a
path of the build machine), and, for an Apple chip, carrying a code signature, without which
the Mac kills it at start (Intel binaries need none, and Apple's own linker gives them none). Usage:

    python3 tools/macho_check.py --arch arm64 --min-macos 11.0 FILE...

Prints one line per file; exits 1 if any file fails.
"""

import argparse
import struct
import sys
from pathlib import Path

MH_MAGIC_64 = 0xFEEDFACF
MH_EXECUTE = 2
CPU_TYPES = {"x86_64": 0x01000007, "arm64": 0x0100000C}
LC_LOAD_DYLIB = 0x0C
LC_CODE_SIGNATURE = 0x1D
LC_BUILD_VERSION = 0x32
LC_VERSION_MIN_MACOSX = 0x24  # in place of LC_BUILD_VERSION for a target before macOS 10.14
PLATFORM_MACOS = 1
CS_SUPERBLOB = 0xFADE0CC0  # big-endian, as every code signature blob
SYSTEM_PREFIXES = ("/usr/lib/", "/System/Library/")


def _version(packed: int) -> tuple[int, int, int]:
    return packed >> 16, (packed >> 8) & 0xFF, packed & 0xFF


def _wanted(text: str) -> tuple[int, int, int]:
    parts = [int(p) for p in text.split(".")] + [0, 0]
    return parts[0], parts[1], parts[2]


def problems(data: bytes, arch: str, min_macos: str) -> list[str]:
    """What is wrong with this binary; empty when it may go out."""
    if len(data) < 32 or struct.unpack_from("<I", data)[0] != MH_MAGIC_64:
        return ["not a 64-bit Mach-O file"]
    _, cputype, _, filetype, ncmds, _, _, _ = struct.unpack_from("<IiiIIIII", data)
    found: list[str] = []
    if cputype != CPU_TYPES[arch]:
        found.append(f"built for another chip (cputype {cputype:#x}, wanted {arch})")
    if filetype != MH_EXECUTE:
        found.append(f"not an executable (filetype {filetype})")
    signed, built_for, offset = False, None, 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, offset)
        if cmd == LC_CODE_SIGNATURE:
            dataoff, datasize = struct.unpack_from("<II", data, offset + 8)
            blob = data[dataoff:dataoff + 4]
            signed = datasize > 0 and len(blob) == 4 and struct.unpack(">I", blob)[0] == CS_SUPERBLOB
        elif cmd == LC_BUILD_VERSION:
            platform, minos = struct.unpack_from("<II", data, offset + 8)
            built_for = (platform, _version(minos))
        elif cmd == LC_VERSION_MIN_MACOSX:
            built_for = (PLATFORM_MACOS, _version(struct.unpack_from("<I", data, offset + 8)[0]))
        elif cmd == LC_LOAD_DYLIB:
            name_at = struct.unpack_from("<I", data, offset + 8)[0]
            name = data[offset + name_at:offset + size].split(b"\0", 1)[0].decode("utf-8", "replace")
            if not name.startswith(SYSTEM_PREFIXES):
                found.append(f"linked to a library a Mac may not have: {name}")
        offset += size
    if not signed and arch == "arm64":
        found.append("no code signature (an Apple-chip Mac would kill it)")
    if built_for is None or built_for[0] != PLATFORM_MACOS:
        found.append("not built for macOS (no macOS build version)")
    elif built_for[1] > _wanted(min_macos):
        found.append("needs macOS {}.{}.{}, newer than {}".format(*built_for[1], min_macos))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arch", choices=sorted(CPU_TYPES), required=True)
    parser.add_argument("--min-macos", required=True, help="the oldest macOS it must start on")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)
    failed = False
    for path in args.files:
        found = problems(path.read_bytes(), args.arch, args.min_macos)
        failed = failed or bool(found)
        signed = ", signed" if args.arch == "arm64" else ""
        print(f"{path.name}: " + ("; ".join(found) if found else f"ok ({args.arch}{signed})"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
