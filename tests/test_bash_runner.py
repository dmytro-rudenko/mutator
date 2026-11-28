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
