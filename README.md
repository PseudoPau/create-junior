# Making Junior. — Editorial v0.1

This branch contains the standalone project presentation. Product and engineering development stays on `main`.

## Publishing

GitHub Pages publishes `gh-pages` from `/ (root)` at:

https://pseudopau.github.io/create-junior/

`index.html` contains the article, inline CSS, SVG plates and illustrative interactions. Keep `.nojekyll`. No build, backend or API key is required.

## Editing safely

Use a dedicated Git worktree for this branch; do not switch the product checkout away from `main`.

```sh
# One-time setup, only if no gh-pages worktree already exists:
git fetch origin
git worktree add ../create-junior-editorial gh-pages

# Inside the Editorial worktree:
git pull --ff-only origin gh-pages
# Edit index.html and preview it locally.
python3 -m http.server 8041
# Then verify desktop/mobile layout and interactions.
git add index.html
git commit -m "docs: update Junior editorial page"
git push origin gh-pages
```

A push to `gh-pages` triggers the GitHub-managed Pages build. Check repository Settings → Pages and Actions → pages build and deployment. Keep Source set to **Deploy from a branch**, **gh-pages**, **/ (root)**.

The previous `main` workflow at `.github/workflows/pages.yml` is disabled in repository Actions settings so it cannot overwrite this presentation. Do not re-enable it or run the product branch's `scripts/github_pages.py enable`, which configures a different publishing source.

Preserve the confirmed five-chapter article and Editorial design for v0.1. Geometry and workflow controls are illustrative, not live AI or manufacturing validation. Do not commit local projects, credentials or private logs.
