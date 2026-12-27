# LinkIQ

A self-hosted link manager built on the existing FastAPI URL shortener. The same process serves the responsive browser app and REST API. The frontend uses HTML, CSS and browser JavaScript modules with no build step.

![LinkIQ home with illustrative click data](docs/home.png)

## Run locally

With Python 3.12 or newer, run these commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
alembic upgrade head
uvicorn app.main:app --no-access-log --no-proxy-headers
```

Open [localhost:8000](http://localhost:8000) and choose **Get started**. Use a test email and a unique passphrase of at least 12 characters. The default database is a local SQLite file. For loopback development with no SMTP server, registration signs you in immediately. Password reset needs SMTP. **Never expose this development configuration publicly.**

For PostgreSQL, Redis, a queue worker and hourly cleanup, use Docker Compose v2.24 or newer.

```bash
docker compose up --build
```

Compose binds the web server to loopback, uses its own PostgreSQL volume and overrides the database, Redis and worker settings in the optional .env file. SQLite and Compose have separate data. See [operations](docs/operations.md) before upgrading an existing installation.

## GitHub Pages

GitHub Pages can publish a **static link directory** with working short URLs and downloadable SVG QR codes. It serves prebuilt files. The FastAPI service, database, accounts, authentication, analytics, expiration, and routing rules still require the server deployment above. The two editions have separate data.

### Publish

1. In [repository Settings → Pages](https://github.com/pooyabrz/url-shortener/settings/pages), choose **GitHub Actions** as the publishing source.
2. Review [pages/links.json](pages/links.json). Every entry, including its destination and query string, will be public. Keep secrets and private URLs out of this file.
3. Push the changes to `main`. The [Publish LinkIQ Pages workflow](.github/workflows/pages.yml) builds the artifact and deploys it. You can also run it manually from the Actions tab.
4. Once deployment succeeds, open [the directory](https://pooyabrz.github.io/url-shortener/) and try [the sample alias](https://pooyabrz.github.io/url-shortener/setup/). The workflow obtains the actual Pages URL from GitHub, including any project path or configured custom domain.

### If Configure GitHub Pages reports “Not Found”

Open [Settings → Pages](https://github.com/pooyabrz/url-shortener/settings/pages) as a repository admin or maintainer. Under **Build and deployment → Source**, select **GitHub Actions**. Then open [Publish LinkIQ Pages](https://github.com/pooyabrz/url-shortener/actions/workflows/pages.yml), select **Run workflow**, and choose `main`. No additional secret is needed for this setup. If Pages is unavailable, check the repository's visibility, plan and organization policy.

For one-time automated setup instead, use a short-lived, fine-grained token restricted to this repository with [Pages and Administration write access](https://docs.github.com/en/rest/pages/pages#create-a-github-pages-site). Add it as an Actions secret named `PAGES_SETUP_TOKEN`, run the workflow manually on `main`, and remove the secret and revoke the token after setup. Push deployments use the default workflow token. See the [configure-pages enablement requirements](https://github.com/actions/configure-pages/blob/v5/action.yml).

### Manage links

Choose **New link**, **Edit**, or **Remove** in the directory. These changes are drafts in the current tab. Download the updated `links.json`, review it, replace `pages/links.json` and push to main. Only repository contributors with permission to publish can change the live links. Alternatively, edit the JSON array directly.

```json
[
  {
    "code": "guide",
    "title": "Project guide",
    "destination_url": "https://example.org/guide"
  }
]
```

Aliases are 3–64 ASCII letters, digits, hyphens or underscores. Case-only duplicates, reserved paths and invalid destinations fail the build. Each alias generates its own directory with a client-side redirect and a fallback link for visitors without JavaScript. Incoming query parameters are ignored. This is a static HTML page with HTTP 200, not a server-side 302. Use the trailing slash shown in the directory.

### Preview locally

With the Python environment above, run the following from the repository root. Choose a fresh output directory for each build so removed aliases cannot be republished accidentally.

```bash
python -m pages.build --base-url http://localhost:8080
python -m http.server 8080 --bind 127.0.0.1 --directory _site
```

Open [the local preview](http://localhost:8080/). The preview QR codes point at localhost. GitHub Actions rebuilds them with the public URL. For hosting restrictions see [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).

## Try it

1. Paste a URL such as `https://example.org/guide`, choose an alias, and set an expiration. Omitting expiration gives 24 hours by default. Selecting **Never** disables expiration.
2. Copy the short URL or download the SVG QR code. Open the link, then check **Analytics**. The example chart on the public home page is illustrative. Account pages use stored data.
3. In **My links**, use the pencil to edit. The three-dot menu opens link details, routing, analytics, pause and deletion controls. Deleted codes stay reserved.
4. Use **API keys** to create a scoped key. Copy it once and keep it in a secret store.

