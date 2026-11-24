"""Database models (SQLAlchemy tables).

Put each model in its own file in this folder, and import it here,
so Alembic and the tests can see every table. For example:

    from app.models.user import User
"""

from app.models.restaurant import Restaurant
from app.models.review import Review
from app.models.user import User
from app.models.wishlist import WishlistItem

__all__ = ["Restaurant", "Review", "User", "WishlistItem"]
