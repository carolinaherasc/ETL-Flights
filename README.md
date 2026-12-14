# Dublin Airport Flight ETL Pipeline

Automated end-to-end ETL pipeline that extracts real-time flight arrivals and departures for Dublin Airport (`EIDW`) from the **OpenSky Network API**, cleans and enriches the records using **Pandas** and **NumPy**, and loads deduplicated data into a **PostgreSQL** database hosted on **Google Cloud Compute Engine** over an encrypted SSH tunnel.

---

## Pipeline Architecture

<img width="1075" height="416" alt="Architecture" src="https://github.com/user-attachments/assets/9c9185f8-e0d5-4e52-91db-cfefa4c039be" />


- **Data Flow:** The Python script extracts flight arrivals and departures from the OpenSky API, cleans and enriches the records, and loads them into PostgreSQL on Google Cloud through an encrypted SSH tunnel. 
- **Orchestration:** Every 30 minutes, `crontab` on the Google Cloud VM triggers the GitHub Actions workflow (which can also be started manually) to run the ETL pipeline.

---

## Project Structure

```text
ETL-Flights/
├── .github/
│   └── workflows/
│       └── etl_gce.yml        # GitHub Actions workflow with SSH tunnel configuration
├── src/
│   ├── flights.py             # Main ETL pipeline (Extract, Clean, Transform, Load)
│   └── credentials.json       # OpenSky API credentials (git-ignored)
├── tests/
│   └── test.py                # Unit and integration tests
└── .gitignore                 # Excludes credentials, caches, and local IDE settings
```

---

## Database Setup & Schema

The pipeline connects to a **PostgreSQL** database (`dublin_flights`) on the Google Cloud VM. For security, the database is not exposed to the public internet (listening only on `localhost:5432`) and is accessed securely via an SSH tunnel. The `flights` table is automatically initialized by SQLAlchemy on the first run and follows a **16 column schema**:

| Column | Type | Description |
| :--- | :--- | :--- |
| `flightType` | `TEXT` | `Arrival` or `Departure` relative to `EIDW`. |
| `callsign` | `TEXT` | Standardized flight callsign (`UNKNOWN` if empty). |
| `airlineName` | `TEXT` | Airline name mapped from the 3-letter ICAO callsign prefix (`Other/Unknown` if unmapped). |
| `icao24` | `TEXT` | Unique ICAO 24-bit address of the aircraft. |
| `originAirport` | `TEXT` | Departure airport ICAO code. |
| `destinationAirport` | `TEXT` | Arrival airport ICAO code. |
| `flightScope` | `TEXT` | `Domestic` if both airports start with `EI` (Ireland); otherwise `International`. |
| `departureTime` | `TIMESTAMP` | UTC departure timestamp. |
| `arrivalTime` | `TIMESTAMP` | UTC arrival timestamp. |
| `timeOfDay` | `TEXT` | Departure window: `Morning` (05–11h), `Afternoon` (12–16h), `Evening` (17–21h), `Night` (22–04h). |
| `dayOfWeek` | `TEXT` | Day name. |
| `isWeekend` | `TEXT` | `Weekend` (Saturday/Sunday) or `Weekday` (Monday–Friday). |
| `durationMinutes` | `DOUBLE PRECISION` | Flight duration in minutes. |
| `flightCategory` | `TEXT` | `Short-Range` (< 180 min), `Medium-Range` (180–359 min), or `Long-Range` (≥ 360 min). |
| `originDistanceKm` | `DOUBLE PRECISION` | Horizontal distance from origin airport in kilometers. |
| `destDistanceKm` | `DOUBLE PRECISION` | Horizontal distance from destination airport in kilometers. |

After appending new records via SQLAlchemy, the pipeline runs a PostgreSQL cleanup query keeping only the earliest physical row (`MIN(ctid)`) per unique flight event `(callsign, departureTime, originAirport, destinationAirport)` to prevent duplicates across overlapping runs.

---

## Testing

The automated tests in `tests/test.py` (using `unittest`) consist of:

- **Unit Tests:** Verifies missing credentials, duplicate removal, whitespace trimming, null imputation, filtering of negative/zero flight durations, and stability on empty DataFrames, amongst others.
- **Integration Test:** Validates live interaction between the Python ETL pipeline and the PostgreSQL database on Google Cloud over the SSH tunnel, verifying end-to-end ingestion and SQL deduplication.

Run all tests from the project root (ensure the SSH tunnel is active for the integration test):
```bash
python -m unittest discover -s tests
```

---

## GitHub Actions

The workflow in `.github/workflows/etl_gce.yml` runs on `ubuntu-latest` via `workflow_dispatch` (manual trigger). Sensitive credentials are never uploaded to the repository and are injected at runtime using **GitHub Repository Secrets**:

| Secret Name | Purpose |
| :--- | :--- |
| `OPENSKY_CREDENTIALS` | OpenSky API credentials used to create `src/credentials.json` during execution. |
| `GCE_SSH_KEY` | Private SSH key used to authenticate the secure tunnel to the Google Cloud VM. |
| `GCE_USER` | Linux username used to connect to the Google Cloud VM. |
| `GCE_IP` | External IP address of the Google Cloud VM. |

---

## Automated Scheduling (Crontab & GitHub API)

In addition to manual runs, periodic ingestion is automated from the Google Cloud VM via `crontab` every 30 minutes (`*/30`). The cron job sends an authenticated `POST` request to the **GitHub REST API** to trigger the `workflow_dispatch` event of `.github/workflows/etl_gce.yml`:

```bash
*/30 * * * * curl -s -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer <GITHUB_PAT>" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  https://api.github.com/repos/<GITHUB_USER>/ETL-Flights/actions/workflows/etl_gce.yml/dispatches \
  -d '{"ref":"main"}'
```

---

## Local Setup & Execution

1. **Install dependencies:**
   ```bash
   pip install pandas numpy sqlalchemy psycopg2-binary git+https://github.com/openskynetwork/opensky-api.git#subdirectory=python
   ```

2. **Add API credentials:**
   Place your OpenSky credentials file at `src/credentials.json`.

3. **Open the SSH tunnel to PostgreSQL (Terminal 1):**
   ```bash
   ssh -N -L 5432:localhost:5432 <GCE_USER>@<GCE_IP>
   ```

4. **Run the ETL pipeline (Terminal 2):**
   ```bash
   python src/flights.py
   ```
---


## Ethical Considerations & Attributions

- **Ethical Data Use:** This project uses publicly available flight data for non-commercial academic purposes. No personal data is collected, and requests are limited to every 30 minutes to avoid overloading the API.
- **Attributions:** Flight data and Python API client © 2021, [The OpenSky Network](https://openskynetwork.github.io/opensky-api/python.html). Built using open-source Python libraries (`pandas`, `numpy`, `SQLAlchemy`, and `psycopg2`).
- **AI Usage:** Used AI for help with this `README.md`.  
