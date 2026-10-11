"""Dependency-free whitespace formatter and syntax/style checker."""

import argparse
import ast
from pathlib import Path


def sources():
    for folder in ("taskboards", "tests", "tools"):
        yield from sorted(Path(folder).rglob("*.py"))


def formatted(text):
    lines = [line.rstrip().replace("\t", "    ") for line in text.splitlines()]
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("format", "lint"))
    args = parser.parse_args()
    errors = []
    for path in sources():
        original = path.read_text(encoding="utf-8")
        clean = formatted(original)
        if args.action == "format":
            if clean != original:
                path.write_text(clean, encoding="utf-8")
            continue
        if clean != original:
            errors.append(f"{path}: whitespace formatting required")
        try:
            ast.parse(original, filename=str(path))
        except SyntaxError as error:
            errors.append(f"{path}:{error.lineno}: {error.msg}")
        for number, line in enumerate(original.splitlines(), 1):
            if len(line) > 110:
                errors.append(f"{path}:{number}: line exceeds 110 characters")
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")


if __name__ == "__main__":
    main()
