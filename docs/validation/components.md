# Components

List of the components of Secretum, with their version and licence (TR-05, CLAUDE.md rule 5). Every component shall be compatible with publication under EUPL-1.2; no component under AGPL is allowed. Versions are pinned in `uv.lock` (SR-09).

## Run time

### Direct components

| Component | Version | Licence | Use |
| --- | --- | --- | --- |
| Python | 3.12 or later | PSF-2.0 | Interpreter |
| presidio-analyzer | 2.2.366 | MIT | Named entity recognition framework (FR-01, FR-04) |
| spaCy | 3.8.21 | MIT | Natural language processing |
| fr_core_news_md | 3.8.0 | LGPL-LR | French spaCy model, used unmodified; installed once from the explosion/spacy-models release, pinned with its hash in `uv.lock` (SR-08 (b), SR-09) |
| en_core_web_md | 3.8.0 | MIT | English spaCy model, used unmodified, for documents in English (FR-04); installed, pinned and verified like the French one. Licences of its training sources in the package (`LICENSES_SOURCES`) |
| lxml | 6.2.1 | BSD-3-Clause (bundles libxml2 and libxslt, MIT) | XML parsing and writing of Word parts (FR-50 to FR-52), with entity resolution, DTD loading and network access disabled |
| openpyxl | 3.1.5 | MIT | Writing and reading the review file `review.xlsx` (FR-40); parses through defusedxml |
| defusedxml | 0.7.1 | PSF-2.0 | Protection of openpyxl's XML parsing against entity expansion and external entities |
| pyobjc-framework-LocalAuthentication | 13.1 | MIT | macOS only: Touch ID or session password for human-only operations (SR-06), through the LocalAuthentication framework; brings pyobjc-core, pyobjc-framework-Cocoa and pyobjc-framework-Security 13.1 (MIT) |
| tldextract | 5.4.0 | BSD-3-Clause | Required by Presidio's e-mail recogniser. Secretum uses the public suffix list bundled in the package and disables its download (SR-08) |

### Data

