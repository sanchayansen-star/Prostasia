# The terminal and Git

## The terminal

Open one in your editor (VS Code: Terminal, then New Terminal). Make sure you're in the `Prostasia` folder: `pwd` (macOS/Linux) or `Get-Location` (PowerShell) shows where you are; `cd Prostasia` moves you there.

## The Git you need

```bash
git status                       # what has changed
git add -A                       # stage everything
git commit -m "Pilot phase 1"    # save a snapshot
git log --oneline -10            # recent snapshots
git checkout week2day7-end       # switch to the reference build for Week 2
git checkout main                # back again
git diff --stat main week1day7-end   # what a build day added
```

**Always commit before you switch branches.** If Git refuses to switch, it is protecting uncommitted work: commit it, or `git stash` it.

## Keeping up to date

If you cloned the original repo directly:

```bash
git pull
```

If you forked it, add the original as `upstream` once, then pull from it:

```bash
git remote add upstream https://github.com/sanchayansen-star/Prostasia.git
git pull upstream main
```

## Your own branch

Build on your own branch so `main` stays clean:

```bash
git checkout -b my-build
```

The coding agent commits for you during builds. It never pushes; you do: `git push -u origin my-build`.
