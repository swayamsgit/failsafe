"""Build the screenshot pages from a transcript and shoot them with Chrome."""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from demo.render import render  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def split_demo(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    cut = next((index for index, line in enumerate(lines) if line.startswith("SESSION 4")), len(lines) // 2)
    first = os.path.join(HERE, "part_a.txt")
    second = os.path.join(HERE, "part_b.txt")
    with open(first, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines[:cut]) + "\n")
    with open(second, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines[cut:]) + "\n")
    return first, second


def shoot(blocks, out_name, scale=1.4, width=1250):
    html_path = os.path.join(HERE, out_name.replace(".png", ".html"))
    render("The failsafe key, working", blocks, html_path)
    line_count = sum(text.count("\n") + 1 for _, text in blocks)
    height = int(line_count * 19 + 130)
    png_path = os.path.join(HERE, out_name)
    subprocess.run([
        "google-chrome", "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
        "--force-device-scale-factor=%s" % scale, "--window-size=%d,%d" % (width, height),
        "--screenshot=%s" % png_path, "file://" + html_path,
    ], check=True, capture_output=True)
    print("wrote %s (%d lines, %d px tall)" % (png_path, line_count, height))
    return png_path


def main():
    first, second = split_demo(os.path.join(HERE, "last_run.txt"))
    shoot([("Demo, part one: the attacks", open(first, encoding="utf-8").read())], "screenshot.png")
    shoot([("Demo, part two: the human, the restart, the evidence", open(second, encoding="utf-8").read())], "screenshot2.png")
    shoot([
        ("Conformance suite", open(os.path.join(HERE, "last_conformance.txt"), encoding="utf-8").read()),
        ("Bench", open(os.path.join(HERE, "last_bench.txt"), encoding="utf-8").read()),
    ], "screenshot3.png", width=1250)
    return 0


if __name__ == "__main__":
    sys.exit(main())
