#!/usr/bin/env python3
"""Combine independently verified frozen CLI layouts in one compiler."""
import argparse
from pathlib import Path
import re


START = "/* Live transfer of checked node rows for a frozen layout."
END = "static FirstCliStamp first_cli_enter(GRef p, GRef c, int64_t target, GRef list_ref, int64_t token) {"
LAYOUT_NAMES = re.compile(r"\b(?:cli_|core_|Core|Cli|Install|CLI_|CORE_)\w*\b")
INCLUDE = re.compile(r'^#include "(late-cli-(?:layout-raw|core-layout|install-layout)\.h)"$', re.M)


def split(path):
    text = path.read_text()
    start, end = text.index(START), text.index(END)
    body = text[start:end]
    assert len(INCLUDE.findall(body)) == 3
    body = INCLUDE.sub(lambda m: (path.parent / m[1]).read_text(), body)
    return text[:start], body, text[end:]


def fingerprint(body):
    begin = body.index("static const InstallSource cli_input_sources[] = {")
    return body[begin:body.index("\n};", begin)]


def specialize(body, ordinal):
    def name(match):
        token = match[0]
        if token == "CLI_TARGET":
            return token
        return f"shape{ordinal}_{token}"

    return LAYOUT_NAMES.sub(name, body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("sources", type=Path, nargs="+")
    args = parser.parse_args()
    assert len(args.sources) >= 2
    prefix, _, suffix = split(args.sources[0])
    processed, fingerprints = [], set()
    for ordinal, path in enumerate(args.sources, 1):
        left, body, right = split(path)
        assert (left, right) == (prefix, suffix), path
        fingerprints.add(fingerprint(body))
        processed.append(specialize(body, ordinal))
    assert len(fingerprints) == 1, "layouts must cover one source fingerprint"
    helper = Path(__file__).with_name("layouts.c").read_text()
    helper = helper.replace("CLI_FINGERPRINT_FUNCTIONS", "\n".join(
        f"CLI_FINGERPRINT_ACCESS({n})" for n in range(1, len(processed) + 1)))
    helper = helper.replace("CLI_VARIANT_ENTRIES", "\n".join(f"    CLI_VARIANT({n})," for n in range(1, len(processed) + 1)))
    assert suffix.count("|| core_worker_active") == 2
    suffix = suffix.replace("|| core_worker_active", "|| cli_core_is_active()")
    args.output.write_text(prefix + "\n".join(processed) + helper + "\n" + suffix)


if __name__ == "__main__":
    main()
