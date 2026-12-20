"""Runs the rules of the design against the prototype.

    uv run python docs/design/bootstraps/prototype/check.py
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import proto  # noqa: E402
from proto import Bootstrap, Param  # noqa: E402


def make(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


class TokensTestCase(unittest.TestCase):
    def test_what_is_not_a_placeholder(self):
        text = "@property\nmail me@example.com\n@echo\n$@\n@a@\n"
        self.assertEqual(proto.scan(text), set())
        self.assertEqual(proto.render(text, {}), text)

    def test_escape(self):
        self.assertEqual(proto.render("a@@b @@X@@", {}), "a@b @X@")
        self.assertEqual(proto.scan("@@X@@"), set())

    def test_adjacent_and_repeated(self):
        values = {"a": "1", "b": "2"}
        self.assertEqual(proto.render("@A@@B@@A@", values), "12" "1")

    def test_unknown_placeholder_names_file_and_line(self):
        with self.assertRaisesRegex(proto.UnknownPlaceholder, r"x.txt:2: .*@X@"):
            proto.render("ok\n@X@\n", {}, "x.txt")


class ParamsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def describe(self, files: dict[str, str], **kw):
        root = make(self.tmp / "b", {"__init__.py": "", **files})
        return proto.describe(Bootstrap(root, **kw))

    def names(self, params):
        return [p.name for p in params]

    def test_entity_asks_for_the_name_alone(self):
        d = self.describe({"@PYTHON_NAME@.py.tmpl": "class @CLASS_NAME@: ..."})
        self.assertEqual(self.names(d.required), ["name"])
        self.assertEqual(self.names(d.optional), ["class_name", "python_name"])

    def test_no_name_when_nothing_uses_it(self):
        d = self.describe({"Makefile.tmpl": "PYTHONS = @PYTHON@\n"})
        self.assertEqual(d.required, [])
        self.assertEqual(self.names(d.optional), ["python"])

    def test_a_param_not_used_is_not_an_option(self):
        d = self.describe(
            {"a.txt.tmpl": "@NAME@"}, params=[Param("repo", ""), Param("x")]
        )
        self.assertEqual(self.names(d.required), ["name"])
        self.assertEqual(d.optional, [])

    def test_declared_required_param(self):
        d = self.describe(
            {"a.txt.tmpl": "@OWNER@"}, params=[Param("owner", help="who")]
        )
        self.assertEqual(self.names(d.required), ["owner"])

    def test_a_typo_is_an_error_not_an_option(self):
        with self.assertRaisesRegex(proto.UnknownPlaceholder, "@CLASS_NAEM@"):
            self.describe({"a.txt.tmpl": "@CLASS_NAEM@"})

    def test_not_a_template_is_not_scanned(self):
        d = self.describe({"README.md": "@WHATEVER@ stays"})
        self.assertEqual((d.required, d.optional), ([], []))

    def test_a_cycle_of_defaults(self):
        params = [
            Param("a", lambda v: v["b"]),
            Param("b", lambda v: v["a"]),
        ]
        with self.assertRaisesRegex(proto.BootstrapError, "cycle"):
            proto.Values({p.name: p for p in params}, {})["a"]


class PinTestCase(unittest.TestCase):
    def pin(self, version: str) -> str:
        values = proto.Values({}, {})
        return proto.pin("x", lambda _: version)(values)

    def test_the_next_minor_is_the_border(self):
        self.assertEqual(self.pin("1.2.3"), ">=1.2.3,<1.3")
        self.assertEqual(self.pin("0.11.0"), ">=0.11.0,<0.12")

    def test_a_pre_release_and_a_local_part_are_cut(self):
        self.assertEqual(self.pin("1.2.3rc1"), ">=1.2.3,<1.3")
        self.assertEqual(self.pin("1.2.3+local.4"), ">=1.2.3,<1.3")

    def test_not_a_release_is_missing(self):
        with self.assertRaises(proto.Missing):
            self.pin("dev")

    def test_a_param_of_a_template(self):
        tmp = Path(tempfile.mkdtemp())
        root = make(tmp / "b", {"pyproject.toml.tmpl": "ingots @INGOTS@\n"})
        b = Bootstrap(
            root, params=[Param("ingots", proto.pin("x", lambda _: "1.2.3"))]
        )
        d = proto.describe(b)
        self.assertEqual(d.required, [])
        self.assertEqual([p.name for p in d.optional], ["ingots"])
        proto.plan(b, tmp / "out", {}).apply()
        self.assertEqual(
            (tmp / "out/pyproject.toml").read_text(), "ingots >=1.2.3,<1.3\n"
        )
        # the option wins over the pin
        out = tmp / "out2"
        proto.plan(b, out, {"ingots": ">=9"}).apply()
        self.assertIn(">=9", (out / "pyproject.toml").read_text())


class PlanTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.dest = self.tmp / "out"

    def bootstrap(self, files: dict[str, str], **kw) -> Bootstrap:
        root = make(self.tmp / "b", {"__init__.py": "", **files})
        return Bootstrap(root, **kw)

    def test_build(self):
        b = self.bootstrap(
            {
                "dot-gitignore": ".venv\n",
                "@PYTHON_NAME@/__init__.py.tmpl": "NAME = '@UPPER_NAME@'\n",
                "dot-github/workflows/ci.yml.tmpl": "${{ matrix.python }}\n",
                "Makefile.tmpl": "x:\n\t@echo $@ @@ done\n",
            }
        )
        proto.plan(b, self.dest, {"name": "random-fish"}).apply()
        self.assertEqual((self.dest / ".gitignore").read_text(), ".venv\n")
        self.assertEqual(
            (self.dest / "random_fish/__init__.py").read_text(),
            "NAME = 'RANDOM_FISH'\n",
        )
        self.assertIn(
            "${{ matrix.python }}",
            (self.dest / ".github/workflows/ci.yml").read_text(),
        )
        self.assertIn("@echo $@ @ done", (self.dest / "Makefile").read_text())
        self.assertFalse((self.dest / "__init__.py").exists())

    def test_a_missing_param_writes_nothing(self):
        b = self.bootstrap({"a.txt.tmpl": "@NAME@"})
        with self.assertRaises(proto.MissingParams) as ctx:
            proto.plan(b, self.dest, {})
        self.assertEqual(ctx.exception.names, ["name"])
        self.assertFalse(self.dest.exists())

    def test_an_invalid_value_writes_nothing(self):
        b = self.bootstrap({"a.txt.tmpl": "@NAME@"})
        with self.assertRaisesRegex(proto.BootstrapError, "--name"):
            proto.plan(b, self.dest, {"name": "../../etc"})
        self.assertFalse(self.dest.exists())

    def test_a_value_cannot_lead_out_of_the_destination(self):
        b = self.bootstrap({"@WHERE@/a.txt": "x"}, params=[Param("where")])
        with self.assertRaisesRegex(proto.BootstrapError, "outside"):
            proto.plan(b, self.dest, {"where": "../up"})

    def test_conflicts(self):
        b = self.bootstrap({"a.txt": "new"})
        self.dest.mkdir()
        (self.dest / "a.txt").write_text("old")
        p = proto.plan(b, self.dest, {})
        with self.assertRaises(proto.Conflict):
            p.apply()
        self.assertEqual((self.dest / "a.txt").read_text(), "old")
        p.apply(on_conflict="skip")
        self.assertEqual((self.dest / "a.txt").read_text(), "old")
        p.apply(on_conflict="overwrite")
        self.assertEqual((self.dest / "a.txt").read_text(), "new")

    def test_the_plan_is_the_dry_run(self):
        b = self.bootstrap({"a.txt": "1", "d/b.txt.tmpl": "@NAME@"})
        p = proto.plan(b, self.dest, {"name": "x-y"})
        self.assertEqual(
            sorted(f.dest.relative_to(self.dest).as_posix() for f in p.files),
            ["a.txt", "d/b.txt"],
        )
        self.assertFalse(self.dest.exists())


class IncludesTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def b(self, name: str, files: dict[str, str], **kw) -> Bootstrap:
        return Bootstrap(make(self.tmp / name, files), **kw)

    def test_own_files_win_and_params_join(self):
        kit = self.b("kit", {"Makefile.tmpl": "kit @PYTHON@", "k.txt": "k"})
        lib = self.b(
            "lib",
            {"Makefile.tmpl": "lib @NAME@"},
            includes=[kit],
            params=[Param("repo", "")],
        )
        p = proto.plan(lib, self.tmp / "out", {"name": "x"})
        by = {f.dest.name: f.content.decode() for f in p.files}
        self.assertEqual(by, {"Makefile": "lib x", "k.txt": "k"})
        self.assertIn("repo", lib.all_params())

    def test_two_includes_on_one_path_is_an_error(self):
        a = self.b("a", {"x.txt": "a"})
        b = self.b("b", {"x.txt": "b"})
        top = self.b("top", {"y.txt": "y"}, includes=[a, b])
        with self.assertRaises(proto.Conflict):
            top.files()

    def test_the_includer_may_override_both(self):
        a = self.b("a", {"x.txt": "a"})
        b = self.b("b", {"x.txt": "b"})
        top = self.b("top", {"x.txt": "top"}, includes=[a, b])
        src, owner = top.files()[Path("x.txt")]
        self.assertEqual(src.read_text(), "top")
        self.assertIs(owner, top)


if __name__ == "__main__":
    unittest.main()
