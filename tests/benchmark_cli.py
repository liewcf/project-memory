"""Compare real CLI processes from two checkouts using synthetic projects."""

import argparse
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def run(script, root, *args):
    start = perf_counter()
    result = subprocess.run([sys.executable, str(script), *args], cwd=root,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                            capture_output=True, check=True)
    return perf_counter() - start, (result.stdout, result.stderr)


def compare(dirs, root, script, args, repeats):
    samples = [[], []]
    for trial in range(repeats):
        outputs = []
        for index in ((0, 1) if trial % 2 == 0 else (1, 0)):
            elapsed, output = run(dirs[index] / script, root, *args)
            samples[index].append(elapsed)
            outputs.append(output)
        if outputs[0] != outputs[1]:
            raise RuntimeError(f"command output differs for {script}")
    return [median(times) for times in samples]


def metadata_sample(scripts, length):
    """Time only parsing and validation in an interpreter dedicated to this revision."""
    sys.path.insert(0, str(scripts))
    from metadata import expected_metadata, parse_frontmatter, render_frontmatter, validate_metadata

    data = expected_metadata("TASKS.md")
    if length:
        data["description"] = "Workflow with evidence and constraints. " * length + "Done."
    document = "---\n" + render_frontmatter(data) + "---\n\n"
    for trial in range(2):
        start = perf_counter()
        for _ in range(800):
            parsed, _, present = parse_frontmatter(document)
            if not present or validate_metadata(parsed, "TASKS.md"):
                raise ValueError("benchmark document failed validation")
        elapsed = perf_counter() - start
    return elapsed / 800


def compare_parser(dirs, repeats):
    for length in (0, 50, 400):
        samples = [[], []]
        for trial in range(repeats):
            for index in ((0, 1) if trial % 2 == 0 else (1, 0)):
                command = [sys.executable, "-B", __file__, "--sample", str(dirs[index]), str(length)]
                samples[index].append(float(subprocess.check_output(command, text=True)))
        old, new = map(median, samples)
        print(f"parse + validate, {(40 * length + 5) if length else 'default'} description chars  "
              f"{old * 1e6:.2f} -> {new * 1e6:.2f} us  {old / new:.2f}x")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="original source checkout")
    parser.add_argument("--lines", type=int, nargs="+", default=[20000], help="extra lines of project instructions")
    parser.add_argument("--repeats", type=int, default=7)
    args = parser.parse_args()
    if min(args.lines) < 0 or args.repeats < 1:
        parser.error("lines must be nonnegative and repeats must be positive")
    current = Path(__file__).resolve().parents[1]
    dirs = [(rev / "project-memory/scripts").resolve() for rev in (args.baseline, current)]
    compare_parser(dirs, args.repeats)
    for extra_lines in dict.fromkeys((0, *args.lines)):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run(dirs[0] / "setup_project_memory.py", root)
            with (root / "AGENTS.md").open("a", encoding="utf-8") as handle:
                for i in range(extra_lines):
                    handle.write(f"- Preserve project guideline {i} when reviewing the associated document.\n")
            for script, flags in (("setup_project_memory.py", ("--dry-run",)),
                                  ("setup_project_memory.py", ()),
                                  ("validate_metadata.py", ()), ("repair_metadata.py", ())):
                old, new = compare(dirs, root, script, flags, args.repeats)
                print(f"{extra_lines:>7} extra lines  {script} {' '.join(flags):9s}  "
                      f"{old * 1000:.2f} -> {new * 1000:.2f} ms  {old / new:.2f}x")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--sample"]:
        print(metadata_sample(Path(sys.argv[2]), int(sys.argv[3])))
    else:
        main()
