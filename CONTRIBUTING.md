# Contributing to RepoRadar

RepoRadar welcomes search examples, catalog suggestions, documentation, and code changes.

## Report a search gap

[Open a search feedback issue](https://github.com/KarmSorathiya378/repordar/issues/new?template=search-feedback.yml). Include the query you tried, any active filters, and the expected repository URL if you know it. For a missing topic, include a few representative public repositories. GitHub issues are public.

## Make a change

1. Fork the repository and create a branch for your change.
2. Follow the [quick start](README.md#quick-start). For frontend development, keep the Python server running and run `npm run dev` in another terminal.
3. Use `crawler/seeds_universal.txt` for discovery topics, `crawler/purpose.py` for use-case phrases, and `web/src/` for interface changes. Use the [crawler guide](docs/operations.md) to test discovery changes locally.
4. Run the relevant checks and open a pull request. Describe what changed and how you verified it. Include a screenshot for visible interface changes and the search query for ranking changes.

```sh
python -m unittest -q
npm run lint
npm run build
```

For browser changes, install Playwright with `python -m pip install playwright`, run `python -m playwright install chromium`, then run `python smoke_web.py` after building the frontend. The browser check covers desktop and mobile and writes screenshots to `screenshots/`.
