import os
# Настройки пула для ClickHouse
from sqlalchemy.pool import QueuePool

SECRET_KEY = 'thisISaSECRET_1234'
MAPBOX_API_KEY = os.getenv('MAPBOX_API_KEY', '')
CACHE_CONFIG = {
    'CACHE_TYPE': 'redis',
    'CACHE_DEFAULT_TIMEOUT': 0,
    # 'CACHE_DEFAULT_TIMEOUT': 300,
    'CACHE_KEY_PREFIX': 'superset_',
    'CACHE_REDIS_HOST': 'redis',
    'CACHE_REDIS_PORT': 6379,
    'CACHE_REDIS_DB': 1,
    'CACHE_REDIS_URL': 'redis://redis:6379/1'}

SQLALCHEMY_DATABASE_URI = \
    'postgresql+psycopg2://superset:superset@postgres:5432/superset'
SQLALCHEMY_TRACK_MODIFICATIONS = True
# Увеличьте время ожидания соединения
SUPERSET_WEBSERVER_TIMEOUT = 300

# GLOBAL_ASYNC_QUERIES_JWT_SECRET = "YOUR_STRONG_32_BYTE_SECRET_KEY"

FEATURE_FLAGS = {
    "GENERIC_CHART_AXES": True,
    # "GLOBAL_ASYNC_QUERIES": True,
    # "ASYNC_EXPORT": True,
    
}

# Добавление русского языка в список доступных языков
LANGUAGES = {
    "ru": {"flag": "ru", "name": "Русский"},
    "en": {"flag": "us", "name": "English"}    
}

EXTRA_CATEGORICAL_COLOR_SCHEMES = [
    {
        "id": "av_scheme",
        "description": "Алтай витамины цветовая схема",
        "label": "AltaiVit",
        "isDefault": True,
        'colors': ['#f7403a', '#747678', '#69be28', '#00b092', '#009b48', '#00675a'],
    }
]

APP_ICON = "/static/assets/images/my_logo.png"

# Superset 6 uses Ant Design theme tokens instead of THEME_OVERRIDES.
THEME_DEFAULT = {
    "token": {
        "brandAppName": "Superset",
        "brandLogoAlt": "AltaiVit",
        "brandLogoUrl": APP_ICON,
        "brandLogoMargin": "18px 0",
        "brandLogoHref": "/",
        "brandLogoHeight": "24px",
        "brandSpinnerUrl": None,
        "brandSpinnerSvg": None,
        "colorPrimary": "#f7403a",
        "colorLink": "#f7403a",
        "colorError": "#e04355",
        "colorWarning": "#fcc700",
        "colorSuccess": "#5ac189",
        "colorInfo": "#66bcfe",
        "fontUrls": [],
        "fontFamily": "Inter, Helvetica, Arial, sans-serif",
        "fontFamilyCode": "'IBM Plex Mono', 'Courier New', monospace",
        "transitionTiming": 0.3,
        "brandIconMaxWidth": 37,
        "fontSizeXS": "8",
        "fontSizeXXL": "28",
        "fontWeightNormal": "400",
        "fontWeightLight": "300",
        "fontWeightStrong": "500",
        "fontWeightBold": "700",
        "colorEditorSelection": "#fff5cf",
    },
    "algorithm": "default",
}

# Установка русского языка в качестве языка по умолчанию
BABEL_DEFAULT_LOCALE = "ru"

# CSV_DELIMITER was removed; 6.x reads separator from CSV_EXPORT.
CSV_EXPORT = {"encoding": "utf-8-sig", "sep": ";"}

# Конфигурация базы данных
DATAABASE_POOL_SIZE = 10
DATABASE_POOL_RECYCLE = 3600
DATABASE_ENGINE_POOL_TIMEOUT = 300
DATABASE_ENGINE_POOL_RECYCLE = 3600
