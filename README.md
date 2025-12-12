# README - Midterm Final Checklist

This README **must remain in your repository** and **must be fully completed** before submitting the midterm.

---

## 1. API Test Coverage Table

Fill in the second column with the **name of the student** who implemented and tested each API.

| # | API Endpoint / Feature | Implemented & Tested By (Student Name) |
|---|------------------------|-----------------------------------------|
| 1 | Create Short Link - **POST /api/v1/urls** | Pooya Barazandeh |
| 2 | Redirect to Original URL - **GET /api/v1/u/{code}** | Ali Ahmadi Esfidi |
| 3 | Get All Shortened Links - **GET /api/v1/urls** | Pooya Barazandeh |
| 4 | Delete Short Link - **DELETE /api/v1/urls/{code}** | Ali Ahmadi Esfidi |

---

## 2. Code Generation Method (Section 6.4)

Check the method you used to generate the short code:
- [ ] **1. Random Generation** 
- [x] **2. ID → Base62 Conversion** 
- [ ] **3. Hash-based Generation**

(Only select the one you actually implemented.)

**Implementation Details:**
- Uses `ShortCodeGenerator.generate_random_code()` method
- Generates random Base62 encoded strings (a-z, A-Z, 0-9)
- Default code length: 6 characters
- Located in: [app/services/url_service.py](app/services/url_service.py)
- Ensures uniqueness by checking database before storing

---

## 3. Bonus User Story: TTL (Expiration Time) for Shortened Links

If you implemented the bonus user story, mark the box and complete the required details.
- [x] **TTL Feature Implemented**

**If checked, fill in the following information:**

- **ENV variable or config key used:**  
`APP_TTL_MINUTES=1440`

You must also ensure this key exists in `.env.example` with a sample value.

- **Location of TTL Logic (File + Function):**  

Specify the exact location where TTL expiration is checked and expired links are detected/removed.

`app/utils/ttl.py → TTLManager.is_expired(created_at)`

- **How TTL cleanup is triggered:**  

You must write a Command that removes expired links (created_at + TTL < now()).

Here, write:
- **Full file path of the command:** `app/commands/cleanup.py`
- **Command name / execution method:** `cleanup_expired_urls()` (can be run directly: `python -m app.commands.cleanup`)
- **Scheduler details:** Function can be called directly or executed as standalone script with `python app/commands/cleanup.py`

**TTL Configuration:**
- Default TTL: 1440 minutes (24 hours)
- Configurable via `APP_TTL_MINUTES` environment variable in `.env`
- TTL validation occurs on every access via [app/utils/ttl.py](app/utils/ttl.py)
- Expired links return HTTP 410 Gone status
- Cleanup removes expired records from database completely

---

## 4. Postman Collection (Required)

A **Postman Collection** has been created and includes all four API routes:
- **POST /api/v1/urls** - Create shortened URL
- **GET /api/v1/u/{code}** - Redirect to original URL  
- **GET /api/v1/urls** - Get all shortened links
- **DELETE /api/v1/urls/{code}** - Delete shortened link

### Screenshots (included in GitHub)

For each route, two screenshots have been added:
- Successful response (2xx)  
- Error-handled response (4xx)

Screenshots are located in:

```
/postman
```

### Naming Example:

```
postman/
post-links-201-success.png
post-links-400-invalid-url.png
get-code-302-redirect.png
get-code-404-not-found.png
get-code-410-expired.png
get-links-200-success.png
delete-code-200-success.png
delete-code-404-not-found.png
```

Filenames must clearly show:
- Route  
- HTTP status  
- Success or error  

---

✔ **Make sure this README is fully completed before submission.**
