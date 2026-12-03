"""Read-only Kishi 02.02.00.00 evidence checks and offline model comparisons."""
import argparse
from collections import deque
import hashlib
import json
import math
from pathlib import Path
import struct
import wave

BASE = 0x8000
HEX_HASH = "e1d440a03cef8668aa465f900a95bba5666e32c5a9a47acbeeebd3b7487a3619"
BIN_HASH = "39c7ffc164f4e1bc5596ded5d53830b88da4dec7a572bfe936f1a8f21459bdb3"
RATE = 4000
ANALYSIS = 128
WINDOW = [0.5 - 0.5 * math.cos(math.tau * n / (ANALYSIS - 1)) for n in range(ANALYSIS)]


def checked_image(path):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != HEX_HASH:
        raise ValueError("The Intel HEX does not match the observed official image")
    data = bytearray()
    base = 0
    ended = False
    for line in payload.splitlines():
        if ended or not line.startswith(b":"):
            raise ValueError("Invalid Intel HEX record order")
        record = bytes.fromhex(line[1:].decode("ascii"))
        length, address, kind = struct.unpack_from(">BHB", record)
        chunk = record[4:-1]
        if length != len(chunk) or sum(record) % 256:
            raise ValueError(f"Bad Intel HEX checksum at {address:x}")
        if kind == 0 and base + address == BASE + len(data):
            data.extend(chunk)
        elif kind == 4 and len(chunk) == 2:
            base = int.from_bytes(chunk, "big") << 16
        elif kind == 1 and not chunk:
            ended = True
        elif kind != 5:
            raise ValueError(f"Unexpected record type/address {kind}/{base + address:x}")
    if not ended or hashlib.sha256(data).hexdigest() != BIN_HASH:
        raise ValueError("Decoded flash image hash mismatch")
    return data


def at(fmt, data, address):
    return struct.unpack_from("<" + fmt, data, address - BASE)


def evidence(data, disassemble):
    print("Vectors:", [hex(word) for word in at("2I", data, BASE)])
    for address, fmt in ((0x15E80, "f"), (0x15E78, "d"), (0x1D66C, "5f"), (0x1D680, "5f"),
                         (0x1BEC4, "13B"), (0x1D784, "8B")):
        print(f"{address:#07x}", at(fmt, data, address))
    if not disassemble:
        return
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
    engine = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    for start, end in ((0x8214, 0x8220), (0x12EDC, 0x12EF8), (0x15B18, 0x15B56),
                       (0x15B78, 0x15B9A), (0x15DC6, 0x15DF2), (0x162C4, 0x162FC),
                       (0x1838C, 0x183AC)):
        for instruction in engine.disasm(bytes(data[start-BASE:end-BASE]), start):
            print(f"{instruction.address:05x} {instruction.mnemonic:9} {instruction.op_str}")


def packet_pcm(path, transparent=False):
    payload = path.read_bytes()
    if len(payload) % 64:
        raise ValueError(f"Incomplete report in {path}")
    packets = range(0, len(payload), 64)
    if not transparent:
        packets = packets[1:-3]  # USB session start and stop silence
    return [frame for offset in packets for frame in struct.iter_unpack("<hh", payload[offset+10:offset+58])]


def stock_pcm(path):
    with wave.open(str(path)) as reader:
        if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (2, 2, RATE):
            raise ValueError("Expected the 4 kHz stereo PCM16 Cortex estimate")
        return list(struct.iter_unpack("<hh", reader.readframes(reader.getnframes())))


