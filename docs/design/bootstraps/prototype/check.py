"""Runs the rules of the design against the prototype.

    uv run python docs/design/bootstraps/prototype/check.py
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import proto  # noqa: E402
from proto import (  # noqa: E402
    AuthorParams,
    Bootstrap,
    DescriptionParams,
    NameParams,
    Param,
    Params,
    PythonVersionParams,
    computed,
)


def make(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


class TokensTestCase(unittest.TestCase):
    def render(self, text: str, **values: str) -> str:
        class P(Params):
            a = Param(default="1")
            b = Param(default="2")

        return proto.render(text, P(values))

    def test_what_is_not_a_placeholder(self):
        text = "@property\nmail me@example.com\n@echo\n$@\n@a@\n"
        self.assertEqual(proto.scan(text), set())
        self.assertEqual(self.render(text), text)

    def test_escape(self):
        self.assertEqual(self.render("a@@b @@X@@"), "a@b @X@")
        self.assertEqual(proto.scan("@@X@@"), set())

    def test_adjacent_and_repeated(self):
        self.assertEqual(self.render("@A@@B@@A@"), "121")

    def test_unknown_placeholder_names_file_and_line(self):
        with self.assertRaisesRegex(proto.UnknownPlaceholder, r"x.txt:2: .*@X@"):
            proto.render("ok\n@X@\n", Params(), "x.txt")


class ParamsClassTestCase(unittest.TestCase):
    def test_attributes_are_typed_values(self):
        p = NameParams({"name": "random-fish"})
        self.assertEqual(p.name, "random-fish")
        self.assertEqual(p.python_name, "random_fish")
        self.assertEqual(p.upper_name, "RANDOM_FISH")
        self.assertEqual(p.class_name, "RandomFish")
        self.assertEqual(p.title, "Random Fish")

    def test_the_class_gives_the_declaration(self):
        self.assertIsInstance(NameParams.name, Param)
        self.assertIsInstance(NameParams.python_name, computed)
        self.assertEqual(set(NameParams.options()), {"name"})
        self.assertIn("class_name", NameParams.declared())

    def test_a_missing_value_names_the_param(self):
        with self.assertRaises(proto.Missing) as ctx:
            NameParams().class_name
        self.assertEqual(ctx.exception.root, "name")

    def test_a_default_raising_bare_missing_gets_its_name(self):
        class P(Params):
            owner = Param(default=lambda p: (_ for _ in ()).throw(proto.Missing()))

        with self.assertRaises(proto.Missing) as ctx:
            P().owner
        self.assertEqual(ctx.exception.root, "owner")

    def test_a_pattern_is_checked_on_read(self):
        with self.assertRaisesRegex(proto.BootstrapError, "--name"):
            NameParams({"name": "../../etc"}).name

    def test_a_cycle_of_defaults(self):
        class P(Params):
            a = Param(default=lambda p: p.b)
            b = Param(default=lambda p: p.a)

        with self.assertRaisesRegex(proto.BootstrapError, "cycle"):
            P().a

    def test_values_are_cached_and_lazy(self):
        calls = []

        class P(Params):
            @computed
            def a(self) -> str:
                calls.append("a")
                return "x"

            @computed
            def never(self) -> str:
                raise RuntimeError("not asked")

        p = P()
        p.a
        p.a
        self.assertEqual(calls, ["a"])

    def test_a_subclass_overrides_a_computed(self):
        class P(NameParams):
            @computed
            def class_name(self) -> str:
                return "My" + self.title.replace(" ", "")

        p = P({"name": "x-y"})
        self.assertEqual(p.class_name, "MyXY")
        self.assertEqual(p.python_name, "x_y")

    def test_mixins_compose(self):
        class P(NameParams, AuthorParams, PythonVersionParams): ...

        self.assertEqual(
            set(P.options()), {"name", "author", "author_email", "python"}
        )
        self.assertEqual(P({"name": "a", "author": "me"}).author, "me")
        self.assertEqual(P({"name": "a"}).python_version_minor, "13")

    def test_derived_from_git_config_is_required_without_it(self):
        class P(Params):
            who = Param(default=proto.git_config("no.such.key.anywhere"))

        with self.assertRaises(proto.Missing) as ctx:
            P().who
        self.assertEqual(ctx.exception.root, "who")


class DescribeTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def describe(self, files: dict[str, str], params=NameParams, **kw):
        root = make(self.tmp / "b", {"__init__.py": "", **files})
        return proto.describe(Bootstrap(root, params=params, **kw))

    def names(self, params):
        return [p.name for p in params]

    def test_entity_asks_for_the_name_alone(self):
        d = self.describe({"@PYTHON_NAME@.py.tmpl": "class @CLASS_NAME@: ..."})
        self.assertEqual(self.names(d.required), ["name"])
        self.assertEqual(d.optional, [])

    def test_no_name_when_nothing_uses_it(self):
        class P(NameParams, PythonVersionParams): ...

        d = self.describe({"Makefile.tmpl": "PYTHONS = @PYTHON@\n"}, params=P)
        self.assertEqual(d.required, [])
        self.assertEqual(self.names(d.optional), ["python"])

    def test_a_silent_probe_reads_past_a_missing_value(self):
        class P(NameParams):
            extra = proto.Param(default="x")

            @proto.computed
            def both(self) -> str:
                return self.name + self.extra

        probe = P(silent=True)
        self.assertEqual(probe["both"][:0], "")
        self.assertEqual(probe.missing, ["name"])
        self.assertIn("extra", probe.accessed)

    def test_a_computed_that_fails_on_undefined_is_undefined(self):
        class P(NameParams):
            @proto.computed
            def number(self) -> str:
                return str(int(self.name))

        probe = P(silent=True)
        probe["number"]
        self.assertEqual(probe.missing, ["name"])
        with self.assertRaises(ValueError):
            P({"name": "x"})["number"]

    def test_a_computed_reading_two_options_lists_both(self):
        class P(NameParams):
            extra = proto.Param(default="x")

            @proto.computed
            def both(self) -> str:
                return self.name + self.extra

        d = self.describe({"a.tmpl": "@BOTH@"}, params=P)
        self.assertEqual(self.names(d.required), ["name"])
        self.assertEqual(self.names(d.optional), ["extra"])

    def test_a_computed_brings_the_options_it_reads(self):
        class P(NameParams, PythonVersionParams): ...

        d = self.describe({"a.tmpl": "@PYTHON_VERSION_MINOR@"}, params=P)
        self.assertEqual(self.names(d.optional), ["python"])

    def test_a_param_not_used_is_not_an_option(self):
        class P(NameParams, DescriptionParams, AuthorParams): ...

        d = self.describe({"a.txt.tmpl": "@NAME@"}, params=P)
        self.assertEqual(self.names(d.required), ["name"])
        self.assertEqual(d.optional, [])

    def test_declared_required_param(self):
        class P(Params):
            owner = Param(cli_help="who")

        d = self.describe({"a.txt.tmpl": "@OWNER@"}, params=P)
        self.assertEqual(self.names(d.required), ["owner"])

    def test_a_typo_is_an_error_not_an_option(self):
        with self.assertRaisesRegex(proto.UnknownPlaceholder, "@CLASS_NAEM@"):
            self.describe({"a.txt.tmpl": "@CLASS_NAEM@"})

    def test_not_a_template_is_not_scanned(self):
        d = self.describe({"README.md": "@WHATEVER@ stays"})
        self.assertEqual((d.required, d.optional), ([], []))

    def test_a_computed_that_is_not_used_is_not_run(self):
        class P(NameParams):
            @computed
            def never(self) -> str:
                raise RuntimeError("not asked")

        d = self.describe({"a.txt.tmpl": "@NAME@"}, params=P)
        self.assertEqual(self.names(d.required), ["name"])


class DiagnoseTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def diagnose(self, files: dict[str, str], params=None, **kw):
        class Own(NameParams): ...  # the descriptor's own class body

        root = make(self.tmp / "b", {"__init__.py": "", **files})
        return proto.diagnose(Bootstrap(root, params=params or Own, **kw))

    def test_clean(self):
        d = self.diagnose({"a.tmpl": "@NAME@"})
        self.assertEqual((d.unknown, d.unused_own), ([], []))

    def test_used_and_not_declared(self):
        d = self.diagnose({"a.tmpl": "@NAME@ @REPO@"})
        self.assertEqual(d.unknown, ["repo"])

    def test_declared_by_itself_and_not_used(self):
        class P(NameParams):
            repo = Param(default="")

        d = self.diagnose({"a.tmpl": "@NAME@"}, params=P)
        self.assertEqual(d.unused_own, ["repo"])

    def test_inherited_and_not_used_is_fine(self):
        class P(NameParams, AuthorParams, DescriptionParams): ...

        d = self.diagnose({"a.tmpl": "@NAME@"}, params=P)
        self.assertEqual((d.unknown, d.unused_own), ([], []))

    def test_used_through_a_computed(self):
        class P(Params):
            base = Param(default="x")

            @computed
            def derived(self) -> str:
                return self.base * 2

        d = self.diagnose({"a.tmpl": "@DERIVED@"}, params=P)
        self.assertEqual((d.unknown, d.unused_own), ([], []))

    def test_the_includes_are_diagnosed_with_their_own(self):
        class Kit(Params):
            kit_only = Param(default="")

        kit = Bootstrap(make(self.tmp / "kit", {"k.txt": "k"}), params=Kit)
        d = self.diagnose({"a.tmpl": "@NAME@"}, includes=[kit])
        self.assertEqual(d.unused_own, [])  # `kit_only` is the kit's own


class CompositionTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def b(self, name: str, files: dict[str, str], **kw) -> Bootstrap:
        return Bootstrap(make(self.tmp / name, files), **kw)

    def test_the_params_of_includes_join_the_own(self):
        kit = self.b("kit", {"Makefile.tmpl": "@PYTHON@"}, params=PythonVersionParams)
        lib = self.b(
            "lib", {"Makefile.tmpl": "@NAME@"}, params=NameParams, includes=[kit]
        )
        cls = proto.compose_params(lib)
        self.assertEqual(set(cls.options()), {"name", "python"})

    def test_two_includes_with_one_mixin(self):
        a = self.b("a", {"a.txt": ""}, params=NameParams)
        b = self.b("b", {"b.txt": ""}, params=NameParams)
        top = self.b("top", {"t.txt": ""}, includes=[a, b])
        self.assertEqual(set(proto.compose_params(top).options()), {"name"})

    def test_an_include_that_inherits_the_own_class(self):
        class Lib(NameParams): ...

        class Kit(Lib): ...

        kit = self.b("kit", {"k.txt": ""}, params=Kit)
        lib = self.b("lib", {"l.txt": ""}, params=Lib, includes=[kit])
        self.assertIs(proto.compose_params(lib), Kit)

    def test_the_own_class_wins_over_an_include(self):
        class Kit(Params):
            x = Param(default="kit")

        class Own(Params):
            x = Param(default="own")

        kit = self.b("kit", {"k.txt": ""}, params=Kit)
        own = self.b("own", {"o.txt": ""}, params=Own, includes=[kit])
        self.assertEqual(proto.compose_params(own)().x, "own")

    def test_the_domain_params_are_mixed_in(self):
        class Domain(Params):
            ingots = Param(default=proto.pin("x", lambda _: "1.2.3"))

        b = self.b(
            "e", {"p.toml.tmpl": "@INGOTS@ @NAME@"}, params=NameParams,
            domain_params=Domain,
        )
        d = proto.describe(b)
        self.assertEqual([p.name for p in d.required], ["name"])
        self.assertEqual([p.name for p in d.optional], ["ingots"])
        out = self.tmp / "out"
        proto.plan(b, out, {"name": "x"}).apply()
        self.assertEqual((out / "p.toml").read_text(), ">=1.2.3,<1.3 x")

    def test_own_files_win_two_includes_clash(self):
        a = self.b("a", {"x.txt": "a"})
        b = self.b("b", {"x.txt": "b"})
        with self.assertRaises(proto.Conflict):
            self.b("top", {"y.txt": "y"}, includes=[a, b]).files()
        top = self.b("top2", {"x.txt": "top"}, includes=[a, b])
        src, owner = top.files()[Path("x.txt")]
        self.assertEqual(src.read_text(), "top")
        self.assertIs(owner, top)

    def test_files_of_includes_are_merged(self):
        kit = self.b("kit", {"Makefile.tmpl": "kit", "k.txt": "k"})
        lib = self.b("lib", {"Makefile.tmpl": "lib"}, includes=[kit])
        p = proto.plan(lib, self.tmp / "out", {})
        by = {f.dest.name: f.content.decode() for f in p.files}
        self.assertEqual(by, {"Makefile": "lib", "k.txt": "k"})


class PinTestCase(unittest.TestCase):
    def pin(self, version: str) -> str:
        return proto.pin("x", lambda _: version)(Params())

    def test_the_next_minor_is_the_border(self):
        self.assertEqual(self.pin("1.2.3"), ">=1.2.3,<1.3")
        self.assertEqual(self.pin("0.11.0"), ">=0.11.0,<0.12")

    def test_a_pre_release_and_a_local_part_are_cut(self):
        self.assertEqual(self.pin("1.2.3rc1"), ">=1.2.3,<1.3")
        self.assertEqual(self.pin("1.2.3+local.4"), ">=1.2.3,<1.3")

    def test_not_a_release_is_missing(self):
        with self.assertRaises(proto.Missing):
            self.pin("dev")

    def test_the_option_wins_over_the_pin(self):
        class P(Params):
            ingots = Param(default=proto.pin("x", lambda _: "1.2.3"))

        self.assertEqual(P().ingots, ">=1.2.3,<1.3")
        self.assertEqual(P({"ingots": ">=9"}).ingots, ">=9")


class PlanTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.dest = self.tmp / "out"

    def bootstrap(self, files: dict[str, str], **kw) -> Bootstrap:
        root = make(self.tmp / "b", {"__init__.py": "", **files})
        kw.setdefault("params", NameParams)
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

    def test_a_computed_cannot_be_given(self):
        b = self.bootstrap({"a.txt.tmpl": "@CLASS_NAME@"})
        with self.assertRaisesRegex(proto.UnknownParam, "class_name"):
            proto.plan(b, self.dest, {"name": "x", "class_name": "Y"})

    def test_an_option_no_template_uses_cannot_be_given(self):
        class P(NameParams, AuthorParams): ...

        b = self.bootstrap({"a.txt.tmpl": "@NAME@"}, params=P)
        with self.assertRaisesRegex(proto.UnknownParam, "author"):
            proto.plan(b, self.dest, {"name": "x", "author": "me"})

    def test_a_value_cannot_lead_out_of_the_destination(self):
        class P(Params):
            where = Param()

        b = self.bootstrap({"@WHERE@/a.txt": "x"}, params=P)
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


if __name__ == "__main__":
    unittest.main()
