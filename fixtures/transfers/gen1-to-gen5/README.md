# Six-file transfer suite

Start with six English international single-entry PK1 exports in this directory's `sources/` folder. Keep originals unchanged. Source files and generated reports are ignored by Git. The reports and expected snapshots contain trainer names and IDs. Review privacy before sharing or committing any of them.

## Anonymous benchmark

After the project build and `dotnet build tools/legality`, run the following command from the repository root.

```sh
python -m unittest tools.test_transfers.TransferTests.test_automatic_bridge && python -m tools.transfers gauntlet
```

The benchmark reads six files once, reports anonymous progress and aggregate statistics, and returns a nonzero exit status if any chain stops. It uses temporary records and requires no entries in `cases.yaml`. Each stage's retention denominator covers the original fields of records that reached and passed that stage.

For an empty recipe, the .NET helper searches PKHeX.Core's ordinary static and wild GBA encounters across FireRed, LeafGreen, Emerald, Ruby and Sapphire. The search preserves moves and prioritizes the smallest total IV deviation, then the smallest maximum deviation. It considers up to 4,096 IV distributions within 30 seconds, including Method 1 and wild Method H correlation checks. It excludes breeding, roaming, event and fixed-trainer encounters. A timeout or exhausted search cannot prove that no legal record exists.

The resolver and the separate legality process use the same pinned Core library. Python writes the record independently and checks its serialized fields and storage order. Generation III origin data and the secret ID are synthetic.

## Reviewed snapshots

Intake prints identifying information. For local fixture review only, run

```sh
python -m tools.transfers intake
```

Intake requires six files. It checks each wrapper, parses the registry specification, and prints the digest, encounter, legality and decoded fields. Fix any invalid inputs at their source. Choose one reviewed Generation III encounter per valid input and add six entries under `cases` in `cases.yaml`. This example uses the synthetic Bulbasaur control's encounter.

```yaml
- id: "01"
  source: sources/01.pk1
  sha256: "<digest from intake>"
  expected: expected/01.json
  recipe:
    game: 4
    location: 88
    level: 5
    pid: 2887860678
    sid: 56798
    ivs: [14, 23, 20, 23, 29, 7]
```

Generation II has no official migration to Generation III. The recipe reconstructs a compatible encounter. Preserve species, OT name and ID, nickname, level, experience, gender and shininess. Use the origin game's numeric ID, met location, met level and a compatible PID, SID and IV spread. IV order is HP, Attack, Defense, Speed, Special Attack, Special Defense. Omitting IVs uses twice each DV plus one, splitting Special. Ball defaults to a Poké Ball. Override `moves` with four IDs only for a reviewed adjustment. The bridge drops items unless both `item3` and `item4` are specified with their generation-specific IDs. The final step removes the item.

The reference writers target English, non-egg Kanto records following this route. They use the existing limited English character tables and a fixed migration date. A complete explicit recipe bypasses the search. A partial recipe fails. A passing legality check cannot establish official provenance across the Gen II to III gap.

```sh
python -m tools.transfers review
PKFMT_REQUIRE_SIX=1 python -m unittest -v tools.test_transfers
```

Review writes candidate histories to `reports/results.json` and `reports/results.md`. Compare each stage against independent evidence, including the original exports, the encounter constraints and official conversion examples. Save each approved JSON object keyed by case ID into its own expected file, without the enclosing ID. Tests never update expectations. The retention denominator counts reported source attributes, including grouped arrays. A field counts as retained only if preserved or reencoded at every step.

The strict command fails if cases are absent. Ordinary CI skips only the unconfigured six-file test and always runs the synthetic control. Once cases are registered CI needs access to all six reviewed files and expectations. The save check embeds the roster in Red and Crystal parties and appends it after an occupied PC slot in Emerald, HeartGold and Black 2 synthetic saves. It verifies extracted record hashes and trainer preservation. It does not migrate story progress.
