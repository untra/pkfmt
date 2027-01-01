# pkfmt

[pkfmt](https://pkfmt.untra.io/) documents Pokémon record formats and transfers across Generations I–V and selected custom file formats used by intrepid ROM HACKS.

## Reference

- The [format reference](https://pkfmt.untra.io/formats/) covers byte layouts and interactive bit diagrams.
- [Game databases](https://pkfmt.untra.io/databases/) and [ROM hacks](https://pkfmt.untra.io/romhacks/) describe the available catalogs.
- [Transfer methods](https://pkfmt.untra.io/transfers/) and the [comparison tool](https://pkfmt.untra.io/compare/) show what can change or be lost.
- The [developer guide](https://pkfmt.untra.io/developers/) covers working with the registry. See [CONTRIBUTING.md](CONTRIBUTING.md) for submissions and translations.

## Build locally

Use Python 3.11, Node.js 22 and Ruby 3.3 with Bundler. From the repository root, run

```sh
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt kaitaistruct==0.11
bundle install
npm ci --ignore-scripts
python -m tools.build
npm run build
JEKYLL_ENV=production bundle exec jekyll build
python -m tools.check
bundle exec jekyll serve
```

Open [the local site](http://localhost:4000/). The [Pages workflow](.github/workflows/pages.yml) lists the full test suite.

## Licensing

Original tooling is [MIT licensed](LICENSE). Original prose and specification data are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

See [credits](https://pkfmt.untra.io/credits/) for authors and sources. Third-party licenses cover the [theme](LICENSE.css-pokemon-gameboy), [Flipper imports](LICENSE.flipper), [PKHeX catalogs](data/vanilla/LICENSE.PKHeX) and [cartridge artwork](assets/icons/cartridges/LICENSE). Pokémon trademarks belong to their respective owners.

## Transfer integration tests

Install the .NET 10 SDK alongside the Python and Node dependencies above. From the repository root run

```sh
dotnet build tools/legality
python -m unittest -v tools.test_transfers tools.test_saves tools.test_kaitai
```

The synthetic control exercises PK1 through PK5 with a pinned PKHeX.Core legality check at every step. The [six-file suite](fixtures/transfers/gen1-to-gen5/README.md) supports an anonymous automatic run with `python -m tools.transfers gauntlet`. Reviewed snapshot tests use separate expectations.
