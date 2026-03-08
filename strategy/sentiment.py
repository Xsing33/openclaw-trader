import json
import logging

import anthropic

from config import settings

logger = logging.getLogger(__name__)


class SentimentAnalyzer:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    def analyze(self, articles: list[dict]) -> dict[str, dict]:
        """Analyze news articles and return sentiment per commodity.

        Returns: {commodity: {sentiment: float (-1 to 1), reasoning: str, events: list}}
        """
        if not articles:
            return {}

        headlines = "\n".join(
            f"- [{a['source']}] {a['title']}: {a['description'] or ''}"
            for a in articles[:15]
        )

        prompt = f"""Analyze these commodity market news headlines and provide a trading sentiment assessment.

Headlines:
{headlines}

For each commodity mentioned (gold, silver, copper, palladium, crude_oil, natural_gas, agriculture, platinum), provide:
1. sentiment: a float from -1.0 (very bearish) to 1.0 (very bullish), 0.0 if neutral or not mentioned
2. reasoning: one sentence explaining why
3. events: list of key events affecting this commodity

Respond ONLY with valid JSON in this exact format:
{{
  "gold": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "silver": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "copper": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "palladium": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "crude_oil": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "natural_gas": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "agriculture": {{"sentiment": 0.0, "reasoning": "", "events": []}},
  "platinum": {{"sentiment": 0.0, "reasoning": "", "events": []}}
}}"""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-5-20250929",
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text
            start = text.index("{")
            end = text.rindex("}") + 1
            return json.loads(text[start:end])
        except Exception as e:
            logger.error(f"Sentiment analysis failed: {e}")
            return {}
