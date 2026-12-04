# RetinaXAI — Run & Deployment Guide

All commands below assume you are in the project root (`c:\Users\hp\Downloads\RetinaGrad`).

---

## 1. Quick Start (Already Set Up Locally)

If `venv` and `db.sqlite3` are already present, start the development server directly:

```powershell
.\venv\Scripts\python.exe manage.py runserver
```

- **App URL:** `http://127.0.0.1:8000/`
- **Admin Panel:** `http://127.0.0.1:8000/admin/`
- **Default Admin Login:** `admin` / `admin123`

---

## 2. Fresh Setup from Scratch

### Windows (PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies (CPU-only PyTorch wheel index)
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# 3. Create .env from template (optional for local dev)
Copy-Item .env.example .env

# 4. Run database migrations
python manage.py makemigrations
python manage.py migrate

# 5. Create an admin user (or use default admin / admin123)
python manage.py createsuperuser

# 6. Run Django system check and start server
python manage.py check
python manage.py runserver
```

### Linux / macOS

```bash
python3 -m venv venv
source venv/bin/activate
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
cp .env.example .env
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py check
python manage.py runserver
```

---

## 3. Optional Configuration (`.env` & Model Weights)

- **LLM Co-Pilot (`GROQ_API_KEY`):** Add your Groq API key in `.env` to enable `llama-3.3-70b-versatile` clinical summaries. If left blank, RetinaXAI uses its built-in bilingual offline fallback.
- **Email OTP (`EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD`):** Configure SMTP in `.env` to send real OTP emails. If `EMAIL_HOST_USER` is blank, OTPs print directly to the terminal console.
- **Trained Model Weights:** Place your trained APTOS ResNet50 checkpoint at `weights/aptos_resnet50.pth`. If absent, RetinaXAI initializes a 5-class ResNet50 fallback on CPU without crashing.

---

## 4. Common Management Commands

```powershell
# Verify project configuration
.\venv\Scripts\python.exe manage.py check

# Collect static files (for production / WhiteNoise)
.\venv\Scripts\python.exe manage.py collectstatic --noinput

# Run server on a custom port (e.g., 7860)
.\venv\Scripts\python.exe manage.py runserver 0.0.0.0:7860
```

---

## 5. Docker / Hugging Face Spaces

Build and run the production container locally on port `7860`:

```powershell
docker build -t retinaxai .
docker run -p 7860:7860 --env-file .env retinaxai
```

Then open `http://127.0.0.1:7860/`.
