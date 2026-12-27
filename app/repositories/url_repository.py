from fastapi import HTTPException
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError

from app.models.url import URL, Bucket, now
from app.services.url_service import RESERVED, ShortCodeGenerator, new_link


class URLRepository:
    def __init__(self, db, owner):
        self.db = db
        self.owner = owner

    def owned(self, **filters):
        link = (
            self.db.query(URL)
            .filter_by(owner=self.owner, **filters)
            .filter(URL.state != "deleted")
            .first()
        )
        if not link:
            raise HTTPException(404, "Link not found")
        return link

    def create(self, data):
        link = new_link(self.owner, data)
        for _ in range(8):
            link.short_code = (
                data.custom_alias or ShortCodeGenerator.generate_random_code()
            )
            if link.short_code.lower() not in RESERVED:
                try:
                    with self.db.begin_nested():
                        self.db.add(link)
                        self.db.flush()
                    return link
                except IntegrityError:
                    if (
                        not self.db.query(URL.id)
                        .filter_by(short_code=link.short_code)
                        .first()
                    ):
                        raise
            if data.custom_alias:
                raise HTTPException(409, "Alias is unavailable")
        raise HTTPException(503, "Please try another code")

    def search(self, q="", tag="", status="", start=None, end=None, sort="newest"):
        clicks = func.coalesce(func.sum(Bucket.clicks), 0)
        query = (
            self.db.query(URL, clicks)
            .outerjoin(Bucket, and_(Bucket.link == URL.id, Bucket.bot.is_(False)))
            .filter(URL.owner == self.owner, URL.state != "deleted")
        )
        if q:
            query = query.filter(
                or_(
                    *(
                        col.icontains(q, autoescape=True)
                        for col in [
                            URL.short_code,
                            URL.title,
                            URL.original_url,
                            URL.tags,
                        ]
                    )
                )
            )
        if tag:
            query = query.filter(
                ("," + URL.tags + ",").contains(
                    "," + tag.lower() + ",", autoescape=True
                )
            )
        if start:
            query = query.filter(URL.created_at >= start)
        if end:
            query = query.filter(URL.created_at < end)
        expired = or_(
            URL.is_expired.is_(True),
            and_(URL.expires_at.is_not(None), URL.expires_at <= now()),
        )
        if status == "blocked":
            query = query.filter(URL.blocked.is_(True))
        elif status:
            query = query.filter(URL.blocked.is_(False))
            query = (
                query.filter(expired)
                if status == "expired"
                else query.filter(~expired, URL.state == status)
            )
        order = {
            "clicks": clicks.desc(),
            "oldest": URL.created_at.asc(),
            "newest": URL.created_at.desc(),
        }[sort]
        return query.group_by(URL.id).order_by(order, URL.id.desc())
