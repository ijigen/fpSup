#!/usr/bin/env python3
"""Read CinemaDNG metadata and storage sizes without modifying a clip.

Inspects the main TIFF IFD, image segment bounds and JPEG SOF markers.
Does not decode pixels or prove frame integrity, visual quality or stop cause.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import statistics
import struct
import xml.etree.ElementTree as ET

TAGS = {256, 257, 258, 259, 273, 279, 305, 322, 323, 324, 325,
        50719, 50720, 51044}
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


def inspect(path, check_jpeg=True):
    size = path.stat().st_size
    with path.open("rb") as f:
        header_cache = f.read(min(size, 65536))
        def read(at, count):
            if at < 0 or count < 0 or at + count > size:
                raise ValueError(f"{path.name}: TIFF read outside file")
            if at + count <= len(header_cache):
                return header_cache[at:at + count]
            f.seek(at)
            value = f.read(count)
            if len(value) != count:
                raise ValueError(f"{path.name}: short read")
            return value

        head = read(0, 8)
        if head[:2] not in (b"II", b"MM"):
            raise ValueError(f"{path.name}: not TIFF")
        endian = "<" if head[:2] == b"II" else ">"
        if struct.unpack(endian + "H", head[2:4])[0] != 42:
            raise ValueError("only classic TIFF is supported")
        offset = struct.unpack(endian + "I", head[4:])[0]
        count = struct.unpack(endian + "H", read(offset, 2))[0]
        if count > 4096:
            raise ValueError("excessive IFD entry count")
        entries = read(offset + 2, count * 12)
        tags = {}
        for at in range(0, len(entries), 12):
            row = entries[at:at + 12]
            tag, kind, n = struct.unpack(endian + "HHI", row[:8])
            if tag not in TAGS:
                continue
            length = SIZES[kind] * n
            if length > 1024 * 1024:
                raise ValueError("excessive metadata field")
            raw = row[8:8 + length] if length <= 4 else read(
                struct.unpack(endian + "I", row[8:])[0], length)
            if kind == 2:
                value = raw.rstrip(b"\0 ").decode("utf-8", "replace")
            elif kind in (3, 4, 9):
                value = list(struct.unpack(endian + {3: "H", 4: "I", 9: "i"}[kind] * n, raw))
            elif kind in (5, 10):
                value = list(struct.unpack(endian + ("I" if kind == 5 else "i") * (2 * n), raw))
            else:
                value = list(raw)
            tags[tag] = value

        compression = tags[259][0]
        offsets = tags.get(324, tags.get(273, []))
        lengths = tags.get(325, tags.get(279, []))
        if not offsets or len(offsets) != len(lengths):
            raise ValueError("missing/mismatched image segment arrays")
        sof3 = 0
        for at, length in zip(offsets, lengths):
            if at < 8 or length <= 0 or at + length > size:
                raise ValueError(f"{path.name}: image segment outside file")
            if compression == 7 and check_jpeg:
                # Parse JPEG marker headers up to SOF or SOS; no pixel decode.
                prefix = read(at, min(length, 4096))
                if prefix[:2] != b"\xff\xd8":
                    raise ValueError(f"{path.name}: missing JPEG SOI")
                pos = 2
                while pos + 4 <= len(prefix):
                    if prefix[pos] != 255:
                        break
                    marker = prefix[pos + 1]
                    if marker == 0xC3:
                        sof3 += 1
                        break
                    if marker in (0xDA, 0xD9):
                        break
                    marker_len = int.from_bytes(prefix[pos + 2:pos + 4], "big")
                    if marker_len < 2:
                        raise ValueError("invalid JPEG segment length")
                    pos += 2 + marker_len
        match = re.search(r"_(\d+)\.dng$", path.name, re.I)
        return dict(name=path.name, number=int(match.group(1)) if match else None,
                    bytes=size, width=tags[256][0], height=tags[257][0],
                    bits=tags[258], compression=compression,
                    crop=tags.get(50720), crop_origin=tags.get(50719),
                    frame_rate=tags.get(51044), software=tags.get(305),
                    segments=len(offsets), image_payload_bytes=sum(lengths),
                    jpeg_sof3_segments=sof3 if check_jpeg else None, segment_bounds_valid=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("--headers-only", action="store_true",
                        help="check TIFF metadata and segment bounds without reading JPEG tile headers")
    parser.add_argument("--summary-only", action="store_true",
                        help="omit individual frame records from JSON output")
    args = parser.parse_args()
    paths = sorted(p for p in args.clip.iterdir() if p.suffix.lower() == ".dng")
    if not paths:
        parser.error("no DNG files")
    rows = [inspect(p, check_jpeg=not args.headers_only) for p in paths]
    numbers = [r["number"] for r in rows]
    raw = [r for r in rows if r["compression"] == 1]
    compressed = [r for r in rows if r["compression"] == 7]
    actual = sum(r["bytes"] for r in rows)
    rate = rows[0]["frame_rate"]
    formats = Counter(json.dumps({k: r[k] for k in (
        "width", "height", "bits", "crop", "crop_origin", "frame_rate", "software")},
        sort_keys=True) for r in rows)
    summary = dict(clip=str(args.clip.resolve()), frames=len(rows),
                   contiguous_numbers=numbers == list(range(1, len(rows) + 1)),
                   compression_counts=dict(Counter(r["compression"] for r in rows)),
                   first_frame=rows[0], formats=[dict(metadata=json.loads(k), frames=v)
                                              for k, v in formats.items()],
                   actual_dng_bytes=actual,
                   duration_from_tag_seconds=len(rows) * rate[1] / rate[0] if rate else None,
                   compressed_segment_count=sum(r["segments"] for r in compressed),
                   jpeg_sof3_segment_count=None if args.headers_only else sum(r["jpeg_sof3_segments"] for r in compressed),
                   all_segment_bounds_valid=all(r["segment_bounds_valid"] for r in rows))
    if compressed:
        sizes = [r["bytes"] for r in compressed]
        summary["compressed_file_bytes"] = dict(min=min(sizes), max=max(sizes), mean=statistics.mean(sizes))
    if raw:
        equivalent = raw[0]["bytes"] * len(rows)
        summary.update(raw_reference_bytes=raw[0]["bytes"], equivalent_raw_dng_bytes=equivalent,
                       file_size_ratio=equivalent / actual)
    xmp = args.clip / "SPP_metadata.xmp"
    if xmp.exists():
        node = ET.fromstring(xmp.read_bytes()).find(".//{http://ns.sigma.com/sigma-photo-pro/1.0/}TotalSize")
        if node is not None:
            value = int(node.text)
            summary["xmp_total_size_value"] = value
            summary["xmp_value_times_1024_equals_equivalent_raw_bytes"] = bool(
                raw and value * 1024 == summary["equivalent_raw_dng_bytes"])
    result = dict(summary=summary)
    if not args.summary_only:
        result["frames"] = rows
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
