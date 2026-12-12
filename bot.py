import os
import sys
import time
import logging

import httpx
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)


# Configuration
load_dotenv()


def require_env(name: str, error: str) -> str:
    value = os.getenv(name)
    if not value:
        sys.exit(error)
    return value


WEATHER_API_KEY = require_env("WEATHER_API_KEY", "Couldn't load API KEY")
TELEGRAM_BOT_TOKEN = require_env("TELEGRAM_BOT_TOKEN", "Couldn't load BOT TOKEN")

WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
GEOCODING_URL = "https://api.openweathermap.org/geo/1.0/direct"

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO
)
# httpx logs every Telegram request URL, which contains the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


class CityNotFoundError(ValueError):
    pass


# One shared client keeps connections to OpenWeather open between requests,
# so each lookup skips a new TLS handshake.
http: httpx.AsyncClient | None = None

# City name -> (lat, lon, label). Coordinates never change, so repeated
# lookups of the same city need only the weather request.
coordinates_cache: dict[str, tuple[float, float, str]] = {}


def client() -> httpx.AsyncClient:
    if http is None:
        raise RuntimeError("HTTP client is not started")
    return http


# Geocoding
async def get_coordinates(city: str) -> tuple[float, float, str]:
    key = city.casefold()
    if key in coordinates_cache:
        return coordinates_cache[key]

    response = await client().get(
        GEOCODING_URL,
        params={"q": city, "limit": 1, "appid": WEATHER_API_KEY}
    )
    response.raise_for_status()

    data = response.json()

    if not data:
        raise CityNotFoundError(f"City '{city}' not found")

    place = data[0]
    name = place["name"]
    country = place.get("country")
    label = f"{name}, {country}" if country else name

    result = (place["lat"], place["lon"], label)
    if len(coordinates_cache) < 1000:
        coordinates_cache[key] = result
    return result


# Weather service
async def get_weather(lat: float, lon: float) -> dict:
    response = await client().get(
        WEATHER_URL,
        params={
            "lat": lat,
            "lon": lon,
            "appid": WEATHER_API_KEY,
            "units": "metric"
        }
    )
    response.raise_for_status()

    return response.json()


# Message formatting
def format_weather(data: dict, place: str) -> str:
    description = data["weather"][0]["description"]
    temp = data["main"]["temp"]
    feels_like = data["main"]["feels_like"]
    humidity = data["main"]["humidity"]
    wind_speed = data["wind"]["speed"]

    message = (
        f"🌤 Weather in {place}\n\n"
        f"🌡 Temperature: {temp:.1f}°C\n"
        f"🧥 Feels like: {feels_like:.1f}°C\n"
        f"☁️ Conditions: {description.capitalize()}\n"
        f"💧 Humidity: {humidity}%\n"
        f"💨 Wind speed: {wind_speed} m/s"
    )

    return message


# Telegram command handlers
async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    chat_message = update.effective_message
    if chat_message is None:
        return

    await chat_message.reply_text(
        "👋 Welcome to Weather Bot!\n\n"
        "Get current weather information for any city.\n\n"
        "Use /weather <city> to check the weather.\n"
        "Use /help to see available commands."
    )


async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    chat_message = update.effective_message
    if chat_message is None:
        return

    await chat_message.reply_text(
        "Available commands:\n\n"
        "/start - Start the bot\n"
        "/help - Show available commands\n"
        "/weather <city> - Get current weather\n\n"
        "Example: /weather Dushanbe"
    )


async def weather(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    # Command handlers also receive edited messages, where update.message
    # is None; effective_message covers both cases.
    chat_message = update.effective_message
    if chat_message is None:
        return

    city = " ".join(context.args).strip() if context.args else ""

    if not city:
        await chat_message.reply_text(
            "Please enter a city name.\n"
            "Example: /weather Dushanbe"
        )
        return

    # Show "typing…" right away while the weather is fetched.
    try:
        await chat_message.reply_chat_action(ChatAction.TYPING)
    except Exception:
        pass

    started = time.perf_counter()
    try:
        lat, lon, place = await get_coordinates(city)
        data = await get_weather(lat, lon)
        message = format_weather(data, place)

    except CityNotFoundError:
        message = (
            f"City '{city}' not found.\n"
            "Please check the spelling."
        )

    except httpx.TimeoutException:
        message = (
            "⏳ The weather service took too long "
            "to respond. Please try again."
        )

    except httpx.ConnectError:
        message = "Couldn't connect to the weather service."

    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        logger.warning("Weather service returned HTTP %s for %r", status, city)
        if status == 401:
            message = (
                "The weather service rejected the API key. "
                "Please contact the bot owner."
            )
        elif status == 429:
            message = (
                "Too many requests to the weather service. "
                "Please try again in a minute."
            )
        else:
            message = (
                "The weather service returned an error. "
                "Please try again later."
            )

    except httpx.HTTPError:
        logger.exception("Request to the weather service failed")
        message = "Couldn't retrieve weather information."

    except (KeyError, IndexError, TypeError, ValueError):
        logger.exception("Unexpected weather data for %r", city)
        message = "Received unexpected weather data."

    logger.info(
        "Weather for %r took %.2f s", city, time.perf_counter() - started
    )
    await chat_message.reply_text(message)


async def on_error(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    logger.error("Unhandled error while processing an update", exc_info=context.error)


async def open_http(app: Application) -> None:
    global http
    http = httpx.AsyncClient(timeout=10)


async def close_http(app: Application) -> None:
    if http is not None:
        await http.aclose()


# Application entry point
def main() -> None:
    app = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        # Handle several users at once instead of one update at a time.
        .concurrent_updates(True)
        .post_init(open_http)
        .post_shutdown(close_http)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("weather", weather))
    app.add_error_handler(on_error)

    # On Render, Telegram pushes each message to the service's public URL
    # (a webhook), which also wakes a sleeping free instance. Locally the
    # bot asks Telegram for new messages itself (polling).
    render_url = os.getenv("RENDER_EXTERNAL_URL")
    if render_url:
        print("Weather Bot is running (webhook)...")
        app.run_webhook(
            listen="0.0.0.0",
            port=int(os.getenv("PORT", "10000")),
            url_path="telegram",
            webhook_url=f"{render_url}/telegram",
            secret_token=os.getenv("WEBHOOK_SECRET"),
        )
    else:
        print("Weather Bot is running (polling)...")
        app.run_polling()


if __name__ == "__main__":
    main()
