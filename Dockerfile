FROM python:3.13-slim
WORKDIR /service
COPY pyproject.toml poetry.lock README.md ./
RUN pip install --no-cache-dir poetry==2.5.3 && poetry config virtualenvs.create false && poetry install --only main --no-root --no-interaction
COPY app app
COPY alembic alembic
COPY alembic.ini .
RUN useradd -m linkiq
USER linkiq
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--no-access-log","--no-proxy-headers"]
