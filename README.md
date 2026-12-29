<div align="center">

<img src="./.github/arx-mark-dark.svg#gh-light-mode-only" width="88" alt="ARX">
<img src="./.github/arx-mark-light.svg#gh-dark-mode-only" width="88" alt="ARX">

# ARX Man

**The assistant that lives on your own computer.**

[فارسی](README.fa.md)

<img src="images/first.png" width="860" alt="ARX Man on its first start: it has looked at the computer and asks what it should do">

</div>

ARX Man looks at your computer, asks what you need and brings a model that fits. Then it works: it reads, writes, runs commands and opens things. Before it changes anything, it asks.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/maddixmhn/arx-man/main/install.sh | sh
arx-man
```

Linux or macOS with Python 3.11 or newer. Nothing else is installed with it. To run models on your own computer you also need [Ollama](https://ollama.com/download).

## What it does

| | |
|---|---|
| **Picks the model** | Reads memory, graphics card and free disk, and suggests the best Qwen that stays quick enough |
| **Finds any other model** | Searches Hugging Face, shows which files fit, installs with one press, measures the real speed |
| **Never stands still** | Add keys for several services. When a key runs out or a service fails, the next one answers. The local model is always there |
| **One address for every program** | `http://127.0.0.1:4170/v1` speaks the OpenAI format, with the same switching |
| **Asks first** | Commands, files it writes and things it opens wait for your yes. So does reading places that hold keys and passwords |

## What stays on your computer

ARX Man listens on this computer only, and other web pages cannot use it. Keys are kept in `~/.config/arx-man/config.json`, readable only by you, and are not encrypted. If you add a service and it answers, your message goes to that service. The line under the conversation always says who answered.

A yes runs the command with your own rights. Read it first: small models make mistakes.

## Work on it

```sh
./arx-man                          # start from this folder
python3 -m unittest tests.test_man # rules, switching, locks
python3 tests/real.py qwen3.5:2b   # the whole way with a real model
```

Version 0.1. Voice is next. MIT licence.

## Updates

Open **Computer** to allow daily GitHub checks. The window checks when it opens and while it stays open. Automatic checks run at most once a day. **Check now** asks GitHub again at any time. Turning checks off stops update requests.

Read the release notes, download the file, then choose whether to install it. ARX Man checks the SHA-256 against the GitHub release asset digest. It sends no device details. GitHub sees the connection address. Files come from GitHub Releases and from no other host.

Linux packages use the system permission window through PolicyKit. Folder installs made by the updated installer keep the previous program files. Quit and reopen after installing or restoring. For an older unmarked install, use its original installer.

For maintainers, add English notes in `packaging/<version>.md` and match the program version to the tag without its leading `v`.
