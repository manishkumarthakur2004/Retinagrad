# RetinaXAI — Features, Architecture & Technical Documentation

> **Explainable AI for Diabetic Retinopathy Screening in Rural India**

---

## 1. Project Overview & Problem Statement

### What RetinaXAI Does
**RetinaXAI** is a lean, production-ready, monolithic full-stack clinical web application built with **Django 5.x** that enables primary health centre (PHC) workers and rural clinicians to screen retinal fundus photographs for **Diabetic Retinopathy (DR)** across 5 clinical severity grades (`0: No DR` through `4: Proliferative DR`).

### Why It Is Built for Rural Indian Healthcare
- **Severe Specialist Shortage:** Rural India faces an acute shortage of ophthalmologists and retina specialists, causing preventable vision loss from undiagnosed Diabetic Retinopathy.
- **Low-Resource Friendly:** Designed to run on CPU-only hardware (no GPU required), SQLite storage, and intermittent internet connectivity (built-in offline clinical triage fallback and console email fallback).
- **Language Accessibility:** Translates clinical AI outputs into a 4-point triage guide including **2 simple sentences in Hindi (Devanagari script)** so rural health workers can explain findings directly to patients.
- **Actionable Referrals:** Generates a one-click `@media print` **Rural Hospital Referral Slip** for urgent Grade 3–4 cases.

### Solving the "Black-Box AI" Trust Issue in Tele-Ophthalmology
Clinicians and patients are reluctant to trust opaque deep-learning predictions that output only a label or percentage. RetinaXAI solves this by pairing every ResNet50 classification with:
1. **Image Quality Gatekeeping:** Rejecting blurry/out-of-focus fundus captures before inference.
2. **Visual Explainability (Grad-CAM):** Highlighting the exact retinal regions (e.g., microaneurysms, hemorrhages, exudates) driving the prediction, plus an interactive `0%`–`100%` opacity overlay slider.
3. **Human-in-the-Loop Verification:** Explicit `doctor_verified` sign-off tracking in both the clinical result page and Django Admin.

---

## 2. Complete Tech Stack & Libraries Used (Why Each One Was Chosen)

| Technology / Library | Source | Exact Role in RetinaXAI | Why It Was Chosen |
| :--- | :--- | :--- | :--- |
| **Django (`>=5.0,<6.0`)** | `requirements.txt` | Core MVT web framework, ORM, session auth, CSRF protection, forms, and Admin panel | Rapid, secure, monolithic backend with built-in auth, ORM, and zero-boilerplate Admin |
| **Python 3.11 / 3.12** | `Dockerfile` / Local `venv` | Runtime language | Modern typing, performance, and full compatibility with PyTorch & Django 5 |
| **PyTorch (`torch`)** | `requirements.txt` (CPU wheel) | CPU-safe deep learning inference & gradient computation | Industry-standard tensor engine; CPU wheel avoids heavy CUDA bloat on rural/cloud CPUs |
| **Torchvision (`torchvision`)** | `requirements.txt` (CPU wheel) | `models.resnet50` architecture and `transforms` preprocessing pipeline | Provides clean `ResNet50` backbone and deterministic `224x224` ImageNet normalization |
| **`grad-cam` (`pytorch-grad-cam>=1.5.0`)** | `requirements.txt` | `GradCAM`, `ClassifierOutputTarget`, and `show_cam_on_image` heatmap generation | Clean, battle-tested Grad-CAM implementation hooking directly into `model.layer4[-1]` |
| **OpenCV (`opencv-python-headless>=4.9.0`)** | `requirements.txt` | Laplacian blur detection (`cv2.Laplacian`), image decoding, BGR/RGB conversion, resizing | Fast C++-backed computer vision without GUI/X11 dependencies in Docker |
| **Pillow (`>=10.0.0`)** | `requirements.txt` | Django `ImageField` validation and `transforms.ToPILImage()` interoperability | Required by Django `ImageField` and Torchvision transforms |
| **Groq SDK (`groq>=0.11.0`)** | `requirements.txt` | Calls `llama-3.3-70b-versatile` for 4-bullet English + Hindi clinical triage summaries | Ultra-low-latency LLM inference with simple Python SDK and clean exception fallback |
| **python-dotenv (`>=1.0.0`)** | `requirements.txt` | Loads `SECRET_KEY`, `GROQ_API_KEY`, `EMAIL_*`, and `DEBUG` from `.env` | Keeps secrets out of source control while supporting `.env.example` templates |
| **WhiteNoise (`>=6.6.0`)** | `requirements.txt` | `WhiteNoiseMiddleware` + `CompressedStaticFilesStorage` | Serves static assets directly from Gunicorn/Django without needing Nginx |
| **Gunicorn (`>=21.2.0`)** | `requirements.txt` | Production WSGI HTTP server (`0.0.0.0:7860`, 2 workers, 120s timeout) | Reliable multi-worker WSGI server for Docker / Hugging Face Spaces |
| **Bootstrap 5.3 & Icons (CDN)** | `templates/base.html` | Responsive medical-grade UI layout, cards, badges, tables, and forms | Zero-build frontend styling with clean clinical aesthetics |
| **Chart.js 4.4 (CDN)** | `templates/base.html` & `dashboard.html` | Interactive bar chart of DR Grade Distribution (`0`–`4`) | Lightweight, responsive data visualization directly from Django context JSON |
| **SQLite (`db.sqlite3`)** | `core/settings.py` | Relational database storing users, OTPs, patients, and screening records | Zero-configuration, file-based ACID database ideal for lean local/clinic deployments |

