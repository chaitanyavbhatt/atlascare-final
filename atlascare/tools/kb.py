"""Knowledge Base Articles (KBA) Tools"""

import copy
from ..data_store import get_store

def search_articles(tags: list[str] | str) -> list[dict]:
    """Return KB articles ranked by total tags matched"""
    #Allow comma-separated tag and strings from tool calls
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    wanted = {t.lower() for t in tags}

    scored = []
    for article in get_store().kb_articles:
        article_tags = {t.lower() for t in article.get("tags", [])}
        overlap = len(wanted & article_tags)
        if overlap:
            scored.append((overlap, article))

    #Rank articles by the number of matching tags
    scored.sort(key=lambda pair: pair[0], reverse=True)

    #Return copy to prevent mutation of KB data
    return [copy.deepcopy(article) for _, article in scored]


def get_article(article_id: str) -> dict | None:
    """Return a single KB article by id"""
    for article in get_store().kb_articles:
        if article["article_id"] == article_id:
            return copy.deepcopy(article)
    return None
