"""Events, deals and the notifications about them."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PromotionKind = Literal["event", "deal"]


class PromotionOut(BaseModel):
    id: int
    restaurant_id: str
    kind: PromotionKind
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime
    is_demo: bool


class PromotionCreate(BaseModel):
    """Used by the add_promotion script (there is no web form for it)."""

    kind: PromotionKind
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=1000)
    starts_at: datetime
    ends_at: datetime


class NotificationOut(BaseModel):
    promotion: PromotionOut
    restaurant_name: str
    reason: Literal["saved", "reviewed"]  # why the user gets it
    notified_at: datetime  # when it showed up for this user
    is_new: bool  # not seen yet


class NotificationList(BaseModel):
    unread: int
    items: list[NotificationOut]
