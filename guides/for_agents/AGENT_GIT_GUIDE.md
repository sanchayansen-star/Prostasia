# Git, for coding agents

Read this when the student asks to pull the latest code, switch branches or open a pull request.

## Pulling the latest

1. `git status`. If there are uncommitted changes, ask the student whether to commit or stash them.
2. Find the remote: `git remote -v`. If `upstream` points at `sanchayansen-star/Prostasia`, pull from it; otherwise from `origin`.
3. `git pull upstream main` (or `origin main`). If there are conflicts in notebooks, prefer the incoming version and tell the student; their own notebook outputs aren't worth keeping. If there are conflicts in their own code, show them and ask.
4. `uv sync`.

## Switching to a reference branch

Commit first, then `git checkout week2day7-end`, `uv sync`, `uv run -m cli seed`. Never use `git reset --hard` or `git checkout -- .` without the student's say-so.

## Contributing

Community contributions go in `community_contributions/<their-name>/`: a case study, an extra eval set, a new red-team attack. To open a pull request:

1. The student forks the repo on GitHub and clones the fork (or adds it as a remote).
2. `git checkout -b contrib/<short-name>`, add only files under `community_contributions/<their-name>/`, commit.
3. The student pushes and opens the pull request. You never push.

Pull requests must not contain `.env`, real personal data or notebook outputs.
