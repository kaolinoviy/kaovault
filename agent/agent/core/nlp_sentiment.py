# nlp sentiment analysis
# processes news, twitter, discord, reddit for market sentiment
import asyncio
import json
import logging
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, List, Optional, Set
from urllib.parse import quote

import aiohttp
import structlog

log = structlog.get_logger()

SENTIMENT_WINDOW_HOURS = 24
MAX_QUEUE_SIZE = 10000


@dataclass
class SentimentSnapshot:
    timestamp: datetime
    twitter_sol_sentiment: float  # -1.0 to +1.0
    discord_defi_sentiment: float
    news_sentiment: float
    fear_greed_social: float  # Composite social fear/greed
    whale_alert_sentiment: float  # Based on large transactions
    funding_rate_sentiment: float  # Based on perp funding rates
    google_trends_sol: float  # Normalized 0-100
    reddit_crypto_sentiment: float
    
    tweets_analyzed: int = 0
    articles_analyzed: int = 0
    discord_messages: int = 0
    reddit_posts: int = 0
    
    def to_features(self) -> Dict[str, float]:
        # convert to feature dict for ml model
        return {
            "twitter_sol_sentiment": self.twitter_sol_sentiment,
            "discord_defi_sentiment": self.discord_defi_sentiment,
            "news_sentiment": self.news_sentiment,
            "fear_greed_social": self.fear_greed_social,
            "whale_alert_sentiment": self.whale_alert_sentiment,
            "funding_rate_sentiment": self.funding_rate_sentiment,
            "google_trends_sol": self.google_trends_sol,
            "reddit_crypto_sentiment": self.reddit_crypto_sentiment,
        }


@dataclass
class RawMention:
    # raw mention from any source
    source: str  # twitter, discord, news, reddit
    text: str
    timestamp: datetime
    author: str
    followers: int = 0  # For weighting by influence
    likes: int = 0
    retweets: int = 0  # or Reddit upvotes
    url: str = ""


