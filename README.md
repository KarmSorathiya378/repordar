<p align="center"><img src="web/public/radar.svg" width="56" height="56" alt=""></p>
<h1 align="center">RepoRadar</h1>
<p align="center">Find GitHub projects by the problem you want to solve.</p>
<p align="center">
  <a href="https://reporadar-rosy.vercel.app/">Live demo</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="CONTRIBUTING.md">Contribute</a> ·
  <a href="https://github.com/KarmSorathiya378/repordar/issues/new?template=search-feedback.yml">Search feedback</a>
</p>

[![RepoRadar desktop interface with a natural-language search and a topic radar](docs/desktop.jpg)](https://reporadar-rosy.vercel.app/)

[View the mobile interface](docs/mobile.jpg)

## Try a search

| What you want to do | Live example |
| --- | --- |
| Back up photos from your phone | [Search phone photo backups](https://reporadar-rosy.vercel.app/?q=back+up+pictures+from+my+phone) |
| Navigate without an internet connection | [Search offline maps](https://reporadar-rosy.vercel.app/?q=navigate+without+internet) |
| Find Sculta, formerly Forma 3D | [Search Forma 3D](https://reporadar-rosy.vercel.app/?q=Forma+3D) |

Search by repository name, GitHub URL, topic, or your own words. Filter by language, stars, or recent activity, then bookmark projects or export a shortlist as Markdown. Press **/** to open quick search.

## How it works

GitHub Actions checks for promising new repositories hourly and runs a broader topic crawl every six hours. When the catalog changes, Vercel builds the search index and publishes it. Search ranks project names, descriptions, topics, and use cases extracted from project metadata. Each result links to its GitHub repository for current information and licensing.

[View crawler runs](https://github.com/KarmSorathiya378/repordar/actions/workflows/catalog.yml) · [Deployment, crawler and API guide](docs/operations.md)

## Quick start

Requires **Python 3.11+** and **Node.js 22.12+**. The bundled catalog works with no token or model download.

```sh
git clone https://github.com/KarmSorathiya378/repordar.git
cd repordar
npm ci --prefix web
npm run build
python server.py --open
```

Open [localhost:8123](http://127.0.0.1:8123). On Windows you can also run `start.bat`. For CLI search, run `python search.py "offline maps"`.

## Contributing

Contributions are welcome. Good places to start include search phrases that should return better results, topics the crawler misses, accessibility fixes, and documentation.

If a project is missing or ranked poorly, use **Search feedback** in the app or [open a report on GitHub](https://github.com/KarmSorathiya378/repordar/issues/new?template=search-feedback.yml). The query you tried and a GitHub URL make it easier to reproduce. See the [contribution guide](CONTRIBUTING.md) for local development and checks.
