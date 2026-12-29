"""Fail if a repo uses the CDK `aws-lambda-python-alpha` package.

Its `PythonFunction` construct builds a Docker image to run `pip install`. The
image can take several GB, CDK doesn't delete it, and every synth that bundles
needs Docker running. `pip` can download the Linux wheels directly instead, with
`--platform`, `--python-version` and `--only-binary=:all:`.

Imports, requirements, manifests and lock files are checked, for Python and
Node.js. In a Python file, only imports and requirement strings count, so a
docstring can name the package. In other files, lines that are only a comment are
skipped.

To accept a specific occurrence, append `# allow-lambda-docker-bundling` (or
`// allow-lambda-docker-bundling`) to that line. For a file that can't hold
comments, such as `package.json`, add its exact repo-relative path to
`.precommit-hooks-allowlist.txt` at the repo root.
"""

import ast
import re
import sys

from aws_precommit_hooks._common import ALLOWLIST_FILENAME, load_allowlist, read_text

# Package names treat "-", "_" and "." as equal, so match any of them.
PACKAGE_RE = re.compile(r"\baws[-_.]lambda[-_.]python[-_.]alpha\b", re.IGNORECASE)
# A string that is a requirement, as in setup.py, and not a sentence about the package.
REQUIREMENT_RE = re.compile(rf"(?:aws[-_.]cdk[-_.])?{PACKAGE_RE.pattern}\s*(?:[<>=!~;\[@].*)?", re.IGNORECASE)
COMMENT_PREFIXES = ("#", "//")
INLINE_MARKER = "allow-lambda-docker-bundling"


def _python_lines(text: str) -> set | None:
    """Line numbers that import or require the package, or None if the file can't be parsed."""
    try:
        nodes = list(ast.walk(ast.parse(text)))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None

    lines = set()
    for node in nodes:
        if isinstance(node, ast.ImportFrom) and PACKAGE_RE.search(node.module or ""):
            lines.add(node.lineno)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            lines |= {alias.lineno for alias in node.names if PACKAGE_RE.search(alias.name)}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if REQUIREMENT_RE.fullmatch(node.value.strip()):
                lines.add(node.lineno)
    return lines


def _text_lines(text: str) -> set:
    """Line numbers that name the package, except in lines that are only a comment."""
    return {
        lineno
        for lineno, line in enumerate(text.replace("\r\n", "\n").split("\n"), start=1)
        if PACKAGE_RE.search(line) and not line.lstrip().startswith(COMMENT_PREFIXES)
    }


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    allowlist = load_allowlist()
    failed = False

    for filename in argv:
        if filename.replace("\\", "/") in allowlist:
            continue

        text = read_text(filename)
        if text is None:
            failed = True
            continue

        found = _python_lines(text) if filename.endswith(".py") else None
        if found is None:
            found = _text_lines(text)

        # Split only on "\n", as ast does, so the line numbers match.
        lines = text.replace("\r\n", "\n").split("\n")
        for lineno in sorted(found):
            if lineno <= len(lines) and INLINE_MARKER in lines[lineno - 1]:
                continue
            print(
                f"{filename}:{lineno}: aws-lambda-python-alpha builds the Lambda package in Docker. "
                f"Build it with pip and the Linux wheels instead. If this is deliberate, add the "
                f"comment '{INLINE_MARKER}' to the line, or this file's path to {ALLOWLIST_FILENAME}."
            )
            failed = True

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
