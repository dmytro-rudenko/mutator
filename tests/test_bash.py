from pathlib import Path

from mutator.functions import is_private, sites_in_file


def _sites(tmp_path: Path, source: str, relative: str = "hooks/x.sh"):
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return sites_in_file(source, path, tmp_path, relative)


def _pairs(sites):
    return {(site.original, site.mutant) for site in sites}


def test_bash_strings_and_comments_are_not_mutated(tmp_path):
    source = """f() {
  echo "-gt && 1"   # -eq 0 && 1
  echo '[ 1 -gt 0 ] || true'
  [ "$1" -gt 2 ]
}
"""
    sites = _sites(tmp_path, source)
    assert _pairs(sites) == {("-gt", "-ge")}
    assert {site.form_id for site in sites} == {"defn/f"}


def test_bash_true_and_false_are_mutated_only_as_commands(tmp_path):
    source = """f() {
  echo true false
  true
}
"""
    sites = _sites(tmp_path, source)
    assert _pairs(sites) == {("true", "false")}
    assert [site.anchor_line for site in sites] == [3]


def test_a_nested_bash_function_owns_its_own_sites(tmp_path):
    source = """outer() {
  inner() { [ "$1" -lt 2 ]; }
  [ "$1" -gt 2 ]
}
"""
    sites = _sites(tmp_path, source, "lib/nest.sh")
    by_form: dict[str, set[tuple[str, str]]] = {}
    for site in sites:
        by_form.setdefault(site.form_id, set()).add((site.original, site.mutant))
    assert by_form == {
        "defn/inner": {("-lt", "-le")},
        "defn/outer": {("-gt", "-ge")},
    }
    assert {site.namespace for site in sites} == {"lib.nest"}


def test_bash_test_connectives_a_and_o_are_not_mutated(tmp_path):
    source = """f() {
  [ -z "$1" -a -n "$2" -o -z "$3" ]
}
"""
    pairs = _pairs(_sites(tmp_path, source))
    assert pairs == {("-z", "-n"), ("-n", "-z")}


def test_a_single_equals_in_a_bash_test_becomes_not_equals(tmp_path):
    sites = _sites(tmp_path, 'f() { [ "$1" = a ]; }\n')
    assert _pairs(sites) == {("=", "!=")}


def test_arithmetic_assignment_in_bash_is_not_turned_into_not_equals(tmp_path):
    source = "f() {\n  (( n = 5 ))\n  for ((i = 0; i < 3; i++)); do :; done\n}\n"
    assert ("=", "!=") not in _pairs(_sites(tmp_path, source))


def test_unary_minus_in_bash_arithmetic_is_not_deleted(tmp_path):
    source = "f() {\n  x=$(( -y ))\n  [[ -1 -eq $x ]]\n}\n"
    assert ("-", "") not in _pairs(_sites(tmp_path, source))


def test_an_equals_in_double_brackets_with_a_connective_becomes_not_equals(tmp_path):
    sites = _sites(tmp_path, 'f() { [[ $a = b && $c = d ]]; }\n')
    assert _described(sites).count(("=", "!=")) == 2


def test_bash_functions_starting_with_an_underscore_are_private(tmp_path):
    source = "f() { :; }\n_g() { :; }\n"
    assert is_private("bash", "_g", source, 2, 2) is True
    assert is_private("bash", "f", source, 1, 1) is False
    assert is_private("bash", "<main>", source, 1, 2) is False


def _described(sites):
    return [(site.original, site.mutant) for site in sites]


def test_a_logical_operator_inside_double_brackets_is_mutated_once(tmp_path):
    sites = _sites(tmp_path, "f() { [[ $a && $b ]]; }\n")
    assert _described(sites) == [("&&", "||")]


def test_only_the_operator_of_a_bash_command_list_is_mutated(tmp_path):
    sites = _sites(tmp_path, "f() {\n  a; b && c\n}\n")
    assert _described(sites) == [("&&", "||")]


def test_a_negation_inside_double_brackets_is_removed_once(tmp_path):
    sites = _sites(tmp_path, 'f() { [[ ! -z "$x" ]]; }\n')
    assert sorted(_described(sites)) == [("!", ""), ("-z", "-n")]


def test_a_negated_bash_command_loses_its_bang_once(tmp_path):
    sites = _sites(tmp_path, "f() { ! grep x y; }\n")
    assert _described(sites) == [("!", "")]


def test_a_bash_site_in_a_branch_body_is_anchored_to_its_own_line(tmp_path):
    source = """f() {
  if [ "$1" -gt 1 ]; then
    true
  fi
}
"""
    sites = _sites(tmp_path, source)
    assert [(site.original, site.line, site.anchor_line) for site in sites] == [
        ("-gt", 2, 2),
        ("1", 2, 2),
        ("true", 3, 3),
    ]
