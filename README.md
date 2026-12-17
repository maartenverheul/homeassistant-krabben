# Krabben HomeAssistant

A Home Assistant integration that checks whether your windscreen will freeze during the coming night. When it will, Home Assistant sends you a notification to put a screen on the car. You get at most one notification per day.

## How it works

The forecast comes from the [Weeronline integration](https://github.com/infoplaza/weeronline-ha), which already fetches the Infoplaza Platform [`v1/weather/forecast`](https://platform.infoplaza.com/reference/v1-weather-forecast) endpoint with hourly temperature, dew point, wind, cloud cover, precipitation, visibility and solar radiation. Krabben reuses that forecast and the Weeronline location, so it makes no API calls and spends no credits of its own.

The frost model is ported from the KrabCast app.

1. **Windscreen temperature.** A tilted windscreen loses heat to a clear night sky through radiation, so it gets colder than the air. Clouds, wind and a sheltered parking spot (street, tree, carport) reduce that cooling. Hours with sunshine warm the glass slightly.
2. **What lands on the glass.** For every hour from parking until departure, the model adds up what forms on the windscreen:
   - frost (thin or rough hoar frost) when the glass is below zero and the air is moist enough;
   - dew, which freezes into a hard layer when the glass drops below zero later;
   - rain on cold glass, which becomes glaze ice;
   - rain that freezes later;
   - rime from freezing fog;
   - snow.

   Above +1 °C, frost and ice melt away again.
3. **Uncertainty.** The forecast is run 9 times with slightly varied temperature, cloud cover and wind. This gives a chance of frost and a frost index from 0 to 10.
4. **Verdict.** The index maps to a category: none, haze, light frost, solid frost or thick ice. The screen is advised when the chance is at least your threshold (30% by default) and there is at least a haze, or when snow is expected.

### Refreshing and notifications

- The model runs again every time Weeronline refreshes its forecast (every 30 minutes, hourly at night), and once right when the notification window opens.
- The first run inside the window that says the screen is needed sends the notification. Later runs that day stay silent, also after a restart.

## Requirements

- Home Assistant 2025.2 or newer
- The [Weeronline integration](https://github.com/infoplaza/weeronline-ha), set up with the location where the car is parked

## Installation

Install and set up the Weeronline integration first. Krabben won't load without it.

### Option A: HACS

1. In HACS, open the ⋮ menu and choose **Custom repositories**.
2. Add `https://github.com/maartenverheul/homeassistant-krabben`, with type **Integration**.
3. Search for "Krabben", install it, and restart Home Assistant.

### Option B: manually

1. Copy the `custom_components/krabben` folder to `/config/custom_components/krabben` on your Home Assistant. The **Samba share** or **Studio Code Server** add-on gives you access to `/config`.
2. Restart Home Assistant.

### Set it up

1. Go to Settings → Devices & services → **Add integration**, and search for "Krabben".
2. Fill in the form:

| Field | Default | Meaning |
| --- | --- | --- |
| Name | Krabben | Becomes the device name and the start of the entity IDs. Add one entry per car if you have several. |
| Weeronline location | the first one | The Weeronline entry whose forecast is used. Its location should be where the car is parked overnight. |
| Parking spot | Open spot | Open spot, street (partly sheltered), under a tree, carport, or garage (never freezes) |
| Car parked from | 18:00 | Start of the period the model looks at |
| Departure next morning | 08:00 | End of that period |
| Send notification to | | Pick your phone (`notify.mobile_app_...`) from the list. Leave empty if you only want the sensors. |
| Earliest / latest notification | 15:00 / 22:00 | Refreshes and notifications happen only between these times |
| Chance needed for a notification | 30% | Lower means more notifications |

To change these settings later, open the integration and click **Configure**.

## What it adds

These entity IDs assume the default name "Krabben" and English as the Home Assistant language. With Dutch, the names are Dutch (for example `sensor.krabben_rijp_vannacht`).

| Entity | What it is |
| --- | --- |
| `binary_sensor.krabben_cover_windscreen` | `on` when you should put the screen on the car |
| `sensor.krabben_frost_tonight` | Frost category for the coming night. The attributes include `summary`, `deposit` (main type of ice), `scrape_minutes`, the window, and the time of the last notification. |
| `sensor.krabben_frost_probability` | Chance of frost, in % |
| `sensor.krabben_lowest_windscreen_temperature` | Lowest expected windscreen temperature, in °C |

You can also use `binary_sensor.krabben_cover_windscreen` in your own automations, for example to flash a lamp in the hallway.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| "Krabben" doesn't appear under Add integration | Check that the folder is at `/config/custom_components/krabben`, with `manifest.json` directly inside it. Restart, and refresh the browser page. |
| "Set up the Weeronline integration first" | Add the Weeronline integration, then add Krabben again. |
| Krabben doesn't update | Check the Weeronline integration: API key problems and rate limits show up there. |
| No notification | Check that "Send notification to" is set and the time is inside the notification window. The `last_notified` attribute of the frost sensor shows when the last one was sent. To test your phone, run `notify.mobile_app_...` with a message from Developer tools → Actions. |

## Development

| Path | Purpose |
| --- | --- |
| `custom_components/krabben/model.py` | The frost model. Pure Python without Home Assistant imports. |
| `custom_components/krabben/coordinator.py` | Runs the model on the Weeronline forecast, and the notification |
| `custom_components/krabben/config_flow.py` | Setup and options screens |
| `tools/krabben_cli.py` | Runs the model from the command line |
| `custom_components/krabben/brand/` | Integration icon (light and dark, 256 and 512 px). Regenerate with `python tools/make_icon.py custom_components/krabben/brand` (needs Pillow). |

To test the model without Home Assistant:

```sh
python tools/krabben_cli.py --lat 52.09 --lon 5.12 --site street
```

The CLI reads the key from `--api-key`, the `PLATFORM_KEY` environment variable or a `.env` file in the repository root. `.env` is ignored by git.
