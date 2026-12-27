from contextlib import suppress
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import math
import os
from pathlib import Path

from dotenv import load_dotenv
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SETTINGS_PATH = REPO_ROOT / "settings.yaml"
REAL_PRICE_LIST = "real"
DEMO_PRICE_LIST = "demo"
VALID_PRICE_LISTS = (REAL_PRICE_LIST, DEMO_PRICE_LIST)
FAKE_PROVIDER = "northwind"
DEFAULT_DASHBOARD_URL = "http://localhost:5173"
DEFAULT_MODEL = "gpt-6-luna"


class SettingsError(Exception):
    """Raised when the settings file is missing or invalid."""


@dataclass(frozen=True)
class ModelPrice:
    input_per_1m: Decimal
    output_per_1m: Decimal

    def cost(self, tokens_in: int, tokens_out: int) -> Decimal:
        """Dollars for this many tokens, with every decimal kept."""
        return (tokens_in * self.input_per_1m + tokens_out * self.output_per_1m) / Decimal(1_000_000)


@dataclass(frozen=True)
class ModelConfig:
    name: str
    provider: str
    backup_model: str
    real_price: ModelPrice
    demo_price: ModelPrice

    def active_price(self, price_list: str) -> ModelPrice:
        """The price list that counts towards budgets."""
        return self.demo_price if price_list == DEMO_PRICE_LIST else self.real_price

    def attempt_costs(
        self, tokens_in: int, tokens_out: int, price_list: str
    ) -> tuple[Decimal, Decimal | None, Decimal]:
        """(real_cost, demo_cost, charged_cost) for a finished attempt."""
        real_cost = self.real_price.cost(tokens_in, tokens_out)
        demo_cost = self.demo_price.cost(tokens_in, tokens_out) if price_list == DEMO_PRICE_LIST else None
        charged_cost = demo_cost if demo_cost is not None else real_cost
        return real_cost, demo_cost, charged_cost


@dataclass(frozen=True)
class ReplyTimeouts:
    """How many seconds a provider gets, before the gateway gives up on a try."""

    first_words: float = 10  # until its first words
    silence: float = 10  # without a new piece, after the first one
    total: float = 60  # for the whole reply


@dataclass(frozen=True)
class Settings:
    company_name: str
    port: int
    database_url: str
    price_list: str = REAL_PRICE_LIST
    short_reply_limit: int = 500
    long_reply_limit: int = 4000
    reply_timeouts: ReplyTimeouts = ReplyTimeouts()
    # Where emails link to. Never taken from a request, or someone could have a link to their own site sent.
    dashboard_url: str = DEFAULT_DASHBOARD_URL
    models: dict[str, ModelConfig] = field(default_factory=dict)
    default_model: str = DEFAULT_MODEL  # a new app's
    test_today: date | None = None


def get_settings_path() -> Path:
    custom_path = os.environ.get("SETTINGS_FILE")
    if custom_path:
        return Path(custom_path)
    return DEFAULT_SETTINGS_PATH


def _parse_price(raw_price: object, label: str, settings_path: Path) -> ModelPrice:
    if not isinstance(raw_price, dict):
        raise SettingsError(f"Settings file {settings_path}: {label} must be a mapping with input_per_1m and output_per_1m.")

    parsed: dict[str, Decimal] = {}
    for key in ("input_per_1m", "output_per_1m"):
        if key not in raw_price or raw_price[key] is None:
            raise SettingsError(f"Settings file {settings_path}: {label} is missing {key}.")
        try:
            value = Decimal(str(raw_price[key]))
        except InvalidOperation as exc:
            raise SettingsError(f"Settings file {settings_path}: {label}.{key} is not a valid number: {raw_price[key]!r}.") from exc
        if value < 0:
            raise SettingsError(f"Settings file {settings_path}: {label}.{key} cannot be negative.")
        parsed[key] = value

    return ModelPrice(
        input_per_1m=parsed["input_per_1m"],
        output_per_1m=parsed["output_per_1m"],
    )


def _parse_models(raw_models: object, settings_path: Path) -> dict[str, ModelConfig]:
    if not isinstance(raw_models, dict) or not raw_models:
        raise SettingsError(f"Settings file {settings_path} must define at least one model under 'models'.")

    models: dict[str, ModelConfig] = {}
    for model_name, entry in raw_models.items():
        name = str(model_name).strip()
        if not isinstance(entry, dict):
            raise SettingsError(f"Settings file {settings_path}: model '{name}' must be a mapping.")

        provider = str(entry.get("provider", "")).strip()
        backup_model = str(entry.get("backup_model", "")).strip()
        if not provider:
            raise SettingsError(f"Settings file {settings_path}: model '{name}' is missing 'provider'.")
        if not backup_model:
            raise SettingsError(f"Settings file {settings_path}: model '{name}' is missing 'backup_model'.")

        prices = entry.get("prices")
        if not isinstance(prices, dict):
            raise SettingsError(f"Settings file {settings_path}: model '{name}' is missing 'prices' (real and demo).")

        real_price = _parse_price(prices.get("real"), f"models.{name}.prices.real", settings_path)
        demo_price = _parse_price(prices.get("demo"), f"models.{name}.prices.demo", settings_path)

        models[name] = ModelConfig(
            name=name,
            provider=provider,
            backup_model=backup_model,
            real_price=real_price,
            demo_price=demo_price,
        )

    for name, cfg in models.items():
        if cfg.backup_model not in models:
            raise SettingsError(
                f"Settings file {settings_path}: model '{name}' has backup_model '{cfg.backup_model}', "
                "which is not in the models list."
            )
        if cfg.backup_model == name:
            raise SettingsError(
                f"Settings file {settings_path}: model '{name}' cannot be its own backup_model."
            )
        # While a provider is marked down, its backup answers: at the same provider it would be down too.
        backup_provider = models[cfg.backup_model].provider
        if cfg.provider != FAKE_PROVIDER and backup_provider in (cfg.provider, FAKE_PROVIDER):
            raise SettingsError(
                f"Settings file {settings_path}: model '{name}' has backup_model '{cfg.backup_model}' "
                f"at {backup_provider}, but it must be at the other real provider."
            )

    return models


