# pkfmt

[pkfmt](https://untra.github.io/pkfmt/) documents Pokémon record formats and transfers across Generations I–V and selected ROM hacks. The registry is a preview. A successful mapping does not establish in-game legality.

## Reference

- The [format reference](https://untra.github.io/pkfmt/formats/) covers byte layouts and interactive bit diagrams.
- [Game databases](https://untra.github.io/pkfmt/databases/) and [ROM hacks](https://untra.github.io/pkfmt/romhacks/) describe the available catalogs.
- [Transfer methods](https://untra.github.io/pkfmt/transfers/) and the [comparison tool](https://untra.github.io/pkfmt/compare/) show what can change or be lost.
- The [developer guide](https://untra.github.io/pkfmt/developers/) covers working with the registry. See [CONTRIBUTING.md](CONTRIBUTING.md) for submissions and translations.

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

Open [the local site](http://localhost:4000/pkfmt/). The [Pages workflow](.github/workflows/pages.yml) lists the full test suite.

## Licensing

Original tooling is [MIT licensed](LICENSE). Original prose and specification data are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

See [credits](https://untra.github.io/pkfmt/credits/) for authors and sources. Third-party licenses cover the [theme](LICENSE.css-pokemon-gameboy), [Flipper imports](LICENSE.flipper), [PKHeX catalogs](data/vanilla/LICENSE.PKHeX) and [cartridge artwork](assets/icons/cartridges/LICENSE). Pokémon trademarks belong to their respective owners.
