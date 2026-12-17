import subprocess
import urllib.error

import pytest

from config import settings
from scripts import preparar_instalacion as prep

NEW_HEADER = "| NVIDIA-SMI 616.92      KMD Version: 616.92      CUDA UMD Version: 13.4     |"
OLD_HEADER = "| NVIDIA-SMI 560.94      Driver Version: 560.94      CUDA Version: 12.6     |"


def fake_run(header, code=0, name="NVIDIA GeForce RTX 4060"):
    def run(command, **kwargs):
        text = header if len(command) == 1 else name
        return subprocess.CompletedProcess(command, code, stdout=text + "\n", stderr="")
    return run


def test_requirements_give_the_cuda_index_the_common_packages_and_torch():
    index, common, torch = prep.read_requirements(settings.BASE_DIR / "requirements.txt")
    assert index.startswith("https://download.pytorch.org/whl/cu")
    assert [line.split("==")[0] for line in torch] == ["torch", "torchvision"]
    assert not any(line.startswith(("torch==", "torchvision==", "--")) for line in common)
    assert any(line.startswith("ultralytics==") for line in common)


def test_cuda_needed_comes_from_the_tag_of_requirements():
    assert prep.cuda_needed(["torch==2.14.1+cu126"]) == (12, 6)
    assert prep.cuda_needed(["torch==2.0.0+cu118"]) == (11, 8)
    assert prep.cuda_needed(["torch==9.0.0+cu130"]) == (13, 0)
    with pytest.raises(prep.InstallError):
        prep.cuda_needed(["torch==2.14.1"])


def test_cpu_lines_change_the_cuda_tag_for_cpu():
    assert prep.cpu_lines(["torch==2.14.1+cu126", "torchvision==0.29.1+cu126"]) == ["torch==2.14.1+cpu",
                                                                                     "torchvision==0.29.1+cpu"]


def test_cpu_lines_are_not_satisfied_by_an_installed_cuda_torch():
    # pip da por cumplido torch==2.14.1 con un 2.14.1+cu126, asi /cpu dejaba el torch con cuda
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version

    _, _, torch = prep.read_requirements(settings.BASE_DIR / "requirements.txt")
    for line in prep.cpu_lines(torch):
        name, version = line.split("==")
        cuda = Version(version.split("+")[0] + "+cu126")
        assert cuda not in SpecifierSet("==" + version), line
        assert Version(version) in SpecifierSet("==" + version)


def test_pip_would_reinstall_torch_with_cpu_over_the_cuda_one_of_this_venv():
    # sin descargar nada, --no-index, pip no da por cumplida la version +cpu si la instalada es +cu126
    import subprocess
    import sys

    import torch

    if "+cu" not in torch.__version__:
        pytest.skip("este .venv no tiene un torch con cuda")
    _, _, lines = prep.read_requirements(settings.BASE_DIR / "requirements.txt")
    line = prep.cpu_lines(lines)[0]
    result = subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--no-deps", "--no-index", line],
                            capture_output=True, text=True, timeout=120)
    assert "already satisfied" not in result.stdout, result.stdout


@pytest.mark.parametrize("header, version", [(NEW_HEADER, (13, 4)), (OLD_HEADER, (12, 6))])
def test_driver_reads_the_new_and_the_old_nvidia_smi_header(header, version):
    driver, name, reason = prep.read_driver(which=lambda _: "nvidia-smi", run=fake_run(header))
    assert driver == version and name == "NVIDIA GeForce RTX 4060" and reason == ""


def test_driver_without_nvidia_smi_says_there_is_no_nvidia_gpu():
    driver, _, reason = prep.read_driver(which=lambda _: None)
    assert driver is None and "No se encontro una GPU NVIDIA" in reason


def test_driver_that_fails_says_it_may_be_badly_installed():
    for run in (fake_run(NEW_HEADER, code=9), fake_run("sin version")):
        driver, _, reason = prep.read_driver(which=lambda _: "nvidia-smi", run=run)
        assert driver is None and "no respondio bien" in reason


