# Pricing Graph Rendering Service (Anti-Scraping API)

This project is a microservice-based web API designed to serve price trend data over time. 

The core feature of this service is **anti-scraping protection**: instead of exposing raw time-series database data as JSON or plaintext (which can be easily harvested by automated bots and scrapers), it retrieves the database records and generates a watermarked chart image (PNG). This makes automated extraction/theft of the pricing data highly difficult while ensuring it remains perfectly legible and consumable for human end-users.

The service connects to an **Oracle Autonomous Database** (OCI Cloud) using a secure Oracle Wallet and oracledb Thin mode.

---

## Architecture

The project is packaged using Docker Compose and consists of two main services (containers):

1. **`saas-gateway` (Nginx Reverse Proxy)**:
   - Exposes the service to the internet on ports `80` (HTTP) and `443` (HTTPS with SSL).
   - Routes request matching `/v1/` to the FastAPI backend.
   - Serves the `.well-known/acme-challenge/` directory for Certbot SSL renewal verification.

2. **`saas-app` (FastAPI Backend)**:
   - Houses the core business logic.
   - Connects to Oracle Autonomous Database.
   - Smooths out the raw price curves using **PCHIP Interpolation** (Monotone Cubic Hermite Interpolation) to prevent overshooting.
   - Generates the pricing chart (including custom styling, color palettes, and diagonal watermarks) using `matplotlib`.
   - Exposes API endpoints for chart generation and brand/model search.

---

## Security Controls (Nginx Gateway)

To protect the backend from abuse, scraping attempts, and unauthorized integration, the Nginx gateway (`saas-gateway`) enforces several security controls:

1. **Origin Verification (CORS enforcement)**:
   - Nginx uses a whitelist map to inspect the `Origin` header of incoming requests.
   - If the request origin does not match the configured client domain (e.g. `https://your-webapp-domain.web.app`), Nginx immediately rejects the request with a `403 Forbidden` response.
   - Pre-flight `OPTIONS` requests are handled and responded to with matching CORS headers only for authorized origins.

2. **Rate Limiting**:
   - Limit-Request zones are declared based on the client IP address (`$binary_remote_addr`).
   - A rate limit of `5r/s` (5 requests per second) is configured with a burst buffer of `10` requests. This accommodates the web app loading multiple elements (like parallel search autocomplete and charts) without triggering false positives, while preventing brute-force searches or high-frequency scraping.

3. **HTTPS / SSL & Hardening**:
   - HTTP requests are strictly redirected to HTTPS (TLSv1.2 & TLSv1.3 only).
   - Server tokens are disabled (`server_tokens off;`) to hide Nginx version details.
   - HTTP security headers are injected (`Strict-Transport-Security`, `X-Frame-Options`, `X-Content-Type-Options`) to harden client-side protection.

---

## Directory Structure & Git Exclusions

For security purposes, all local configurations, credentials, and credentials-bearing directories are excluded from git tracking in `.gitignore`:
- `.env` (contains Oracle DB connection strings and keys)
- `oracle_wallet/` and `Wallet_AUTOSTORICHE.zip` (Oracle connection certificate files)
- `certbot/` (Let's Encrypt certificates, logs, and private keys)

---

## Prerequisites & Setup

### 1. Database Connection and Wallet
Download your Oracle Autonomous DB connection wallet zip file (`Wallet_*.zip`) from the OCI Console.
1. Extract the contents of the wallet into a directory named `oracle_wallet` at the root of the project.
2. In the extracted folder, you do not need to configure `sqlnet.ora` since the database utility is run in Thin mode, but ensure you keep the credentials file secure.

### 2. Environment Configuration
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Fill in the `.env` file with your credentials:
- `DB_USER` & `DB_PASSWORD`: Oracle DB credentials.
- `DB_DSN`: The TNS name defined in your wallet's `tnsnames.ora`.
- `WALLET_PASSWORD`: The password set when downloading the wallet zip from the OCI console.
- `SAAS_SECRET_KEY`: The API key that clients must pass in the `X-Price-SaaS-Key` header.
- `DEBUG`: Set to `True` or `False`.

### 3. Nginx Domain Configuration
Open `nginx/default.conf` and update `your-api-domain.duckdns.org` (lines 12, 26, 29, 30) with your actual deployment domain.

---

## Deployment & Operation

### Build and Start Containers
To build and run the services in the background:
```bash
docker compose down && docker compose up -d --build
```

### Check Status
To verify if both containers (`saas-app` and `saas-gateway`) are running correctly:
```bash
docker ps
```

### View Logs
To view output and debug logs from the containers:
```bash
docker compose logs -f
```

---

## SSL Certificates (Let's Encrypt / Certbot)

To secure the Nginx gateway with Let's Encrypt HTTPS, generate a certificate using Certbot:

1. Temporarily use a port 80-only configuration if starting from scratch, or let Nginx run. The Nginx config serves the `.well-known/acme-challenge/` directory directly from `./certbot/www`.
2. Run Certbot to generate the certificates:
   ```bash
   sudo /usr/local/bin/certbot -v certonly --webroot -w /path/to/your-project-dir/certbot/www -d your-api-domain.duckdns.org
   ```
3. Certbot will place certificates in `./certbot/conf/live/your-api-domain.duckdns.org/`.
4. These directories are mounted into the Nginx container, enabling full TLS support on port 443.

---

## Testing API Endpoints

Once the stack is running, you can test the endpoints using `curl`. 

> [!IMPORTANT]
> **CORS Origin Check Bypass**: When testing endpoints directly via `curl` (or outside the web browser/authorized web application), you must temporarily disable or adjust the CORS origin checking configuration on Nginx (in `nginx/default.conf`, e.g. the check checking `$cors_origin = ""`), since direct `curl` requests do not provide an authorized `Origin` header and will otherwise trigger a `403 Forbidden` error.

The general query flow is as follows:

### 1. Search Brand by Free Text
Search for matching vehicle brands in the database:
```bash
curl -H "X-Price-SaaS-Key: your_super_secret_saas_key" "http://localhost/v1/searchBrand?q=Fia"
```

### 2. Search Model by Brand and Free Text
Using the brand found in the previous query, search for vehicle models:
```bash
curl -H "X-Price-SaaS-Key: your_super_secret_saas_key" "http://localhost/v1/searchModel?q=500&brand=Fiat"
```

### 3. Generate Pricing Chart
Once the unique vehicle ID is retrieved from the database, request and build the output chart image:
```bash
curl -H "X-Price-SaaS-Key: your_super_secret_saas_key" http://localhost/v1/chart/2720 --output test.png
```
