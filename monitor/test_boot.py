"""Guard the startup order that caused the 74759841fd9703fa boot loop."""
from pathlib import Path
import unittest


class BootTest(unittest.TestCase):
    def test_console_after_thread_guard(self):
        for role in ("sensor", "master"):
            with self.subTest(role=role):
                path = Path(__file__).resolve().parents[1] / f"sparklingz-{role}-node/src/main.cpp"
                source = path.read_text()
                setup = source[source.index("void setup()"):]
                # The fallback DEBUG_PORT branch is excluded for XIAO.
                xiao = setup.split("#elif defined(DEBUG_PORT)", 1)[0]
                self.assertEqual(xiao.count("consoleInit();"), 1)
                self.assertEqual(setup.count("    szBoot();"), 1)
                guard = xiao.index("concurrency::hasBeenSetup = true;")
                console = xiao.index("consoleInit();")
                self.assertLess(guard, console)
                self.assertLess(xiao.index("Serial.begin(115200);"), console)
                self.assertLess(console, setup.index("    szBoot();"))
                if role == "sensor":
                    self.assertLess(setup.index("    szBoot();"), setup.index("    fsInit();"))
