# danieldavies.co

Personal academic website of Daniel Davies, served by GitHub Pages at <https://danieldavies.co>.

Plain HTML — no build step.

| What | Where |
| --- | --- |
| Pages | `*.html` in the repo root |
| Styles (shared) | `assets/style.css` |
| Menu, footer, mobile nav (shared) | `assets/site.js` (edit the `PAGES` list to change the menu) |
| Copy-paste blocks for updates, publications, courses | `templates.html` (open it in a browser) |
| Interactive projects | `berwick/`, `expulsion-atlas/`, `merchant-london/` |

Homepage "Latest Updates" holds exactly five items, newest first.

## Works in Progress (notes)

Write notes in Obsidian; they appear on the site as `wip/` pages.

1. Open the `notes/` folder as an Obsidian vault (or keep it inside a larger vault).
2. Copy `notes/_template.md` for each new note. Notes are **private unless** the frontmatter says `publish: true`. Files starting with `_` are never published.
3. Commit and push (the Obsidian Git plugin does this from inside Obsidian, or use GitHub's web upload). GitHub then runs `tools/build_notes.py` and commits the rebuilt pages to `wip/`. Never edit `wip/` by hand.
4. To see a build before pushing: `pip install markdown pyyaml`, then `python3 tools/build_notes.py`.

What the builder handles: `[[wikilinks]]` (to published notes only; links to private notes appear as plain text), `[[Note#Heading]]`, aliases, backlinks, `![[image.png]]` embeds, callouts (`> [!note]`), footnotes, tables, and `%% comments %%` (which are removed). Each note shows its status (seedling, budding, evergreen), the dates it was planted and last tended (taken from git history), a citation block, and links to its revision history on GitHub.

The introduction on the index page comes from `notes/index.md` (set `publish: true`).

To add the page to the site menu, uncomment the `wip/` line in the `PAGES` list in `assets/site.js`.