---

## 3. End-to-End System Architecture & Data Flow

```text
[1. Clinician Login / OTP Auth]
        │  (@login_required session auth)
        ▼
[2. Upload Fundus Scan + Patient Details]  ──► templates/screening/upload_scan.html
        │  (Select existing Patient or create new Patient)
        ▼
[3. Image Quality Gatekeeper]              ──► screening/forms.py (FundusUploadForm)
        │  cv2.Laplacian(gray, CV_64F).var() < 40.0  ──► Reject blurry image with error
        ▼ (Sharpness >= 40.0)
[4. Save Initial Record & Run AI Engine]   ──► screening/ai_engine.py
        ├──► Resize 224x224 + ImageNet Norm ──► ResNet50 (CPU) ──► Grade (0-4) + Softmax %
        ├──► GradCAM(layer4[-1])            ──► Heatmap Overlay saved to media/gradcam/
        └──► Groq llama-3.3-70b-versatile   ──► 4-Bullet EN + Hindi Summary (or offline fallback)
        │
        ▼
[5. Persist to SQLite (ScreeningRecord)]   ──► screening/models.py
        │
        ▼
[6. Result & Referral View]                ──► templates/screening/result.html
        ├──► Side-by-side Original vs Grad-CAM + 0%-100% Opacity Slider
        ├──► Doctor Verification Toggle (POST -> toggle_verify_view)
        └──► One-Click Print Referral Slip (@media print)
```

---

## 4. Feature-by-Feature Deep Dive (How Each Feature Works Internally)

### A. Authentication & 6-Digit Email OTP System (`models.py` + `views.py` + `forms.py`)
- **Registration (`register_view`):** Validates unique username/email and matching passwords via `RegisterForm`. Creates the `User` with `is_active=False` so unverified accounts cannot log in.
- **OTP Generation (`_send_otp_email`):** Generates a random 6-digit code (`100000`–`999999`), stores/updates it in `EmailOTP` (`OneToOneField` to `User`), and sends it via Django `send_mail`.
- **SMTP with Console Fallback (`core/settings.py`):** If `EMAIL_HOST_USER` is configured in `.env`, Django uses `smtp.EmailBackend`; if empty, it automatically falls back to `console.EmailBackend` so local testing never crashes.
- **Verification & Expiry (`verify_otp_view`):** Reads `pending_otp_user_id` from `request.session`, checks `EmailOTP.is_expired(minutes=15)` and exact 6-digit match, activates the user (`is_active=True`), and deletes the used `EmailOTP`.
- **Forgot / Reset Password (`forgot_password_view`, `reset_password_view`):** Sends a 6-digit OTP to the registered email, stores `reset_password_email` in session, verifies OTP, and updates the password via `user.set_password(...)`.

### B. Image Quality Gatekeeper (`screening/forms.py`)
- `FundusUploadForm.clean_fundus_image()` reads the uploaded file bytes into memory, resets the stream (`image_file.seek(0)`), and decodes the image with `cv2.imdecode(np_arr, cv2.IMREAD_COLOR)`.
- Converts the image to grayscale (`cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)`) and computes the variance of the Laplacian:
  ```python
  laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
  ```
- If `laplacian_var < 40.0` (`BLUR_LAPLACIAN_THRESHOLD`), Django raises a `forms.ValidationError` displaying the measured sharpness score and prompting the technician to recapture with better focus.

### C. 5-Stage Diabetic Retinopathy CNN Classifier (`screening/ai_engine.py`)
- **Lazy Singleton Model Loader (`get_resnet50_model`):** Initializes `torchvision.models.resnet50(weights=None)` with a 5-class linear head (`nn.Linear(model.fc.in_features, 5)`) on CPU (`torch.device("cpu")`).
- **Weights Handling:** Checks for `weights/aptos_resnet50.pth` (supporting raw `state_dict`, `"state_dict"`, or `"model_state_dict"` checkpoints). If absent, it cleanly uses the initialized 5-class fallback without crashing or attempting an internet download.
- **Preprocessing & Inference (`analyze_fundus_image`):** Converts BGR to RGB, resizes to `224x224`, normalizes with ImageNet statistics (`mean=[0.485, 0.456, 0.406]`, `std=[0.229, 0.224, 0.225]`), runs inference inside `torch.no_grad()`, and extracts `predicted_grade` (`argmax`) and `confidence_score` (`softmax * 100.0`).

