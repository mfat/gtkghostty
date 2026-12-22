#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
# Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
"""Compare two GtkGhostty-1.gir files: is the new API compatible?

    python3 tools/check_api.py BASELINE.gir CANDIDATE.gir

Prints what would break a program written for the baseline, and exits with 1
if there is anything. Additions are fine. Both files should come from the same
g-ir-scanner, so that its own changes do not show up as ours.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET

C, GLIB, TYPE = ("{http://www.gtk.org/introspection/%s/1.0}" % name for name in ("core", "glib", "c"))
CALLABLES = {C + "function": "function", C + "method": "method", C + "constructor": "constructor",
             GLIB + "signal": "signal"}
ENUMS = {C + "enumeration", C + "bitfield"}


def type_of(node) -> str:
    array = node.find(C + "array")
    if array is not None:
        attributes = " ".join(f"{key}={array.get(key)}" for key in ("length", "zero-terminated", "fixed-size")
                              if array.get(key) is not None)
        return f"array<{type_of(array)}> {attributes}".rstrip()
    found = node.find(C + "type")
    if found is None:
        return "?"
    return f"{found.get('name')} ({found.get(TYPE + 'type')})"


def describe(node) -> dict:
    """What a caller relies on, for one element."""
    if node.tag in CALLABLES:
        parameters = node.find(C + "parameters")
        returns = node.find(C + "return-value")
        return {
            "kind": CALLABLES[node.tag],
            "symbol": node.get(TYPE + "identifier"),
            "throws": node.get("throws", "0"),
            "when": node.get("when"), "detailed": node.get("detailed"),
            "returns": type_of(returns),
            "return transfer": returns.get("transfer-ownership"),
            "return nullable": returns.get("nullable", "0"),
            "parameters": [{
                "name": p.get("name"), "type": type_of(p), "direction": p.get("direction", "in"),
                "transfer": p.get("transfer-ownership"), "nullable": p.get("nullable", "0"),
                "optional": p.get("optional", "0"), "scope": p.get("scope"),
            } for p in (parameters.findall(C + "parameter") if parameters is not None else [])],
        }
    if node.tag == C + "property":
        return {"kind": "property", "type": type_of(node), "readable": node.get("readable", "1"),
                "writable": node.get("writable", "0"), "construct": node.get("construct", "0"),
                "construct-only": node.get("construct-only", "0"), "transfer": node.get("transfer-ownership"),
                "default": node.get("default-value")}
    if node.tag == C + "member":
        return {"kind": "member", "value": node.get("value"), "symbol": node.get(TYPE + "identifier")}
    if node.tag == C + "constant":
        return {"kind": "constant", "type": type_of(node)}  # the version numbers change
    return {"kind": node.tag.split("}")[1], "parent": node.get("parent"), "final": node.get(GLIB + "final"),
            "get-type": node.get(GLIB + "get-type"),
            "implements": sorted(i.get("name") for i in node.findall(C + "implements"))}


def surface(path) -> dict:
    """Every public element by name."""
    namespace = ET.parse(path).getroot().find(C + "namespace")
    found = {}

    def add(node, prefix):
        name = f"{prefix}{CALLABLES.get(node.tag, node.tag.split('}')[1])} {node.get('name')}"
        found[name] = describe(node)
        for child in node:
            if child.tag in CALLABLES or child.tag in (C + "property", C + "member"):
                add(child, node.get("name") + " ")

    for node in namespace:
        if node.tag in CALLABLES or node.tag in ENUMS or node.tag in (
                C + "class", C + "interface", C + "record", C + "constant", C + "callback"):
            if node.tag != C + "callback":
                add(node, "")
    return found


def differences(old: dict, new: dict):
    for key, before in old.items():
        after = new.get(key)
        if before == after:
            continue
        if key == "implements" and set(before) <= set(after):
            continue
        if key == "return nullable" and before == "1":
            continue  # callers already handle NULL
        if key in ("writable", "readable") and before == "0":
            continue
        if key == "returns" and before.startswith("none ") and after == "gboolean (gboolean)" \
                and old["kind"] != "signal":
            continue  # a result where there was none: old callers ignore it
        if key == "parameters" and len(before) == len(after):
            for one, other in zip(before, after):
                for part, value in one.items():
                    if value == other[part]:
                        continue
                    if part == "nullable" and value == "0" and one["direction"] == "in" and old["kind"] != "signal":
                        continue  # NULL is accepted now
                    yield f"parameter {one['name']}: {part} was {value}, is {other[part]}"
            continue
        yield f"{key} was {before}, is {after}"


def breaks(baseline, candidate) -> list[str]:
    old, new = surface(baseline), surface(candidate)
    if not old:
        raise SystemExit(f"{baseline}: no API found")
    found = []
    for name, before in old.items():
        if name not in new:
            found.append(f"{name}: removed")
        else:
            found.extend(f"{name}: {what}" for what in differences(before, new[name]))
    return found


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 2:
        raise SystemExit(__doc__)
    found = breaks(*argv)
    for line in found:
        print(line)
    old, new = surface(argv[0]), surface(argv[1])
    print(f"{len(old)} elements compared, {len(new.keys() - old.keys())} added, {len(found)} incompatible")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
