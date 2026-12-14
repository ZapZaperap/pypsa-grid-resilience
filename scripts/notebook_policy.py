"""Strip notebook execution state on Git add, or verify the Git index."""

import argparse
import json
import os
import subprocess
import sys


def has_output(cell):
    return cell.get("cell_type") == "code" and (
        bool(cell.get("outputs")) or cell.get("execution_count") is not None
    )


def strip(source):
    notebook = json.loads(source)
    if not any(map(has_output, notebook["cells"])):
        return source
    for cell in notebook["cells"]:
        if cell.get("cell_type") == "code":
            cell["outputs"] = []
            cell["execution_count"] = None
    return json.dumps(notebook, ensure_ascii=False, indent=1) + "\n"


def git(*args):
    return subprocess.check_output(["git", *args])


def check_index():
    failed = []
    for entry in git("ls-files", "-z", "--", "*.ipynb").split(b"\0"):
        if entry:
            path = os.fsdecode(entry)
            source = git("show", f":{path}").decode("utf-8")
            if source != strip(source):
                failed.append(path)
    for path in failed:
        print(f"Notebook output in the Git index: {path}", file=sys.stderr)
    if failed:
        print("Install the notebook clean filter and stage the notebooks again.", file=sys.stderr)
    return bool(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strip-stdin", action="store_true")
    if parser.parse_args().strip_stdin:
        sys.stdout.buffer.write(strip(sys.stdin.buffer.read().decode("utf-8")).encode("utf-8"))
        return 0
    return check_index()


if __name__ == "__main__":
    raise SystemExit(main())
