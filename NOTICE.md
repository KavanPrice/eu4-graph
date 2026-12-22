# Notices

**Unofficial.** This project is a fan-made tool. It is not affiliated with, endorsed by, or sponsored by Paradox Interactive. Europa Universalis and Paradox Interactive are trademarks of Paradox Interactive AB.

**What the MIT licence covers.** The code in this repository (the builder, the tests, the website, the deployment files) and the ontology and SHACL shapes in `model/`. Nothing in the repository is copied from the game.

**What it does not cover: the generated dataset.** Running the builder against your own copy of EU4 produces files (`output/`) derived from Paradox Interactive's game files, plus CC BY-SA 3.0 content from the [EU4 wiki](https://eu4.paradoxwikis.com/) (modifier descriptions and types, and the formulas in `formulas.ttl`). Those files are not part of this repository and are not under the MIT licence. Wiki-derived content keeps its CC BY-SA licence and needs attribution; the files record the wiki revisions they came from. The hosted copy of the dataset is published for non-commercial reference only, and will be taken down or trimmed on request from Paradox.

**Third-party code in `web/vendor/`.**

- [Oxigraph](https://github.com/oxigraph/oxigraph) (WASM build of `oxigraph` on npm): MIT OR Apache-2.0; see `web/vendor/oxigraph/LICENSE-MIT` and `LICENSE-APACHE`.
- [Cytoscape.js](https://js.cytoscape.org/): MIT; see `web/vendor/cytoscape.LICENSE`.
- [cytoscape-cola](https://github.com/cytoscape/cytoscape.js-cola) with [WebCola](https://github.com/tgdwyer/WebCola), bundled into one ES module: both MIT; see `web/vendor/cytoscape-cola.LICENSE` and `webcola.LICENSE`.

**Fonts in `web/fonts/`.** [Barlow and Barlow Condensed](https://github.com/jpt/barlow), by Jeremy Tribby: SIL Open Font License 1.1; see `web/fonts/LICENSE`.

The deployment image also uses the Oxigraph server (MIT OR Apache-2.0), nginx (BSD-2-Clause), and Debian.