def _parse_default_model(raw_value: object, models: dict[str, ModelConfig], settings_path: Path) -> str:
    if raw_value is None:
        return DEFAULT_MODEL  # an older file, which may not have this model: then the apps' pages mark it
    name = str(raw_value).strip()
    if name not in models:
        raise SettingsError(f"Settings file {settings_path}: default_model '{name}' is not in the models list.")
    return name


def _parse_reply_limit(raw_value: object, name: str, settings_path: Path) -> int:
    if isinstance(raw_value, bool) or not isinstance(raw_value, int) or raw_value <= 0:
        raise SettingsError(
            f"Settings file {settings_path}: {name} must be a whole number above 0, got {raw_value!r}."
        )
    return raw_value


def _parse_reply_limits(raw: dict, settings_path: Path) -> tuple[int, int]:
    short_limit = _parse_reply_limit(raw["short_reply_limit"], "short_reply_limit", settings_path)
    long_limit = _parse_reply_limit(raw["long_reply_limit"], "long_reply_limit", settings_path)
    if short_limit > long_limit:
        raise SettingsError(
            f"Settings file {settings_path}: short_reply_limit ({short_limit}) "
            f"cannot be above long_reply_limit ({long_limit})."
        )
    return short_limit, long_limit


def _parse_reply_timeouts(raw_value: object, settings_path: Path) -> ReplyTimeouts:
    if raw_value is None:
        return ReplyTimeouts()
    names = [one.name for one in fields(ReplyTimeouts)]
    if not isinstance(raw_value, dict) or not raw_value.keys() <= set(names):
        raise SettingsError(f"Settings file {settings_path}: reply_timeouts can only have {', '.join(names)}.")
    for name, seconds in raw_value.items():
        if isinstance(seconds, bool) or not isinstance(seconds, int | float) or not 0 < seconds < math.inf:
            raise SettingsError(
                f"Settings file {settings_path}: reply_timeouts.{name} must be a number of seconds above 0, "
                f"got {seconds!r}."
            )
    return ReplyTimeouts(**raw_value)


def _parse_test_today(raw_value: object, settings_path: Path) -> date | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, date) and not isinstance(raw_value, datetime):
        return raw_value
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        with suppress(ValueError):
            parsed = date.fromisoformat(cleaned)
            if cleaned == parsed.isoformat():
                return parsed
    raise SettingsError(f"Settings file {settings_path}: test_today must be a YYYY-MM-DD date, got {raw_value!r}.")


def _parse_dashboard_url(raw_value: object, settings_path: Path) -> str:
    url = str(raw_value or DEFAULT_DASHBOARD_URL).strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise SettingsError(
            f"Settings file {settings_path}: dashboard_url must start with http:// or https://, got {raw_value!r}."
        )
    return url


def load_settings(path: Path | None = None) -> Settings:
    load_dotenv(REPO_ROOT / ".env")
    settings_path = path if path is not None else get_settings_path()

    if not settings_path.exists():
        raise SettingsError(
            f"Settings file not found: {settings_path}. "
            "Create settings.yaml (or set SETTINGS_FILE) before starting the gateway."
        )

    try:
        raw = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SettingsError(f"Settings file {settings_path} is not valid YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise SettingsError(f"Settings file {settings_path} must contain key/value settings.")

    missing = [key for key in ("company_name", "port", "database_url", "price_list", "models") if not raw.get(key)]
    missing += [key for key in ("short_reply_limit", "long_reply_limit") if raw.get(key) is None]
    if missing:
        raise SettingsError(
            f"Settings file {settings_path} is missing required field(s): {', '.join(missing)}."
        )

    try:
        port = int(raw["port"])
    except (TypeError, ValueError) as exc:
        raise SettingsError(f"Settings file {settings_path} has an invalid port: {raw['port']!r}.") from exc

    if not (1 <= port <= 65535):
        raise SettingsError(f"Settings file {settings_path} port must be between 1 and 65535, got {port}.")

    price_list = str(raw["price_list"]).strip()
    if price_list not in VALID_PRICE_LISTS:
        raise SettingsError(
            f"Settings file {settings_path} has unknown price_list '{price_list}'. "
            f"Expected one of: {', '.join(VALID_PRICE_LISTS)}."
        )

    short_reply_limit, long_reply_limit = _parse_reply_limits(raw, settings_path)
    models = _parse_models(raw["models"], settings_path)
    test_today = _parse_test_today(raw.get("test_today"), settings_path)
    dashboard_url = _parse_dashboard_url(raw.get("dashboard_url"), settings_path)

    return Settings(
        company_name=str(raw["company_name"]).strip(),
        port=port,
        database_url=str(raw["database_url"]).strip(),
        price_list=price_list,
        short_reply_limit=short_reply_limit,
        long_reply_limit=long_reply_limit,
        reply_timeouts=_parse_reply_timeouts(raw.get("reply_timeouts"), settings_path),
        models=models,
        default_model=_parse_default_model(raw.get("default_model"), models, settings_path),
        test_today=test_today,
        dashboard_url=dashboard_url,
    )
