from pathlib import Path

import pytest

from c3g import cli
from c3g.utils.cpu_guard import CPUOnlyError, assert_cpu_only, find_cuda_code_paths


CPU_ENV = {
    "C3G_DEVICE": "cpu",
    "CUDA_VISIBLE_DEVICES": "",
}


def test_cpu_selected_even_if_cuda_hardware_is_visible_to_probe():
    report = assert_cpu_only(
        environ=CPU_ENV,
        cuda_available_probe=lambda: True,
    )
    assert report.selected_device == "cpu"
    assert report.torch_cuda_available is True


@pytest.mark.parametrize("device", ["cuda", "cuda:0", "mps", "auto"])
def test_non_cpu_config_is_rejected(device):
    with pytest.raises(CPUOnlyError, match="only supports device='cpu'"):
        assert_cpu_only(
            config_device=device,
            environ=CPU_ENV,
            cuda_available_probe=lambda: False,
        )


def test_visible_cuda_devices_are_rejected():
    with pytest.raises(CPUOnlyError, match="must be empty"):
        assert_cpu_only(
            environ={"C3G_DEVICE": "cpu", "CUDA_VISIBLE_DEVICES": "0"},
            cuda_available_probe=lambda: False,
        )


def test_missing_explicit_cpu_environment_is_rejected():
    with pytest.raises(CPUOnlyError, match="C3G_DEVICE"):
        assert_cpu_only(environ={}, cuda_available_probe=lambda: False)


@pytest.mark.parametrize(
    "source, expected_rule",
    [
        ("value = tensor.cuda()\n", "cuda_method_call"),
        ("value = tensor.to('cuda:0')\n", "explicit_cuda_device_call"),
        ("device = 'cuda'\n", "explicit_cuda_device_assignment"),
    ],
)
def test_static_cuda_paths_are_detected(tmp_path, source, expected_rule):
    source_path = tmp_path / "unsafe.py"
    source_path.write_text(source, encoding="utf-8")
    findings, scanned = find_cuda_code_paths([source_path])
    assert scanned == 1
    assert [finding.rule for finding in findings] == [expected_rule]


def test_safe_cpu_source_passes_static_audit(tmp_path):
    source_path = tmp_path / "safe.py"
    source_path.write_text("device = 'cpu'\n", encoding="utf-8")
    report = assert_cpu_only(
        source_paths=[source_path],
        environ=CPU_ENV,
        cuda_available_probe=lambda: False,
    )
    assert report.scanned_python_files == 1


def test_cli_calls_cpu_guard(monkeypatch):
    calls = []

    class Report:
        def to_dict(self):
            return {"selected_device": "cpu"}

    def fake_guard(config_device):
        calls.append(config_device)
        return Report()

    monkeypatch.setattr(cli, "assert_cpu_only", fake_guard)
    assert cli.main(["--device", "cpu"]) == 0
    assert calls == ["cpu"]
