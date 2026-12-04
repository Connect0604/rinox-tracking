# Rinox tracking app — working rules

## Feature access list (features.csv) — MUST be kept up to date
`features.csv` is the single list of every user-facing feature and who can use it:
- `access` = `free` (everyone) or `login` (only visible after the admin Login).
- `index.html` reads this file at start-up; the owner changes access by editing the CSV only.

**Whenever you add, rename or remove a user-facing feature, update `features.csv` in the same change:**
1. Add a row: `category,feature_id,feature,access,notes` (new features: ask the owner for free/login; default `free`).
2. Make the code obey it: put `data-feat="<feature_id>"` on the HTML element, or call `feat("<feature_id>")` in JS where the element is built dynamically (and re-render when login state changes).
3. Remove the row if the feature is removed. Never leave a feature in the app that is not in the CSV.
4. Bump the cache name in `sw.js` (`rinox-shell-vNN`).

Note: this is a convenience lock only (the page and Google Sheet data are public); it hides UI, it is not security.

## Other conventions
- Validate YAML (`.github/workflows`) before merging; quote step names containing `: `.
- Do not merge to `main` until the owner says "merge".
