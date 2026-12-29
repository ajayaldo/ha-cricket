<img src="docs/icon.svg" alt="" width="96">

# HA Cricket

Cricket scores, fixtures, scorecards and alerts for [Home Assistant](https://www.home-assistant.io/). Follow every match, or only the competitions, teams and matches you care about. Choose where the data comes from: ESPN needs no account, and CricketData uses your own free key.

![The Cricket page, with live matches, fixtures and the filter bar](docs/cricket-page.png)

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Setup](#setup)
- [The Cricket page](#the-cricket-page)
- [Dashboard card](#dashboard-card)
- [Alerts](#alerts)
- [Calendars](#calendars)
- [Entities](#entities)
- [Automation examples](#automation-examples)
- [Data sources](#data-sources)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

## Features

- **Live scores**, recent results, and fixtures for the next 14 days
- **A Cricket page** in the sidebar, with filters for international and domestic matches by format
- **Full scorecards:** batting, bowling, fall of wickets, toss, venue and umpires
- **A dashboard card** for one match or a list
- **Alerts** when a match starts, a wicket falls or a match ends
- **Calendars** of fixtures for everything you follow
- **Sensors** for score, status, runs, wickets, overs and run rate, to use in automations

## Requirements

- Home Assistant 2026.10 or later. Older versions are untested.
- Internet access.

## Installation

### From the Home Assistant Marketplace or HACS

The Marketplace is built into Home Assistant 2026.11 and later, and replaces HACS.

[![Add HA Cricket to your Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ajayaldo&repository=ha-cricket&category=integration)

Or add it by hand:

1. Go to **Settings > Marketplace** and select **Add from link**. Adding a repository needs a GitHub account, and the Marketplace asks you to connect it.
2. Enter `ajayaldo/ha-cricket` and select **Add**.
3. Open **HA Cricket** and select **Install**.
4. Restart Home Assistant if it asks you to.

On Home Assistant 2026.10, open **HACS**, choose **Custom repositories** from the menu, and add `https://github.com/ajayaldo/ha-cricket` with the type **Integration**.

New versions then appear with your other Home Assistant updates.

### By hand

1. Download the source code of the [latest release](https://github.com/ajayaldo/ha-cricket/releases/latest).
2. Copy `custom_components/ha_cricket` into the `custom_components` folder of your Home Assistant configuration. Create that folder if it doesn't exist.
3. Restart Home Assistant.

**To update,** replace the folder with the new version, restart Home Assistant and refresh your browser. Your settings are kept.

### Removing it

Delete HA Cricket under **Settings > Devices & services**. Then remove it in the Marketplace or HACS, or delete the folder if you copied it by hand, and restart.

## Setup

1. Go to **Settings > Devices & services** and select **Add integration**.
2. Search for **HA Cricket**.
3. Choose a [data source](#data-sources). CricketData also asks for your key.
4. Choose what to follow. You can combine these:

| Option | What it does |
|---|---|
| All matches | Follows every match in the feed, including a lot of club cricket |
| Competitions | Follows every match in the competitions you pick |
| Teams | Follows the teams you pick, and gives each one its own sensors |
| Single matches | Follows matches that are in progress or start in the next 14 days |

If a team or competition isn't listed, type its name exactly as your data source shows it. Men's and women's teams are separate, such as `India` and `India Women`.

To change what you follow, select **Configure** on the HA Cricket integration. Devices for anything you stop following are removed.

To change the data source, open the menu on the integration and select **Reconfigure**. Single matches are cleared, because each source numbers them differently. Check your teams and competitions too, because their names can differ.

## The Cricket page

Select **Cricket** in the sidebar to see live matches, fixtures and results. Internationals come first in the live and results lists. The page shows only the matches you follow.

**Filters.** The bar on the right shows or hides international and domestic matches by format: Test, 50 overs, T20 and T10. Domestic "Test" means any multi-day match. You can collapse the bar or either group. Your choices are saved to your Home Assistant account, so they are the same on every device. They change only this page, not your sensors, alerts or calendars.

**Scorecards.** Select a match to see its details. An open scorecard refreshes every minute during play. Before a match starts, you see the squads if your data source has them.

![A scorecard](docs/match-details.png)

## Dashboard card

Edit a dashboard, select **Add card** and choose **HA Cricket**. Or add it as YAML:

```yaml
type: custom:ha-cricket-card
entity: sensor.cricket_live_matches
title: Live now
limit: 5
```

| Option | Required | Description |
|---|---|---|
| `entity` | Yes | A team's **Score** sensor for one match, or **Live matches**, **Upcoming matches** or **Recent results** for a list |
| `title` | No | A heading for the card |
| `limit` | No | The most matches to show. The default is 5 |

Select a match on the card to open its scorecard. Team logos are loaded from the data source by your browser, and the team's initials are shown if a logo can't load.

## Alerts

The **Cricket alerts** blueprint tells you when a match starts, a wicket falls or a match ends:

1. Import the blueprint. It isn't part of the installation:

   [![Import the Cricket alerts blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fajayaldo%2Fha-cricket%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fha_cricket%2Fcricket_alerts.yaml)

2. Go to **Settings > Automations & scenes > Blueprints** and select **Cricket alerts**.
3. Choose one or more **Alerts** entities. Use a team's to hear about that team, or the main Cricket device's for everything you follow.
4. Choose which alerts you want and what should happen. The default is a notification inside Home Assistant.

In your own actions, `{{ message }}` is ready-made text such as `Wicket! Australia 233/5 (79.1 ov)`, and `{{ match }}` is the name of the match.

With ESPN, scores are checked once a minute, so an alert can arrive a minute or more after the event. CricketData's free plan is slower. If several wickets fall between two checks, you get one alert that says how many. Alerts don't name the batter who is out.

## Calendars

You get a **Fixtures** calendar for everything you follow, and one for each competition and team. With ESPN, they cover current matches and the next 14 days. CricketData decides how far ahead its fixtures go. Multi-day matches have one event for each day. End times are estimates based on the format.

## Entities

| Device | Entities |
|---|---|
| Cricket (always present) | Live matches, Upcoming matches, Recent results, Next match, Alerts, Fixtures |
| Each competition | Live matches, Next match, Alerts, Fixtures |
| Each team | Score, Status, Runs, Wickets, Overs, Run rate, Next match, Alerts, Fixtures |
| Each single match | Score, Status, Runs, Wickets, Overs, Run rate, Alerts |

Entity IDs normally look like `sensor.australia_score`, but Home Assistant may add the name of an area. Check yours under **Settings > Devices & services > Entities**.

| Entity | Value |
|---|---|
| Live matches, Upcoming matches, Recent results | The number of matches, with the matches in the `matches` attribute |
| Next match | The start time of the next match |
| Score | Both scores, such as `Australia 228 & 233/4 (78 ov), New Zealand 374` |
| Status | `scheduled`, `live`, `break`, `stumps` or `finished` |
| Runs, Wickets, Overs, Run rate | The innings in progress, whichever side is batting. Unknown when no innings is in progress |
| Alerts | An event of type `match_start`, `wicket` or `result` |

A team's sensors show its match in progress. If there isn't one, they show a match starting within 12 hours, then the latest result, then the next fixture.

<details>
<summary>Match attributes</summary>

The Score and Next match sensors, and each item in a `matches` list, have these attributes:

| Attribute | Example |
|---|---|
| `match_id` | `1528713` |
| `match` | `Australia v New Zealand` |
| `title` | `3rd Test` |
| `competition` | `New Zealand tour of Australia 2026/27` |
| `match_type` | `Test` |
| `format` | `test`, `50_over`, `t20`, `t10` or `other` |
| `international` | `true` |
| `status` | `stumps` |
| `summary` | `Australia lead by 87 runs with 6 wickets remaining` |
| `start` | `2026-12-25T23:00:00+00:00` |
| `venue`, `url`, `days` | The ground, the match page if there is one, and the scheduled number of days |
| `teams` | A list with `name`, `abbreviation`, `score`, `batting`, `winner` and `logo` |

</details>

<details>
<summary>Alert attributes</summary>

Every alert has `event_type`, `message`, `match_id`, `match`, `competition`, `score`, `summary` and `url`. Wicket alerts also have `batting_team`, `runs`, `wickets`, `overs` and `wickets_fallen`.

</details>

## Automation examples

Change the entity IDs to match your own.

Turn on a lamp while Australia are playing:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.australia_status
    to: live
actions:
  - action: light.turn_on
    target:
      entity_id: light.living_room
```

Remind yourself 30 minutes before the next match:

```yaml
triggers:
  - trigger: time
    at:
      entity_id: sensor.australia_next_match
      offset: "-00:30:00"
actions:
  - action: persistent_notification.create
    data:
      title: Cricket
      message: "{{ state_attr('sensor.australia_next_match', 'match') }} starts in 30 minutes."
```

## Data sources

| | ESPN | CricketData (beta) |
|---|---|---|
| Sign-up | None | Your own free key from [cricketdata.org](https://cricketdata.org/) |
| Live scores | Every minute | About every 10 to 15 minutes on the free plan, faster on paid plans |
| Fixtures | 14 days | As many as CricketData lists |
| Scorecards | Full, with fall of wickets, players still to bat, umpires and squads | Batting, bowling, extras, toss and venue |
| Status | Unofficial: could change or stop | A public API meant for developers |

**ESPN.** The feed is public but **unofficial**. ESPN doesn't document or support it, so it could change or stop without notice. Check that your use fits [ESPN's terms](https://disneytermsofuse.com/english/), which restrict automated access and commercial use. One shared request covers every entity:

| When | How often it checks |
|---|---|
| A followed match is in play | Every minute |
| A followed match is at stumps | Every 10 minutes |
| Otherwise | Every 15 minutes, or when the next followed match starts |
| Fixtures | Every 6 hours |
| Scorecards | Only when someone opens one |

**CricketData.** The free plan allows 100 requests a day. HA Cricket spreads what is left over the rest of the day and keeps a tenth back for scorecards. This source is in beta because it hasn't been checked against live data yet.

HA Cricket is not affiliated with or endorsed by either source. Your choices and your key stay in Home Assistant, except that the key is sent to CricketData with each request. The source sees your IP address, as with any website.

## Troubleshooting

**HA Cricket isn't in the list of integrations.** Check that the folder is `custom_components/ha_cricket`, without an extra folder in between. Restart Home Assistant and refresh your browser.

**The card shows "Configuration error", or the Cricket page is out of date.** Refresh the browser, bypassing its cache with Ctrl+Shift+R, or Cmd+Shift+R on a Mac.

**A team's sensors are unknown.** It may have no match in the next 14 days. If you typed the name, check that it matches your data source's exactly.

**A score is behind.** Smaller competitions are updated less often. CricketData's free plan also limits how often scores can be read.

**There are too many club matches.** Use the filters on the Cricket page, or select **Configure**, turn off **All matches** and choose teams or competitions.

**Something else.** Turn on debug logging from the menu on the HA Cricket integration, then [report a problem](https://github.com/ajayaldo/ha-cricket/issues/new/choose) with the log and the diagnostics file from the same menu. You need a GitHub account. Diagnostics leave out your key.

## Development

### Run it from VS Code

This starts a separate Home Assistant on your computer, using the code in this folder. It doesn't touch your real Home Assistant.

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), running, and [VS Code](https://code.visualstudio.com/).

1. Clone the repository and open its folder in VS Code:

   ```bash
   git clone https://github.com/ajayaldo/ha-cricket.git
   ```

2. Install the recommended Python extensions when VS Code offers them.
3. Press **F5** (**Fn+F5** on some Mac keyboards). The first start downloads about 700 MB.
4. Your browser opens [localhost:8123](http://localhost:8123). Create an account for this test copy, then add **HA Cricket** under **Settings > Devices & services**.

| To | Do this |
|---|---|
| Load your code changes | **Shift+F5**, then **F5**, then refresh the browser |
| Stop | **Shift+F5** |
| Pause at a line of Python | Click left of its line number to set a breakpoint |
| See the log | **Terminal > Run Task > Show Home Assistant log** |
| Start again from nothing | **Terminal > Run Task > Reset Home Assistant** |

The account and settings are kept between runs, in `dev/config`, which git ignores.

Without VS Code, run `./dev/run.sh` to start or restart, and `./dev/run.sh stop`, `logs` or `reset` for the rest.

If it says port 8123 is already in use, something else on your computer is using it, perhaps another Home Assistant. Stop that first.

### Run the tests

You need Python 3.14.

```bash
pip install -r requirements_test.txt
pytest
ruff check .
```

The dashboard card and the Cricket page are tested in headless Chrome, and skipped if you don't have Chrome or Chromium. You can also open `tests/card.html` in any browser to see the results.

### Where things are

| File in `custom_components/ha_cricket` | Purpose |
|---|---|
| `providers/base.py` | The interface every data source implements |
| `providers/espn`, `providers/cricketdata` | The data sources |
| `models.py` | Matches, teams and innings, independent of the source |
| `coordinator.py` | Polling, fixtures and cached scorecards |
| `alerts.py` | Works out what changed between two updates |
| `config_flow.py` | The setup and options screens |
| `sensor.py`, `event.py`, `calendar.py` | The entities |
| `websocket.py` | Sends scorecards to the browser |
| `www/ha-cricket-card.js` | The dashboard card and the Cricket page |

### Adding a data source

1. Create a folder in `providers` with a class that extends `CricketProvider`.
2. Implement `async_get_current` and `async_get_details`, returning the models in `models.py`. Implement `async_get_fixtures` too if fixtures need separate requests.
3. Override the intervals or `poll_interval` to respect the source's limits.
4. Add the class to `PROVIDERS` in `providers/__init__.py`, and its label to `translations/en.json`.

Nothing outside `providers` should need to change, unless the source needs new setup fields.

Contributions are welcome through pull requests, which the maintainer reviews before anything changes. Please open an issue before making a large change.

## License

[MIT](LICENSE). The license covers this code, not the data it reads.
