# Lightning AI guide

take-me-cloud also manages [Lightning AI](https://lightning.ai) **studios**, through the official lightning-sdk. A studio gets the same [setup](setup.md) as a Colab runtime, and it can also become a host in your `~/.ssh/config`. Then `ssh NAME` and VS Code Remote-SSH just work.

`lightning` has the short alias `ln`.

## Sign in

take-me-cloud uses lightning-sdk's own sign-in. Either run `lightning login` once, or set `LIGHTNING_API_KEY` and `LIGHTNING_USER_ID` in your shell.

## List your studios

```bash
take-me-cloud ln list           # your studios, in every teamspace you belong to
take-me-cloud ln list --all     # also other members' studios, with a USER column
```

Studios are grouped by teamspace (`owner/teamspace`), whether it is your own, an organization's or another user's, with each studio's machine and status.

## Create a studio

```bash
take-me-cloud ln create box                             # machine from your config
take-me-cloud ln create box -m L4 -t my-org/research    # choose machine and teamspace
take-me-cloud ln create box --clone my-project          # also clone a repository
take-me-cloud ln create box --replace                   # delete an existing "box" first
ssh box
```

`create` creates the studio, starts it, runs the setup and adds it to `~/.ssh/config`.

| Option | What it does |
| --- | --- |
| `-m, --machine` | Machine to start on, such as `CPU`, `T4`, `L4` or `A100`. |
| `-t, --teamspace` | Teamspace, as `OWNER/TEAMSPACE`. |
| `--cloud` | Cloud provider or cloud account, such as `AWS` or `GCP`. |
| `--interruptible` | Use a cheaper interruptible machine. |
| `--clone REPO` | Also clone a repository, with your `vscode_settings`. |
| `--replace` | Delete an existing studio with this name first, instead of failing. |
| `--no-setup` | Skip the setup. |
| `--no-ssh` | Don't add the studio to `~/.ssh/config`. |

**Teamspace:** `--teamspace`, else you choose from `lightning.teamspaces` in your config, else from every teamspace you can access. When there is only one choice, there's no prompt.

**Machine:** `--machine`, else the teamspace's own `machine`, else `lightning.machine`. With none of these, `create` stops before changing anything and asks you for a machine. It never falls back to a default machine.

## Go straight to a project

```bash
take-me-cloud ln go my-project -m T4             # = create my-project --replace --clone my-project
take-me-cloud ln go my-project -m T4 --vscode    # ...and open it in VS Code
```

A bare `NAME` uses `github_user` from your config as the owner.

`--vscode` opens the cloned repository in a new VS Code window over Remote-SSH, through the studio's `~/.ssh/config` host. Like on Colab, it needs VS Code's `code` command and the Remote - SSH extension, and checks for both before anything is created.

## Manage a studio

```bash
take-me-cloud ln setup box --clone my-project   # run the setup again
take-me-cloud ln start box -m L4                # start a stopped studio
take-me-cloud ln switch box -m A100             # move a running studio to another machine
take-me-cloud ln stop box
take-me-cloud ln delete box                     # asks first; -y skips the question
```

`start` picks its machine the same way as `create`. `delete` removes the studio's files and its SSH host. When a studio name is in several teamspaces, add `-t OWNER/TEAMSPACE`.

## SSH and `~/.ssh/config`

```bash
take-me-cloud ln ssh-sync        # your studios become SSH hosts
take-me-cloud ln ssh-sync --all  # also other members' studios
```

`ssh-sync` makes the Lightning hosts in `~/.ssh/config` exactly your current studios. `create` and `delete` update just the one host they change.

- Entries use the same format and key (`~/.ssh/lightning_ed25519`) as `lightning ssh configure`. The key is created and added to your account if it's missing.
- Hosts that are not Lightning studios are never touched. A Lightning host is one whose `HostName` is `ssh.lightning.ai`.
- Hosts for studios that no longer exist are removed.
- The previous file is kept as `~/.ssh/config.bak`, and the new one is written atomically.
- Studio names become host names, so they must be unique across teamspaces. `ssh-sync` refuses duplicates before writing anything.

Once a studio is a host, VS Code Remote-SSH can open it. Your `vscode_extensions` are already installed there by the setup.
