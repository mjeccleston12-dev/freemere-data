# Freemere data

Daily data files read by [freemere.co.uk](https://freemere.co.uk), a free guide for swimmers and open water users.

- `live.json` storm overflow status, from the water companies' live feeds published through Stream (CC BY 4.0)
- `ev.json` recent spill start and end times derived from those feeds
- `env.json` Environment Agency bathing water pollution risk forecasts and river levels (Open Government Licence)
- `outlook.json` forecast rainfall (Open-Meteo) and the dry-weather check, which confirms each flagged spill against Environment Agency rain gauges (Open Government Licence) and Met Office radar. Contains Met Office radar data, Crown copyright, licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Updated each morning. Please credit Freemere and link to freemere.co.uk if you reuse these files.

## Cloud pipeline (since 22 December 2026)

The data is now built here by GitHub Actions instead of on Michael's Mac.

- `.github/workflows/poll.yml` polls the water companies' storm overflow feeds every 15 minutes (`pipeline/poll.py`) and keeps the event log on the `state` branch.
- `.github/workflows/daily.yml` builds live.json, ev.json, outlook.json, env.json and the dashboard CSVs each morning and saves them on the `out` branch. With `PUBLISH: main` it also commits the site files here on `main`.
- The `state` and `out` branches are replaced by a single commit each time, so their history never grows.
- Welsh Water is left out until its reuse terms are confirmed.
