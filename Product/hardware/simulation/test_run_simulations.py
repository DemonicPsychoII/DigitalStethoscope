import contextlib
import dataclasses
import io
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

import run_simulations


FIRST = "headphone_frequency_response.net"
SECOND = "headphone_turn_on.net"
STARTUP = "converter_startup.net"
POWER_LATCH = "power_latch.net"
WAVEFORM = b"waveform data"
MEASUREMENT_LOG = ".step load=16\n.step load=32\nMeasurement: marker\n step value\n  1 2\n  2 2.5\n"


class ChargerTests(unittest.TestCase):
    def calculate(self, **resistors: str) -> tuple[int, str]:
        parts = [dataclasses.replace(part, value=resistors.get(part.reference, part.value))
                 for part in run_simulations.design.PARTS]
        with (tempfile.TemporaryDirectory() as folder, mock.patch.object(tempfile, "tempdir", folder),
              mock.patch.object(run_simulations.design, "PARTS", parts),
              mock.patch.object(run_simulations, "NETLISTS", []),
              mock.patch.object(run_simulations.sys, "argv", ["run_simulations.py", "--ltspice", "LTspice.exe"]),
              contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO())):
            status = run_simulations.main()
            return status, output.getvalue()

    def test_revision_b_keeps_the_unlimited_request_and_checks_the_input_budget(self):
        status, output = self.calculate()
        self.assertEqual(status, 0)
        self.assertIn("| 397.1 | 441.2 | 485.3 | - … 1920 | mA |", output)
        self.assertIn("| 393.1 | 441.2 | 490.2 | - … 1920 | mA |", output)
        self.assertIn("| 436.8 | 441.2 | 445.6 | - … 450 | mA |", output)
        self.assertIn("| 450 | 475 | 498 | 450 … 500 | mA |", output)
        self.assertIn("| 450 | 475 | 485.3 |", output)
        self.assertIn("| 450 | 475 | 490.2 |", output)
        self.assertIn("| 90 | 115 | 138 |", output)
        self.assertIn("| 293 | 293 | 293 | - … 360 | min |", output)

    def test_system_load_has_priority_even_when_it_consumes_the_entire_input(self):
        for load, expected in ((0, 441), (9, 441), (10, 440), (360, 90), (450, 0), (600, 0)):
            with self.subTest(load=load):
                self.assertEqual(run_simulations.charge_ceiling(441, 450, load), expected)

    def test_nominal_cell_current_must_be_present_and_within_the_input_budget(self):
        check, = [item for item in run_simulations.CHECKS if item.measurement == "cell_charge_current"
                  and item.high is not None]
        steps = [{"scenario": 2, "usb": 1}, {"scenario": 7, "usb": 1}]
        for reading, expected, missing_count in ((0.450, "pass", 0), (0.450001, "FAIL", 0), (None, "FAIL", 1),
                                                 (float("nan"), "FAIL", 1), (float("-inf"), "FAIL", 1),
                                                 (float("inf"), "FAIL", 1)):
            with self.subTest(reading=reading):
                measurements = {"cell_charge_current": {1: 0.441, 2: reading}}
                _, verdict, missing = run_simulations.measurement_result(check, steps, measurements, {"": 0.0})
                self.assertEqual(verdict, expected)
                self.assertEqual(missing, missing_count)

    def test_missing_current_reduction_fails_the_minimum_input_corner(self):
        with mock.patch.object(run_simulations, "charge_ceiling", side_effect=lambda request, limit, load: request):
            status, output = self.calculate()
        self.assertEqual(status, 1)
        self.assertRegex(output, r"SYS 0 mA.*490\.2 .* … 450 .*FAIL")
        self.assertRegex(output, r"SYS 360 mA.*850\.2 .* … 450 .*FAIL")

    def test_wrong_input_setting_fails_even_with_a_valid_charge_setpoint(self):
        for resistance in ("13k", "24k"):
            with self.subTest(resistance=resistance):
                status, output = self.calculate(R3=resistance)
                self.assertEqual(status, 1)
                self.assertRegex(output, r"R3.*450 … 500.*FAIL")

    def test_other_voltage_and_open_input_setting_cannot_use_the_charging_model(self):
        for resistance in ("75k", "220k"):
            with self.subTest(resistance=resistance), self.assertRaisesRegex(SystemExit, r"R3.*4\.2 V"):
                self.calculate(R3=resistance)

    def test_input_limiting_cannot_mask_an_excessive_setpoint_or_a_slow_charge(self):
        for resistance, limit in (("670", "450"), ("150", "1920"), ("1k", "360")):
            with self.subTest(resistance=resistance):
                status, output = self.calculate(R4=resistance)
                self.assertEqual(status, 1)
                self.assertRegex(output, rf"6 Charger.* … {limit} .*FAIL")


