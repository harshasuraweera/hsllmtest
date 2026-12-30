"""Command line interface for creating and running an editable test project."""

import argparse
import subprocess
import sys
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path

PROJECT = {
    "adapters.py": "adapters.py.tmpl",
    "conftest.py": "conftest.py.tmpl",
    "pytest.ini": "pytest.ini.tmpl",
    "metric_registry.py": "metric_registry.py.tmpl",
    "suites.json": "suites.json.tmpl",
    "specs/test_golden.py": "test_golden.py.tmpl",
    "data/chat.json": "chat.json.tmpl",
    "data/responses.json": "responses.json.tmpl",
    "data/policy.txt": "policy.txt.tmpl",
    "data/golden.json": "golden.json.tmpl",
    "requirements.txt": "requirements.txt.tmpl",
    "README.md": "README.md.tmpl",
    ".gitignore": "gitignore.tmpl",
}


def init(directory):
    root = Path(directory).expanduser()
    templates = files("hsllmtest").joinpath("templates")
    pending = {}
    for name, template in PROJECT.items():
        dest = root / name
        if dest.is_symlink() or dest.exists():
            if name == ".gitignore" and dest.is_file() and not dest.is_symlink():
                continue
            raise FileExistsError(
                f"{dest} already exists. Use hsllmtest init NEW_FOLDER."
            )
        if dest.parent.is_symlink() or (
            dest.parent.exists() and not dest.parent.is_dir()
        ):
            raise FileExistsError(f"Cannot create project files under {dest.parent}")
        pending[dest] = templates.joinpath(template).read_bytes()
    for dest, data in pending.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            output.write(data)
    print(f"Created HSLLMTest project in {root.resolve()}")
    if root.resolve() != Path.cwd():
        print(f'  cd "{root}"')
    print("  hsllmtest test")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="hsllmtest", description="Create and run LLM and RAG regression tests."
    )
    parser.add_argument(
        "--version", action="version", version="%(prog)s " + version("hsllmtest")
    )
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("report", help="Rebuild reports from saved results")
    render.add_argument("path", nargs="?", default="results/run.json")
    render.add_argument(
        "--allure", action="store_true", help="Also render official Allure HTML via npx"
    )
    diff = commands.add_parser("compare", help="Compare saved run.json files")
    diff.add_argument(
        "--allure",
        action="store_true",
        help="Also build allure.html via npx (downloads Allure 3)",
    )
    diff.add_argument("runs", nargs="+", metavar="LABEL=PATH")
    diff.add_argument("-o", "--output", default="results/comparison.html")
    diff.add_argument("--title", default="Run comparison")
    create = commands.add_parser(
        "init", help="Create an editable project in this directory or a new folder"
    )
    create.add_argument("directory", nargs="?", default=".")
    commands.add_parser(
        "test", help="Run the project's pytest suite and forward pytest options"
    )
    commands.add_parser("generate", help="Draft golden cases from a document")
    commands.add_parser("metrics", help="List checks, presets and required inputs")
    commands.add_parser("suites", help="List suites in the current project")
    if args and args[0] == "test":
        if not Path("pytest.ini").is_file() or not Path("conftest.py").is_file():
            parser.error("Run hsllmtest init first or change to the project folder.")
        return subprocess.call(
            [sys.executable, "-m", "pytest", "-p", "no:deepeval", *args[1:]]
        )
    if args and args[0] == "generate":
        from .generate import main as generate

        return generate(args[1:])
    parsed = parser.parse_args(args)
    if parsed.command == "report":
        from .report import rebuild

        try:
            rebuild(parsed.path, parsed.allure)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            parser.error(str(exc))
        print("Reports saved in", Path(parsed.path).parent)
        return 0
    if parsed.command == "compare":
        from .compare import compare

        try:
            compare(parsed.runs, parsed.output, parsed.title, allure=parsed.allure)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            parser.error(str(exc))
        print("Comparison saved to", parsed.output)
        if parsed.allure:
            print("Allure saved to", Path(parsed.output).with_name("allure.html"))
        return 0
    if parsed.command == "metrics":
        from .metrics import GROUPS, METRICS

        for name, (cls, needs, limit) in METRICS.items():
            print(f"{name:22} {cls or 'local':30} {needs or '-':16} {limit}")
        for name, names in GROUPS.items():
            print(name, "=", ", ".join(names))
        return 0
    if parsed.command == "suites":
        import json

        try:
            print(
                json.dumps(
                    json.loads(Path("suites.json").read_text(encoding="utf-8")),
                    indent=2,
                )
            )
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        return 0
    try:
        init(parsed.directory)
    except OSError as error:
        parser.error(str(error))
    return 0
