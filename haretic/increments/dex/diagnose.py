"""HOST diagnostics only. No change to compare.py decisions."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

if __package__:
    from . import compare
else:
    import compare

HERE = Path(__file__).parent


def scan(path, source, *flags):
    names, _ = compare.entries(path)
    return compare.run("java", "-Xmx768m", *flags, "-cp",
                       compare.SDK / "cmdline-tools/latest/lib/apkanalyzer-classpath.jar",
                       HERE / source, path, *sorted(names))


def symbols(path):
    defs, refs = {}, set()
    for line in scan(path, "Symbols.java"):
        if not line:
            continue
        key, info = line.split("\t")
        if info == "ref":
            refs.add(key.lstrip("["))
        else:
            compare.require(key not in defs, f"duplicate definition {key}")
            defs[key] = info
    external = {key for key in refs if key.startswith("L") and key.partition("->")[0] not in defs}
    return defs, external


def public(defs, key):
    # Even public synthetic bridges matter. Keep package-private changes in the full report.
    return all(int(defs[k].split()[0]) & 0x5 for k in (key, key.partition("->")[0]) if k in defs)


def lambdas(lines):
    # Do not modify instruction operands, literals, reference names, or flags.
    groups = defaultdict(list)
    for block in "\n".join(lines).split("\n.method ")[1:]:
        header, body = block.split("\n", 1)
        flags, _, signature = header.rpartition(" ")
        name, proto = signature.split("(", 1)
        if "synthetic" in flags.split() and re.fullmatch(r"(?:\$r8\$lambda\$.+|lambda\$.+\$\d+)", name):
            groups[flags, proto, body.split("\n.end method\n", 1)[0]].append(signature)
    return groups


def rename_hints(old, new):
    return sorted([names[0], new[k][0]] for k, names in old.items()
                  if len(names) == len(new.get(k, ())) == 1 and names != new[k])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--owner", action="append", default=[], help="exact DEX class descriptor")
    args = parser.parse_args()
    pair = (args.before, args.after)
    hashes = [compare.digest(path) for path in pair]
    (old, refs), (new, added) = map(symbols, pair)
    delta = compare.changes(old, new)
    visible = [key for key in delta if any(key in defs and public(defs, key) for defs in (old, new))]
    hints = {}
    for owner in args.owner:
        compare.require(owner in old and owner in new and "->" not in owner, "expected shared class")
        hints[owner] = rename_hints(*(lambdas(scan(path, "Inventory.java", "-Dinspect=" + owner))
                                      for path in pair))
    compare.require(hashes == [compare.digest(path) for path in pair], "input changed during analysis")
    print(json.dumps({"kind": "HOST_DIAGNOSTIC_ONLY", "sha256": hashes,
                      "new_external": sorted(added - refs), "removed_external": sorted(refs - added),
                      "visible_changes": visible, "definitions": delta, "lambda_hints": hints}, indent=2))


if __name__ == "__main__":
    main()