### D. Explainable AI — Grad-CAM Heatmap & Interactive Opacity Slider (`ai_engine.py` + `result.html`)
- **Grad-CAM Generation:** Runs `GradCAM(model=model, target_layers=[model.layer4[-1]])` targeting `ClassifierOutputTarget(predicted_grade)` (with gradients enabled).
- **Overlay & Storage:** Blends the normalized `224x224` fundus image (`rgb_float`) with the Grad-CAM activation map using `show_cam_on_image(..., use_rgb=True)`, converts back to BGR, and writes the image to `media/gradcam/gradcam_<id>_<hex>.jpg`.
- **Interactive Opacity Slider (`templates/screening/result.html`):** Displays three panels—Original Fundus, Grad-CAM Heatmap, and an Interactive Overlay where the Grad-CAM `<img>` is positioned directly over the Original Fundus `<img>`. A JavaScript listener on `<input type="range" id="opacitySlider" min="0" max="100">` dynamically updates `overlay.style.opacity` from `0.00` to `1.00`.

### E. Bilingual LLM Clinical Co-Pilot with Offline Fallback (`screening/ai_engine.py`)
- `generate_clinical_summary(grade, confidence, patient)` checks `settings.GROQ_API_KEY`.
- **Online Mode:** Sends patient context (age, gender, diabetes duration, village/district) and AI prediction (grade + confidence) to Groq's `llama-3.3-70b-versatile` model (`temperature=0.3`, `max_tokens=400`), requesting 4 concise bullet points:
  1. **Clinical Meaning**
  2. **Referral Urgency**
  3. **Lifestyle Advice**
  4. **सरल हिंदी सलाह** (2 simple sentences in Hindi Devanagari script)
- **Offline Fallback (`_offline_fallback_summary`):** If `GROQ_API_KEY` is missing or any network/API error occurs, returns a pre-authored, clinically structured 4-bullet English + Hindi triage guide specific to Grades `0`–`4`.

### F. Clinical Dashboard, Analytics, Referral Slip & Doctor Verification
- **Dashboard (`dashboard_view` + `dashboard.html`):** Computes 3 KPI cards (`Total Screened`, `Urgent Referrals` where `predicted_grade >= 3`, and `Doctor Verified Cases`), passes `grade_counts_json` to **Chart.js** for a 5-bar DR distribution chart, and supports live search (`?q=`) across `patient_id`, `full_name`, and `village_district`.
- **Printable Referral Slip (`base.html` + `result.html`):** Uses CSS `@media print` (`.no-print` hides navbar, buttons, and slider; `.print-only` reveals the formal Rural Hospital Referral Header and Medical Officer signature block) triggered by `window.print()`.
- **Doctor Verification (`toggle_verify_view` + `admin.py`):** Clinicians can toggle `doctor_verified` via a CSRF-protected `POST` button on the result page, or filter/review records in Django Admin.

---

## 5. Database Schema & Models (`screening/models.py`)

| Model | Fields & Types | Relationships & Constraints |
| :--- | :--- | :--- |
| **`EmailOTP`** | `id` (BigAutoField), `otp` (CharField, max 6), `created_at` (DateTimeField, `auto_now=True`) | `user`: `OneToOneField(User, on_delete=CASCADE, related_name="email_otp")`. Helper `is_expired(minutes=15)`. |
| **`Patient`** | `patient_id` (CharField, max 32, **unique**), `full_name` (CharField, 150), `age` (PositiveSmallIntegerField), `gender` (CharField, choices `M/F/O`), `village_district` (CharField, 150), `diabetes_years` (PositiveSmallIntegerField), `created_at` (DateTimeField, `auto_now_add=True`) | `created_by`: `ForeignKey(User, on_delete=CASCADE, related_name="patients")`. Ordered by `-created_at`. |
| **`ScreeningRecord`** | `fundus_image` (`ImageField(upload_to="fundus/")`), `gradcam_image` (`ImageField(upload_to="gradcam/", blank=True)`), `predicted_grade` (IntegerField, choices `0..4`), `confidence_score` (FloatField), `ai_clinical_summary` (TextField), `doctor_verified` (BooleanField, default `False`), `screened_at` (DateTimeField, `auto_now_add=True`) | `patient`: `ForeignKey(Patient, on_delete=CASCADE, related_name="screenings")`. Property `is_urgent` (`predicted_grade >= 3`). Ordered by `-screened_at`. |