def bins(values):
    data = [complex(value * WINDOW[i]) for i, value in enumerate(values)]
    j = 0
    for i in range(1, ANALYSIS):
        bit = ANALYSIS >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            data[i], data[j] = data[j], data[i]
    span = 2
    while span <= ANALYSIS:
        for index in range(span // 2):
            angle = -math.tau * index / span
            weight = complex(math.cos(angle), math.sin(angle))
            for base in range(index, ANALYSIS, span):
                a, b = data[base], weight * data[base+span//2]
                data[base], data[base+span//2] = a + b, a - b
        span *= 2
    return [abs(value) * (2 / sum(WINDOW)) for value in data[:ANALYSIS // 2]]


def command(envelope, gain, consecutive, spectral):
    consecutive = consecutive + 1 if int(envelope[0] * gain) >= 61 else 0
    attenuation = 0.125 if spectral else 0.75 if consecutive > 14 else 1.0
    return [max(-127, min(127, int(value * gain * attenuation))) for value in envelope], consecutive


def model(words, coefficients, sensitivity, attenuate_spectrum):
    b0, b1, b2, a1, a2 = coefficients
    x1 = x2 = y1 = y2 = 0.0
    filtered = []
    for word in words:
        x = word * (1 / 32768) * 0.95
        y = b0 * x + b1 * x1 + b2 * x2 + a1 * y1 + a2 * y2
        filtered.append(y)
        x1, x2, y1, y2 = x, x1, y, y1

    # Each 20 ms output window has a 128-sample analysis frame in this proxy.
    # Selection constants below characterize the proxy, not the firmware.
    output = []
    gain = sensitivity / 100 * 1.2 * 64
    consecutive = 0
    spectrum_windows = 0
    sustained_windows = 0
    prior = 0.0
    for start in range(0, len(filtered), 80):
        portion = filtered[max(0, start-48):start+80]
        portion = [0] * max(0, 48-start) + portion
        portion += [0] * (ANALYSIS-len(portion))
        magnitudes = bins(portion)
        dominant = max(range(1, len(magnitudes)), key=magnitudes.__getitem__)
        peak = max(map(abs, portion[-80:]), default=0)
        transient = peak > prior * 1.8 and peak > magnitudes[dominant] * 1.4
        prior = peak
        height = peak if transient else magnitudes[dominant]
        envelope = [height] * 80 if transient else [height] * 60 + [height * 0.5] * 10 + [-height * 0.25] * 10
        damp = attenuate_spectrum and not transient
        block, consecutive = command(envelope, gain, consecutive, damp)
        spectrum_windows += damp
        sustained_windows += consecutive > 14 and not damp
        output.extend(block)
    return output[:len(words)], spectrum_windows, sustained_windows


def rms(values):
    return math.sqrt(sum(x*x for x in values) / len(values)) if values else 0.0


def cosine(a, b):
    aa, bb = sum(x*x for x in a), sum(y*y for y in b)
    return sum(x*y for x, y in zip(a, b)) / math.sqrt(aa*bb) if aa and bb else None


def metrics(values, reference, saturation, active):
    length = min(len(values), len(reference))
    left, right = values[:length], reference[:length]
    rolling = deque()
    energy = maximum = 0
    run = longest = 0
    for value in left:
        square = value * value
        energy += square
        rolling.append(square)
        if len(rolling) > RATE // 10:
            energy -= rolling.popleft()
        maximum = max(maximum, energy)
        run = run + 1 if abs(value) >= saturation else 0
        longest = max(longest, run)
    envelope = [rms(left[i:i+40]) for i in range(0, length, 40)]
    ref_envelope = [rms(right[i:i+40]) for i in range(0, length, 40)]
    return dict(peak=max(map(abs, left)), rms=rms(left), rms_during_effect=rms([v for i, v in enumerate(left) if active[i]]),
                max_rms_100ms=math.sqrt(maximum / (RATE // 10)), saturated_words=sum(abs(x) >= saturation for x in left),
                longest_saturation_ms=longest * 1000 / RATE, waveform_cosine=cosine(left, right),
                envelope_10ms_cosine=cosine(envelope, ref_envelope))


def compare(prefix, stock, coefficients, sensitivity, scale):
    names = ("CortexRate", "CortexConfig", "CortexNoPeak", "CortexNoRms", "CortexNoLimits", "Transparent4k")
    signals = {name: packet_pcm(Path(f"{prefix}-{name}.csv.usb.bin"), name == "Transparent4k") for name in names}
    signals["StockCortexEstimate"] = stock_pcm(stock)
    signals["IndependentFixedScale"] = [
        tuple(max(-32768, min(32767, round(value * multiplier))) for value, multiplier in zip(frame, scale))
        for frame in signals["Transparent4k"]
    ]
    reference = signals["Transparent4k"]
    result = {}
    for grip, ref in enumerate(zip(*reference)):
        active = [False] * len(ref)
        for i in range(0, len(ref), 40):
            active[i:i+40] = [max(map(abs, ref[i:i+40])) >= 1000] * len(ref[i:i+40])
        ref_command, _, _ = model(ref, coefficients, sensitivity, False)
        for name, frames in signals.items():
            channel = [frame[grip] for frame in frames]
            low, spectral_blocks, _ = model(channel, coefficients, sensitivity, True)
            high, _, sustained_blocks = model(channel, coefficients, sensitivity, False)
            result.setdefault(name, []).append(dict(
                pcm=metrics(channel, ref, 32767, active), estimated_rtp=metrics(high, ref_command, 127, active),
                spectrum_attenuation_scenario_rms=rms(low), spectral_blocks_in_scenario=spectral_blocks,
                sustained_blocks=sustained_blocks))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hex", type=Path)
    parser.add_argument("--disassemble", action="store_true")
    parser.add_argument("--compare", action="append", nargs=2, metavar=("REPLAY_PREFIX", "STOCK_WAV"), default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sensitivity", type=int, choices=range(1, 101), default=66)
    parser.add_argument("--grip-scale", type=float, nargs=2, default=(1.0, 1.0))
    args = parser.parse_args()
    data = checked_image(args.hex)
    evidence(data, args.disassemble)
    assert command([1.0] * 80, 200, 13, False)[0][0] == 127
    assert command([1.0] * 80, 100, 14, False)[0][0] == 75
    assert command([1.0] * 80, 100, 14, True)[0][0] == 12
    assert command([-1.0] * 80, 200, 0, False)[0][0] == -127
    if args.compare:
        output = {Path(prefix).name: compare(prefix, Path(stock), at("5f", data, 0x1D680),
                                             args.sensitivity, args.grip_scale) for prefix, stock in args.compare}
        report = json.dumps(output, indent=2)
        if args.output:
            args.output.write_text(report + "\n", encoding="utf-8")
        else:
            print(report)


if __name__ == "__main__":
    main()
