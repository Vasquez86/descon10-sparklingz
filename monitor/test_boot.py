"""Guard the startup order that caused the 74759841fd9703fa boot loop."""
from pathlib import Path
import unittest


class BootTest(unittest.TestCase):
    def test_console_after_thread_guard(self):
        for role in ("sensor", "master"):
            with self.subTest(role=role):
                path = Path(__file__).resolve().parents[1] / f"sparklingz-{role}-node/src/main.cpp"
                source = path.read_text()
                setup = source[source.index("void setup()"):source.index("    fsInit();")]
                self.assertEqual(setup.count("consoleInit();"), 1)
                self.assertLess(setup.index("Serial.begin(115200);"), setup.index("    szBoot();"))
                self.assertLess(setup.index("concurrency::hasBeenSetup = true;"),
                                setup.index("consoleInit();"))
