# Contributing

| Branch | How changes get in |
|---|---|
| `main` | Pull request, approved by the repository owner (@saransh21122112). No direct pushes |
| `det` | Pull request from your own branch. No direct pushes, by anyone |

## Steps

Start your branch **from `det`**, and open your pull request **into `det`** (GitHub suggests `main` by default,
so change the base).

```bash
git fetch origin
git switch -c my-change origin/det      # your own child branch
# ...edit, then run the checks below...
git add -A && git commit -m "describe the change"
git push -u origin my-change
gh pr create --base det                 # or use the GitHub website
```

Without write access, fork the repository, push your branch to your fork, and open the pull request into `det`.

Moving work from `det` to `main` is a second pull request (`det` → `main`) that the owner approves.

## Checks before a pull request

```bash
.venv/bin/python -m pytest -q
(cd frontend && npm test && npm run build)
```

Never commit API keys, `.env` files, `config/llm.json` or anything under `data/`.

## Phase docs

Every phase of work gets a page in `docs/phases/`: add an entry to `PHASES` in `docs/phases/build.py`, run
`python3 docs/phases/build.py`, and commit the generated HTML in the same pull request.