class WaveformRetentionTests(unittest.TestCase):
    def setUp(self):
        contexts = contextlib.ExitStack()
        self.addCleanup(contexts.close)
        temporary = contexts.enter_context(tempfile.TemporaryDirectory())
        self.root = pathlib.Path(temporary)
        self.arguments = ["run_simulations.py", "--ltspice", "LTspice.exe"]
        self.stdout = contexts.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stderr = contexts.enter_context(contextlib.redirect_stderr(io.StringIO()))
        contexts.enter_context(mock.patch.object(tempfile, "tempdir", temporary))
        contexts.enter_context(mock.patch.object(run_simulations.sys, "argv", self.arguments))
        contexts.enter_context(mock.patch.object(run_simulations, "NETLISTS", [FIRST, SECOND]))
        contexts.enter_context(mock.patch.object(run_simulations, "calculated_checks", return_value=[]))
        contexts.enter_context(mock.patch.object(run_simulations, "CHECKS", [
            run_simulations.Check("headphone", "test measurement", netlist, "marker", {}, 1, 3, "V", "test")
            for netlist in (FIRST, SECOND, STARTUP)
        ]))

    def write_outputs(self, command, log=MEASUREMENT_LOG):
        netlist = pathlib.Path(command[-1])
        self.assertTrue(netlist.is_file())
        netlist.with_suffix(".raw").write_bytes(WAVEFORM)
        if log is not None:
            netlist.with_suffix(".log").write_text(log, encoding="ascii")
        return netlist

    def run_batch(self, simulate, *arguments):
        self.arguments.extend(arguments)
        with mock.patch.object(run_simulations.subprocess, "run", side_effect=simulate):
            return run_simulations.main()

    def automatic_folder(self):
        work, = self.root.glob("board-simulation-*")
        return work

    def test_default_releases_waveforms_between_runs_and_keeps_measurements(self):
        sentinel = (self.root / FIRST).with_suffix(".raw")
        sentinel.write_bytes(b"caller waveform")

        def simulate(command, *, cwd, **options):
            if pathlib.Path(command[-1]).name == SECOND:
                self.assertFalse((cwd / FIRST).with_suffix(".raw").exists())
                self.assertTrue((cwd / FIRST).with_suffix(".log").is_file())
            netlist = self.write_outputs(command)
            netlist.with_suffix(".log.raw").write_bytes(b"step measurements")
            netlist.with_suffix(".op.raw").write_bytes(b"operating-point measurements")
            return subprocess.CompletedProcess(command, 0)

        self.assertEqual(self.run_batch(simulate), 0)
        work = self.automatic_folder()
        self.assertTrue((work / "params.inc").is_file())
        self.assertEqual(sentinel.read_bytes(), b"caller waveform")
        for netlist in (FIRST, SECOND):
            self.assertFalse((work / netlist).with_suffix(".raw").exists())
            self.assertEqual((work / netlist).with_suffix(".log.raw").read_bytes(), b"step measurements")
            self.assertEqual((work / netlist).with_suffix(".op.raw").read_bytes(), b"operating-point measurements")
            log = (work / netlist).with_suffix(".log")
            self.assertEqual(log.read_text(encoding="ascii"), MEASUREMENT_LOG)
            self.assertEqual(run_simulations.read_log(log)[1], {"marker": {1: 2, 2: 2.5}})
        self.assertEqual(self.stdout.getvalue().count("| test | pass |"), 2)
        self.assertIn(f"{STARTUP}: not run", self.stdout.getvalue())
        self.assertEqual(self.stdout.getvalue().count("| test | not run |"), 1)

    def test_keep_retains_regular_and_all_split_vendor_waveforms(self):
        keep = self.root / "review"
        keep.mkdir()
        vendor = self.root / "vendor"
        vendor.mkdir()
        model = vendor / "TPS63802_TRANS.LIB"
        model.write_text("* disposable placeholder", encoding="ascii")

        def simulate(command, **options):
            self.write_outputs(command, "marker: V(test)=2\n")
            return subprocess.CompletedProcess(command, 0)

        self.assertEqual(self.run_batch(simulate, "--keep", str(keep), "--vendor-models", str(vendor),
                                        "--netlists", FIRST, STARTUP), 0)
        expected = [pathlib.Path(FIRST).stem] + [f"converter_startup_scenario_{scenario}"
                                                 for scenario in range(1, 7)]
        self.assertEqual(sorted(path.stem for path in keep.glob("*.raw")), sorted(expected))
        for name in expected:
            self.assertEqual((keep / f"{name}.raw").read_bytes(), WAVEFORM)
            self.assertTrue((keep / f"{name}.net").is_file())
            self.assertTrue((keep / f"{name}.log").is_file())
        self.assertEqual((keep / model.name).read_bytes(), model.read_bytes())
        self.assertEqual(self.stdout.getvalue().count("| test | pass |"), 2)
        self.assertIn(f"{STARTUP}: 6 steps", self.stdout.getvalue())

    def test_waveform_recording_modes_only_compact_the_work_copy_of_power_latch(self):
        original = {name: (run_simulations.HERE / name).read_bytes() for name in (POWER_LATCH, FIRST)}
        expected_save = b".save V(3v3) V(power_hold) V(buck_enable) V(press)"

        for mode, keep, compact in (
            (None, False, True), (None, True, False),
            ("--compact-waveforms", False, True), ("--compact-waveforms", True, True),
            ("--full-waveforms", False, False), ("--full-waveforms", True, False),
        ):
            with self.subTest(mode=mode, keep=keep), tempfile.TemporaryDirectory(dir=self.root) as case:
                self.arguments[:] = self.arguments[:3]
                folder = pathlib.Path(case)
                options = [mode] if mode else []
                if keep:
                    options += ["--keep", str(folder)]

                def simulate(command, **keywords):
                    netlist = self.write_outputs(command)
                    lines = netlist.read_bytes().splitlines(keepends=True)
                    if compact and netlist.name == POWER_LATCH:
                        self.assertEqual(lines.pop(1).rstrip(), expected_save)
                    self.assertEqual(b"".join(lines), original[netlist.name])
                    return subprocess.CompletedProcess(command, 0)

                with (mock.patch.object(tempfile, "tempdir", case),
                      mock.patch.object(run_simulations, "NETLISTS", [POWER_LATCH, FIRST])):
                    self.assertEqual(self.run_batch(simulate, *options), 0)
                if not keep:
                    folder, = folder.glob("board-simulation-*")
                for name, contents in original.items():
                    self.assertEqual((run_simulations.HERE / name).read_bytes(), contents)
                    self.assertTrue((folder / name).with_suffix(".log").is_file())
                    self.assertEqual((folder / name).with_suffix(".raw").exists(), keep)

    def test_conflicting_waveform_modes_are_rejected_before_launch(self):
        simulate = mock.Mock()
        with self.assertRaises(SystemExit) as error:
            self.run_batch(simulate, "--compact-waveforms", "--full-waveforms")
        self.assertEqual(error.exception.code, 2)
        simulate.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_default_split_vendor_run_keeps_only_the_failed_scenario(self):
        vendor = self.root / "vendor"
        vendor.mkdir()
        (vendor / "TPS63802_TRANS.LIB").touch()
        visited = []

        def simulate(command, **options):
            scenario = len(visited) + 1
            if visited:
                self.assertEqual(visited[-1].with_suffix(".raw").exists(), scenario == 3)
            voltage = 4 if scenario == 2 else 2
            visited.append(self.write_outputs(command, f"marker: V(test)={voltage}\n"))
            return subprocess.CompletedProcess(command, 0)

        self.assertEqual(self.run_batch(simulate, "--vendor-models", str(vendor), "--netlists", STARTUP), 1)
        work = self.automatic_folder()
        self.assertEqual(sorted(path.name for path in work.glob("*.raw")), ["converter_startup_scenario_2.raw"])
        self.assertEqual(len(list(work.glob("*.log"))), 6)
        self.assertIn("| 2 | 2 | 4 | 1 … 3 | V | test | FAIL |", self.stdout.getvalue())

    def test_failed_scenario_with_passing_readings_fails_the_batch(self):
        vendor = self.root / "vendor"
        vendor.mkdir()
        (vendor / "TPS63802_TRANS.LIB").touch()
        failed_scenario = "converter_startup_scenario_2"

        def simulate(command, **options):
            failed = pathlib.Path(command[-1]).stem == failed_scenario
            voltage = 2.5 if failed else 2
            self.write_outputs(command, f"marker: V(test)={voltage}\n")
            return subprocess.CompletedProcess(command, 7 if failed else 0)

        status = self.run_batch(simulate, "--vendor-models", str(vendor), "--netlists", STARTUP)
        work = self.automatic_folder()
        self.assertEqual(list(work.glob("*.raw")), [work / f"{failed_scenario}.raw"])
        self.assertEqual(len(list(work.glob("*.log"))), 6)
        self.assertIn(f"{failed_scenario}.net: LTspice exited with status 7", self.stdout.getvalue())
        self.assertIn(f"{STARTUP}: 6 steps", self.stdout.getvalue())
        self.assertIn("| 2 | 2 | 2.5 | 1 … 3 | V | test | pass |", self.stdout.getvalue())
        self.assertEqual(status, 1)

    def test_existing_keep_directory_is_protected(self):
        keep = self.root / "existing"
        keep.mkdir()
        files = {f"{pathlib.Path(FIRST).stem}.{extension}": extension.encode()
                 for extension in ("log", "raw", "net")}
        files["params.inc"] = b"caller parameters"
        for name, contents in files.items():
            (keep / name).write_bytes(contents)
        simulate = mock.Mock()
        with self.assertRaises(SystemExit) as error:
            self.run_batch(simulate, "--keep", str(keep))
        self.assertEqual(error.exception.code, 2)
        simulate.assert_not_called()
        self.assertEqual({path.name: path.read_bytes() for path in keep.iterdir()}, files)

    def test_failures_preserve_evidence_and_survive_a_later_success(self):
        for failure, log, process_message in (
            ("missing log", None, "no log"),
            ("log error", MEASUREMENT_LOG + "\nERROR: engine diagnostic\n", "engine diagnostic"),
            ("singular matrix", MEASUREMENT_LOG + "\nSingular matrix\n", "Singular matrix"),
            ("timeout", MEASUREMENT_LOG, "stopped after 1800 s"),
            ("nonzero exit", MEASUREMENT_LOG, "LTspice exited with status 7"),
            ("missing measurement", MEASUREMENT_LOG.replace("2.5", "FAIL'ed"), "without a result"),
            ("non-finite measurement", MEASUREMENT_LOG.replace("2.5", "NaN"), "without a result"),
        ):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory(dir=self.root) as case:
                self.arguments[:] = self.arguments[:3]
                self.stdout.seek(0)
                self.stdout.truncate()
                self.stderr.seek(0)
                self.stderr.truncate()

                def simulate(command, **options):
                    if pathlib.Path(command[-1]).name == SECOND:
                        self.write_outputs(command)
                        return subprocess.CompletedProcess(command, 0)
                    self.write_outputs(command, log)
                    if failure == "timeout":
                        raise subprocess.TimeoutExpired(command, options["timeout"], stderr=b"timeout details")
                    if failure == "nonzero exit":
                        return subprocess.CompletedProcess(command, 7, stderr=b"process details")
                    if failure == "missing log":
                        return subprocess.CompletedProcess(command, 0, stderr=b"missing log details")
                    return subprocess.CompletedProcess(command, 0)

                with mock.patch.object(tempfile, "tempdir", case):
                    status = self.run_batch(simulate)
                work, = pathlib.Path(case).glob("board-simulation-*")
                self.assertEqual((work / FIRST).with_suffix(".raw").read_bytes(), WAVEFORM)
                self.assertFalse((work / SECOND).with_suffix(".raw").exists())
                self.assertEqual((work / SECOND).with_suffix(".log").read_text(encoding="ascii"), MEASUREMENT_LOG)
                if log is not None:
                    self.assertEqual((work / FIRST).with_suffix(".log").read_text(encoding="ascii"), log)
                if failure in {"log error", "singular matrix", "timeout", "nonzero exit"}:
                    self.assertEqual(self.stdout.getvalue().count("| 2 | 2.5 | 2.5 | 1 … 3 | V | test | pass |"), 2)
                self.assertIn(process_message, self.stdout.getvalue())
                if failure in {"timeout", "nonzero exit", "missing log"}:
                    self.assertIn("details", self.stderr.getvalue())
                self.assertEqual(status, 1)

    def test_locked_waveform_reports_cleanup_failure_and_keeps_results(self):
        def simulate(command, **options):
            self.write_outputs(command)
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(pathlib.Path, "unlink", side_effect=PermissionError("waveform is busy")):
            self.assertEqual(self.run_batch(simulate, "--netlists", FIRST), 0)
        work = self.automatic_folder()
        self.assertTrue((work / FIRST).with_suffix(".raw").is_file())
        self.assertIn("waveform is busy", self.stderr.getvalue())
        self.assertIn("| test | pass |", self.stdout.getvalue())

    def test_rounding_cannot_hide_a_limit_violation(self):
        def simulate(command, **options):
            self.write_outputs(command, MEASUREMENT_LOG.replace("1 2\n  2 2.5", "1 0.99999\n  2 3.00001"))
            return subprocess.CompletedProcess(command, 0)

        self.assertEqual(self.run_batch(simulate, "--netlists", FIRST), 1)
        self.assertIn("0.99999 < 1 V", self.stdout.getvalue())
        self.assertIn("3.00001 > 3 V", self.stdout.getvalue())
        self.assertTrue((self.automatic_folder() / FIRST).with_suffix(".raw").exists())

    def test_log_parsing_exception_preserves_the_log_and_waveform(self):
        malformed = "marker: V(test)=1e\n"

        def simulate(command, **options):
            self.write_outputs(command, malformed)
            return subprocess.CompletedProcess(command, 0)

        with self.assertRaises(ValueError):
            self.run_batch(simulate, "--netlists", FIRST)
        work = self.automatic_folder()
        self.assertIn(str(work), self.stderr.getvalue())
        self.assertEqual((work / FIRST).with_suffix(".log").read_text(encoding="ascii"), malformed)
        self.assertEqual((work / FIRST).with_suffix(".raw").read_bytes(), WAVEFORM)


if __name__ == "__main__":
    unittest.main()
