"""Bounds shared by every request schema, so a value that would not fit the database or the page is refused up front
with a 422 that says which field, instead of a 500 from the database or a 2 MB description sent to every manager.

Amounts are taka. numeric(12,2) holds up to 9,999,999,999.99; a project budget above one billion is not real, and NaN
and Infinity (which Python's JSON parser accepts and Postgres numeric stores) are refused.
"""

from datetime import date
from typing import Annotated

from pydantic import Field

# Money: finite, never negative, never more than the column can hold.
MAX_AMOUNT = 1_000_000_000
Money = Annotated[float, Field(ge=0, le=MAX_AMOUNT, allow_inf_nan=False)]
# A request to add money (a top-up, a budget change) must be more than nothing.
PositiveMoney = Annotated[float, Field(gt=0, le=MAX_AMOUNT, allow_inf_nan=False)]

# Dates people type: a sighting or a deadline outside these years is a typo (1950, 9999), not a record.
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)
RecordDate = Annotated[date, Field(ge=MIN_DATE, le=MAX_DATE)]

# Text. The web form allows 600 characters; the server allows more for staff and for other clients, but not megabytes.
NAME_MAX = 200
TITLE_MAX = 200
SHORT_MAX = 500
NOTE_MAX = 2000
LONG_MAX = 5000

# A drawn outline: [lat, lon] pairs of real numbers, and no more points than a person could draw.
MAX_OUTLINE_POINTS = 5000
MAX_HOLES = 50
Coordinate = Annotated[float, Field(allow_inf_nan=False)]
PointIn = Annotated[list[Coordinate], Field(min_length=2, max_length=2)]
