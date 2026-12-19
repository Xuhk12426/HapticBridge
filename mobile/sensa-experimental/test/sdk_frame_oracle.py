#!/usr/bin/env python3
"""Reproduce the vendor payload fixture from the pinned official ARM64 HAR library.

Only the frame encoder and bit writer execute in emulation. The test supplies
synthetic actuator state and intercepts lookup and memory allocation. No USB,
firmware, Android system calls, proprietary service, or SDK files are bundled.
"""
import argparse
import hashlib
import io
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP,
                                 UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X8)

LIBRARY_SHA256 = "30da9c5aa873353afdc8a8d31e8bb69691dc218955a8bfb06732748736d4c9c6"
REFERENCE = "153c49e24f12789be8df46fa37d1ffabfd5feaff56f9802fffffffffffffdf46fa37d1be8e7803c01e00f01fcc0900"
BASE = 0x10000
STOP = BASE + 0x150000
STACK = BASE + 0x16fff0


def vector(address, byte_length):
    return struct.pack("<QQQ", address, address + byte_length, address + byte_length)


class Oracle:
    def __init__(self, image):
        if hashlib.sha256(image).hexdigest() != LIBRARY_SHA256:
            raise ValueError("Expected the pinned Unity CoreSDK ARM64 HAR library")
        self.vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.vm.mem_map(BASE, 0x300000)
        elf = ELFFile(io.BytesIO(image))
        for segment in elf.iter_segments(type="PT_LOAD"):
            self.vm.mem_write(BASE + segment["p_vaddr"], segment.data())
        self.heap = BASE + 0x170000
        self.symbols = {}
        for entry in elf.get_section_by_name(".dynsym").iter_symbols():
            if entry["st_value"]:
                self.symbols[entry.name] = BASE + entry["st_value"]
        self.bodies = {}
        self.vm.hook_add(UC_HOOK_CODE, self.plt, begin=BASE + 0x1098f0, end=BASE + 0x10b640)

    def alloc(self, length):
        address = self.heap
        self.heap += max((length + 15) // 16, 1) * 16
        if self.heap > BASE + 0x2f0000:
            raise ValueError("Offline fixture heap exhausted")
        return address

    def store(self, data):
        address = self.alloc(len(data))
        if data:
            self.vm.mem_write(address, data)
        return address

    def actuator(self, grip, amplitudes, frequencies, impacts):
        components = b""
        for values in (amplitudes, frequencies, impacts):
            packed = struct.pack(f"<{len(values)}d", *values)
            components += vector(self.store(packed), len(packed))
        data = bytearray(0x80)
        data[:24] = vector(self.store(components), len(components))
        struct.pack_into("<ii", data, 0x20, 30, 400)
        struct.pack_into("<i?3xii", data, 0x40, 4, True, 3, 2)
        struct.pack_into("<d", data, 0x70, .01)
        arrangement = self.store(vector(self.store(bytes(data)), len(data)))
        self.bodies[grip] = self.store(bytes(8) + vector(arrangement, 24))

    def plt(self, vm, address, size, _):
        relative = address - BASE
        r0, r1, r2 = (vm.reg_read(r) for r in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        if relative == 0x10a2d0:  # HumanAvatar::GetBodypart
            vm.reg_write(UC_ARM64_REG_X0, self.bodies[r2])
        elif relative == 0x109900:  # operator new
            vm.reg_write(UC_ARM64_REG_X0, self.alloc(r0))
        elif relative == 0x109910:  # memcpy
            vm.mem_write(r0, bytes(vm.mem_read(r1, r2)))
        elif relative == 0x10b630:  # Call the actual in-image bit writer.
            vm.reg_write(UC_ARM64_REG_PC, self.symbols["_ZN21BitStreamInterhaptics7addBitsEhi"])
            return
        elif relative != 0x1098f0:  # operator delete does not recycle the bounded fixture heap.
            raise ValueError(f"Unexpected native call at {relative:#x}")
        vm.reg_write(UC_ARM64_REG_PC, vm.reg_read(UC_ARM64_REG_LR))

    def render(self):
        ids = struct.pack("<ii", 216, 116)
        output = self.alloc(24)
        symbol, = [p for name, p in self.symbols.items() if name.startswith("_ZN21BitStreamInterhaptics12GetBitstreamE")]
        self.vm.reg_write(UC_ARM64_REG_X0, self.store(vector(self.store(ids), len(ids))))
        self.vm.reg_write(UC_ARM64_REG_X1, 0)
        self.vm.reg_write(UC_ARM64_REG_X8, output)
        self.vm.reg_write(UC_ARM64_REG_SP, STACK)
        self.vm.reg_write(UC_ARM64_REG_LR, STOP)
        self.vm.emu_start(symbol, STOP, count=20_000)
        if self.vm.reg_read(UC_ARM64_REG_PC) != STOP:
            raise ValueError("Native fixture did not return")
        first, last, _ = struct.unpack("<QQQ", self.vm.mem_read(output, 24))
        return bytes(self.vm.mem_read(first, last - first))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    oracle = Oracle(args.library.read_bytes())
    # The newer event is present in the fixture. The vendor writer emits only the first.
    oracle.actuator(216, [.25, .5, 1] * 4, [59, 132, 280] * 4, [.001, .5, 0, 0, .008, 1, 0, 0])
    oracle.actuator(116, [1, .5, .25] * 4, [400, 132, 30] * 4, [.009, 1, 0, 0])
    output = oracle.render().hex()
    if output != REFERENCE:
        raise SystemExit(f"Unexpected vendor payload {output}")
    # Additional three-band fixtures exercise low levels and the encoded rails.
    for left, left_hz, right, right_hz, expected in (
        ([.1, .2, .3], [40, 100, 190], [.2, .1, .4], [55, 120, 240],
         "151818c0c6063039860c3061830c526c93649b24daf98029820c10608304463c31e18f0c7acc86643321991fcc0900"),
        ([1, 1, 1], [400, 400, 400], [0, 0, 0], [30, 30, 30],
         "15fffffffffffffffffffffffffffffffffffffffef98028000000000000400000000000020000000000001fcc0900"),
    ):
        case = Oracle(args.library.read_bytes())
        case.actuator(216, left * 4, left_hz * 4, [.001, .5, 0, 0])
        case.actuator(116, right * 4, right_hz * 4, [.009, 1, 0, 0])
        if case.render().hex() != expected:
            raise SystemExit("Additional vendor payload mismatch")
    print(output)


if __name__ == "__main__":
    main()
