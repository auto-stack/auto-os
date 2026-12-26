"""Fail-closed evidence tests. No VM boot or artifact build is reachable."""
import unittest
from check_results import OUTPUT, check_native, check_session, check_ipc


class EvidenceTests(unittest.TestCase):
    def test_native(self):
        check_native(f"{OUTPUT}\nOS125_NATIVE_PASS\n")

    def test_bad_native(self):
        for bad in ("", OUTPUT.replace("rc=0", "rc=1"),
                    OUTPUT.replace("210a", "210a00"), OUTPUT + "ff", OUTPUT + "\n" + OUTPUT):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_native(f"{bad}\nOS125_NATIVE_PASS\n")

    def test_upstream_only(self):
        with self.assertRaisesRegex(ValueError, "run id"):
            check_session("WAYLAND_TEST_PASSED\n", "fresh")

    def test_wrong_run(self):
        with self.assertRaisesRegex(ValueError, "run id"):
            check_session("OS125_BEGIN run=previous\nOS125_GUEST_DONE\n", "fresh")

    def test_same_process(self):
        with self.assertRaisesRegex(ValueError, "peer identity"):
            check_ipc("OS125_IPC pid=5 uid=3 peer_pid=5 peer_uid=3 expected_pid=5\n" * 2)


if __name__ == "__main__":
    unittest.main()
