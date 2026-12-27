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
            {"Attributes": "0x0050", "CFName": "whole disk", "Data": table, "ID": "0", "Name": "whole disk"}], "plst": []}})
        dst.write(plist)
        # The master checksum covers the checksums of the tables, of which there is one.
        master = zlib.crc32(struct.pack(">I", crc_raw))
        koly = (b"koly" + struct.pack(">IIIQQQQQII", 4, 512, 1, 0, 0, at, 0, 0, 1, 1) + uuid4().bytes + _checksum(crc_data)
                + struct.pack(">QQ", at, len(plist)) + bytes(120) + _checksum(master) + struct.pack(">IQ", 1, sectors) + bytes(12))
        assert len(koly) == 512
        dst.write(koly)


def make(folder: Path, name: str, out: Path) -> None:
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        raw = Path(tmp) / "disk.raw"
        subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-R", "-hfsplus", "-V", name, "-o", raw, folder], check=True)
        with raw.open("r+b") as f:
            f.truncate(-(-raw.stat().st_size // SECTOR) * SECTOR)
        compress(raw, out)
