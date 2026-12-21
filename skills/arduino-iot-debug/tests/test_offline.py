"""Hardware-free tests for the skill scripts.  Run: python -m unittest discover -s tests -v"""

import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import _common as C  # noqa: E402
import debug_cycle as DC  # noqa: E402
import decode_backtrace as D  # noqa: E402
import serial_capture as S  # noqa: E402

try:
    import serial  # noqa: F401
    HAVE_SERIAL = True
except ImportError:
    HAVE_SERIAL = False


class InTempDir:
    def __enter__(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        return Path(self.tmp.name)

    def __exit__(self, *exc):
        os.chdir(self.old)
        self.tmp.cleanup()


class TestPorts(unittest.TestCase):
    def test_bluetooth_ignored(self):
        p = C.classify_port("COM4", "Standard Serial over Bluetooth link", "BTHENUM\\{...}", None, None)
        self.assertEqual(p.kind, "BLUETOOTH")
        self.assertLess(p.score, 0)

    def test_espressif_native(self):
        p = C.classify_port("COM7", "USB JTAG/serial debug unit", "USB VID:PID=303A:1001", 0x303A, 0x1001)
        self.assertEqual(p.family, "esp")
        self.assertGreater(p.score, 0)

    def test_leonardo_is_native(self):
        p = C.classify_port("COM9", "Arduino Leonardo", "", 0x2341, 0x8036)
        self.assertEqual(p.family, "native")

    def test_natural_sort(self):
        devs = sorted(["COM10", "COM3", "COM2"], key=C.natural_port_key)
        self.assertEqual(devs, ["COM2", "COM3", "COM10"])


INI = textwrap.dedent("""
    [platformio]
    default_envs = esp32dev

    [env]
    framework = arduino
    monitor_speed = 115200 ; inline comment

    [env:esp32dev]
    platform = espressif32
    board = esp32dev

    [env:esp32dev_debug]
    extends = env:esp32dev
    build_type = debug

    [env:uno]
    platform = atmelavr
    board = uno
    monitor_speed = 9600
""")


class TestPio(unittest.TestCase):
    def test_parse_and_resolve(self):
        with InTempDir() as d:
            (d / "platformio.ini").write_text(INI)
            pr = C.load_pio_project()
            self.assertEqual(set(pr.envs), {"esp32dev", "esp32dev_debug", "uno"})
            self.assertEqual(pr.resolve_env(None), ("esp32dev", None))
            self.assertEqual(pr.get("esp32dev_debug", "board"), "esp32dev")   # via extends
            self.assertEqual(C.monitor_speed(pr, "esp32dev"), 115200)          # from [env]
            self.assertEqual(C.monitor_speed(pr, "uno"), 9600)
            self.assertEqual(pr.family("uno"), "avr")
            self.assertEqual(pr.family("esp32dev_debug"), "esp")
            env, err = pr.resolve_env("nope")
            self.assertIsNone(env)
            self.assertIn("not in platformio.ini", err)

    def test_ambiguous_env_refused(self):
        with InTempDir() as d:
            (d / "platformio.ini").write_text("[env:a]\nboard=x\n[env:b]\nboard=y\n")
            env, err = C.load_pio_project().resolve_env(None)
            self.assertIsNone(env)
            self.assertIn("--env", err)

    def test_baud_from_serial_begin(self):
        with InTempDir() as d:
            (d / "platformio.ini").write_text("[env:a]\nplatform=atmelavr\nboard=uno\n")
            (d / "src").mkdir()
            (d / "src" / "main.cpp").write_text("void setup(){ Serial.begin(57600); }")
            self.assertEqual(C.monitor_speed(C.load_pio_project(), "a"), 57600)


def analyse(lines, did_reset=False, sent=False):
    a = S.Analysis()
    for ln in lines:
        a.feed(ln)
    a.finalize(did_reset, sent)
    return a


ESP32_BOOT = "rst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)"
ESP32_BROWNOUT = [
    ESP32_BOOT, "[BOOT] fw", "Brownout detector was triggered", "",
    "ets Jun  8 2016 00:22:57", "rst:0xc (SW_CPU_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)",
    "Brownout detector was triggered",
    "rst:0xc (SW_CPU_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)",
]


class TestAnalysis(unittest.TestCase):
    def test_brownout_boot_loop(self):
        a = analyse(ESP32_BROWNOUT)
        self.assertIn("BROWNOUT", a.findings)
        self.assertEqual(a.findings["BROWNOUT"].count, 2)
        self.assertIn("BOOT_LOOP", a.findings)
        self.assertTrue(a.has_errors)

    def test_single_reset_is_not_loop(self):
        a = analyse([ESP32_BOOT, "[BOOT] fw", "[READY]"], did_reset=True)
        self.assertNotIn("BOOT_LOOP", a.findings)
        self.assertFalse(a.has_errors)

    def test_download_mode(self):
        a = analyse(["rst:0x1 (POWERON_RESET),boot:0x3 (DOWNLOAD_BOOT(UART0/UART1/SDIO_REI_REO_V2))",
                     "waiting for download"])
        self.assertIn("DOWNLOAD_MODE", a.findings)

    def test_esp8266_reset_cause(self):
        a = analyse([" ets Jan  8 2013,rst cause:4, boot mode:(3,6)"])
        self.assertIn("hardware watchdog", a.resets[0])

    def test_silent(self):
        a = analyse([])
        self.assertIn("SILENT", a.findings)

    def test_garbled(self):
        junk = "��\x03���\x07�"
        a = analyse([junk] * 5)
        self.assertIn("GARBLED", a.findings)

    def test_one_garbled_rom_line_ok(self):
        a = analyse(["��\x03���\x07�", "[BOOT] ok", "temp=21.5", "[READY]"])
        self.assertNotIn("GARBLED", a.findings)

    def test_arduino_esp32_error_line_is_warning(self):
        a = analyse(["[  1234][E][Wire.cpp:499] requestFrom(): i2cRead returned Error 263"])
        self.assertIn("IDF_ERROR", a.findings)
        self.assertFalse(a.has_errors)

    def test_avr_user_boot_loop(self):
        a = analyse(["[BOOT] fw", "x", "[BOOT] fw", "y", "[BOOT] fw"])
        self.assertIn("BOOT_LOOP", a.findings)


XTENSA_LOG = """
Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.
Core  1 register dump:
PC      : 0x400d1a2b  PS      : 0x00060230  A0      : 0x800d2c3d  A1      : 0x3ffb1f50
EXCVADDR: 0x00000000  LBEG    : 0x400014fd  LEND    : 0x4000150d  LCOUNT  : 0xfffffffd

Backtrace: 0x400d1a28:0x3ffb1f50 0x400d2c3a:0x3ffb1f70 0x400e0f11:0x3ffb1f90

ELF file SHA256: 1234abcd5678ef90
"""

RISCV_LOG = """
Guru Meditation Error: Core  0 panic'ed (Load access fault). Exception was unhandled.
MEPC    : 0x42001234  RA      : 0x42005678  SP      : 0x3fc9a000  GP      : 0x3fc8d800
MTVAL   : 0x00000004
Stack memory:
3fc9a000: 0x00000000 0x4200abcd 0x3fc9a020 0x40380001
"""

ESP8266_LOG = """
Exception (28):
epc1=0x40201234 epc2=0x00000000 epc3=0x00000000 excvaddr=0x00000000 depc=0x00000000
>>>stack>>>
ctx: cont
3ffffe00:  3fffdad0 00000000 40205678 3ffee5c8
3ffffe10:  4020abcd 3ffee5c8 3ffffe40 40100000
<<<stack<<<
"""


class TestDecoder(unittest.TestCase):
    def test_xtensa(self):
        addrs, notes = D.extract_addresses(XTENSA_LOG)
        self.assertEqual(addrs[:3], ["0x400d1a2b", "0x400d1a28", "0x400d2c3a"])
        self.assertNotIn("0x3ffb1f50", addrs)
        self.assertTrue(any("NULL" in n for n in notes))

    def test_riscv(self):
        addrs, notes = D.extract_addresses(RISCV_LOG)
        self.assertEqual(addrs[:2], ["0x42001234", "0x42005678"])
        self.assertIn("0x4200abcd", addrs)
        self.assertTrue(any("NULL" in n for n in notes))

    def test_esp8266(self):
        addrs, notes = D.extract_addresses(ESP8266_LOG)
        self.assertEqual(addrs[0], "0x40201234")
        self.assertIn("0x40205678", addrs)
        self.assertTrue(any("Exception (28)" in n for n in notes))

    def test_last_crash_only(self):
        old = XTENSA_LOG.replace("0x400d1a28", "0x400d9999").replace("0x400d1a2b", "0x400d9998")
        text = old + "\n" * 100 + "rst:0xc (SW_CPU_RESET)\n" + XTENSA_LOG
        addrs, _ = D.extract_addresses(text)
        self.assertNotIn("0x400d9999", addrs)
        self.assertIn("0x400d1a28", addrs)

    def test_elf_sha_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            elf = Path(d) / "firmware.elf"
            elf.write_bytes(b"\x7fELF" + b"\0" * 60)
            msgs = D.check_elf_identity(XTENSA_LOG, elf, None)
            self.assertTrue(any("MISMATCH" in m for m in msgs))


BUILD_FAIL = """
Compiling .pio/build/esp32dev/src/main.cpp.o
src/main.cpp: In function 'void setup()':
src/main.cpp:12:3: error: 'ledcSetup' was not declared in this scope
   12 |   ledcSetup(0, 5000, 8);
      |   ^~~~~~~~~
.pio/libdeps/esp32dev/Foo/foo.cpp:3:1: warning: unused variable 'x'
src/main.cpp:20:7: warning: unused variable 'y' [-Wunused-variable]
*** [.pio/build/esp32dev/src/main.cpp.o] Error 1
"""

BUILD_OK_AVR = """
RAM:   [========  ]  81.3% (used 1665 bytes from 2048 bytes)
Flash: [===       ]  30.2% (used 9744 bytes from 32256 bytes)
========================= [SUCCESS] Took 2.31 seconds =========================
"""


class TestBuildDigest(unittest.TestCase):
    def test_compile_error_digest(self):
        out, hints = DC.digest_output(BUILD_FAIL, "esp")
        self.assertTrue(out[0].startswith("E| src/main.cpp:12:3"))
        self.assertTrue(any("ledcSetup(0, 5000, 8)" in o for o in out))   # source context kept
        self.assertTrue(any("unused variable 'y'" in o for o in out))     # project warning shown
        self.assertFalse(any("Foo/foo.cpp" in o for o in out))           # library warning hidden
        self.assertTrue(any("ledcAttach" in h for h in hints))

    def test_avr_ram_warning(self):
        out, _ = DC.digest_output(BUILD_OK_AVR, "avr")
        self.assertTrue(any("RAM 81%" in o for o in out))

    def test_package_manager_retry_not_error(self):
        out, _ = DC.digest_output("Tool Manager: Error: Please read https://bit.ly/package-manager-ioerror\n"
                                  + BUILD_OK_AVR, "avr")
        self.assertFalse(any(o.startswith("E|") for o in out))
        self.assertTrue(any(o.startswith("W| Tool Manager") for o in out))

    def test_missing_header_hint(self):
        _, hints = DC.digest_output("src/main.cpp:1:10: fatal error: DHT.h: No such file or directory", "esp")
        self.assertTrue(any("DHT.h" in h for h in hints))


class TestRunPioHeartbeat(unittest.TestCase):
    def test_streams_log_and_heartbeats(self):
        import contextlib
        import io
        script = ("import time,sys\n"
                  "print('Tool Manager: Installing toolchain-xtensa', flush=True)\n"
                  "time.sleep(2.5)\n"
                  "print('done', flush=True)\n"
                  "sys.exit(3)\n")
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "b.log"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code, text, secs = DC.run_pio([sys.executable, "-c", script], [], log, 30, heartbeat=1.0)
            self.assertEqual(code, 3)
            self.assertIn("done", text)
            self.assertIn("Installing toolchain-xtensa", log.read_text())
            self.assertIn("still running", buf.getvalue())
            self.assertIn("Installing toolchain-xtensa", buf.getvalue())

    def test_timeout_kills(self):
        with tempfile.TemporaryDirectory() as d:
            code, text, _ = DC.run_pio([sys.executable, "-c", "import time; time.sleep(30)"], [],
                                       Path(d) / "t.log", 2, heartbeat=0)
            self.assertEqual(code, 124)
            self.assertIn("TIMEOUT", text)


class TestAcceptance(unittest.TestCase):
    LINES = ["[BOOT] app=x", "[INIT] bme280 ok", "[READY]",
             "[DATA] temp=21.5 hum=40", "[DATA] temp=22.0 hum=41"]

    def test_expect_and_check_pass(self):
        res = S.evaluate_checks(self.LINES, [r"\[INIT\] bme280 ok"], [r"temp=([-\d.]+) in 15..35"])
        self.assertTrue(all(ok for ok, _ in res), res)

    def test_check_out_of_range(self):
        res = S.evaluate_checks(self.LINES + ["[DATA] temp=85.0"], [], [r"temp=([-\d.]+) in 15..35"])
        self.assertFalse(res[0][0])
        self.assertIn("85", res[0][1])

    def test_check_needs_a_match(self):
        res = S.evaluate_checks(["[DATA] temp=nan"], [r"\[NET\] connected"], [r"temp=([-\d.]+) in 15..35"])
        self.assertFalse(res[0][0])
        self.assertFalse(res[1][0])

    def test_bad_check_syntax(self):
        with self.assertRaises(ValueError):
            S.evaluate_checks([], [], ["temp=([-\\d.]+) 15-35"])
        with self.assertRaises(ValueError):
            S.evaluate_checks([], [], ["temp=[-\\d.]+ in 1..2"])

    def test_soak_leak_and_reboot(self):
        lines = ["[BOOT] app"] + [f"[MEM] heap={200000 - i * 3000}" for i in range(10)] + ["[BOOT] app"]
        a = S.Analysis()
        for ln in lines:
            a.feed(ln)
        a.finalize(did_reset=True, sent_any=False, soak=True)
        self.assertEqual(a.findings["MEM_LEAK"].severity, "error")
        self.assertIn("UNEXPECTED_REBOOT", a.findings)

    def test_stable_heap_ok(self):
        a = S.Analysis()
        for ln in ["[BOOT] app"] + ["[MEM] heap=200000 min=1"] * 8:
            a.feed(ln)
        a.finalize(did_reset=True, sent_any=False, soak=True)
        self.assertFalse(a.has_errors, a.findings)


class TestNewProject(unittest.TestCase):
    def run_np(self, *argv):
        import new_project as NP
        old = sys.argv
        sys.argv = ["new_project.py", *argv]
        try:
            return NP.main()
        finally:
            sys.argv = old

    def test_esp32_wifi_scaffold(self):
        with InTempDir() as d:
            self.assertEqual(self.run_np("--board", "esp32dev", "--dir", "proj", "--wifi"), 0)
            p = d / "proj"
            for f in ("platformio.ini", "src/main.cpp", "src/net.cpp", "include/config.h",
                      "include/net.h", "include/secrets.h", "include/secrets.h.example", ".gitignore"):
                self.assertTrue((p / f).is_file(), f)
            for f in p.rglob("*"):
                if f.is_file():
                    self.assertNotIn("@@", f.read_text(encoding="utf-8"), f)
            self.assertIn("include/secrets.h", (p / ".gitignore").read_text())
            self.assertIn("#define APP_USE_WIFI 1", (p / "include/config.h").read_text())
            pr = C.load_pio_project(p)
            self.assertEqual(pr.resolve_env(None), ("esp32dev", None))
            self.assertEqual(pr.family("esp32dev"), "esp")
            self.assertEqual(C.detect_serial_begin(p), {115200})
            # never overwrite an existing project
            self.assertEqual(self.run_np("--board", "esp32dev", "--dir", "proj"), 2)

    def test_uno_no_wifi(self):
        with InTempDir() as d:
            self.assertEqual(self.run_np("--board", "uno", "--dir", "u", "--baud", "9600"), 0)
            self.assertFalse((d / "u" / "src" / "net.cpp").exists())
            self.assertEqual(C.monitor_speed(C.load_pio_project(d / "u"), "uno"), 9600)
            self.assertEqual(self.run_np("--board", "uno", "--dir", "u2", "--wifi"), 2)

    def test_unknown_board_needs_platform(self):
        with InTempDir():
            self.assertEqual(self.run_np("--board", "mystery_board", "--dir", "m"), 2)
            self.assertEqual(self.run_np("--board", "mystery_board", "--platform", "atmelsam",
                                         "--dir", "m2"), 0)


class TestDocs(unittest.TestCase):
    def test_referenced_files_exist(self):
        import re
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        refs = set(re.findall(r"(?:references|assets)/[\w./-]+\.(?:md|h|cpp)", text))
        router = ROOT.parent / "maker-project-router"   # flow rules live in the router skill
        for ref in refs:
            self.assertTrue((ROOT / ref).is_file() or (router / ref).is_file(), ref)


class TestEnvironment(unittest.TestCase):
    def test_platform_name(self):
        self.assertEqual(C.platform_name("espressif32@^6.9.0"), "espressif32")
        self.assertEqual(C.platform_name("platformio/atmelavr"), "atmelavr")
        self.assertEqual(C.platform_name("https://github.com/maxgerhardt/platform-raspberrypi.git"),
                         "raspberrypi")
        self.assertEqual(C.platform_name("https://github.com/pioarduino/platform-espressif32/"
                                         "releases/download/stable/platform-espressif32.zip"),
                         "espressif32")

    def test_platform_installed(self):
        with tempfile.TemporaryDirectory() as d:
            core = Path(d)
            self.assertFalse(C.platform_installed("atmelavr", core))
            (core / "platforms" / "atmelavr").mkdir(parents=True)
            self.assertTrue(C.platform_installed("atmelavr@^5", core))
            self.assertFalse(C.platform_installed("espressif32", core))

    def test_pnp_parse(self):
        js = ('[{"Name":"USB-SERIAL CH340","DeviceID":"USB\\\\VID_1A86&PID_7523\\\\5&1","ConfigManagerErrorCode":28},'
              '{"Name":"Unknown USB Device (Device Descriptor Request Failed)",'
              '"DeviceID":"USB\\\\VID_0000&PID_0002\\\\5&2","ConfigManagerErrorCode":43},'
              '{"Name":"Some GPU","DeviceID":"PCI\\\\VEN_10DE","ConfigManagerErrorCode":22}]')
        probs = C.parse_pnp_json(js)
        self.assertEqual(len(probs), 2)
        self.assertIn("CH341SER", probs[0].explain())
        self.assertIn("cable", probs[1].explain())
        single = C.parse_pnp_json('{"Name":"FT232R USB UART","DeviceID":"USB\\\\VID_0403&PID_6001\\\\A",'
                                  '"ConfigManagerErrorCode":10}')
        self.assertEqual(single[0].code, 10)
        self.assertEqual(C.parse_pnp_json(""), [])

    def test_env_issues(self):
        with tempfile.TemporaryDirectory() as d:
            proj = Path(d) / "OneDrive" / ("x" * 90)
            proj.mkdir(parents=True)
            issues = C.environment_issues(proj, core=Path("C:/Users/Şükrü/.platformio"), platform="win32")
            msgs = " ".join(i.message for i in issues)
            self.assertIn("synced folder", msgs)
            self.assertIn("long project path", msgs)
            self.assertTrue(any(i.level == "fail" and "non-ASCII" in i.message for i in issues))


@unittest.skipUnless(HAVE_SERIAL, "pyserial not installed")
class TestLoopbackCapture(unittest.TestCase):
    def test_send_and_until(self):
        with InTempDir():
            res = S.capture(port="loop://", baud=115200, duration=3, sends=["[READY]"],
                            send_delay=0.1, until=r"\[READY\]", tail_after_match=0.1,
                            max_print=50)
        self.assertTrue(res.matched_until)
        self.assertLess(res.elapsed, 2.5)

    def test_refuses_1200(self):
        with InTempDir():
            with self.assertRaises(ValueError):
                S.capture(port="loop://", baud=1200, duration=0.2)


if __name__ == "__main__":
    unittest.main()
