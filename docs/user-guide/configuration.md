# Folders and security checks

## The three folders

Secretum keeps three separate folders (SR-03).

| Folder | Default | Content |
| --- | --- | --- |
| Confidential folder | `~/IA/Confidentiel/` | Restored files, in its `restored/` sub-folder: they hold the original values again, so they never go to the outputs folder. Created at the first restore. You may keep your source documents here, but it is not required. |
| Data root | `~/IA/Secretum/` | Lists, proposals, runs, mapping tables, review files and the log. Confidential. |
| Outputs | `~/IA/Sorties-IA/` | The only folder from which files may be sent outside, after a passed check. |

Your source documents can stay in any folder, except the outputs folder. If a document is in a folder synchronised by iCloud Drive, `neutralise` works but shows a warning, because its confidential content is copied outside your Mac (FR-78).

The data root follows Appendix B of the SRS:

```
~/IA/Secretum/
  common/            denylist.txt, allowlist.txt, history/
  STUDY-99/          denylist.txt, allowlist.txt, proposals/, history/, runs/<date>_R<nnnn>/
  logs/
```

## Changing the folders

The installer asks for the working folder that holds the three folders ([installation](installation.md)). Each folder can also be changed later (TR-08). In the configuration file and the options, the confidential folder is named `sources`. Paths must be absolute; `~/` stands for the home folder.

1. In the configuration file `~/.config/secretum/config.toml`:

   ```toml
   data_root = "~/IA/Secretum"
   sources = "~/IA/Confidentiel"
   outputs = "~/IA/Sorties-IA"
   ```

   Missing keys keep their default. An unknown key, or a value that is not a non-empty string, is refused (exit status 3).

2. With the environment variables `SECRETUM_DATA_ROOT`, `SECRETUM_SOURCES` and `SECRETUM_OUTPUTS`, which take precedence over the file. `SECRETUM_CONFIG` names another configuration file.

## Checks before every command

Before a command processes data, Secretum runs these checks, in this order. Each refusal stops the command with exit status 3 and a message that names the setting, never the path. Nothing is created before checks 1 and 2 pass.

1. **Separate folders (SR-03).** None of the three folders may be the same as another or inside another. The comparison follows symbolic links and ignores case, as APFS does.
2. **No iCloud Drive for the data root (SR-03).** The data root is refused inside iCloud Drive (`~/Library/Mobile Documents/`), and inside `~/Desktop` or `~/Documents` when "Desktop & Documents Folders" is synchronised.
3. **FileVault on (SR-02).** Secretum runs `fdesetup status`, which needs no administrator rights. Only "FileVault is On." is accepted. FileVault off, encryption or decryption in progress, or any unexpected answer, refuses the command. On a system other than macOS, the state cannot be confirmed and every command is refused.
4. **Private data root (SR-02).** The data root, `common/` and `logs/` are created with mode 0700. A study folder made in the Finder is restricted to mode 0700 at its first run. If the folders above already exist, they must be real folders (not symbolic links), belong to the current user and give no access to other users. Otherwise Secretum stops and asks you to run `chmod 700` on the folder.

## No network

Secretum makes no network connection at run time and sends no telemetry (SR-08). At every launch it installs a block, inside its own process, that refuses any connection, name resolution, datagram or listening socket that does not use a loopback address (`127.0.0.1`, `::1`, `localhost`) or a local Unix socket. It also disables HTTP proxies, including the macOS system proxy settings, for its own process.

A blocked attempt fails the command with exit status 4, even if a component tried to ignore the error. The only connections allowed are to Ollama on the loopback address, for `propose`.

Limitation: the block covers connections made through Python. Its effect on native libraries is verified by demonstration on the reference workstation.