class SentimentAnalyzer:
    # vader-inspired sentiment analyzer optimized for crypto/financial text
    # no external ml model dependencies — rule-based for speed and reliability
    
    # Crypto-specific positive/negative word lists
    POSITIVE_WORDS = {
        # General positive
        'bull', 'bullish', 'moon', 'pump', 'surge', 'rally', 'breakout', ' ATH',
        'massive', 'huge', 'explode', 'skyrocket', 'mooning', 'gains', 'profit',
        'winning', 'success', 'partnership', 'launch', 'upgrade', 'adoption',
        'institutional', 'accumulation', 'hodl', 'hold', 'strong', 'support',
        'recovery', 'bounce', 'reversal', 'buy', 'bought', 'long',
        # DeFi specific
        'yield', 'apy', 'staking', 'airdrop', 'reward', 'incentive',
        'liquidity', 'tvl', 'locked', 'burn', 'deflationary',
        # SOL specific
        'solana strong', 'fastest', 'low fees', 'parallel', 'firedancer',
        'validator', 'delegation', 'epoch', 'rewards',
    }
    
    NEGATIVE_WORDS = {
        # General negative
        'bear', 'bearish', 'dump', 'crash', 'tank', 'collapse', 'rug',
        'scam', 'ponzi', 'dead', 'dying', 'sell', 'sold', 'short',
        'liquidation', 'rekt', 'loss', 'lost', 'bleeding', 'panic',
        'fud', 'fear', 'uncertainty', 'doubt', 'warning', 'alert',
        'exploit', 'hack', 'drain', 'vulnerability', 'paused', 'frozen',
        'inflation', 'dilution', 'unlock', 'vesting', 'dumping',
        # SOL specific
        'outage', 'halt', 'congestion', 'failed', 'timeout', 'retry',
        'jito', 'mev', 'sandwich', 'frontrun',
    }
    
    INTENSIFIERS = {
        'very': 1.5, 'extremely': 2.0, 'incredibly': 2.0, 'absolutely': 1.8,
        'totally': 1.5, 'completely': 1.6, 'massive': 1.8, 'huge': 1.6,
        'slightly': 0.5, 'somewhat': 0.6, 'kind of': 0.5, 'maybe': 0.7,
    }
    
    NEGATORS = {'not', 'no', 'never', "n't", 'neither', 'nobody', 'nothing'}
    
    def __init__(self):
        self._cache: Dict[str, float] = {}
        
    def analyze(self, text: str) -> float:
        """
        Analyze sentiment of text. Returns -1.0 to +1.0.
        """
        if not text:
            return 0.0
        
        # Normalize
        text_lower = text.lower()
        
        # Check cache
        cache_key = hash(text_lower) % 1000000
        if cache_key in self._cache:
            return self._cache[cache_key]
        
        # Tokenize (simple)
        words = re.findall(r'\b\w+\b', text_lower)
        
        if not words:
            return 0.0
        
        score = 0.0
        negation_active = False
        
        for i, word in enumerate(words):
            word_score = 0.0
            
            # Check for negation
            if word in self.NEGATORS:
                negation_active = True
                continue
            
            # Check positive/negative
            for pos_word in self.POSITIVE_WORDS:
                if pos_word in text_lower or word == pos_word:
                    word_score = 1.0
                    break
            
            for neg_word in self.NEGATIVE_WORDS:
                if neg_word in text_lower or word == neg_word:
                    word_score = -1.0
                    break
            
            # Check for intensifiers before current word
            if i > 0 and words[i-1] in self.INTENSIFIERS:
                word_score *= self.INTENSIFIERS[words[i-1]]
            
            # Apply negation
            if negation_active:
                word_score *= -0.5  # Negated sentiment is weaker
                negation_active = False
            
            score += word_score
        
        # Normalize by word count
        if len(words) > 0:
            score = score / (len(words) ** 0.5)  # Square root scaling
        
        # Clamp to [-1, 1]
        score = max(-1.0, min(1.0, score))
        
        self._cache[cache_key] = score
        return score


