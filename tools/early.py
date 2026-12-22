"""Rebuild the early game databases from pinned git objects, never working files."""
import json
import re
import subprocess
import sys
from pathlib import Path

SOURCES = {
    "pk1-rb": ("pokered", "bf7ecb0c34cb6de46fb7c1ffc4ddd1d6cacce7d8", 151, 165),
    "pk2-crystal": ("pokecrystal", "d138ed1bd4db80cf8caa549878600448fedf674e", 251, 251),
}


def extract(root, profile):
    repo, revision, species_count, move_count = SOURCES[profile]

    def source(path):
        return subprocess.check_output(
            ["git", "-C", root / repo, "show", revision + ":" + path], text=True
        )

    red = profile == "pk1-rb"
    files = re.findall(r'INCLUDE "(data/pokemon/base_stats/.*?.asm)"', source("data/pokemon/base_stats.asm"))
    if red:
        files.append("data/pokemon/base_stats/mew.asm")
        order = re.findall(r'^\s*db (\w+)', source("data/pokemon/dex_order.asm"), re.M)
    species = {}
    for national, path in enumerate(files, 1):
        rows = re.findall(r'^\s*db ([^;\n]+)', source(path), re.M)
        name = rows[0].strip()
        local = order.index(name) + 1 if red else national
        species[str(national)] = dict(
            id=local, form=0, name=name.removeprefix("DEX_").replace("_", " ").title(),
            identity=f"species:{national}:0", stats=list(map(int, rows[1].split(","))),
            types=[s.strip() for s in rows[2].split(",")],
        )
    moves = {}
    for index, row in enumerate(re.findall(r'^\s*move (.+)', source("data/moves/moves.asm"), re.M), 1):
        fields = row.split(';')[0].split(',')
        moves[str(index)] = dict(id=index, name=fields[0].strip(), base_pp=int(fields[5]), identity=f"move:{index}")
    if len(species) != species_count or len(moves) != move_count:
        raise ValueError(profile)
    catalogs = dict(species_forms=species, moves=moves)
    if not red:
        names = re.findall(r'li "([^"]+)"', source("data/items/names.asm"))
        catalogs["items"] = {str(i): dict(id=i, name=name) for i, name in enumerate(names, 1)
                             if i < 256 and name not in ("TERU-SAMA", "?")}
    doc = dict(schema_version=3, profile_id=profile, kind="official", revision=1, format=profile[:3],
               provenance=f"https://github.com/untra/{repo}/tree/{revision}",
               catalogs=catalogs, translations={})
    Path(f"registry/profiles/{profile}.json").write_text(json.dumps(doc, indent=2) + "\n")


if __name__ == "__main__":
    for key in SOURCES:
        extract(Path(sys.argv[1]), key)