**DR Grade Choices (`ScreeningRecord.DR_GRADE_CHOICES`):**
- `0`: No DR
- `1`: Mild NPDR
- `2`: Moderate NPDR
- `3`: Severe NPDR *(Urgent Referral)*
- `4`: Proliferative DR *(Emergency Referral)*

---

## 6. URL Routing & Pages Map (`screening/urls.py` & `core/urls.py`)

| Route | URL Name | View | Template | Access / Permissions |
| :--- | :--- | :--- | :--- | :--- |
| `/` | `dashboard` | `dashboard_view` | `templates/screening/dashboard.html` | `@login_required` |
| `/upload/` | `upload_scan` | `upload_scan_view` | `templates/screening/upload_scan.html` | `@login_required` |
| `/result/<int:pk>/` | `screening_result` | `result_view` | `templates/screening/result.html` | `@login_required` |
| `/result/<int:pk>/verify/` | `toggle_verify` | `toggle_verify_view` | Redirects to `screening_result` | `@login_required`, `@require_POST` |
| `/auth/register/` | `register` | `register_view` | `templates/auth/register.html` | Public (redirects if logged in) |
| `/auth/verify-otp/` | `verify_otp` | `verify_otp_view` | `templates/auth/verify_otp.html` | Session `pending_otp_user_id` |
| `/auth/login/` | `login` | `login_view` | `templates/auth/login.html` | Public |
| `/auth/logout/` | `logout` | `logout_view` | Redirects to `login` | Any user |
| `/auth/forgot-password/` | `forgot_password` | `forgot_password_view` | `templates/auth/forgot_password.html` | Public |
| `/auth/reset-password/` | `reset_password` | `reset_password_view` | `templates/auth/forgot_password.html` | Session `reset_password_email` |
| `/admin/` | Django Admin | `admin.site.urls` | Built-in Django Admin | Staff / Superuser (`is_staff`) |
| `/media/<path>` | Media Serve | `django.views.static.serve` | N/A (serves uploaded images) | Enabled in `core/urls.py` |

---

## 7. Viva & Defense Quick-Reference Q&A

1. **Q: Why did you choose a monolithic Django MVT architecture instead of React + FastAPI?**
   **A:** For rural health clinics and lean deployments, a monolithic Django MVT app eliminates CORS/API-sync overhead, gives us built-in CSRF protection, session auth, ORM migrations, and a full Admin panel out of the box, and runs in a single lightweight container on Hugging Face Spaces.

2. **Q: How does RetinaXAI prevent garbage-in, garbage-out predictions on low-cost rural cameras?**
   **A:** `FundusUploadForm.clean_fundus_image()` in `screening/forms.py` computes the OpenCV Laplacian variance (`cv2.Laplacian(gray, cv2.CV_64F).var()`). Any image below `40.0` is rejected with a clear validation error before PyTorch inference ever runs.

3. **Q: Which layer does Grad-CAM target in ResNet50, and why?**
   **A:** It targets `model.layer4[-1]`, the final convolutional bottleneck block before global average pooling. This layer preserves spatial 2D feature maps while capturing high-level semantic features (microaneurysms, hemorrhages, neovascularization).

4. **Q: What happens if `weights/aptos_resnet50.pth` is not present?**
   **A:** `get_resnet50_model()` in `screening/ai_engine.py` logs a notice and cleanly initializes a 5-class `models.resnet50(weights=None)` fallback on CPU without crashing or attempting an external weight download.

5. **Q: What happens if the rural clinic has no internet or `GROQ_API_KEY` is missing?**
   **A:** `generate_clinical_summary()` catches missing keys or API exceptions and automatically returns `_offline_fallback_summary(grade, confidence)`—a clinically structured 4-bullet English + Hindi triage guide tailored to Grades `0`–`4`.

6. **Q: How does email OTP work locally without configuring an SMTP server?**
   **A:** In `core/settings.py`, if `EMAIL_HOST_USER` is empty in `.env`, Django automatically switches `EMAIL_BACKEND` to `console.EmailBackend`, printing the 6-digit OTP directly to the terminal so registration and password reset work seamlessly offline.

7. **Q: Why is `/media/` explicitly routed with `serve` in `core/urls.py`?**
   **A:** Django's `static()` helper only serves media files when `DEBUG=True`. Using `re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT})` ensures uploaded fundus and Grad-CAM images still render when deployed in Docker / Hugging Face Spaces with `DEBUG=False`, while `WhiteNoiseMiddleware` serves `/static/`.

8. **Q: How do you make the AI output actionable for an ophthalmologist at a district hospital?**
   **A:** `result.html` provides a side-by-side Original vs. Grad-CAM view, an interactive `0%`–`100%` opacity overlay slider for inspecting lesions, a `doctor_verified` sign-off toggle, and a `@media print` stylesheet that turns the page into a clean, printable **Rural Hospital Referral Slip**.
