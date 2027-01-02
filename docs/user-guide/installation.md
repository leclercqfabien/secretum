# Installation

Secretum installs for your user account only, without administrator rights (SRS TR-02). During the beta, macOS asks once for an administrator of the Mac, to allow the application to open (step 3). It needs a Mac with Apple silicon. Version 1.0 is to be qualified on macOS 27; the beta was tested on macOS 26. macOS 15 is not supported: Secretum was never tried on it, although the installer does not refuse it yet (SRS TR-01).

There are two ways to install it, with the same result: the application `Secretum.app`, without the Terminal, or the script `scripts/install.sh`, for users of the Terminal.

In both cases, turn on FileVault first (System Settings > Privacy & Security > FileVault). Secretum refuses to run without it (SR-02).

## With the application

### Install

1. Download `Secretum-<version>.zip` from the [releases page of the project](https://github.com/leclercqfabien/secretum/releases), and from nowhere else. If macOS did not open it, double-click it: you get the application **Secretum**.
2. Double-click **Secretum**. macOS refuses to open it, because the beta is not signed with an Apple certificate. Click **Done**, not **Move to Bin**.
3. Open **System Settings > Privacy & Security** and scroll down to **Security**. Next to the message about Secretum, click **Open Anyway**. Click **Open Anyway** again in the window that opens, then confirm with Touch ID or the password of an administrator of the Mac. The button stays for about an hour after step 2.
4. In the window of Secretum, choose the working folder, or keep the one proposed (`IA`, in your home folder), then click **Install**. Secretum downloads its components: allow a few minutes, and keep the lid of the Mac open, since sleep cuts the network. The window shows the step in progress and how much is downloaded; on a first installation, a bar fills. If a firewall such as LuLu or Little Snitch asks about `uv`, the tool that downloads the components, allow it: without an answer, the installation fails after about two minutes.
5. Click **Open my studies**, then **New study…** ([Create a study](new-study.md)). When you have quit Secretum, drag the application into your **Applications** folder: you need it again for your studies and for updates.
6. In the Finder, right click on a document, then **Quick Actions > Secretum – Neutralise** ([Quick Actions](quick-actions.md)).

On a Mac managed by your employer, **Open Anyway** may be missing or refused. Do not try to get round it: ask your IT department.

To check the file downloaded, compare its SHA-256 with the one of the releases page: `shasum -a 256 ~/Downloads/Secretum-*.zip`.

### The author and IRCAP

On the home screen, **The author and IRCAP** opens the public page of Secretum in your browser. It opens only when you click, and nothing about your documents or studies is sent. Secretum itself does not connect to the Internet.

### Update or uninstall

Download the new version and quit Secretum. Drag the new application into **Applications**, choose **Replace**, then open it from there, in the same way as the first time. The window opens on the update: click **Update**. Replacing the application is not enough, because the part that reads your documents is installed apart; the window gives no access to your studies before the update is done. The Quick Actions **Apply review**, **Check** and **Restore** of the Finder do not make this check: until you update, they use the older version. Your folders are kept if you leave the box ticked. A review that was waiting must be started again. To see this screen again, click **Update or uninstall…** at the bottom of **My studies**. **Uninstall…** removes the program and the Quick Actions; your documents, lists, runs and mapping tables are kept.

The application cannot be closed while it works. If the installation fails, the window gives the cause. If the folder is refused, click **Back** and choose another one, outside iCloud Drive.

The application runs the script described below, with its own copy of uv. Python and uv's files stay in `~/.local/share/secretum`, and are removed with it.

## With the Terminal: before you start

1. Install [uv](https://docs.astral.sh/uv/), the tool that builds the Python environment of Secretum, following its official installation page. Do not use `sudo`.
2. Download Secretum: open [its GitHub page](https://github.com/leclercqfabien/secretum), then **Code > Download ZIP**. The file goes to your Downloads folder. If macOS did not open it, double-click it: you get a folder `secretum-main`. Delete an older `secretum-main` folder first, otherwise the new one gets another name (`secretum-main 2`).

## With the Terminal: install or update

1. Open **Terminal** (press Command and the space bar, type `Terminal`, press Enter).
2. Paste this line and press Enter. It goes to the downloaded folder, then starts the installation:

   ```
   cd ~/Downloads/secretum-main && scripts/install.sh
   ```

   If the folder is elsewhere, type `cd` and a space, drag the folder from the Finder into the Terminal window, press Enter, then type `scripts/install.sh`.
3. If macOS asks whether Terminal may access the Downloads folder, accept.
4. Answer the question about the working folder. The installation ends with a line that gives the version installed.

The messages are in French when your Terminal is in French, otherwise in English. If the script stops, it gives the cause: correct it before you run the script again.

The script:

- refuses to run as root or with `sudo`, outside macOS, or on a macOS version older than 15;
- builds the environment in `~/.local/share/secretum/venv` (folder mode 0700) from `uv.lock`, with the hash of every package and of the French and English spaCy models verified, the tool that builds the `secretum` package included (SR-09). This is the only time Secretum downloads anything (SR-08); after installation it makes no network connection;
- clears the macOS "hidden" flag on the `.pth` files of the environment. When the Secretum folder is under `~/Documents`, macOS can mark these files hidden, Python 3.13 then skips them and the command fails with `No module named 'secretum'`;
- refuses an incomplete copy of Secretum, and checks that the installed code is the code of this copy;
- links the `secretum` command into `~/.local/bin` and checks that it starts. The command ignores the `PYTHONPATH` and other `PYTHON*` variables of your account, which could make it load another copy of Secretum (SR-16);
- asks for your **working folder** (press Enter for `~/IA`; you can drag a folder from the Finder). It holds three separate folders: `Confidentiel` (restored files; your own documents can stay where they are), `Secretum` (data) and `Sorties-IA` (outputs). The choice is refused, and asked again, when the data folder would be synchronised by iCloud Drive, including `Desktop` and `Documents` when macOS synchronises them (SR-03). It is recorded in `~/.config/secretum/config.toml`. If Secretum is already configured, the script shows the folders and keeps them unless you answer `n`; the former configuration is then saved as `config.toml.previous`, and your files are not moved;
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

## With the Terminal: uninstall

```
scripts/install.sh --uninstall
```

This removes `~/.local/share/secretum`, the `secretum` link and the Secretum Quick Actions. Your folders, with your lists, runs, mapping tables and log, and the configuration file are not touched: delete runs with `secretum purge` first if you need to.
