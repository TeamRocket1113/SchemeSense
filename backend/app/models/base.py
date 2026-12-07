from sqlalchemy import MetaData
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import DeclarativeBase

from app.db import SCHEMA


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


# CREATE TYPE verification_level AS ENUM ('UNVERIFIED', 'REVIEWED', 'VERIFIED');
# The type is created by schema.sql (Alembic 0001), never by SQLAlchemy.
VerificationLevel = ENUM(
    "UNVERIFIED",
    "REVIEWED",
    "VERIFIED",
    name="verification_level",
    schema=SCHEMA,
    create_type=False,
)
