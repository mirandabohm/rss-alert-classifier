# keyword_rules.py
import re
from typing import Tuple

KEYWORD_CATEGORIES = {
    "Commentary": [
        "op-ed", "commentary," "opinion", "market outlook", "economic commentary", "macro commentary", "investor sentiment",
        "market sentiment", "market perspective", "market overview", "weekly recap",
        "investment insights", "investment themes", "monthly review", "global markets outlook",
        "market commentary", "economic views", "investment viewpoint", "broad market analysis",
        "macro view", "outlook for investors", "market discussion", "long-term view",
        "financial commentary", "strategy notes", "weekly market wrap", "market diary",
        "market reflections", "investment commentary", "morning briefing", "closing bell commentary"
    ],
    "Treasury": [
        "treasury", "treasuries", "treasury bonds", "treasury notes", "T-bill", "T-bills",
        "T-note", "T-notes", "government bond", "government bonds", "bond auction", "bond auctions",
        "UST", "USTs", "yield curve", "yield inversion", "10-year yield", "2-year yield", "30-year yield",
        "coupon payments", "bond issuance", "Fed purchases", "Fed funds rate", "repo market", "liquidity injection",
        "bond market", "bond yields", "bond rally", "bond selloff", "interest rate", "interest rates"
    ],
    "Muni Bonds": [
        "municipal bond", "municipal bonds", "muni bond", "muni bonds", "munis", "muni", "muni yields",
        "tax-exempt bond", "tax-exempt bonds", "state issuance", "school bond", "school bonds",
        "local government bonds", "general obligation bond", "GO bond", "GO bonds",
        "revenue bond", "revenue bonds", "MUB ETF", "muni market", "public financing", "city bonds",
        "county bonds", "state bonds", "tax-free income", "municipal issuance", "municipal financing"
    ],
    "Corporate Bonds": [
        "corporate bond", "corporate bonds", "credit spread", "credit spreads", "high yield", "junk bond",
        "junk bonds", "investment grade", "IG spreads", "HY spreads", "corporate issuance",
        "company debt", "company bonds", "corporate debt", "fixed income ETF", "credit market",
        "bond downgrade", "bond downgrades", "bond upgrade", "bond upgrades", "credit risk",
        "credit outlook", "bond maturities", "senior notes", "convertible bonds", "floating rate bonds"
    ],
    "Real Estate": [
        "real estate", "REIT", "REITs", "commercial real estate", "CRE", "multifamily", "multifamily housing",
        "residential real estate", "property values", "home sales", "housing starts", "office space",
        "rental market", "apartment rents", "mortgage rate", "mortgage rates", "zillow", "redfin",
        "housing bubble", "Fannie Mae", "Freddie Mac", "mortgage application", "mortgage applications",
        "home builders", "real estate market", "property development", "land value", "real estate prices"
    ],
    "Commodities": [
        "commodity", "commodities", "oil", "crude", "crude oil", "brent", "WTI", "gold", "silver",
        "natural gas", "copper", "corn", "soybeans", "wheat", "OPEC", "metals market", "energy prices",
        "commodity prices", "agricultural commodities", "soft commodities", "hard commodities",
        "futures market", "futures contract", "commodity futures", "spot price", "mining stocks",
        "resource prices", "commodity rally", "commodity selloff", "energy futures", "raw materials"
    ],
    "Indices": [
        "index", "indices", "stock index", "stock indices", "index futures", "benchmark index",
        "benchmark indices", "S&P 500", "nasdaq", "nasdaq composite", "dow jones", "DJIA",
        "Russell 2000", "MSCI", "volatility index", "vix", "sector index", "index weighting",
        "index tracking", "passive investing", "index fund", "index funds", "market index",
        "broad index", "index rebalancing", "index inclusion", "index exclusion", "market benchmark"
    ],
    "Equities": [
        "stock", "stocks", "equity", "equities", "shares", "common stock", "preferred stock",
        "dividend", "dividends", "dividend-paying", "dividend-paying stocks", "dividend-yielding",
        "dividend yield", "high-dividend stocks", "blue chip stocks", "growth stock", "value stock",
        "earnings report", "earnings season", "quarterly results", "EPS", "analyst rating", "buy rating",
        "sell rating", "stock upgrade", "stock downgrade", "price target", "stock forecast",
        "IPO", "IPOs", "initial public offering", "company earnings", "profit warning", "stock rally",
        "stock drop", "market cap", "SEC filing", "Form 10-K", "guidance raised", "guidance lowered",
        "share repurchase", "buyback", "stock buyback", "public equity", "stock performance"
    ]
}

# Compile keyword matchers
CATEGORY_REGEX = {
    category: re.compile(r'\b(?:' + '|'.join(map(re.escape, keywords)) + r')\b', re.IGNORECASE)
    for category, keywords in KEYWORD_CATEGORIES.items()
}

def apply_keyword_rules(text: str) -> Tuple[str, str]:
    """
    Attempts to assign a category based on keyword rules.
    Returns (category, matched_keyword) if found, else ("", "")
    """
    for category, pattern in CATEGORY_REGEX.items():
        match = pattern.search(text)
        if match:
            return category, match.group(0)
    return "", ""
