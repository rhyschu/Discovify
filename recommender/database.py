"""Shared local database connection for catalog tools and offline evaluation."""
from pathlib import Path
from urllib.parse import urlparse
import pymysql
import yaml

ROOT = Path(__file__).resolve().parents[1]


def connect():
    config = yaml.safe_load((ROOT / "server/application-local.yml").read_text(encoding="utf-8-sig"))
    ds = config["spring"]["datasource"]
    uri = urlparse(ds["url"].removeprefix("jdbc:"))
    return pymysql.connect(host=uri.hostname, port=uri.port or 3306, user=ds["username"],
                           password=str(ds["password"]), database=uri.path.lstrip("/"),
                           charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)
