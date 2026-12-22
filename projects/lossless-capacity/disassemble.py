#!/usr/bin/env python3
"""Inspect an extracted fp 5.02 MAIN image locally using Apple's LLVM tools.

Does not modify the image or talk to a camera. Output must stay under private/.
All instructions in the selected range are decoded as ARM; data and Thumb
regions must not be interpreted as ARM code merely because they decode.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

MAIN_SHA256 = "aaa5208a028d9c4aebb9cc8614add723d456e96b2a95914f433079954320e622"
BASE = 0xC0000000


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image", type=Path)
    ap.add_argument("address", type=lambda s: int(s, 0))
    ap.add_argument("length", type=lambda s: int(s, 0))
    ap.add_argument("--output", type=Path, default=Path(__file__).parent / "private" / "traces")
    args = ap.parse_args()
    data = args.image.read_bytes()
    if hashlib.sha256(data).hexdigest() != MAIN_SHA256:
        ap.error("image does not match the verified extracted fp 5.02 MAIN")
    offset = args.address - BASE
    if (args.address % 4 or args.length % 4 or args.length <= 0 or
            offset < 0 or offset + args.length > len(data)):
        ap.error("select an aligned ARM range within MAIN")
    dest = args.output.resolve()
    if "private" not in dest.parts:
        ap.error("firmware-derived output must stay under a private/ directory")
    dest.mkdir(parents=True, exist_ok=True)
    stem = dest / f"{args.address:08x}-{args.address + args.length:08x}"
    region = data[offset:offset + args.length]
    asm = ".syntax unified\n.arm\n.fpu neon\n.text\n"
    asm += "".join(f".inst 0x{word:08x}\n" for word, in struct.iter_unpack("<I", region))
    stem.with_suffix(".S").write_text(asm)
    obj = stem.with_suffix(".o")
    subprocess.run(["clang", "-target", "armv7-none-eabi", "-c",
                    str(stem.with_suffix(".S")), "-o", str(obj)], check=True)
    # Relocatable ELF32: give the executable section its actual firmware VA.
    # Using .inst avoids LLVM's ARM data-mapping symbols for .incbin payloads.
    elf = bytearray(obj.read_bytes())
    if elf[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", elf, 18)[0] != 40:
        raise ValueError("compiler did not produce little-endian ELF32 ARM")
    shoff = struct.unpack_from("<I", elf, 32)[0]
    shsize, shcount = struct.unpack_from("<HH", elf, 46)
    changed = 0
    for index in range(shcount):
        at = shoff + index * shsize
        kind, flags = struct.unpack_from("<II", elf, at + 4)
        if kind == 1 and flags & 4:
            file_at, file_size = struct.unpack_from("<II", elf, at + 16)
            if elf[file_at:file_at + file_size] != region:
                raise ValueError("executable bytes differ from the selected firmware range")
            struct.pack_into("<I", elf, at + 12, args.address)
            changed += 1
    if changed != 1:
        raise ValueError("expected exactly one executable section")
    obj.write_bytes(elf)
    result = subprocess.run(["objdump", "-d", "--triple=armv7-none-eabi",
                             "--mattr=+hwdiv-arm", str(obj)],
                            capture_output=True, text=True, check=True)
    stem.with_suffix(".txt").write_text(result.stdout)
    receipt = dict(image_sha256=MAIN_SHA256, address=hex(args.address),
                   length=args.length, range_sha256=hashlib.sha256(region).hexdigest(),
                   executable_bytes_verified=True, disassembly=str(stem.with_suffix(".txt")))
    stem.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
