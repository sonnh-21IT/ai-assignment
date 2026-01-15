from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import event
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)

# Get database URL and log it (mask password for security)
db_url = settings.get_database_url()
# Mask password in log
if "@" in db_url:
    parts = db_url.split("@")
    if ":" in parts[0]:
        user_pass = parts[0].split("://")[1]
        if ":" in user_pass:
            user, _ = user_pass.split(":", 1)
            masked_url = db_url.replace(user_pass, f"{user}:***")
            logger.info(f"Database URL: {masked_url}")
        else:
            logger.info(f"Database URL: {db_url.split('@')[0]}@***")
    else:
        logger.info(f"Database URL configured")
else:
    logger.info(f"Database URL: {db_url}")

engine = create_engine(db_url)

# Log connection attempts
@event.listens_for(engine, "connect")
def receive_connect(dbapi_conn, connection_record):
    logger.debug(f"New database connection established")

@event.listens_for(engine, "checkout")
def receive_checkout(dbapi_conn, connection_record, connection_proxy):
    logger.debug(f"Connection checked out from pool")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