def test_driver_that_cannot_start_is_handled():
    def broken(command, **kwargs):
        raise OSError("no arranca")

    driver, _, reason = prep.read_driver(which=lambda _: "nvidia-smi", run=broken)
    assert driver is None and "no respondio bien" in reason


def test_choose_gpu_only_when_the_driver_reaches_the_needed_cuda():
    assert prep.choose_mode(None, (12, 6), (12, 6), "RTX", "")[0] == "gpu"
    assert prep.choose_mode(None, (12, 6), (13, 4), "RTX", "")[0] == "gpu"
    mode, text = prep.choose_mode(None, (12, 6), (12, 4), "RTX", "")
    assert mode == "cpu" and "admite CUDA 12.4 y la GPU necesita 12.6 o mas" in text and "actualice" in text


def test_choose_cpu_without_gpu_and_with_cpu_forced():
    mode, text = prep.choose_mode(None, (12, 6), None, "", "No se encontro una GPU NVIDIA (falta nvidia-smi)")
    assert mode == "cpu" and text == "No se encontro una GPU NVIDIA (falta nvidia-smi): se instala PyTorch para CPU."
    assert prep.choose_mode("cpu", (12, 6), (13, 4), "RTX", "") == ("cpu", "Se instala PyTorch para CPU, como se pidio.")


def test_forced_gpu_without_a_gpu_that_serves_stops_with_the_reason():
    with pytest.raises(prep.InstallError, match="Se pidio /gpu pero no se encontro una GPU NVIDIA"):
        prep.choose_mode("gpu", (12, 6), None, "", "No se encontro una GPU NVIDIA (falta nvidia-smi)")
    assert prep.choose_mode("gpu", (12, 6), (12, 8), "", "")[0] == "gpu"


def test_internet_check_only_asks_for_headers_and_fails_on_any_url():
    seen = []

    class Reply:
        def close(self):
            pass

    def opener(request, timeout):
        seen.append(request.get_method())
        return Reply()

    assert prep.has_internet(["https://a/", "https://b/"], opener=opener) and seen == ["HEAD", "HEAD"]

    def offline(request, timeout):
        raise urllib.error.URLError("sin red")

    assert prep.has_internet(["https://a/"], opener=offline) is False


def test_venv_problem_is_none_without_venv_or_with_a_working_one(tmp_path):
    assert prep.venv_problem(python=tmp_path / "no_existe.exe") is None
    python = tmp_path / "python.exe"
    python.write_bytes(b"x")
    ok = lambda command, **kwargs: subprocess.CompletedProcess(command, 0, "", "")  # noqa: E731
    assert prep.venv_problem(python=python, run=ok) is None


def test_venv_problem_when_it_fails_or_cannot_start(tmp_path):
    python = tmp_path / "python.exe"
    python.write_bytes(b"x")
    wrong = lambda command, **kwargs: subprocess.CompletedProcess(command, 2, "Python 3.9.0 no sirve", "")  # noqa: E731

    def broken(command, **kwargs):
        raise OSError("no es un programa")

    for run in (wrong, broken):
        assert "no funciona en este PC" in prep.venv_problem(python=python, run=run)


def plan(tmp_path, forced=None, driver=((13, 4), "RTX", ""), online=True, venv=None, dry_run=False):
    lines = []
    mode = prep.prepare(tmp_path / "plan", forced=forced, dry_run=dry_run, driver_reader=lambda: driver,
                        internet=lambda urls: online, venv_check=lambda: venv, out=lines.append)
    return mode, lines


def test_prepare_writes_the_gpu_lists_and_the_plan_for_the_bat(tmp_path):
    mode, lines = plan(tmp_path)
    assert mode == "gpu"
    folder = tmp_path / "plan"
    assert all("+cu126" in line for line in (folder / "torch.txt").read_text(encoding="utf-8").split())
    assert "ultralytics==" in (folder / "principal.txt").read_text(encoding="utf-8")
    cmd = (folder / "plan.cmd").read_bytes().decode("ascii")
    assert '@set "DEX_MODO=gpu"' in cmd and "whl/cu126" in cmd and "2,8 GB" in cmd
    assert cmd.count("\r\n") == 3 and "\r\r" not in cmd
    sh = (folder / "plan.sh").read_bytes()
    assert b"\r" not in sh and b"DEX_MODO='gpu'" in sh and b"DEX_INDICE='https://download.pytorch.org/whl/cu126'" in sh


