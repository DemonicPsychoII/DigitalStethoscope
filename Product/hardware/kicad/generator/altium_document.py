"""Reads the board origin and the component placement of an Altium PcbDoc without Altium Designer.

A PcbDoc is a Compound File Binary file (Microsoft, "[MS-CFB]: Compound File Binary File Format", Open
Specifications, https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-cfb/, accessed 2026-12-04). Its storage
"Board6" holds the board record with ORIGINX and ORIGINY, and "Components6" one record per component with
X, Y, ROTATION, LAYER and SOURCEDESIGNATOR. Each record is a 32-bit length followed by "|KEY=VALUE|..." text.
The file is only read.
"""

from __future__ import annotations

import dataclasses
import pathlib
import struct

FREE_SECTOR = 0xFFFFFFFF
END_OF_CHAIN = 0xFFFFFFFE
MIL_IN_NANOMETRES = 25400


@dataclasses.dataclass(frozen=True)
class Placement:
    reference: str
    x: int  # nm from the board origin, Altium's axes (y up)
    y: int
    rotation: float  # degrees
    bottom: bool


class CompoundFile:
    def __init__(self, path: pathlib.Path):
        self.data = path.read_bytes()
        if self.data[:8] != bytes.fromhex("D0CF11E0A1B11AE1"):
            raise ValueError(f"{path} is not a compound file")
        self.sector_size = 1 << struct.unpack_from("<H", self.data, 0x1E)[0]
        self.mini_sector_size = 1 << struct.unpack_from("<H", self.data, 0x20)[0]
        directory_start, = struct.unpack_from("<I", self.data, 0x30)
        self.mini_cutoff, mini_fat_start = struct.unpack_from("<II", self.data, 0x38)
        difat_start, difat_count = struct.unpack_from("<II", self.data, 0x44)
        fat_sectors = [sector for sector in struct.unpack_from("<109I", self.data, 0x4C) if sector != FREE_SECTOR]
        per_sector = self.sector_size // 4
        sector = difat_start
        for _ in range(difat_count):
            entries = struct.unpack_from(f"<{per_sector}I", self.data, self.offset(sector))
            fat_sectors += [entry for entry in entries[:-1] if entry != FREE_SECTOR]
            sector = entries[-1]
        self.fat = []
        for fat_sector in fat_sectors:
            self.fat += struct.unpack_from(f"<{per_sector}I", self.data, self.offset(fat_sector))
        directory = self.chain(directory_start)
        self.entries = []
        for index in range(len(directory) // 128):
            entry = directory[index * 128:(index + 1) * 128]
            name_length, kind = struct.unpack_from("<HB", entry, 64)
            left, right, child = struct.unpack_from("<III", entry, 68)
            start, size = struct.unpack_from("<IQ", entry, 116)
            name = entry[:max(0, name_length - 2)].decode("utf-16-le")
            self.entries.append((name, kind, left, right, child, start, size))
        root = self.entries[0]
        self.mini_stream = self.chain(root[5])[:root[6]]
        self.mini_fat = list(struct.unpack(f"<{len(self.chain(mini_fat_start)) // 4}I", self.chain(mini_fat_start))) \
            if mini_fat_start not in (FREE_SECTOR, END_OF_CHAIN) else []

    def offset(self, sector: int) -> int:
        return (sector + 1) * self.sector_size

    def chain(self, sector: int) -> bytes:
        parts = []
        while sector not in (FREE_SECTOR, END_OF_CHAIN):
            parts.append(self.data[self.offset(sector):self.offset(sector) + self.sector_size])
            sector = self.fat[sector]
        return b"".join(parts)

    def children(self, index: int) -> dict[str, int]:
        """Entries below a storage, by name; the directory keeps siblings in a tree of left and right links."""
        found = {}
        pending = [self.entries[index][4]]
        while pending:
            current = pending.pop()
            if current == FREE_SECTOR:
                continue
            name, _kind, left, right, _child, _start, _size = self.entries[current]
            found[name] = current
            pending += [left, right]
        return found

    def stream(self, *path: str) -> bytes:
        index = 0
        for name in path:
            index = self.children(index)[name]
        _name, _kind, _left, _right, _child, start, size = self.entries[index]
        if size >= self.mini_cutoff:
            return self.chain(start)[:size]
        parts = []
        sector = start
        while sector not in (FREE_SECTOR, END_OF_CHAIN):
            parts.append(self.mini_stream[sector * self.mini_sector_size:(sector + 1) * self.mini_sector_size])
            sector = self.mini_fat[sector]
        return b"".join(parts)[:size]


def records(stream: bytes) -> list[dict[str, str]]:
    found = []
    position = 0
    while position + 4 <= len(stream):
        length, = struct.unpack_from("<I", stream, position)
        text = stream[position + 4:position + 4 + length].rstrip(b"\0").decode("cp1252", errors="replace")
        position += 4 + length
        found.append({key.upper(): value for key, _, value in (field.partition("=") for field in text.split("|") if "=" in field)})
    return found


def nanometres(value: str) -> int:
    return round(float(value.removesuffix("mil")) * MIL_IN_NANOMETRES)


def placements(document: pathlib.Path) -> dict[str, Placement]:
    """Component placement by designator, relative to the board origin."""
    compound = CompoundFile(document)
    board = records(compound.stream("Board6", "Data"))[0]
    origin_x, origin_y = nanometres(board["ORIGINX"]), nanometres(board["ORIGINY"])
    found = {}
    for record in records(compound.stream("Components6", "Data")):
        reference = record.get("SOURCEDESIGNATOR", "")
        found[reference] = Placement(reference, nanometres(record["X"]) - origin_x, nanometres(record["Y"]) - origin_y,
                                     float(record.get("ROTATION", "0")) % 360, record.get("LAYER", "TOP").upper() == "BOTTOM")
    return found
