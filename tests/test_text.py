import pytest

from shared_memory.auth import platform_name
from shared_memory.config import Config, ConfigError, clean_database_url
from shared_memory.text import find_secret, rank, similarity

DOCS = [
    "Prefers short answers with code first preference",
    "正在做一个天气预报平台 weather project",
    "Plays chess on a wooden board fact",
]


@pytest.mark.parametrize(
    ("query", "best"),
    [("chess boards", 2), ("天气平台", 1), ("预报", 1), ("answer style", 0)],
)
def test_rank_finds_english_and_chinese(query, best):
    assert rank(query, DOCS)[0][0] == best


def test_rank_ignores_unrelated_and_filler():
    assert rank("cooking", DOCS) == []
    assert rank("what is the", DOCS) == []


def test_similarity():
    assert similarity("Plays chess on weekends", "Plays chess every weekend") >= 0.6
    assert similarity("我住在里斯本老城区", "用户住在里斯本老城区") >= 0.6
    assert similarity("Plays chess", "Works on evaluation tools") == 0


@pytest.mark.parametrize(
    "text",
    [
        "card 4242 4242 4242 4242",
        "ssn 123-45-6789",
        "key sk-abcdefghijklmnopqrstuvwx",
        "ghp_" + "a" * 36,
    ],
)
def test_secrets_are_noticed(text):
    assert find_secret(text)


@pytest.mark.parametrize(
    "text", ["Call 212-555-0188", "Order 1234567890123", "Released 2026-12-29", "Weighs 180 lbs"]
)
def test_ordinary_numbers_are_not_secrets(text):
    assert find_secret(text) is None


@pytest.mark.parametrize(
    ("name", "label"),
    [("Claude", "claude"), ("ChatGPT", "chatgpt"), ("Google Gemini", "gemini"),
     ("Grok", "grok"), ("Cursor", "Cursor"), (None, "unknown")],
)
def test_platform_name(name, label):
    assert platform_name(name) == label


def test_clean_database_url():
    url = "postgresql://u:p%40x@h/db?sslmode=require&channel_binding=require"
    assert clean_database_url(url) == "postgresql://u:p%40x@h/db?sslmode=require"


def test_refuses_to_start_without_a_login(monkeypatch):
    for name in ("LOCAL_NO_AUTH", "BASE_URL", "GITHUB_CLIENT_ID", "OWNER_GITHUB_LOGIN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://x/y")
    with pytest.raises(ConfigError, match="OWNER_GITHUB_LOGIN"):
        Config.from_env()


def test_without_a_login_it_stays_on_this_machine(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://x/y")
    monkeypatch.setenv("LOCAL_NO_AUTH", "1")
    assert Config.from_env().host == "127.0.0.1"
