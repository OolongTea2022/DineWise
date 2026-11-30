"""Database models (SQLAlchemy tables).

Put each model in its own file in this folder, and import it here,
so Alembic and the tests can see every table. For example:

    from app.models.user import User
"""

from app.models.ai_conversation import AiConversation
from app.models.ai_deep_dive import AiDeepDive, AiDeepDiveView
from app.models.ai_usage import AiUserUsage
from app.models.api_usage import ApiUsage
from app.models.google_cache import GoogleCache
from app.models.promotion import Promotion
from app.models.reservation import Reservation
from app.models.restaurant import Restaurant
from app.models.review import Review
from app.models.user import User
from app.models.wishlist import WishlistItem

__all__ = [
    "AiConversation",
    "AiDeepDive",
    "AiDeepDiveView",
    "AiUserUsage",
    "ApiUsage",
    "GoogleCache",
    "Promotion",
    "Reservation",
    "Restaurant",
    "Review",
    "User",
    "WishlistItem",
]
