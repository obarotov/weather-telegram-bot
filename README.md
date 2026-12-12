# Weather Bot

A Telegram bot that replies with the current weather for any city, using the [OpenWeather](https://openweathermap.org/api) API.

```
/weather Tashkent
```

```
🌤 Weather in Tashkent, UZ

🌡 Temperature: 12.3°C
🧥 Feels like: 10.0°C
☁️ Conditions: Clear sky
💧 Humidity: 40%
💨 Wind speed: 3.1 m/s
```

## Features

- Current temperature, feels-like temperature, conditions, humidity and wind speed
- Finds cities by name and shows the country, so you can tell same-named cities apart
- Remembers city coordinates, so asking about the same city again needs one request instead of two
- Serves several users at once and shows "typing…" while it fetches the weather
- Clear replies for unknown cities, timeouts, a rejected API key and rate limits

## Requirements

- Python 3.10 or newer
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A free [OpenWeather API key](https://home.openweathermap.org/api_keys)

## Setup

```bash
git clone https://github.com/<your-username>/weather-bot.git
cd weather-bot

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env               # Windows: copy .env.example .env
```

Open `.env` and fill in your two keys:

```env
TELEGRAM_BOT_TOKEN=123456789:your-bot-token
WEATHER_API_KEY=your-openweather-key
```

## Run

```bash
python -m weather_bot
```

Then open your bot in Telegram and send `/start`.

## Commands

| Command | Description |
| --- | --- |
| `/start` | Welcome message |
| `/help` | List of commands |
| `/weather <city>` | Current weather, for example `/weather Dushanbe` |

## Project structure

```
weather-bot/
├── weather_bot/
│   ├── __main__.py   # Entry point: builds and starts the bot
│   ├── config.py     # Loads the tokens from .env
│   ├── weather.py    # OpenWeather client: city lookup and current weather
│   └── handlers.py   # Telegram commands and reply formatting
├── tests/
│   └── test_weather.py
├── .env.example
├── requirements.txt
└── requirements-dev.txt
```

The weather code knows nothing about Telegram, and the Telegram handlers only call the weather client. That keeps each part small and lets the weather logic be tested without a bot.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests replace OpenWeather with fake responses, so they need no API key or network.

## Troubleshooting

- **"The weather service rejected the API key"**: a new OpenWeather key can take up to a couple of hours to become active. Check that `WEATHER_API_KEY` in `.env` is correct.
- **Slow or missing replies**: make sure only one copy of the bot is running. Two copies with the same token compete for messages.
- **"Couldn't load BOT TOKEN" or "Couldn't load API KEY"**: the `.env` file is missing or a key is empty.

Never commit your `.env` file. It is already listed in `.gitignore`.