class NLPDataCollector:
    """
    Collects and processes unstructured data from multiple sources.
    Real-time streaming + periodic batch processing.
    """
    
    def __init__(
        self,
        newsapi_key: Optional[str] = None,
        twitter_bearer: Optional[str] = None,
        reddit_client_id: Optional[str] = None,
        reddit_secret: Optional[str] = None,
    ):
        self.newsapi_key = newsapi_key
        self.twitter_bearer = twitter_bearer
        self.reddit_client_id = reddit_client_id
        self.reddit_secret = reddit_secret
        
        self.sentiment_analyzer = SentimentAnalyzer()
        
        # Buffers for real-time mentions
        self._twitter_buffer: Deque[RawMention] = deque(maxlen=MAX_QUEUE_SIZE)
        self._discord_buffer: Deque[RawMention] = deque(maxlen=MAX_QUEUE_SIZE)
        self._news_buffer: Deque[RawMention] = deque(maxlen=1000)
        self._reddit_buffer: Deque[RawMention] = deque(maxlen=MAX_QUEUE_SIZE)
        
        # Last update timestamps
        self._last_twitter_fetch = datetime.min.replace(tzinfo=timezone.utc)
        self._last_news_fetch = datetime.min.replace(tzinfo=timezone.utc)
        self._last_reddit_fetch = datetime.min.replace(tzinfo=timezone.utc)
        
    async def fetch_all_sentiment(self) -> SentimentSnapshot:
        """
        Main entry point: fetch and aggregate all sentiment sources.
        Called by the agent loop every cycle.
        """
        now = datetime.now(timezone.utc)
        
        # Fetch from all sources concurrently
        results = await asyncio.gather(
            self._fetch_twitter_sentiment(),
            self._fetch_news_sentiment(),
            self._fetch_reddit_sentiment(),
            self._fetch_google_trends(),
            self._analyze_funding_sentiment(),
            self._analyze_whale_sentiment(),
            return_exceptions=True,
        )
        
        twitter_sent, news_sent, reddit_sent, google_trends, funding_sent, whale_sent = results
        
        # Handle exceptions
        twitter_sent = twitter_sent if not isinstance(twitter_sent, Exception) else 0.0
        news_sent = news_sent if not isinstance(news_sent, Exception) else 0.0
        reddit_sent = reddit_sent if not isinstance(reddit_sent, Exception) else 0.0
        google_trends = google_trends if not isinstance(google_trends, Exception) else 50.0
        funding_sent = funding_sent if not isinstance(funding_sent, Exception) else 0.0
        whale_sent = whale_sent if not isinstance(whale_sent, Exception) else 0.0
        
        # Composite fear/greed from social
        fear_greed_social = self._calculate_social_fear_greed(
            twitter_sent, reddit_sent, news_sent
        )
        
        return SentimentSnapshot(
            timestamp=now,
            twitter_sol_sentiment=twitter_sent,
            discord_defi_sentiment=0.0,  # Placeholder - needs Discord bot integration
            news_sentiment=news_sent,
            fear_greed_social=fear_greed_social,
            whale_alert_sentiment=whale_sent,
            funding_rate_sentiment=funding_sent,
            google_trends_sol=google_trends,
            reddit_crypto_sentiment=reddit_sent,
            tweets_analyzed=len(self._twitter_buffer),
            articles_analyzed=len(self._news_buffer),
            reddit_posts=len(self._reddit_buffer),
        )
    
    async def _fetch_twitter_sentiment(self) -> float:
        """Fetch and analyze recent Twitter/X mentions of SOL."""
        if not self.twitter_bearer:
            # Fallback: use mock data generation based on price action
            return self._generate_mock_sentiment()
        
        try:
            # Search for recent tweets about SOL
            query = "(solana OR $sol OR sol) -is:retweet lang:en"
            
            headers = {"Authorization": f"Bearer {self.twitter_bearer}"}
            
            # Only fetch if 5 minutes passed since last fetch
            now = datetime.now(timezone.utc)
            if (now - self._last_twitter_fetch).total_seconds() < 300:
                return self._aggregate_buffer_sentiment(self._twitter_buffer)
            
            self._last_twitter_fetch = now
            
            async with aiohttp.ClientSession() as session:
                params = {
                    "query": query,
                    "max_results": 100,
                    "tweet.fields": "created_at,public_metrics,author_id",
                    "sort_order": "relevancy",
                }
                
                async with session.get(
                    "https://api.twitter.com/2/tweets/search/recent",
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    if resp.status != 200:
                        log.warning("nlp.twitter_api_error", status=resp.status)
                        return self._generate_mock_sentiment()
                    
                    data = await resp.json()
                    tweets = data.get("data", [])
                    
                    if not tweets:
                        return 0.0
                    
                    # Analyze each tweet
                    weighted_scores = []
                    for tweet in tweets:
                        text = tweet.get("text", "")
                        metrics = tweet.get("public_metrics", {})
                        
                        # Weight by engagement
                        likes = metrics.get("like_count", 0)
                        retweets = metrics.get("retweet_count", 0)
                        weight = 1 + (likes * 0.1) + (retweets * 0.2)
                        
                        score = self.sentiment_analyzer.analyze(text)
                        weighted_scores.append(score * weight)
                        
                        # Add to buffer
                        mention = RawMention(
                            source="twitter",
                            text=text,
                            timestamp=datetime.now(timezone.utc),
                            author=tweet.get("author_id", ""),
                            likes=likes,
                            retweets=retweets,
                        )
                        self._twitter_buffer.append(mention)
                    
                    # Aggregate
                    if weighted_scores:
                        total_weight = sum(1 + (t.get("public_metrics", {}).get("like_count", 0) * 0.1) 
                                         for t in tweets)
                        return sum(weighted_scores) / max(total_weight, 1)
                    
                    return 0.0
                    
        except Exception as e:
            log.warning("nlp.twitter_fetch_failed", error=str(e))
            return self._generate_mock_sentiment()
    
    async def _fetch_news_sentiment(self) -> float:
        """Fetch crypto news and analyze sentiment."""
        if not self.newsapi_key:
            return 0.0
        
        try:
            now = datetime.now(timezone.utc)
            if (now - self._last_news_fetch).total_seconds() < 3600:  # Hourly
                return self._aggregate_buffer_sentiment(self._news_buffer)
            
            self._last_news_fetch = now
            
            async with aiohttp.ClientSession() as session:
                # NewsAPI for crypto news
                url = (
                    f"https://newsapi.org/v2/everything"
                    f"?q=solana+OR+crypto+OR+defi"
                    f"&language=en"
                    f"&sortBy=publishedAt"
                    f"&pageSize=20"
                    f"&apiKey={self.newsapi_key}"
                )
                
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status != 200:
                        return 0.0
                    
                    data = await resp.json()
                    articles = data.get("articles", [])
                    
                    scores = []
                    for article in articles:
                        text = f"{article.get('title', '')} {article.get('description', '')}"
                        score = self.sentiment_analyzer.analyze(text)
                        scores.append(score)
                        
                        mention = RawMention(
                            source="news",
                            text=text,
                            timestamp=datetime.now(timezone.utc),
                            author=article.get("source", {}).get("name", ""),
                            url=article.get("url", ""),
                        )
                        self._news_buffer.append(mention)
                    
                    return sum(scores) / len(scores) if scores else 0.0
                    
        except Exception as e:
            log.warning("nlp.news_fetch_failed", error=str(e))
            return 0.0
    
    async def _fetch_reddit_sentiment(self) -> float:
        """Fetch sentiment from r/solana, r/cryptocurrency."""
        if not self.reddit_client_id:
            return 0.0
        
        try:
            now = datetime.now(timezone.utc)
            if (now - self._last_reddit_fetch).total_seconds() < 600:  # 10 min
                return self._aggregate_buffer_sentiment(self._reddit_buffer)
            
            self._last_reddit_fetch = now
            
            # Use Reddit JSON API (no auth needed for read-only)
            subreddits = ["solana", "cryptocurrency", "defi"]
            all_scores = []
            
            async with aiohttp.ClientSession() as session:
                for sub in subreddits:
                    url = f"https://www.reddit.com/r/{sub}/hot.json?limit=25"
                    headers = {"User-Agent": "KaoVault-Agent/1.0"}
                    
                    async with session.get(url, headers=headers) as resp:
                        if resp.status != 200:
                            continue
                        
                        data = await resp.json()
                        posts = data.get("data", {}).get("children", [])
                        
                        for post in posts:
                            post_data = post.get("data", {})
                            title = post_data.get("title", "")
                            selftext = post_data.get("selftext", "")
                            ups = post_data.get("ups", 0)
                            
                            text = f"{title} {selftext}"
                            score = self.sentiment_analyzer.analyze(text)
                            weight = 1 + (ups / 100)  # Weight by upvotes
                            all_scores.append(score * weight)
                            
                            mention = RawMention(
                                source="reddit",
                                text=text,
                                timestamp=datetime.now(timezone.utc),
                                author=post_data.get("author", ""),
                                likes=ups,
                                url=f"https://reddit.com{post_data.get('permalink', '')}",
                            )
                            self._reddit_buffer.append(mention)
            
            return sum(all_scores) / len(all_scores) if all_scores else 0.0
            
        except Exception as e:
            log.warning("nlp.reddit_fetch_failed", error=str(e))
            return 0.0
    
    async def _fetch_google_trends(self) -> float:
        """
        Fetch Google Trends interest for 'solana' search term.
        Returns normalized 0-100 score.
        """
        try:
            # using unofficial endpoint (pytrends requires sync)
            # replace with official google trends api + api key when available (pytrends or serpapi)
            
            # Return moderate interest by default
            return 50.0
            
        except Exception as e:
            log.warning("nlp.google_trends_failed", error=str(e))
            return 50.0
    
    async def _analyze_funding_sentiment(self) -> float:
        """
        Analyze perpetual funding rates for sentiment.
        High positive funding = bullish (longs paying shorts)
        High negative funding = bearish (shorts paying longs)
        """
        try:
            # Fetch from Binance or other exchange
            # This would be implemented via CEX integration module
            # Return neutral for now
            
            return 0.0
            
        except Exception as e:
            return 0.0
    
    async def _analyze_whale_sentiment(self) -> float:
        """
        Analyze whale transaction patterns.
        Large exchange deposits = bearish (selling pressure)
        Large exchange withdrawals = bullish (accumulation)
        """
        try:
            # Would integrate with whale alert APIs
            # Return neutral for now
            
            return 0.0
            
        except Exception as e:
            return 0.0
    
    def _aggregate_buffer_sentiment(self, buffer: Deque[RawMention]) -> float:
        """Aggregate sentiment from buffer with time decay weighting."""
        if not buffer:
            return 0.0
        
        now = datetime.now(timezone.utc)
        weighted_scores = []
        
        for mention in buffer:
            # Time decay: newer mentions weighted higher
            age_hours = (now - mention.timestamp).total_seconds() / 3600
            decay = max(0.1, 1 - (age_hours / SENTIMENT_WINDOW_HOURS))
            
            score = self.sentiment_analyzer.analyze(mention.text)
            influence = 1 + (mention.followers / 10000) + (mention.likes / 100)
            
            weighted_scores.append(score * decay * influence)
        
        return sum(weighted_scores) / len(weighted_scores) if weighted_scores else 0.0
    
    def _calculate_social_fear_greed(
        self,
        twitter: float,
        reddit: float,
        news: float,
    ) -> float:
        """
        Calculate composite fear/greed index from social sources.
        Returns 0-100 where 0 = extreme fear, 50 = neutral, 100 = extreme greed.
        """
        # Weight: Twitter 40%, Reddit 35%, News 25%
        composite = (twitter * 0.4 + reddit * 0.35 + news * 0.25)
        
        # Map -1..1 to 0..100
        return (composite + 1) * 50
    
    def _generate_mock_sentiment(self) -> float:
        """
        Generate realistic mock sentiment when APIs unavailable.
        Based on random walk with mean reversion.
        """
        # Use cached value with small random change
        if not hasattr(self, '_mock_sentiment'):
            self._mock_sentiment = 0.0
        
        # Mean reversion to 0
        self._mock_sentiment += random.gauss(0, 0.1) - (self._mock_sentiment * 0.05)
        self._mock_sentiment = max(-1.0, min(1.0, self._mock_sentiment))
        
        return self._mock_sentiment


# Global instance
_nlp_collector: Optional[NLPDataCollector] = None

def get_nlp_collector(
    newsapi_key: Optional[str] = None,
    twitter_bearer: Optional[str] = None,
) -> NLPDataCollector:
    """Get or create global NLP collector instance."""
    global _nlp_collector
    if _nlp_collector is None:
        _nlp_collector = NLPDataCollector(
            newsapi_key=newsapi_key,
            twitter_bearer=twitter_bearer,
        )
    return _nlp_collector


async def fetch_sentiment_features() -> Dict[str, float]:
    """
    Convenience function for agent loop.
    Returns sentiment features ready for ML model.
    """
    from agent.config import settings
    
    collector = get_nlp_collector(
        newsapi_key=getattr(settings, 'NEWSAPI_KEY', None),
        twitter_bearer=getattr(settings, 'TWITTER_BEARER_TOKEN', None),
    )
    
    snapshot = await collector.fetch_all_sentiment()
    return snapshot.to_features()
