"""Check a B117P3-T image against its ELF, resolved pin map and target-specific configuration."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import struct

from elftools.elf.elffile import ELFFile
from esptool import elf2image
import yaml

SUITE = Path(__file__).resolve().parent
ZEPHYR = "357467a011cd2557a1a3f0b4be83d817c4addc9b"
FLASH = 16 * 1024 * 1024
PSRAM = 8 * 1024 * 1024
PARTITIONS = {
    "slot0_partition": (0, 0xE80000),
    "storage_partition": (0xE80000, 0x30000),
    "server_profile_partition": (0xF00000, 0x30000),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return path.read_text(encoding="utf-8-sig")


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check_configuration(directory: Path, instrumented: bool, diagnostics: bool):
    configuration = read(directory / "zephyr/.config")
    flags = dict(re.findall(r"^CONFIG_([A-Z0-9_]+)=(.+)$", configuration, re.M))
    required = """
        CLOCK_CONTROL_ESP32_RTC_CLK_SRC_INT_RC ESP_SIMPLE_BOOT ESPTOOLPY_FLASHSIZE_16MB ESP_SPIRAM SPIRAM_MODE_OCT
        SPIRAM_TYPE_ESPPSRAM64 WIFI_ESP32 ESP32_WIFI_AP_STA_MODE NET_IPV4
        MBEDTLS_SSL_PROTO_TLS1_3 MBEDTLS_SSL_SERVER_NAME_INDICATION MBEDTLS_HAVE_TIME_DATE
        CSPRNG_ENABLED ENTROPY_ESP32_RNG ZMS SETTINGS_ZMS SPI GPIO_PCA_SERIES I2S_ESP32
        DMA GC9X01X DISPLAY MIPI_DBI_SPI UART_CONSOLE PWM WDT_ESP32 INIT_STACKS THREAD_STACK_INFO
    """.split()
    if instrumented:
        required += ["THREAD_RUNTIME_STATS", "SCHED_THREAD_USAGE", "SCHED_THREAD_USAGE_AUTO_ENABLE"]
    forbidden = ["CLOCK_CONTROL_ESP32_RTC_CLK_SRC_EXT_CRYS", "CLOCK_CONTROL_ESP32_RTC_CLK_SRC_EXT_OSC",
                 "SHELL", "NET_IPV6", "MBEDTLS_SSL_PROTO_TLS1_2", "BT",
                 "THREAD_RUNTIME_STATS_USE_TIMING_FUNCTIONS"]
    if not instrumented:
        forbidden += ["THREAD_RUNTIME_STATS"]
    expected = {"BOARD_TARGET": '"esp32s3_devkitc/esp32s3/procpu"', "SOC": '"esp32s3"',
                "FLASH_LOAD_OFFSET": "0", "ESPTOOLPY_FLASHSIZE": '"16MB"',
                "LOG_MAX_LEVEL": "2", "SYS_CLOCK_HW_CYCLES_PER_SEC": "240000000",
                "I2S_ESP32_RX_BLOCK_COUNT": "3", "I2S_ESP32_TX_BLOCK_COUNT": "4"}
    if diagnostics:
        required = """CLOCK_CONTROL_ESP32_RTC_CLK_SRC_INT_RC ESP_SIMPLE_BOOT ESPTOOLPY_FLASHSIZE_16MB
            ESP_SPIRAM SPIRAM_MODE_OCT SPIRAM_TYPE_ESPPSRAM64 SPI GPIO_PCA_SERIES GC9X01X DISPLAY
            MIPI_DBI_SPI UART_CONSOLE PWM PRINTK""".split()
        forbidden.extend(["NETWORKING", "WIFI", "WIFI_ESP32", "I2S", "I2S_ESP32", "SETTINGS", "ZMS"])
        for name in ("I2S_ESP32_RX_BLOCK_COUNT", "I2S_ESP32_TX_BLOCK_COUNT", "LOG_MAX_LEVEL"):
            del expected[name]
    expected.update({name: "y" for name in required})
    for key, value in expected.items():
        require(flags.get(key) == value, f"CONFIG_{key} must be {value}")
    for key in forbidden:
        require(flags.get(key) != "y", f"CONFIG_{key} must be disabled")
    meta = yaml.safe_load(read(directory / "zephyr/zephyr.meta"))
    require(meta["zephyr"]["revision"] == ZEPHYR and not meta["workspace"]["dirty"], "Zephyr checkout")
    modules = {m["name"]: {"remote": m["remote"], "revision": m["revision"]} for m in meta["modules"]}
    header = read(directory / "zephyr/include/generated/zephyr/devicetree_generated.h")
    for address in ("60004000", "60004800"):
        require(re.search(r"_gpio_" + address + "_REG_IDX_0_VAL_ADDRESS 1610629120\\b", header),
                "GPIO controller base " + address)
    return {"required": expected, "disabled": forbidden, "zephyr": ZEPHYR, "modules": modules}


def check_dts(path, gpio, diagnostics):
    text = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)

    def node(label):
        start = re.search(r"^([ \t]*)" + label + r": [^{]+\{", text, re.M)
        assert start, label
        return text[start.end():].split("\n" + start[1] + "};", 1)[0]

    def property_text(parent, name):
        return re.search(r"\b" + name + r"\s*=\s*([^;]+);", parent)[1].strip()

    def pinmux(label):
        values = re.findall(r"pinmux\s*=\s*([^;]+);", node(label))
        numbers = [int(value, 16) for value in re.findall(r"0x[0-9a-f]+", " ".join(values))]
        return sorted((value & 63, (value >> 6) & 511, (value >> 15) & 511) for value in numbers)

    # GPIO matrix signal numbers from ESP32-S3's esp32s3-gpio-sigmap.h. An absent direction encodes as 511.
    for label, direction, channel, pins in [
        ("i2s0", "rx", 2, "pilot_microphone_pins"),
        ("i2s1", "tx", 5, "pilot_dac_pins"),
    ]:
        device = node(label)
        assert property_text(device, "status") == ('"disabled"' if diagnostics else '"okay"')
        assert property_text(device, "dma-names") == '"' + direction + '"'
        assert property_text(device, "dmas") == f"< &dma {channel:#x} >"
        assert property_text(device, "pinctrl-0") == f"< &{pins} >"
    assert property_text(node("dma"), "status") == '"okay"'
    assert pinmux("pilot_microphone_pins") == sorted([
        (gpio["MICROPHONE_CLOCK"], 26, 26), (gpio["MICROPHONE_WORD_SELECT"], 27, 27),
        (gpio["MICROPHONE_DATA"], 25, 511),
    ])
    assert pinmux("pilot_dac_pins") == sorted([
        (gpio["DAC_MASTER_CLOCK_MCU"], 511, 21), (gpio["DAC_BIT_CLOCK"], 28, 28),
        (gpio["DAC_WORD_CLOCK"], 29, 29), (gpio["DAC_DATA"], 511, 30),
    ])
    i2c = node("i2c0")
    assert property_text(i2c, "status") == '"okay"'
    assert property_text(i2c, "pinctrl-0") == "< &i2c0_default >"
    assert int(property_text(i2c, "clock-frequency").strip("<> "), 0) <= 400000
    assert pinmux("i2c0_default") == sorted([(gpio["I2C_DATA"], 90, 90), (gpio["I2C_CLOCK"], 89, 89)])

    def pins(name):
        bindings = re.findall(r"< &gpio(\d) (0x\w+) (0x\w+) >", property_text(text, name))
        return sorted((32 * int(port) + int(pin, 0), int(flags, 0)) for port, pin, flags in bindings)

    assert pins("pilot-dac-reset-gpios") == [(gpio["DAC_RESET"], 1)]
    driven = [pin for label in ("pilot_microphone_pins", "pilot_dac_pins") for pin, _, signal in pinmux(label)
              if signal != 511]
    assert pins("pilot-i2s-idle-gpios") == sorted((pin, 0) for pin in driven)



def check_wires(path: Path, diagnostics: bool):
    rows = table(SUITE / "Signals.csv")
    require(len(rows) == 44, "signal rows")
    gpio, expand = {}, {}
    for row in rows:
        target = gpio if row["Device"] == "U1" else expand
        target[row["Net"]] = int(row["GpioOrPort0Bit"])
    require(len(gpio) == 36 and len(expand) == 8, "pin assignments")
    check_dts(path, gpio, diagnostics)
    require([expand[k] for k in ("FILTER_BPM", "HEADPHONE_DETECT", "FUEL_GAUGE_ALERT",
            "CHARGER_FAULT", "CHARGER_STATUS", "USB_POWER_SENSE", "DISPLAY_RESET",
            "DISPLAY_CHIP_SELECT")] == list(range(8)), "expander input order")

    text = re.sub(r"/\*.*?\*/", "", read(path), flags=re.S)

    def node(label):
        start = re.search(r"^([ \t]*)(?:[a-zA-Z0-9_]+:\s+)?" + re.escape(label) +
                          r"(?:: [^{\n]+)?\s*\{", text, re.M)
        require(start, label)
        return text[start.end():].split("\n" + start[1] + "};", 1)[0]

    def prop(parent, name):
        match = re.search(r"^\s*" + re.escape(name) + r"\s*=\s*([^;]+);", parent, re.M)
        require(match, name)
        return " ".join(match[1].split())

    def numbers(value):
        return [int(x, 0) for x in re.findall(r"0x[0-9a-f]+", value)]

    def expect_numbers(parent, name, *expected):
        require(numbers(prop(node(parent), name)) == list(expected), f"{parent} {name}")

    for label in ("spi2", "i2c0", "uart0", "ledc0", "gpio0", "gpio1", "wdt0", "psram0"):
        require(prop(node(label), "status") == '"okay"', label)
    for label in ("i2c1", "spi3", "uart1"):
        require(prop(node(label), "status") == '"disabled"', label)
    expect_numbers("clock", "slow-clk-src", 0)
    expect_numbers("psram0", "size", PSRAM)
    expect_numbers("flash0", "reg", 0, FLASH)
    for name, values in PARTITIONS.items():
        expect_numbers(name, "reg", *values)
    require("read-only;" in node("server_profile_partition"), "runtime profile is read only")
    require(prop(node("chosen"), "zephyr,code-partition") == "&slot0_partition", "app partition")
    require(prop(node("chosen"), "zephyr,display") == "&pilot_panel", "LCD reference")
    require(prop(node("chosen"), "zephyr,console") == "&uart0", "console")
    expect_numbers("pilot_expander", "reg", 0x20)
    expect_numbers("pilot_expander", "ngpios", 16)
    expect_numbers("i2c0", "clock-frequency", 400000)
    expect_numbers("uart0", "current-speed", 115200)
    expect_numbers("pilot_panel", "width", 240)
    expect_numbers("pilot_panel", "height", 240)
    expect_numbers("pilot_panel", "mipi-max-frequency", 20000000)
    expect_numbers("pilot_panel", "pixel-format", 16)
    require("zephyr,deferred-init;" in node("pilot_panel"), "controlled LCD reset")
    require(prop(node("pilot_mipi"), "spi-dev") == "< &spi2 >", "SPI controller")
    expect_numbers("zephyr,user", "pwms", 0, 40000, 0)

    def binding(parent, name):
        return [(chip, int(pin, 0), int(flags, 0))
                for chip, pin, flags in re.findall(r"< &(\w+) (0x\w+) (0x\w+) >", prop(node(parent), name))]

    for name, signals, flags in (
        ("power-hold", ["POWER_HOLD"], 0), ("key-light", ["START_STOP_LIGHT"], 0),
        ("key", ["START_STOP_BUTTON"], 17), ("switch", ["FILTER_RAW", "FILTER_MURMUR"], 17),
        ("encoder", ["VOLUME_LEFT_A", "VOLUME_LEFT_B", "VOLUME_RIGHT_A", "VOLUME_RIGHT_B"], 17),
    ):
        expected = [("gpio" + str(gpio[k] // 32), gpio[k] % 32, flags) for k in signals]
        require(binding("zephyr,user", name + "-gpios") == expected, name)
    require(binding("pilot_mipi", "dc-gpios") == [("gpio0", gpio["DISPLAY_DATA_COMMAND"], 0)], "DC")
    require(binding("pilot_mipi", "reset-gpios") == [("pilot_expander", 6, 1)], "reset")
    require(binding("zephyr,user", "panel-select-gpios") == [("pilot_expander", 7, 1)], "CS")
    # ESP32-S3 GPIO matrix selectors are independent of the physical pad number.
    # A selector of 511 leaves that direction disconnected.
    for bus, pins, signals in (
        ("spi2", "spim2_default", [("DISPLAY_CLOCK_MCU", 511, 101), ("DISPLAY_DATA_MCU", 511, 103)]),
        ("ledc0", "pilot_backlight_pin", [("DISPLAY_BACKLIGHT_MCU", 511, 73)]),
        ("uart0", "uart0_default", [("UART_TRANSMIT", 511, 12), ("UART_RECEIVE", 12, 511)]),
    ):
        require(prop(node(bus), "pinctrl-0") == f"< &{pins} >", bus)
        pinmux = re.findall(r"pinmux\s*=\s*([^;]+);", node(pins))
        connections = [(value & 63, (value >> 6) & 511, (value >> 15) & 511)
                       for value in numbers(" ".join(pinmux))]
        require(connections == [(gpio[signal], source, output) for signal, source, output in signals], pins)
    return {"signal_map": digest(SUITE / "Signals.csv"), "partitions": PARTITIONS}


def ram_image(data: bytes):
    require(len(data) >= 24 and data[0] == 0xE9 and data[1] == 3, "ESP image header")
    require(data[2:4] == b"\x02\x4f" and data[12:14] == b"\x09\x00", "DIO 80 MHz 16MB ESP32-S3")
    require(data[23] == 0, "unexpected simple-boot digest mode")
    visible = {}
    checksum = 0xEF
    offset = 24
    for _ in range(data[1]):
        address, size = struct.unpack_from("<II", data, offset)
        offset += 8
        require(address not in visible and 0 < size <= len(data) - offset, "ESP segment")
        visible[address] = data[offset:offset + size]
        for byte in visible[address]:
            checksum ^= byte
        offset += size
    require(offset | 15 < len(data) and data[offset | 15] == checksum, "visible RAM checksum")
    return visible, checksum, (offset | 15) + 1


def check_executable(directory, instrumented, diagnostics):
    binary = directory / "zephyr/zephyr.bin"
    objects = directory / "zephyr/zephyr.elf"
    data = binary.read_bytes()
    executable = objects.read_bytes()
    visible, checksum, last_end = ram_image(data)
    require(0 < len(data) <= PARTITIONS["slot0_partition"][1], "app overflow")
    require((b"B117D START B117P3-T DAC_RESET" in data) == diagnostics, "wrong application")
    if diagnostics:
        require(b"FIXTURE_REQUIRED" in data and b"Observation" not in data, "diagnostic identity")
    else:
        require(data.count(b"time.b117.test\x00") == 1 and b"pool.ntp.org" not in data, "lab time")
        require(b"Stetho-%.*s" in data and b"Observation" in data, "network markers")
    for marker in (b"B117T,", b"B117W,", b"B117S,"):
        require((marker in data) == instrumented, "timing build identity")
    # The PEM parser contains a standalone envelope marker, which is not a certificate.
    require(not re.search(rb"-----BEGIN CERTIFICATE-----\s+[a-zA-Z0-9+/]{20}", data)
            and b"PRIVATE KEY-----" not in data and not re.search(rb"https://[A-Za-z0-9]", data),
            "unexpected PEM key, certificate block or endpoint literal")
    image_symbols = {}
    segments = []
    # Simple boot omits a digest, and its XOR covers only the RAM payloads.
    with redirect_stdout(StringIO()):
        rebuilt = elf2image(
            input=executable, chip="esp32s3", flash_mode="dio",
            flash_freq="80m", flash_size="16MB", ram_only_header=True,
        )
    require(data == rebuilt, "binary differs from the ESP32-S3 image generated from its ELF")
    identity = {"file_bytes": len(data), "sha256": sha256(data).hexdigest(),
                "elf_sha256": sha256(executable).hexdigest()}
    with BytesIO(executable) as stream:
        elf = ELFFile(stream)
        require(elf.header.e_machine == "EM_XTENSA" and elf.little_endian, "Xtensa")
        require(elf.header.e_entry == struct.unpack_from("<I", data, 4)[0], "entry point")
        symbols = elf.get_section_by_name(".symtab")
        def symbol(name):
            entries = symbols.get_symbol_by_name(name) or []
            require(len(entries) == 1, f"ELF symbol {name}")
            return entries[0]
        def address(name):
            return symbol(name)["st_value"]

        mapped = 0
        ram_sizes = {address: 0 for address in visible}
        for segment in elf.iter_segments():
            if segment["p_type"] != "PT_LOAD" or not segment["p_filesz"]:
                continue
            start = segment["p_vaddr"]
            size = segment["p_filesz"]
            payload = segment.data()
            offset = segment["p_paddr"]
            if 0x42000000 <= start < 0x44000000 or 0x3C000000 <= start < 0x3E000000:
                # The smaller diagnostic can fit the ROM loader below the first 64 KiB boundary.
                expected = (last_end + 0xffff) & ~0xffff
                require(offset == expected and data[offset:offset + size] == payload, "flash mapping")
                last_end = offset + size
                storage = "mapped"
                mapped += 1
            else:
                matches = [base for base, block in visible.items()
                           if base <= start and start + size <= base + len(block)]
                require(len(matches) == 1, "RAM segment mapping")
                base = matches[0]
                local = start - base
                require(local == ram_sizes[base] and visible[base][local:local + size] == payload,
                        f"RAM payload at {start:#x}")
                ram_sizes[base] += size
                storage = "ROM loader"
            segments.append({"type": storage, "address": hex(start), "bytes": size,
                             "sha256": sha256(payload).hexdigest()})
        require(mapped == 2 and ram_sizes == {base: len(v) for base, v in visible.items()},
                "ELF coverage")
        require(address("_image_drom_start") + address("_image_drom_size") == len(data), "image length")
        if diagnostics:
            for name in ("pilot_stream_inhibit", "pilot_heart", "pilot_render", "bpm_decideWindow",
                         "settings_load", "fhir_buildObservation", "wifi_connect", "communication_init"):
                require(not symbols.get_symbol_by_name(name), f"unexpected {name}")
            for name in ("board_start", "board_sample_inputs", "board_initializePanel", "board_power_down"):
                require(address(name) > 0, name)
            return identity
        for name in ("pilot_stream_inhibit", "pilot_collect_signals", "pilot_worker_stalled",
                     "bpm_decideWindow", "pilot_render", "pilot_rotate_changed", "fhir_buildObservation"):
            require(address(name) > 0, name)
        for name, length in (("recording", 320000), ("logical", 230400), ("transformed", 115200),
                             ("strip", 3840), ("estimator", None), ("instrument", None),
                             ("wifi_TimeSynchronizationStack", 3072)):
            item = symbol(name)
            size = item["st_size"]
            start = item["st_value"]
            require(size > 0 and length in (None, size), f"symbol size {name}")
            external = name in ("recording", "logical", "transformed")
            if external:
                require(address("_ext_ram_bss_start") <= start and
                        start + size <= address("_ext_ram_bss_end"), f"PSRAM buffer {name}")
            else:
                require(0x3FC80000 <= start < 0x3FD00000, f"on-chip {name}")
            image_symbols[name] = {"memory": "PSRAM" if external else "DRAM",
                                   "address": hex(start), "bytes": size}
        clips = {}
        for clip in ("heart", "murmur", "breathing"):
            source = (directory / "sounds" / (clip + ".pcm")).read_bytes()
            offset = address("pilot_" + clip) - address("_image_drom_vaddr") + address("_image_drom_start")
            require(len(source) == 320000 and data.count(source) == 1
                    and data[offset:offset + len(source)] == source, f"unmatched PCM {clip}")
            clips[clip] = {"bytes": len(source), "flash_offset": hex(offset), "sha256": sha256(source).hexdigest()}
        high = address("_ext_ram_end") - 0x3C000000
        require(0 < high <= PSRAM, "PSRAM boundary")
        return {
            **identity,
            "ESP32_S3": {"flash": FLASH, "mode": "DIO", "MHz": 80, "offset": 0,
                         "entry": hex(elf.header.e_entry), "visible_RAM_XOR": hex(checksum),
                         "mapped_ELF_payloads_compared": mapped, "loader_segments": len(visible),
                         "embedded_image_SHA256": False},
            "live_flash_slot_bytes": PARTITIONS["slot0_partition"][1],
            "unused_slot_bytes": PARTITIONS["slot0_partition"][1] - len(data),
            "physical_PSRAM_bytes": PSRAM, "mapped_external_end_relative_to_0x3c000000": high,
            "external_reserved_area_bytes": address("_ext_ram_end") - address("_ext_ram_start"),
            "external_heap_reservation_bytes": address("_ext_ram_heap_end") - address("_ext_ram_heap_start"),
            "variables": image_symbols, "loops": clips, "verified_segments": segments,
        }


def main() -> None:
    if not __debug__:
        raise ValueError("use Python without optimization for wiring assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("live", "timing", "diagnostics"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    timing = args.target == "timing"
    diagnostics = args.target == "diagnostics"
    report = {
        "target": args.target,
        "configuration": check_configuration(directory, timing, diagnostics),
        "connections": check_wires(directory / "zephyr/zephyr.dts", diagnostics),
        "image": check_executable(directory, timing, diagnostics),
    }
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS", args.target, report["image"]["sha256"])


if __name__ == "__main__":
    main()
