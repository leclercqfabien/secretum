# Components

List of the components of Secretum, with their version and licence (TR-05, CLAUDE.md rule 5). Every component shall be compatible with publication under EUPL-1.2; no component under AGPL is allowed. Versions are pinned in `uv.lock` (SR-09).

## Run time

Secretum v0.0.1 uses only the Python standard library at run time.

| Component | Version | Licence | Use |
| --- | --- | --- | --- |
| Python | 3.12 or later | PSF-2.0 | Interpreter |

## Development and validation only

These components are not distributed with Secretum and are not loaded at run time.

| Component | Version | Licence | Use |
| --- | --- | --- | --- |
| pytest | 9.2.0 | MIT | Test runner |
| ruff | 0.17.7 | MIT | Linter and formatter |
| mypy | 2.4.1 | MIT | Static type checker (`--strict`) |
| hatchling | build only | MIT | Build back end |
| uv | 0.11 or later | MIT or Apache-2.0 | Environment and lock file |

Indirect development dependencies, pinned in `uv.lock`:

| Component | Version | Licence | Required by |
| --- | --- | --- | --- |
| ast_serialize | 0.13.1 | MIT | mypy |
| iniconfig | 2.3.1 | MIT | pytest |
| librt | 0.17.0 | MIT | mypy |
| mypy_extensions | 1.2.0 | MIT | mypy |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | pytest |
| pathspec | 1.1.1 | MPL-2.0 | mypy |
| pluggy | 1.7.0 | MIT | pytest |
| Pygments | 2.21.0 | BSD-2-Clause | pytest |
| typing_extensions | 4.16.0 | PSF-2.0 | mypy |

*MPL-2.0 (pathspec) is a file-level copyleft licence, compatible with EUPL-1.2; pathspec is used by mypy during development only and is not distributed with Secretum.*