def test_prepare_with_cpu_forced_does_not_look_at_the_gpu(tmp_path):
    def no_gpu_reading():
        raise AssertionError("no debia leer la gpu")

    mode = prep.prepare(tmp_path / "plan", forced="cpu", driver_reader=no_gpu_reading, internet=lambda urls: True,
                        venv_check=lambda: None, out=lambda line: None)
    assert mode == "cpu" and b"DEX_MODO='cpu'" in (tmp_path / "plan" / "plan.sh").read_bytes()


def test_prepare_writes_the_cpu_lists_without_the_tag(tmp_path):
    mode, _ = plan(tmp_path, driver=(None, "", "No se encontro una GPU NVIDIA (falta nvidia-smi)"))
    folder = tmp_path / "plan"
    assert mode == "cpu" and "+cu" not in (folder / "torch.txt").read_text(encoding="utf-8")
    assert f'DEX_INDICE={prep.CPU_INDEX}"' in (folder / "plan.cmd").read_text(encoding="ascii")


def test_prepare_stops_without_internet_and_writes_nothing(tmp_path):
    with pytest.raises(prep.InstallError, match="Sin conexion a internet.*unos 2,8 GB"):
        plan(tmp_path, online=False)
    assert not (tmp_path / "plan").exists()


def test_prepare_checks_the_venv_before_internet(tmp_path):
    with pytest.raises(prep.InstallError, match="no funciona en este PC"):
        plan(tmp_path, online=False, venv="El .venv que ya existe no funciona en este PC")


def test_dry_run_reports_without_failing_or_writing(tmp_path):
    mode, lines = plan(tmp_path, online=False, dry_run=True)
    assert mode == "gpu" and "Modo prueba: no se crea ni se instala nada." in lines
    assert "Internet: NO, la instalacion real se detendria" in lines
    assert not (tmp_path / "plan").exists()


def test_main_returns_1_with_a_one_line_message(capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise prep.InstallError("Sin conexion a internet: prueba")

    monkeypatch.setattr(prep, "prepare", fail)
    assert prep.main(["carpeta"]) == 1
    assert capsys.readouterr().out.strip() == "Sin conexion a internet: prueba"


def test_certificate_and_http_errors_mean_the_site_answered():
    import ssl

    cert = urllib.error.URLError(ssl.SSLCertVerificationError(1, "unable to get issuer certificate"))
    http = urllib.error.HTTPError("https://a/", 403, "prohibido", {}, None)
    for error in (cert, http):
        def opener(request, timeout, error=error):
            raise error
        assert prep.has_internet(["https://a/"], opener=opener)


def test_site_root_keeps_only_scheme_and_host():
    assert prep.site_root("https://github.com/ultralytics/assets/releases/download/v0.0.0/torch.whl") == "https://github.com/"


def test_environment_check_for_linux_skips_local_wheels_and_reports_one_line():
    seen, lines = [], []
    ok = prep.check_environment(["https://github.com/a/torch.whl", "/media/pendrive/torch.whl"], venv_check=lambda: None,
                                internet=lambda urls: seen.extend(urls) or True, out=lines.append)
    assert ok == 0 and seen == [prep.PYPI_URL, "https://github.com/"] and lines == []
    assert prep.check_environment([], venv_check=lambda: None, internet=lambda urls: False, out=lines.append) == 1
    assert lines == ["Sin conexion a internet: la instalacion lo necesita una sola vez. Conecte el equipo y ejecute de nuevo."]
    lines.clear()
    assert prep.check_environment([], venv_check=lambda: "venv roto", internet=lambda urls: True, out=lines.append) == 1
    assert lines == ["venv roto"]


def test_venv_python_path_follows_the_system():
    import os

    expected = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    assert prep.VENV_PYTHON.parts[-2:] == expected and prep.VENV_PYTHON.parts[-3] == ".venv"
