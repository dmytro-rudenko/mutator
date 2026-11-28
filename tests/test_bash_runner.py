from pathlib import Path

from mutator.runner import test_plan as plan_command


def _touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")


def test_a_bats_test_runs_through_bats(tmp_path):
    _touch(tmp_path, "lib/x.sh", "test/x.bats")
    command, cwd = plan_command(tmp_path, tmp_path / "lib" / "x.sh", "bash", None)
    assert (command, cwd) == ("bats test/x.bats", tmp_path.resolve())


def test_each_bash_test_name_pairs_with_its_source(tmp_path):
    _touch(tmp_path, "x.sh", "x_test.sh", "test_x.sh", "x.test.bash", "xy.test.sh")
    command, _ = plan_command(tmp_path, tmp_path / "x.sh", "bash", None)
    assert command == "bash test_x.sh && bash x.test.bash && bash x_test.sh"


def test_a_test_command_overrides_the_bash_plan(tmp_path):
    _touch(tmp_path, "x.sh", "x.test.sh")
    command, cwd = plan_command(tmp_path, tmp_path / "x.sh", "bash", "make check")
    assert (command, cwd) == ("make check", tmp_path.resolve())


def test_a_test_path_with_a_space_is_quoted(tmp_path):
    _touch(tmp_path, "my dir/x.sh", "my dir/x.test.sh")
    command, _ = plan_command(tmp_path, tmp_path / "my dir" / "x.sh", "bash", None)
    assert command == "bash 'my dir/x.test.sh'"


def test_no_bash_tests_means_the_baseline_fails(tmp_path):
    _touch(tmp_path, "x.sh")
    assert plan_command(tmp_path, tmp_path / "x.sh", "bash", None) == (["false"], tmp_path.resolve())


COBERTURA = """<?xml version="1.0" ?>
<coverage><sources><source>{root}/</source></sources>
<packages><package name="p"><classes><class name="x_sh" filename="x.sh">
<lines><line number="1" hits="1"/><line number="2" hits="0"/></lines>
</class></classes></package></packages></coverage>
"""


def test_an_existing_bash_report_is_read_without_kcov(tmp_path, monkeypatch):
    from mutator.coverage import covered_lines

    monkeypatch.delenv("KCOV", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    source = tmp_path / "x.sh"
    source.write_text("a\nb\n")
    report = tmp_path / "target" / "coverage" / "bash" / "0" / "x.sh"
    report.mkdir(parents=True)
    (report / "cobertura.xml").write_text(COBERTURA.format(root=tmp_path.resolve().as_posix()))
    assert covered_lines(tmp_path, source, "bash") == {1}


def test_without_kcov_a_non_ascii_script_covers_every_line(tmp_path, monkeypatch):
    from mutator.coverage import covered_lines

    monkeypatch.delenv("KCOV", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    monkeypatch.setenv("LC_ALL", "C")
    source = tmp_path / "x.sh"
    source.write_bytes("echo 'привіт'\necho ok\n".encode("utf-8"))
    assert covered_lines(tmp_path, source, "bash") == {1, 2}


def test_with_kcov_a_script_missing_from_the_report_is_absent(tmp_path, monkeypatch):
    from mutator.coverage import covered_lines

    monkeypatch.delenv("KCOV", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/kcov")
    source = tmp_path / "x.sh"
    source.write_text("a\nb\n")
    assert covered_lines(tmp_path, source, "bash") is None


def test_an_unavailable_marker_covers_every_line_even_with_kcov(tmp_path, monkeypatch):
    from mutator.coverage import covered_lines

    monkeypatch.delenv("KCOV", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/kcov")
    source = tmp_path / "x.sh"
    source.write_text("a\nb\nc\n")
    marker = tmp_path / "target" / "coverage" / "bash" / "unavailable"
    marker.parent.mkdir(parents=True)
    marker.write_text("")
    assert covered_lines(tmp_path, source, "bash") == {1, 2, 3}


def test_a_bash_test_linked_from_outside_the_root_does_not_break_the_plan(tmp_path):
    root = tmp_path / "proj"
    outside = tmp_path / "elsewhere"
    _touch(root, "x.sh")
    _touch(outside, "x.test.sh")
    (root / "x.test.sh").symlink_to(outside / "x.test.sh")
    command, _ = plan_command(root, root / "x.sh", "bash", None)
    assert command.startswith("bash ") and command.endswith("x.test.sh")


def test_without_kcov_a_latin1_script_covers_every_line(tmp_path, monkeypatch):
    from mutator.coverage import covered_lines

    monkeypatch.delenv("KCOV", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    source = tmp_path / "x.sh"
    source.write_bytes("echo 'café'\necho ok\necho done\n".encode("latin-1"))
    assert covered_lines(tmp_path, source, "bash") == {1, 2, 3}
