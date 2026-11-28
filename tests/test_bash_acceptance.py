from pathlib import Path

from mutator.cli import run
from mutator.coverage import covered_lines
from mutator.functions import sites_in_file
from mutator.runner import test_plan as plan_command

SRC = """f() {
  if [ "$1" -gt 1 ] && [[ $a == b || -z "$c" ]]; then return 0; fi
  ! true
  (( n * 2 >= 1 ))
  y=$(( a / 2 ))
}
_g() { false; }
echo top || exit 1
"""

COBERTURA = """<?xml version="1.0" ?>
<!DOCTYPE coverage SYSTEM "http://cobertura.sourceforge.net/xml/coverage-04.dtd">
<coverage line-rate="0.5" version="1.9"><sources><source>{root}/</source></sources>
<packages><package name="p"><classes><class name="x_sh" filename="x.sh" line-rate="0.5">
<lines><line number="1" hits="1"/><line number="2" hits="0"/></lines>
</class></classes></package></packages></coverage>
"""


def _sites(root: Path, relative: str, source: str):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)
    return sites_in_file(source, path, root, relative)


def test_bash_mutation_sites(tmp_path):
    sites = _sites(tmp_path, "hooks/x.sh", SRC)
    pairs = {(site.original, site.mutant, site.form_id) for site in sites}
    assert {
        ("-gt", "-ge", "defn/f"),
        ("&&", "||", "defn/f"),
        ("==", "!=", "defn/f"),
        ("||", "&&", "defn/f"),
        ("-z", "-n", "defn/f"),
        ("0", "1", "defn/f"),
        ("!", "", "defn/f"),
        ("true", "false", "defn/f"),
        ("*", "/", "defn/f"),
        (">=", ">", "defn/f"),
        ("false", "true", "defn-/_g"),
        ("||", "&&", "defn/<main>"),
        ("1", "0", "defn/<main>"),
    } <= pairs
    assert not any(site.original == "/" for site in sites)
    assert {site.namespace for site in sites} == {"hooks.x"}


def test_a_script_without_functions_has_main_sites(tmp_path):
    sites = _sites(tmp_path, "nudge.sh", 'if [ -n "$X" ]; then exit 0; fi\n')
    assert {site.form_id for site in sites} == {"defn/<main>"}
    assert ("-n", "-z") in {(site.original, site.mutant) for site in sites}


def test_bash_test_plan_prefers_tests_named_after_the_source(tmp_path):
    (tmp_path / "hooks").mkdir()
    for name in ["x.sh", "x.test.sh", "y.test.sh"]:
        (tmp_path / "hooks" / name).write_text("")
    command, cwd = plan_command(tmp_path, tmp_path / "hooks" / "x.sh", "bash", None)
    assert (command, cwd) == ("bash hooks/x.test.sh", tmp_path.resolve())
    command, _ = plan_command(tmp_path, tmp_path / "hooks" / "z.sh", "bash", None)
    assert command == "bash hooks/x.test.sh && bash hooks/y.test.sh"


def test_bash_coverage_reads_kcov_cobertura(tmp_path, monkeypatch):
    monkeypatch.setenv("KCOV", "/bin/true")
    source = tmp_path / "x.sh"
    source.write_text("a\nb\n")
    report = tmp_path / "target" / "coverage" / "bash" / "0" / "x.sh"
    report.mkdir(parents=True)
    (report / "cobertura.xml").write_text(COBERTURA.format(root=tmp_path.resolve().as_posix()))
    assert covered_lines(tmp_path, source, "bash") == {1}


def test_bash_without_kcov_covers_every_line(tmp_path, monkeypatch):
    monkeypatch.delenv("KCOV", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    source = tmp_path / "x.sh"
    source.write_text("a\nb\nc\n")
    assert covered_lines(tmp_path, source, "bash") == {1, 2, 3}


def test_bash_mutants_run_against_bash_tests(tmp_path):
    (tmp_path / "x.sh").write_text('big() { if [ "$1" -gt 1 ]; then echo yes; else echo no; fi; }\n')
    (tmp_path / "x.test.sh").write_text(
        '. "$(dirname "$0")/x.sh"\n[ "$(big 2)" = yes ] || exit 1\n[ "$(big 1)" = no ] || exit 1\n'
    )
    code = run(["--root", str(tmp_path), "--no-coverage", str(tmp_path / "x.sh")])
    assert code in (0, 3)
    assert ":killed" in (tmp_path / ".metrics" / "mutate" / "x.edn").read_text()