## API

[Interactive API](http://localhost:8000/api/docs) · [OpenAPI JSON](http://localhost:8000/api/openapi.json)

```bash
export LINKIQ_URL=http://localhost:8000
# Supply LINKIQ_KEY from your secret store.
curl -fsS "$LINKIQ_URL/api/v1/urls" \
  -H "Authorization: Bearer $LINKIQ_KEY" \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: guide-001' \
  -d '{"destination_url":"https://example.org/guide","custom_alias":"guide","tags":["docs"],"expires_at":null}'
curl -I "$LINKIQ_URL/guide"
curl -fsS "$LINKIQ_URL/api/v1/urls?tag=docs" -H "Authorization: Bearer $LINKIQ_KEY"
```

- The existing `original_url` input, `status/data` success envelope, integer IDs, `short_code`, `/urls/{code}/info`, 200 delete and public `/api/v1/u/{code}` route remain supported. Management now requires a session or scoped Bearer key. Anonymous creation is disabled. Error bodies contain `error.code`, `error.message` and `error.request_id`.
- Browser mutations use JSON, same-origin requests and `X-LinkIQ: 1`. API keys use read and/or write scopes. Only sessions can issue or revoke keys. Tokens belong in headers or cookies. HTTP 429 includes Retry-After.
- List filters include q, tag, status, start, end and sort. Use next_cursor as cursor for the next offset page. Results have an ID tiebreaker. Concurrent changes can shift page boundaries. CSV link export covers the newest 5,000 accessible links.
- `POST /api/v1/links/bulk` accepts an array of up to 100 creation objects. Set Idempotency-Key for bulk and optionally for individual creations. Keys are scoped to account and endpoint for 24 hours. Retry with the same body. A changed body returns 409. The browser also accepts one URL per line.
- `PATCH /api/v1/urls/{code}` accepts rules and variants. Rules are evaluated in order with inclusive start and exclusive end. Unmatched requests use weighted variants or the main URL. See [routing and measurement](docs/operations.md#routing-and-measurement).

## Verification

```bash
python -m pip install pytest httpx playwright ruff
python -m pytest -q
ruff check --select E9,F app pages tests
python tests/browser.py
python tests/pages_browser.py
```

The browser test uses an installed Google Chrome, an isolated SQLite database and loopback port 18763. Set SCREENSHOTS to an existing directory for captures. The CI workflow also builds Compose and runs `python tests/stack.py` against a disposable local deployment. That smoke test creates an account. For a local latency sample run `python tests/benchmark.py guide --clients 10 --requests 500` with an active, unprotected test link. It times HEAD requests including client overhead and excludes analytics. No production capacity or availability target has been verified.

## Scope

This implementation targets individual accounts and one canonical host. It includes a [shadow classifier workflow](ml/MODEL_CARD.md), manual moderation and versioned routing. Team workspaces, custom domain verification, OAuth, semantic search, page retrieval, forecasting, adaptive experiments, browser extensions and automated deployment remain future work. No public service, externally sourced training data or third-party AI provider is configured.

The original project credits Pooya in pyproject.toml. See the Git history for contributions. No new license has been assigned.
