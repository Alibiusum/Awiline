# Landing page verification — 2026-12-07

Scope: only the new `website-awiline-landing/` directory was added to the Awiline workspace. Existing tracked runtime, launcher, macOS and test modifications were retained. The public GitHub repository contains only the standalone website, artwork provenance and README.

Tools actually queried: Node v26.0.0; Python 3.9.6; Git 2.50.1 (Apple Git-155); GitHub CLI 2.93.0 (2026-05-27). No dependency was installed.

Checks actually executed:
- `node --check dist/app.js` passed.
- `python3 -m http.server 8765 --bind 127.0.0.1 --directory dist` served the website; urllib readiness check returned HTTP 200.
- Python HTMLParser/urllib checks confirmed all internal anchors resolve, all linked local files exist, and assets return HTTP 200.
- In-app browser rendered desktop and mobile layouts without observed horizontal overflow. All images loaded, one h1 was present; console inspection returned no warning/error messages. Native expandable FAQ was opened and verified through its DOM state.
- `git status --short --untracked-files=no` matched the initial existing tracked modifications; the new directory is the only root status addition from this work.

Publication commands:
- `git init -b main outputs/github-pages`
- `git add index.html style.css app.js assets ASSETS.txt README.md .nojekyll`
- `git commit -m 'Build light Awiline landing page'`
- `gh repo create Alibiusum/awiline-website --public --description 'Awiline — Windows gaming on Apple Silicon. Project website.' --source . --remote origin --push`
- `gh api --method POST repos/Alibiusum/awiline-website/pages -f 'source[branch]=main' -f 'source[path]=/'`
- `gh run watch 47767072707 --repo Alibiusum/awiline-website --exit-status --interval 5`

Sites staging: a private, unpublished Site was created before the user chose GitHub Pages. Its source was saved, but no Sites deployment was started. Two archive packaging attempts were rejected because the destination was not ignored; adding a checkout-local outputs/ ignore fixed packaging. No application runtime files were changed.

Remaining limits: this is a static introduction, with no signup form, download, or backend. Product interface is explicitly labeled illustrative. Public game compatibility has not been retested as part of website work. Broad accessibility/device coverage and SEO indexing are not claimed.

Final optimization: Apple sips-316 resized the copied logo to 128 pixels and converted the copied hero to an 1100-pixel JPEG (quality 78). Combined artwork is about 136 KiB rather than 3 MiB; original project assets were left untouched. Commands: `sips -Z 128 ...`, `sips -s format jpeg -s formatOptions 78 -Z 1100 ...`, followed by a website-only commit/push. GitHub Pages initial deployment 47767072707 succeeded. The public homepage returned HTTP 200 with `curl --max-time 20 -sS -o /dev/null -w ...`. Update deployment: 47767362690.

Final results: deployment 47767362690 completed successfully. All five deployed HTML/CSS/JS/image files returned HTTP 200 and matched the final local bytes by SHA-256. A fresh browser URL bypassed the prior cached HTML; all images loaded and the published FAQ expanded correctly. Root URL is https://alibiusum.github.io/awiline-website/.

Remaining deployment warning: GitHub's generated Pages workflow uses actions/upload-artifact@v4 with a deprecated Node 20 target and runs it under Node 24. Deployment still succeeded; no custom workflow was added. Initial checks of the new hero before the update completed returned 404; final checks passed after publication.

Local preview log also recorded two BrokenPipeError messages when browser requests were interrupted during navigation; final public asset checks passed. The owned preview server was stopped after verification (SIGTERM, exit 143).
