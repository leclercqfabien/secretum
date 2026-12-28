# Installation

Secretum installs for your user account only, without administrator rights (SRS TR-02). It needs macOS 15 or later and [uv](https://docs.astral.sh/uv/), the tool that builds its Python environment.

## Before you start

1. Turn on FileVault (System Settings > Privacy & Security > FileVault). Secretum refuses to run without it (SR-02).
2. Install uv, following its official installation page. Do not use `sudo`.
3. Get a complete copy of Secretum (the folder that holds `pyproject.toml`, `uv.lock` and `scripts/`).

## Install or update

In Terminal, from the Secretum folder:

```
scripts/install.sh
```

The script:

- refuses to run as root or with `sudo`, outside macOS, or on a macOS version older than 15;
- builds the environment in `~/.local/share/secretum/venv` (folder mode 0700) from `uv.lock`, with the hash of every package and of the French spaCy model verified (SR-09). This is the only time Secretum downloads anything (SR-08); after installation it makes no network connection;
- clears the macOS "hidden" flag on the `.pth` files of the environment. When the Secretum folder is under `~/Documents`, macOS can mark these files hidden, Python 3.13 then skips them and the command fails with `No module named 'secretum'`;
- links the `secretum` command into `~/.local/bin` and checks that it starts;
- asks for your **working folder** (press Enter for `~/IA`; you can drag a folder from the Finder). It holds three separate folders: `Confidentiel` (sources), `Secretum` (data) and `Sorties-IA` (outputs). The choice is refused, and asked again, when the data folder would be synchronised by iCloud Drive, including `Desktop` and `Documents` when macOS synchronises them (SR-03). It is recorded in `~/.config/secretum/config.toml`. If Secretum is already configured, the script shows the folders and keeps them unless you answer `n`; the former configuration is then saved as `config.toml.previous`, and your files are not moved;
- writes the four [Finder Quick Actions](quick-actions.md) to `~/Library/Services`, replacing an earlier version.

To install without a question, give the folders as options; those you leave out keep their present value:

```
scripts/install.sh --data-root ~/Work/Secretum --sources ~/Work/Sources --outputs ~/Work/Outputs
```

The script never creates, reads or changes these folders: Secretum creates the ones it needs at the first use. Running it again from a newer copy updates Secretum in place, rebuilding the secretum package even when its version number has not changed; your lists, runs and log are kept.

If the script says that `~/.local/bin` is not on your PATH, add this line to `~/.zshrc`, then open a new Terminal window:

```
export PATH="$HOME/.local/bin:$PATH"
```

Then check the installation:

```
secretum --version
```

## Uninstall

```
scripts/install.sh --uninstall
```

This removes `~/.local/share/secretum`, the `secretum` link and the Secretum Quick Actions. Your folders, with your lists, runs, mapping tables and log, and the configuration file are not touched: delete runs with `secretum purge` first if you need to.