| Data | Version | Licence | Use |
| --- | --- | --- | --- |
| FINESS, national register of health establishments (French Ministry of Health) | Extract of 4 May 2026 | Licence Ouverte (Open Licence, Etalab); source and date of update named here and in the file | List of French towns that have a hospital and of French hospitals (FR-82): `src/secretum/detect/data/french_places.tsv`, written by `scripts/build_french_places.py` from the [extract on data.gouv.fr](https://www.data.gouv.fr/datasets/finess-extraction-du-fichier-des-etablissements); names simplified, never downloaded at run time |

No component under AGPL. The light mode installs neither PyTorch, nor eds-pseudo, nor any Hugging Face component (FR-04).

### All run-time packages

Direct and indirect, as installed from `uv.lock` on 30 December 2026:

| Component | Version | Licence |
| --- | --- | --- |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| blis | 1.3.4 | BSD |
| catalogue | 2.0.10 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cloudpathlib | 0.26.0 | MIT |
| confection | 1.3.4 | MIT |
| cymem | 2.0.16 | MIT |
| defusedxml | 0.7.1 | PSF-2.0 |
| en_core_web_md | 3.8.0 | MIT |
| et-xmlfile | 2.0.0 | MIT |
| filelock | 4.6.1 | MIT |
| fr_core_news_md | 3.8.0 | LGPL-LR |
| h11 | 0.16.0 | MIT |
| httpcore2 | 2.18.1 | BSD-3-Clause |
| httpx2 | 2.18.1 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD |
| lxml | 6.2.1 | BSD-3-Clause |
| markdown-it-py | 4.3.0 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT |
| murmurhash | 1.0.16 | MIT |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| openpyxl | 3.1.5 | MIT |
| phonenumbers | 9.0.45 | Apache-2.0 |
| preshed | 3.0.13 | MIT |
| presidio_analyzer | 2.2.366 | MIT |
| pydantic | 2.14.4 | MIT |
| pyobjc-core | 13.1 | MIT |
| pyobjc-framework-Cocoa | 13.1 | MIT |
| pyobjc-framework-LocalAuthentication | 13.1 | MIT |
| pyobjc-framework-Security | 13.1 | MIT |
| pydantic_core | 2.50.5 | MIT |
| PyYAML | 6.0.5 | MIT |
| regex | 2026.12.10 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache-2.0 |
| requests-file | 3.0.1 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| setuptools | 84.2.1 | MIT |
| shellingham | 1.5.4 | ISC |
| smart_open | 10.0.5 | MIT |
| spacy | 3.8.21 | MIT |
| spacy-legacy | 3.0.12 | MIT |
| spacy-loggers | 1.0.5 | MIT |
| srsly | 2.5.6 | MIT |
| thinc | 10.0.0 | MIT |
| tldextract | 5.4.0 | BSD-3-Clause |
| tqdm | 4.70.2 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typer | 0.29.3 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |
| wasabi | 1.1.3 | MIT |
| weasel | 1.1.0 | MIT |
| wrapt | 2.5.2 | BSD-2-Clause |

*Copyleft licences in this list: LGPL-LR (spaCy model, linguistic resources, used unmodified) and MPL-2.0 (certifi, tqdm; file-level copyleft). Both are compatible with publication under EUPL-1.2: its appendix of compatible licences names the LGPL (v. 2.1 and v. 3) and the Mozilla Public Licence (v. 2); in any case both components are used unmodified, as separate libraries.*

### Locked for other platforms only

`uv.lock` also pins these packages for platforms other than macOS. They are not installed on the reference workstation.

| Component | Version | Licence | Platform |
| --- | --- | --- | --- |
| colorama | 0.4.6 | BSD-3-Clause | Windows (`sys_platform == 'win32'`) |
| httpx2-jsfetch | 1.0 | BSD-3-Clause | WebAssembly (`sys_platform == 'emscripten'`) |

`tests/unit/test_components.py` checks that every package of `uv.lock` is listed in this file with its locked version.

## Installation only

| Component | Version | Licence | Use |
| --- | --- | --- | --- |
| uv | 0.11.32 in `Secretum.app`; 0.11 or later for `scripts/install.sh` | MIT or Apache-2.0 | Environment and lock file. Distributed, unmodified except for its signature, inside `Secretum.app`, with its MIT licence; version and SHA-256 set in `integrations/macos/app/build.sh` (TR-02) |

`Secretum.app` installs Python 3.13.14 (python-build-standalone, PSF-2.0), downloaded by uv, which holds its hash.

## Development and validation only

These components are not distributed with Secretum and are not loaded at run time.

| Component | Version | Licence | Use |
| --- | --- | --- | --- |
| pytest | 9.2.0 | MIT | Test runner |
| ruff | 0.17.7 | MIT | Linter and formatter |
| mypy | 2.4.1 | MIT | Static type checker (`--strict`) |
| lxml-stubs | 0.5.1 | Apache-2.0 | Type annotations of lxml for mypy |
| types-openpyxl | 3.1.5.20261216 | Apache-2.0 | Type annotations of openpyxl for mypy |
| hatchling | 1.33.0 | MIT | Build back end. Locked in `uv.lock`; installed by the installer to build the `secretum` package, then removed (SR-09) |
| hypothesis | 6.177.0 | MPL-2.0 | Property-based tests (VMP section 6.2) |
| mutmut | 3.10.0 | BSD-3-Clause | Mutation testing of the high-priority modules (VMP section 7.2) |
| pytest-cov | 7.1.0 | MIT | Branch coverage measurement (VMP section 7.2) |
| dmgbuild | 2.0.0 | MIT | Disk image of `Secretum.app`, on a Mac only (`integrations/macos/app/build.sh`, TR-02). In a group of its own, never installed with Secretum |
| pip-audit | 2.10.1 | Apache-2.0 | Known-vulnerability audit of the locked packages, run in CI from the locked development environment (SR-09). It evaluates environment markers for Python 3.13 on Linux: the packages locked for other platforms only (`colorama`, `httpx2-jsfetch`, see above) are not audited |

Indirect development dependencies, pinned in `uv.lock`:

| Component | Version | Licence | Required by |
| --- | --- | --- | --- |
| ast_serialize | 0.13.1 | MIT | mypy |
| boolean-py | 5.0 | BSD-2-Clause | pip-audit (license-expression) |
| cachecontrol | 0.15.0 | Apache-2.0 | pip-audit |
| coverage | 7.18.0 | Apache-2.0 | pytest-cov, mutmut |
| cyclonedx-python-lib | 11.14.0 | Apache-2.0 | pip-audit |
| defusedxml | 0.7.1 | PSF-2.0 | pip-audit (py-serializable) |
| ds-store | 1.3.4 | MIT | dmgbuild |
| iniconfig | 2.3.1 | MIT | pytest |
| libcst | 1.9.0 | MIT (some files PSF-2.0) | mutmut |
| librt | 0.17.0 | MIT | mypy |
| license-expression | 30.4.4 | Apache-2.0 | pip-audit (cyclonedx-python-lib) |
| linkify-it-py | 2.2.1 | MIT | textual |
| mac-alias | 2.2.4 | MIT | dmgbuild, ds-store |
| mdit-py-plugins | 0.7.0 | MIT | textual |
| msgpack | 1.2.4 | Apache-2.0 | pip-audit (cachecontrol) |
| mypy_extensions | 1.2.0 | MIT | mypy |
| packageurl-python | 0.17.6 | MIT | pip-audit (cyclonedx-python-lib) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | pytest |
| pathspec | 1.1.1 | MPL-2.0 | mypy |
| pip | 26.3.1 | MIT | pip-audit (pip-api) |
| pip-api | 0.0.35 | Apache-2.0 | pip-audit |
| pip-requirements-parser | 32.0.1 | MIT | pip-audit |
| platformdirs | 4.15.1 | MIT | textual |
| pluggy | 1.7.0 | MIT | pytest |
| py-serializable | 2.2.0 | Apache-2.0 | pip-audit (cyclonedx-python-lib) |
| Pygments | 2.21.0 | BSD-2-Clause | pytest |
| pyparsing | 3.3.4 | MIT | pip-audit (pip-requirements-parser) |
| pyyaml-ft | 8.0.0 | MIT | libcst |
| setproctitle | 1.3.8 | BSD-3-Clause | mutmut |
| sortedcontainers | 2.4.0 | Apache-2.0 | hypothesis |
| textual | 8.2.8 | MIT | mutmut |
| tomli | 2.5.0 | MIT | pip-audit |
| tomli-w | 1.2.0 | MIT | pip-audit |
| tomlkit | 0.15.3 | MIT | hatchling |
| trove-classifiers | 2026.9.21.13 | Apache-2.0 | hatchling |
| typing_extensions | 4.16.0 | PSF-2.0 | mypy |

*MPL-2.0 (pathspec, hypothesis) is a file-level copyleft licence, compatible with EUPL-1.2; these packages are used during development only and are not distributed with Secretum.*
