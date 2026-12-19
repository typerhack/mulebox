"""tools/macho_check.py on Mach-O headers made here: what a cross-built Mac binary must carry."""

import importlib.util
import struct
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "macho_check", Path(__file__).parent.parent / "tools" / "macho_check.py")
macho_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(macho_check)

ARM64 = macho_check.CPU_TYPES["arm64"]


def _binary(cpu=ARM64, filetype=2, signed=True, minos=(11, 0, 0), platform=1,
            dylibs=("/usr/lib/libSystem.B.dylib",), old_style=False):
    """A 64-bit Mach-O with the load commands macho_check reads, its signature blob at the end."""
    cmds = []
    if minos is not None:
        packed = minos[0] << 16 | minos[1] << 8 | minos[2]
        cmds.append(struct.pack("<IIII", macho_check.LC_VERSION_MIN_MACOSX, 16, packed, 0)
                    if old_style else
                    struct.pack("<IIIIII", macho_check.LC_BUILD_VERSION, 24, platform, packed, 0, 0))
    for name in dylibs:
        raw = name.encode() + b"\0"
        raw += b"\0" * (-(24 + len(raw)) % 8)
        cmds.append(struct.pack("<IIIIII", macho_check.LC_LOAD_DYLIB, 24 + len(raw), 24, 0, 0, 0)
                    + raw)
    sign_at = 32 + sum(len(c) for c in cmds) + (16 if signed else 0)
    if signed:
        cmds.append(struct.pack("<IIII", macho_check.LC_CODE_SIGNATURE, 16, sign_at, 12))
    head = struct.pack("<IiiIIIII", macho_check.MH_MAGIC_64, cpu, 0, filetype, len(cmds),
                       sum(len(c) for c in cmds), 0, 0)
    blob = struct.pack(">III", macho_check.CS_SUPERBLOB, 12, 0) if signed else b""
    return head + b"".join(cmds) + blob


def test_a_signed_arm64_binary_for_macos_11_with_system_libraries_passes():
    assert macho_check.problems(_binary(), "arm64", "11.0") == []


def test_an_unsigned_arm64_binary_is_refused():
    assert any("no code signature" in p for p in macho_check.problems(_binary(signed=False),
                                                                      "arm64", "11.0"))


def test_an_unsigned_intel_binary_for_macos_10_12_passes():
    """As Apple's own linker makes it: no signature, the version in LC_VERSION_MIN_MACOSX."""
    intel = _binary(cpu=macho_check.CPU_TYPES["x86_64"], signed=False, minos=(10, 12, 0),
                    old_style=True)
    assert macho_check.problems(intel, "x86_64", "10.12") == []
    assert any("needs macOS 10.12.0" in p for p in macho_check.problems(intel, "x86_64", "10.9"))


def test_another_chip_is_refused():
    found = macho_check.problems(_binary(), "x86_64", "11.0")
    assert any("another chip" in p for p in found)


def test_a_newer_minimum_macos_is_refused_and_an_older_one_passes():
    assert any("needs macOS 13.0.0" in p
               for p in macho_check.problems(_binary(minos=(13, 0, 0)), "arm64", "11.0"))
    assert macho_check.problems(_binary(minos=(10, 12, 0)), "arm64", "11.0") == []


def test_a_library_of_the_build_machine_is_refused():
    found = macho_check.problems(_binary(dylibs=("/usr/lib/libSystem.B.dylib",
                                                 "/opt/zig/lib/libc++.dylib")), "arm64", "11.0")
    assert found == ["linked to a library a Mac may not have: /opt/zig/lib/libc++.dylib"]


def test_no_macos_build_version_or_not_an_executable_is_refused():
    assert any("not built for macOS" in p
               for p in macho_check.problems(_binary(minos=None), "arm64", "11.0"))
    assert any("not built for macOS" in p
               for p in macho_check.problems(_binary(platform=2), "arm64", "11.0"))
    assert any("not an executable" in p
               for p in macho_check.problems(_binary(filetype=6), "arm64", "11.0"))


def test_a_file_that_is_not_mach_o_is_refused():
    assert macho_check.problems(b"\x7fELF" + b"\0" * 60, "arm64", "11.0") == [
        "not a 64-bit Mach-O file"]


def test_main_exits_1_when_any_file_fails(tmp_path, capsys):
    good, bad = tmp_path / "good", tmp_path / "bad"
    good.write_bytes(_binary())
    bad.write_bytes(_binary(signed=False))
    assert macho_check.main(["--arch", "arm64", "--min-macos", "11.0", str(good)]) == 0
    assert macho_check.main(["--arch", "arm64", "--min-macos", "11.0", str(good), str(bad)]) == 1
    out = capsys.readouterr().out
    assert "good: ok (arm64, signed)" in out and "bad: no code signature" in out
