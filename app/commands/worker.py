import time

from sqlalchemy.exc import SQLAlchemyError

from app.services.events import consume

if __name__ == "__main__":
    while True:
        try:
            if not consume():
                time.sleep(1)
        except SQLAlchemyError:
            print("Analytics database unavailable. Retrying.", flush=True)
            time.sleep(5)
