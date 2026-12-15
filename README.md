# RepoRadar

Search GitHub projects by name, topic, or the problem you want to solve. RepoRadar runs a local index and serves a React interface. Try `game engine`, `pdf invoice parser in Python`, `music 500+ stars`, or paste a repository URL. Press **/** or **Ctrl/⌘ K** for quick search.

A fresh installation searches the hosted catalog and 119 starter projects. Locally crawled projects take precedence. The catalog combines public GitHub metadata from multiple crawl dates. Use cases come from project descriptions, topic tags or a documented problem when available. A project's GitHub page has its current license, activity and documentation. Coverage is a sample of GitHub.

![RepoRadar desktop view with the discovery feed](docs/desktop.jpg)

[See the mobile layout](docs/mobile.jpg)

## Start the site

Use Python 3.11+ and Node 22.12+ (Node 24 recommended). No GitHub token, model download, or Python package installation is required for keyword search. On Windows, run `start.bat`. On other systems, run these commands from the project root.

```sh
npm ci --prefix web
npm run build
python server.py --open
```

Open http://127.0.0.1:8123. For development, leave the Python server running and use `npm run dev` in another terminal. The Vite proxy forwards API requests to port 8123. To use the command line, run `python search.py "offline maps"`.

## Deploy to Vercel

Import the repository using the branch that contains `vercel.json` and keep Vercel's Root Directory at the repository root. The configured install and build commands run inside `web/`, where the frontend lockfile lives. Vercel serves the search API through a Python Function. The hosted catalog supports keyword search and links to project READMEs on GitHub. Query strings are omitted from public activity statistics.

The refresh workflow runs an hourly scan for recently created projects and a broader scan every six hours on the default branch. The hourly scan rechecks four age bands from the past 90 days with lower star thresholds for newer projects. It searches across languages and topics, including repositories without topic tags. The broader scan rotates through topic and historical searches. The workflow uses GitHub's built-in token, caches crawl progress and commits only the merged public catalog when it changes. A manual hourly-style scan is available under **Actions > Refresh public catalog**. Vercel builds the compressed search index before bundling the Python function.

For local updates, run `python export_hosted_catalog.py` to merge public metadata with the existing snapshot. Pass `--history PATH` to import a prior public crawler JSONL export. The historical import requires 20 stars, activity within two years, at least 25 description characters and a README of at least 200 characters. Run `python build_catalog.py` to rebuild the hosted index locally. The full README, rejection logs, checkpoints and credentials stay out of the deployment.

## Grow the index within a request budget

```sh
python crawler/crawler.py --dry-run
python crawler/crawler.py --max-requests 48 --per-field 3
python crawler/crawler.py --max-requests 160 --loop
python crawler/crawler.py --continuous --skip-hosted --max-requests 44 --per-field 4
python crawler/crawler.py --seed "topic:astronomy" --max-requests 8
```

- `--continuous` repeats bounded runs with a five-minute pause or the longer GitHub cooldown. Stop it with Ctrl+C. Restart with the same command to resume. `--skip-hosted` avoids fetching READMEs already represented in the published snapshot.
- Each invocation defaults to 48 application requests total across search pages and README calls. GitHub may also redirect requests. The default turn allows up to three README attempts. The same cap applies across queries that return projects classified in the same field during a rotation. The crawler may stop early when the rotation finishes, GitHub asks it to wait, or a request fails. `--loop` allows more rotations within the same budget.
- Both Windows launchers now run one scheduler. It locks the data directory, reads previous IDs and canonical names, skips duplicate and low-quality candidates before README retrieval, and retains unprocessed candidates, page cursors and cooldowns in `crawler/data/discovery.sqlite3` (one transaction per checkpoint). It stops on rate limits and observes GitHub's retry time on restart. Old duplicates in rejection logs are ignored. Other rejections expire after 30 days.
- `crawler/seeds_universal.txt` groups topics by field. Fields with fewer completed turns go first. Existing coverage breaks ties in favor of underrepresented fields. The open search rotates star ranges and creation dates without restricting topic, language, country, or field. Edit the topic file to extend coverage, or supply `--seeds-file` with one plain query per line. A project's primary field is estimated from topics and description.
- The quality gate excludes archived, disabled, private and forked projects, projects under 30 days old or inactive for more than two years, and READMEs shorter than 200 characters. Projects without a recognized license need 50 stars or 10 forks. `--no-gate` relaxes checks for new candidates. Private repositories are always excluded. Review each project's license before reuse.
- Set `GITHUB_TOKEN` in the environment or an ignored root `.env` for authenticated access. Only public access is needed. The crawler never sends tokens to the frontend. Legacy files in `crawler/data/` stay in place. Stop any old crawler processes before switching. Restart the site after a crawl to load new records.

## Ranking and optional features

The default feed interleaves fields. Text search uses an inverted BM25 index, boosts names and topics, prioritizes exact repository names, and suggests close spellings for single unknown terms. Filters apply before pagination. When embeddings are available, reciprocal rank fusion combines independent keyword and semantic ranks.

```sh
python -m pip install fastembed numpy
python embed.py build
python server.py --open
```

The first vector build downloads a model. Repeat the build to append vectors for newly indexed names. If you replace an existing dataset or change text under the same name, back up and move both `vectors.npy` and `vector_names.jsonl` out of `crawler/data` before rebuilding. Run the build and the server in the same Python environment.

To opt into remote parsing, install `groq` and set `GROQ_API_KEY` in the environment or root `.env`. Longer queries may then be sent to Groq. Successful parses are cached by query and date. Use `--no-llm` to force local rules. The web client requests GitHub avatars and serves Public Sans locally. Saved items, preferences, and recent searches use browser storage. Server query statistics, including recent query strings, are in memory. Keep the server on localhost or provide access control before sharing it.

## API

| Route | Result |
| --- | --- |
| `GET /api/health` | Index size and semantic availability |
| `GET /api/discover` | Paginated, field-balanced projects |
| `GET /api/search?q=offline+maps` | Results, matching text, filters, total, elapsed time |
| `GET /api/repo?name=ollama/ollama` | Project details and available README |
| `GET /api/popular` | Top projects, available fields and language counts |
| `GET /api/stats` | Query counts, recent queries and uptime |

Discovery and search accept `field`, `language`, `min_stars`, `updated_after` (ISO date), `sort` (rrf, stars, updated, bm25 or sem), `offset`, and `limit` (1–100).

## Verification

```sh
python -m unittest -v
npm run build
npm run lint
python -m pip install playwright
python -m playwright install chromium
python smoke_web.py
```

The offline tests use temporary crawl data and simulated GitHub responses. The browser check runs the built app on a temporary port, exercises the core flow at desktop and phone widths and writes screenshots to `screenshots/`.

## Design references

- [GitHub REST best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api) informed serial requests and cooldown handling.
- [Nielsen Norman Group usability heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/) informed visible filters, shortcuts, and reversible navigation. [Response time guidance](https://www.nngroup.com/articles/response-times-3-important-limits/) informed loading and error feedback.
- [W3C motion guidance](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html) informed the reduced-motion styles.
