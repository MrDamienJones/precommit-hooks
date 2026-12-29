import pytest

from aws_precommit_hooks.check_lambda_docker_bundling import main

# Put together here, so the hook does not fail on its own test file.
DASHED = "-".join(["aws", "lambda", "python", "alpha"])
UNDERSCORED = DASHED.replace("-", "_")


def _write(tmp_path, content, name="stack.py"):
    """Write the content, with <DASH> and <UNDER> replaced with the package name."""
    content = content.replace("<DASH>", DASHED).replace("<UNDER>", UNDERSCORED)
    path = tmp_path / name
    path.write_text(content)
    return path


@pytest.mark.parametrize(
    "name,line",
    [
        ("stack.py", "from aws_cdk.<UNDER> import PythonFunction"),
        ("stack.py", "import aws_cdk.<UNDER> as python_lambda"),
        ("stack.py", "from aws_cdk import <UNDER> as python_lambda"),
        ("setup.py", 'setup(install_requires=["aws-cdk.<DASH>>=2"])'),
        ("broken.py", "from aws_cdk.<UNDER> import ("),
        ("requirements.txt", "aws-cdk.<DASH>==2.261.0a0"),
        ("requirements.txt", "aws_cdk.<UNDER>"),
        ("pyproject.toml", 'dependencies = ["aws-cdk.<DASH>>=2"]'),
        ("uv.lock", 'name = "aws-cdk-<DASH>"'),
        ("stack.ts", 'import { PythonFunction } from "@aws-cdk/<DASH>";'),
        ("package.json", '    "@aws-cdk/<DASH>": "^2.261.0-alpha.0"'),
    ],
)
def test_flags_the_package(tmp_path, capsys, name, line):
    path = _write(tmp_path, f"\n{line}\n", name)
    assert main([str(path)]) == 1
    assert f"{path}:2:" in capsys.readouterr().out


@pytest.mark.parametrize(
    "line",
    [
        "from aws_cdk import aws_lambda as lambda_",
        "aws-cdk.aws-glue-alpha==2.261.0a0",
        "aws-cdk.aws-lambda-go-alpha==2.261.0a0",
        "# Do not use aws-cdk.<DASH> here",
        "  // @aws-cdk/<DASH> was removed",
    ],
)
def test_other_packages_and_comments_pass(tmp_path, line):
    assert main([str(_write(tmp_path, line + "\n"))]) == 0


def test_flags_the_name_in_a_multi_line_import(tmp_path, capsys):
    content = "from aws_cdk import (\n    aws_iam as iam,\n    <UNDER> as python_lambda,\n)\n"
    path = _write(tmp_path, content)
    assert main([str(path)]) == 1
    assert f"{path}:3:" in capsys.readouterr().out


def test_python_docstring_can_name_the_package(tmp_path):
    content = '"""Replaces <DASH>.\n\n<DASH> needs Docker.\n"""\n'
    assert main([str(_write(tmp_path, content))]) == 0


def test_inline_marker_works_on_a_python_import(tmp_path):
    content = "from aws_cdk import <UNDER>  # allow-lambda-docker-bundling\n"
    assert main([str(_write(tmp_path, content))]) == 0


def test_inline_marker_suppresses_only_its_line(tmp_path, capsys):
    path = _write(
        tmp_path,
        "aws-cdk.<DASH>==1  # allow-lambda-docker-bundling\naws-cdk.<DASH>==2\n",
        "requirements.txt",
    )
    assert main([str(path)]) == 1
    out = capsys.readouterr().out
    assert f"{path}:1:" not in out
    assert f"{path}:2:" in out


def test_allowlisted_file_passes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path, '"@aws-cdk/<DASH>": "2"\n', "package.json")
    assert main(["package.json"]) == 1
    _write(tmp_path, "package.json  # sandbox app\n", ".precommit-hooks-allowlist.txt")
    assert main(["package.json"]) == 0


def test_unreadable_file_fails(tmp_path):
    assert main([str(tmp_path / "missing.py")]) == 1
