"""Makes a compressed Mac disk image on Linux, where hdiutil does not exist. On a Mac, build.py uses hdiutil."""
import lzma
import plistlib
import struct
import subprocess
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

SECTOR, CHUNK = 512, 2048  # sectors per compressed piece: 1 MB


def _checksum(crc: int) -> bytes:
    return struct.pack(">II", 2, 32) + struct.pack(">I", crc) + bytes(124)


def compress(raw: Path, out: Path) -> None:
    """Writes the disk in `raw` as a ULMO image (macOS 10.15 and later): LZMA pieces, a table of where they are, and a trailer."""
    sectors = raw.stat().st_size // SECTOR
    runs, crc_raw, crc_data, at = [], 0, 0, 0
    with raw.open("rb") as src, out.open("wb") as dst, ThreadPoolExecutor() as pool:
        def pieces():
            while block := src.read(CHUNK * SECTOR):
                yield block

        def pack(block):
            return block, lzma.compress(block, preset=6)

        first, waiting, more = 0, [], pieces()
        while True:
            while len(waiting) < 32 and (block := next(more, None)) is not None:
                waiting.append(pool.submit(pack, block))
            if not waiting:
                break
            block, packed = waiting.pop(0).result()
            kind, data = (0x80000008, packed) if len(packed) < len(block) else (1, block)
            dst.write(data)
            count = len(block) // SECTOR
            runs.append(struct.pack(">IIQQQQ", kind, 0, first, count, at, len(data)))
            crc_raw, crc_data = zlib.crc32(block, crc_raw), zlib.crc32(data, crc_data)
            first, at = first + count, at + len(data)
        runs.append(struct.pack(">IIQQQQ", 0xFFFFFFFF, 0, first, 0, at, 0))
        table = (b"mish" + struct.pack(">IQQQII", 1, 0, sectors, 0, CHUNK + 8, 0) + bytes(24)
                 + _checksum(crc_raw) + struct.pack(">I", len(runs)) + b"".join(runs))
        plist = plistlib.dumps({"resource-fork": {"blkx": [
            {"Attributes": "0x0050", "CFName": "whole disk", "Data": table, "ID": "-1", "Name": "whole disk"}], "plst": []}})
        dst.write(plist)
        # The master checksum covers the checksums of the tables, of which there is one.
        master = zlib.crc32(struct.pack(">I", crc_raw))
        koly = (b"koly" + struct.pack(">IIIQQQQQII", 4, 512, 1, 0, 0, at, 0, 0, 1, 1) + uuid4().bytes + _checksum(crc_data)
                + struct.pack(">QQ", at, len(plist)) + bytes(120) + _checksum(master) + struct.pack(">IQ", 1, sectors) + bytes(12))
        assert len(koly) == 512
        dst.write(koly)


def unpack(image: Path, raw: Path) -> None:
    """The disk inside an image made by compress, whose checksum has to be right."""
    with image.open("rb") as src, raw.open("wb") as dst:
        src.seek(-512, 2)
        at, size = struct.unpack_from(">QQ", src.read(512), 216)
        src.seek(at)
        table = plistlib.loads(src.read(size))["resource-fork"]["blkx"][0]["Data"]
        crc = 0
        for i in range(struct.unpack_from(">I", table, 200)[0]):
            kind, _, _, _, at, size = struct.unpack_from(">IIQQQQ", table, 204 + 40 * i)
            if kind != 0xFFFFFFFF:
                src.seek(at)
                block = src.read(size) if kind == 1 else lzma.decompress(src.read(size))
                crc = zlib.crc32(block, crc)
                dst.write(block)
        if crc != struct.unpack_from(">I", table, 72)[0]:
            raise ValueError(f"{image.name} is damaged")


def clear_unknown_types(raw: Path) -> int:
    """xorriso marks every file with the type "????". macOS shows that as extra Finder information, which a signed app
    may not have. This walks the catalog of the Mac (HFS+) side of the disk and clears it. Links have a type of their
    own, which stays."""
    with raw.open("r+b") as f:
        def read(at, form):
            f.seek(at)
            return struct.unpack(form, f.read(struct.calcsize(form)))

        parts = [read(SECTOR * i, ">2s6xI36x32s") for i in range(1, 8)]
        base = next(SECTOR * start for mark, start, kind in parts if mark == b"PM" and kind.startswith(b"Apple_HFS\0"))
        assert read(base + 1024, ">2s")[0] in (b"H+", b"HX"), "no HFS+ side on this disk"
        block = read(base + 1024 + 40, ">I")[0]
        size = read(base + 1024 + 272, ">Q")[0]
        extents = read(base + 1024 + 272 + 16, ">16I")
        catalog = bytearray()
        for start, count in zip(extents[::2], extents[1::2]):
            f.seek(base + start * block)
            catalog += f.read(count * block)
        assert len(catalog) >= size, "the catalog is in more than eight pieces"
        node, cleared = struct.unpack_from(">H", catalog, 14 + 18)[0], 0
        for at in range(0, size, node):
            kind, _, records = struct.unpack_from(">bBH", catalog, at + 8)
            if kind != -1:  # only leaves hold files
                continue
            for i in range(records):
                key = at + struct.unpack_from(">H", catalog, at + node - 2 * (i + 1))[0]
                record = key + 2 + struct.unpack_from(">H", catalog, key)[0]
                if struct.unpack_from(">H", catalog, record)[0] == 2 and catalog[record + 48:record + 56] == b"????????":
                    catalog[record + 48:record + 56] = bytes(8)
                    cleared += 1
        done = 0
        for start, count in zip(extents[::2], extents[1::2]):
            f.seek(base + start * block)
            f.write(catalog[done:done + count * block])
            done += count * block
    return cleared


def make(folder: Path, name: str, out: Path) -> None:
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        raw = Path(tmp) / "disk.raw"
        subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-R", "-hfsplus", "-V", name, "-o", raw, folder], check=True)
        with raw.open("r+b") as f:
            f.truncate(-(-raw.stat().st_size // SECTOR) * SECTOR)
        files = sum(1 for f in folder.rglob("*") if f.is_file() and not f.is_symlink())
        assert clear_unknown_types(raw) == files, "not every file was found in the catalog"
        compress(raw, out)
