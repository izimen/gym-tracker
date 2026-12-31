# 🏋️ Gym Tracker

> Gym occupancy history and a personal workout calendar

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![Flask](https://img.shields.io/badge/flask-2.3+-green.svg)
![Cloud Run](https://img.shields.io/badge/Google%20Cloud-Run-orange.svg)
![License](https://img.shields.io/badge/license-MIT-purple.svg)

Gym Tracker is a self-hosted dashboard for gym attendance and workout tracking. It starts in archive mode. Live collection is optional and depends on a compatible eFitness portal exposing a counter.

## ✨ Features

### 📊 Gym Occupancy Monitoring
- **Live counter** - Available when collection is enabled and the portal provides current occupancy
- **Statistics** - Averages by day of week, hour, and trends
- **Best/Worst Hours** - Analysis of optimal training times
- **New Year Effect** - January vs December comparison

### 📅 Workout Calendar
- **Body part tracking** - Customize categories for your routine
- **Weight tracking** - Log weights, sets, and reps
- **Personal Records** - Automatic PR tracking
- **Yearly heatmap** - GitHub-style activity visualization

### 📈 Data Analytics
- **Data completeness indicators** - Visual dots showing data quality per day:
  - 🟢 Green: Full data collected
  - 🟡 Yellow border: Partial data (1-3 hours missing)
  - ⚪ Gray: Holiday/early closure detected
  - 🔴 Red: No data
- **Smart holiday detection** - Automatically detects early closures
- **Debug endpoint** - `/api/debug/day/YYYY-MM-DD` for data inspection

### 👥 Multi-User Support
- User authentication system
- Isolated workout data per user
- Admin panel

## 🚀 Quick Start

### Requirements
- Python 3.11+
- SQLite for a local run or a Google Cloud account with Firestore for the default storage backend
- Access to a compatible gym portal only for live collection

### Local Installation

```bash
# Clone the repo
git clone https://github.com/your-username/gym-tracker.git
cd gym-tracker

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/macOS
# On Windows PowerShell, activate with .\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Use an isolated SQLite file for a local preview (Bash)
export DB_BACKEND=sqlite
export DB_PATH="$(mktemp -d)/gym.db"
export SCRAPER_ENABLED=0

# Run
python app.py
```

Open http://localhost:5000

A fresh preview has no workouts or occupancy history. Set `ADMIN_PASSWORD` before the first launch to choose the initial admin password. Otherwise the app generates a random one. Reuse the same `DB_PATH` to keep its data across launches. See the [verification guide](docs/VERIFICATION.md) for expected responses and local tests.

## ⚙️ Configuration

### Environment Variables

Set variables in the process environment before starting Python. Use `.env.example` as a reference. Running `python app.py` does not load it automatically.

| Variable | Description | Required |
|----------|-------------|----------|
| `DB_BACKEND` | `firestore` by default or `sqlite` for local storage | Optional |
| `DB_PATH` | SQLite file in a writable directory | Recommended for SQLite |
| `SCRAPER_ENABLED` | Set to `1` to enable live collection | Optional |
| `GYM_URL` | Gym portal URL | Live collection only |
| `GYM_EMAIL` | Login email for the gym portal | Live collection only |
| `GYM_PASSWORD` | Login password for the gym portal | Live collection only |
| `ADMIN_SECRET` | Secret token for admin endpoints | Admin requests only |
| `PORT` | Server port (default: 5000) | ❌ |

### Google Cloud Firestore
For the default Firestore backend, set `GOOGLE_APPLICATION_CREDENTIALS` or deploy to Cloud Run with an appropriate service account.

## 🔧 Customization

### Gym Operating Hours

Edit `database.py` and modify `GYM_HOURS` to match your gym's schedule:

```python
GYM_HOURS = {
    'weekday': (6, 23),  # Monday-Friday: 6:00 - 24:00
    'weekend': (8, 19),  # Saturday-Sunday: 8:00 - 20:00
}
```

### Workout Categories

Customize body parts in `database.py` by modifying `BODY_PARTS`:

```python
BODY_PARTS = {
    'chest': {'name': 'Chest', 'emoji': '💪', 'color': '#FF6B6B'},
    'back': {'name': 'Back', 'emoji': '🔙', 'color': '#4ECDC4'},
    # Add your own categories...
}
```

### Deployment Configuration

For forked repositories deploying to Google Cloud:

1. Add `GCP_PROJECT_ID` to your GitHub repository secrets
2. Add `GCP_SA_KEY` with your service account credentials
3. Push to `main` to trigger automatic deployment

## 🌐 Deployment (Google Cloud Run)

The repo includes automatic deployment via GitHub Actions:

1. Add secrets in GitHub repo settings:
   - `GCP_PROJECT_ID`: Your Google Cloud project ID
   - `GCP_SA_KEY`: Service account key JSON
2. Push to `main` branch to trigger deployment
3. Set environment variables in Cloud Run Console

## 📡 API Endpoints

### Public
| Endpoint | Description |
|----------|-------------|
| `GET /` | Dashboard |
| `GET /calendar` | Workout calendar |
| `GET /api/occupancy` | Archive status or current occupancy when enabled |
| `GET /api/stats` | Historical statistics |
| `GET /health` | Health check |

### Workouts (require auth)
| Endpoint | Description |
|----------|-------------|
| `POST /api/workout` | Save workout |
| `GET /api/workout/{date}` | Read one workout |
| `DELETE /api/workout/{date}` | Remove one workout |
| `GET /api/workouts/month/{year}/{month}` | List workouts for a month |
| `GET /api/workouts/dashboard` | Dashboard stats |
| `GET /api/analytics/weekly` | Weekly statistics |
| `GET /api/analytics/heatmap/{year}` | Yearly heatmap |
| `GET /api/analytics/completeness/{year}/{month}` | Data completeness per day |

### Admin (require the `X-Admin-Secret` header)

Keep admin credentials out of URLs. For `POST`, `PUT` and `DELETE` requests under `/api/`, also include `X-Requested-With: XMLHttpRequest`.

| Endpoint | Description |
|----------|-------------|
| `GET /api/debug/day/{date}` | Debug raw hourly data |
| `GET /api/admin/users` | List users |
| `POST /api/admin/reset-password` | Reset password |

## 🛡️ Security

- Set `SECRET_KEY` in production to keep Flask sessions valid across restarts. Without it, the app tries to reuse `.flask_secret` under `APP_HOME` (default `/tmp`). The database stores password hashes.
- Rate limiting on auth endpoints
- Admin endpoints protected by secret
- See [SECURITY.md](SECURITY.md) for vulnerability reporting

## 🤝 Contributing

Contributions are welcome! Here's how to get started:

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

### Development Guidelines

- Follow PEP 8 for Python code
- Add docstrings to new functions
- Update documentation for new features
- Test locally before submitting PRs

## 📁 Project Structure

```
gym-tracker/
├── app.py              # Flask application
├── database.py         # Storage selection and data access
├── docstore.py         # SQLite document store
├── routes/             # Authentication, workouts, analytics and administration
├── templates/
│   ├── dashboard.html  # Main dashboard
│   ├── calendar.html   # Workout calendar
│   └── index.html      # Legacy view
├── .github/workflows/
│   ├── deploy.yml      # Auto-deploy to Cloud Run
│   └── security-scan.yml # Security scanning
├── Dockerfile
├── requirements.txt
├── LICENSE
└── SECURITY.md
```

## 📱 PWA

Add to your phone's home screen:
- **Android**: Chrome → Menu → "Add to Home Screen"
- **iPhone**: Safari → Share → "Add to Home Screen"

## 📄 License

MIT License - see [LICENSE](LICENSE)

---

Made with 💪 for gym enthusiasts everywhere

