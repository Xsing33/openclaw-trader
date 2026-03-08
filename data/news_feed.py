import logging
from datetime import datetime, timedelta

import requests

from config import settings
from config.instruments import COMMODITY_ETFS

logger = logging.getLogger(__name__)


class NewsFeed:
    BASE_URL = "https://newsapi.org/v2/everything"

    def __init__(self):
        self.api_key = settings.NEWS_API_KEY

    def get_commodity_news(self, max_articles: int = 10) -> list[dict]:
        """Fetch recent commodity-related news headlines."""
        commodities = set()
        for info in COMMODITY_ETFS.values():
            commodities.add(info["commodity"].replace("_", " "))

        query = " OR ".join(f'"{c}"' for c in commodities)
        query += ' AND ("price" OR "market" OR "trading")'

        params = {
            "q": query,
            "from": (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),
            "sortBy": "publishedAt",
            "language": "en",
            "pageSize": max_articles,
            "apiKey": self.api_key,
        }

        try:
            resp = requests.get(self.BASE_URL, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            articles = []
            for a in data.get("articles", []):
                articles.append(
                    {
                        "title": a.get("title", ""),
                        "description": a.get("description", ""),
                        "source": a.get("source", {}).get("name", ""),
                        "published_at": a.get("publishedAt", ""),
                        "url": a.get("url", ""),
                    }
                )
            return articles
        except Exception as e:
            logger.error(f"Failed to fetch news: {e}")
            return []
