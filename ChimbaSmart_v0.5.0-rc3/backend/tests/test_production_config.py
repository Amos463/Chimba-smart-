import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    ("name", "overrides", "message"),
    [
        ("missing database", {"DATABASE_URL": ""}, "DATABASE_URL inahitajika"),
        ("sqlite database", {"DATABASE_URL": "sqlite:///prod.db"}, "PostgreSQL/PostGIS"),
        ("missing redis", {"REDIS_URL": ""}, "REDIS_URL inahitajika"),
        ("wildcard cors", {"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
    ],
)
def test_production_configuration_rejects_missing_or_unsafe_services(name, overrides, message):
    env = os.environ.copy()
    env.update(
        ENV="prod",
        DATABASE_URL="postgresql+psycopg://user:pass@db:5432/chimba",
        REDIS_URL="redis://redis:6379/0",
        JWT_SECRET="0123456789abcdef0123456789abcdef0123456789abcdef",
        CORS_ORIGINS="https://field.example.org",
    )
    env.update(overrides)
    result = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=os.path.dirname(os.path.dirname(__file__)),
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, name
    assert message in result.stderr, result.stderr


def test_production_configuration_accepts_postgres_redis_and_strong_secret():
    env = os.environ.copy()
    env.update(
        ENV="prod",
        DATABASE_URL="postgresql+psycopg://user:pass@db:5432/chimba",
        REDIS_URL="redis://redis:6379/0",
        JWT_SECRET="0123456789abcdef0123456789abcdef0123456789abcdef",
        CORS_ORIGINS="https://field.example.org",
    )
    result = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=os.path.dirname(os.path.dirname(__file__)),
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
