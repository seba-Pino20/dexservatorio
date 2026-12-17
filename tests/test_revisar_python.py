import ast
import io

import pytest

from config import settings
from scripts import revisar_python as rp


@pytest.mark.parametrize("version", [(3, 11, 0), (3, 12, 7), (3, 13, 1), (3, 14, 0), (3, 14, 2)])
def test_desktop_versions_with_wheels_for_every_package_are_accepted(version):
    assert rp.problem(version, "AMD64") is None


@pytest.mark.parametrize("version", [(2, 7, 18), (3, 9, 13), (3, 10, 12), (3, 14, 1), (3, 15, 0)])
def test_desktop_versions_without_wheels_get_one_line_saying_what_is_needed(version):
    message = rp.problem(version, "AMD64")
    assert message and "\n" not in message
    assert message.startswith("Python %d.%d.%d no sirve" % version) and "3.11 a 3.14 (sin 3.14.1)" in message


def test_jetson_only_accepts_python_310():
    assert rp.problem((3, 10, 12), "aarch64") is None
    for version in ((3, 8, 10), (3, 11, 4), (3, 12, 3)):
        message = rp.problem(version, "aarch64")
        assert "Jetson" in message and "3.10" in message and "\n" not in message


def test_exit_if_unsupported_stops_with_code_2_and_the_message():
    stream = io.StringIO()
    with pytest.raises(SystemExit) as stop:
        rp.exit_if_unsupported((3, 15, 0), "AMD64", stream)
    assert stop.value.code == 2 == settings.CONFIG_ERROR_EXIT_CODE
    assert stream.getvalue().count("\n") == 1 and "3.15.0" in stream.getvalue()


def test_this_pc_python_is_accepted():
    assert rp.problem() is None and rp.main() == 0


def test_checker_uses_only_old_syntax_and_the_standard_library():
    source = (settings.BASE_DIR / "scripts" / "revisar_python.py").read_text(encoding="utf-8")
    ast.parse(source, feature_version=(3, 4))
    imports = {node.names[0].name for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Import)}
    assert imports <= {"platform", "sys"}
    assert 'f"' not in source and "f'" not in source


@pytest.mark.parametrize("name,line", [
    ("iniciar_demo.bat", r'".venv\Scripts\python.exe" -m scripts.revisar_python'),
    ("instalar_requisitos.bat", "%PY_CMD% -m scripts.revisar_python"),
    ("iniciar_demo.sh", '"$PY" -m scripts.revisar_python || falla'),
    ("instalar_requisitos_jetson.sh", "python3 -m scripts.revisar_python || exit 1"),
])
def test_installers_and_starters_check_python_first(name, line):
    text = (settings.BASE_DIR / name).read_text(encoding="utf-8")
    assert line in text
    # antes de cualquier pip install o arranque del supervisor
    position = text.index(line)
    for later in ("pip install", "scripts.supervisor", "venv --system-site-packages"):
        if later in text:
            assert text.index(later) > position, later


@pytest.mark.parametrize("module", ["scripts/iniciar_servidor.py", "scripts/supervisor.py"])
def test_server_and_supervisor_check_python_before_other_imports(module):
    text = (settings.BASE_DIR / module).read_text(encoding="utf-8")
    assert text.index("exit_if_unsupported()") < text.index("from backend")


def test_installer_prints_the_version_without_percent_signs_that_cmd_would_eat():
    text = (settings.BASE_DIR / "instalar_requisitos.bat").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if "en {}'.format" in l)
    assert "%d" not in line and "%s" not in line
