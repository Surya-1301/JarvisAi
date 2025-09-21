# Jarvis 2025

A modern AI assistant with two modes:

1. **Web App** (Flask): Chat interface with user management, multi-provider LLM support (GitHub Models/Copilot, Perplexity, Gemini), and comprehensive **file upload & processing capabilities**
2. **Desktop Assistant** (Eel): Local UI with hotword detection and OS automation

This README reflects the current codebase layout and how to run both modes.

## 🆕 File Upload & Processing Features

Jarvis now supports comprehensive file upload and text extraction capabilities:

- **📁 File Upload**: Drag & drop or browse to upload images, documents, and text files
- **🔍 OCR Processing**: Extract text from images using Tesseract OCR
- **📄 Document Parsing**: Process PDFs, Word documents, and various text formats
- **🔎 Smart Search**: Search through all uploaded content with intelligent snippets
- **👥 User Management**: Each user has their own file collection
- **🛡️ Admin Panel**: Comprehensive file management for administrators

**Supported formats**: Images (PNG, JPG, etc.), PDFs, Word docs, text files, code files, and more.

See [FILE_UPLOAD_GUIDE.md](FILE_UPLOAD_GUIDE.md) for detailed documentation.

<p align="center">
  <a href="https://jarvis-ai-ftti.onrender.com/">
    <img src="https://img.shields.io/badge/View Demo-0077B5?style=for-the-badge&logo=linkedin&logoColor=white"/>
  </a>
</p>

## Quick Start (Web App)

Prerequisites: Python 3.10+ recommended (Render uses 3.11), `pip`, and an API key for either GitHub Models, Perplexity, or Gemini.

### For File Upload Features
For full functionality including OCR and document processing, install system dependencies:
```bash
# Run the setup script (macOS/Linux)
./setup_file_upload.sh

# Or install manually:
# macOS: brew install tesseract
# Ubuntu: sudo apt-get install tesseract-ocr tesseract-ocr-eng
```

### Basic Setup
1) Create a virtual environment and install dependencies:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2) Create a `.env` file (choose ONE provider):
```bash
# Common
SECRET_KEY=change-me
PORT=5000

# Option A: GitHub Models via Azure AI Inference
LLM_PROVIDER=copilot
GITHUB_TOKEN=ghu_xxx   # or set COPILOT_TOKEN
COPILOT_MODEL=gpt-4o-mini
# Optional
# COPILOT_API_BASE=https://models.inference.ai.azure.com
# COPILOT_ALLOWED_MODELS=gpt-4o,gpt-4o-mini,o4-mini
# COPILOT_AUTH_SCHEME=bearer   # or api-key (some endpoints)

# Option B: Perplexity
# LLM_PROVIDER=perplexity
# PERPLEXITY_API_KEY=pplx-...

# Option C: Google Gemini  
# LLM_PROVIDER=gemini
# GEMINI_API_KEY=AIza...

# Seed an admin user on boot (optional - strongly recommended)
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your-strong-password
```

3) Run the web server:
```bash
python app.py
```
Open http://localhost:${PORT:-5000} in your browser.

Login at /login, or create an account at /signup. The admin user is created/updated from `ADMIN_USERNAME` and `ADMIN_PASSWORD` on startup.

## Endpoints

### Chat & AI
- **POST `/chat`**: Send message to AI (requires login)
	- Request JSON: `{ "message": "...", "model": "optional-model" }`
	- If no model is provided, the server uses env `COPILOT_MODEL`, `PERPLEXITY_MODEL`, or `GEMINI_MODEL`.

### File Upload & Processing 🆕
- **POST `/upload`**: Upload and process files (images, documents, text)
	- Multipart form data with 'file' field
	- Supports OCR for images, text extraction for documents
	- Returns extracted text preview and metadata
- **GET `/search-files?q=query`**: Search through uploaded file content
	- Full-text search across all extracted content
	- Returns relevant snippets and file metadata
- **GET `/my-files`**: List user's uploaded files
- **DELETE `/delete-file/<id>`**: Delete specific file

### Admin File Management
- **GET `/admin/files`**: Admin file management dashboard
- **GET `/admin/files?q=query&category=&user_id=`**: Search all files (admin)
- **GET `/admin/file-content/<id>`**: View extracted content (admin)
- **DELETE `/admin/delete-file/<id>`**: Delete any file (admin)

### Authentication
- **GET/POST `/login`**: User login
- **GET/POST `/signup`**: User registration  
- **POST `/logout`**: User logout

Note: `/chat` POST requires a logged-in session. Use the browser UI for interactive chat.

## Using GitHub Models (Copilot), Perplexity, or Gemini

This server supports multiple LLM providers. Select with `LLM_PROVIDER`.

**GitHub Copilot:**
	- Requires `GITHUB_TOKEN` (or `COPILOT_TOKEN`).
	- Endpoint is `https://models.inference.ai.azure.com` by default.
	- Optional `COPILOT_ALLOWED_MODELS=*` or a comma list to control UI model choices.
	- The server adapts `max_tokens` vs `max_completion_tokens` automatically for o3/o4 models.

**Perplexity:**
	- Requires `PERPLEXITY_API_KEY`.
	- Great for search-enhanced responses.

**Google Gemini:**
	- Requires `GEMINI_API_KEY`.
	- Latest Google AI models.

List available models:
```bash
curl http://localhost:${PORT:-5000}/models
```

## Project Structure

```
Jarvis-2025/
├── app.py                 # Flask web app (login, chat, admin)
├── run.py                 # Spawns local UI + hotword processes (desktop mode)
├── main.py                # Local Eel UI bootstrap (desktop mode)
├── backend/
│   ├── feature.py         # Hotword, YouTube, Copilot chat helper (desktop)
│   ├── command.py         # TTS/command utilities
│   ├── config.py          # Assistant name and constants
│   ├── helper.py          # Parsing helpers
│   └── auth/              # Face authentication (Eel UI)
├── templates/             # Flask templates (home, login, signup, admin)
├── static/                # Flask static assets
├── frontend/              # Eel local UI assets
├── render.yaml            # Render.com service definition (gunicorn app:app)
├── Procfile               # Heroku-style process file
├── requirements.txt       # Server dependencies
└── README.md
```

Important: The app uses an SQLite database `jarvis.db` in the project root (auto-created). If you have an older DB file under `backend/`, it will not be used by the Flask app.

## Local Desktop Assistant (Optional)

The desktop assistant uses Eel, hotword detection (Picovoice Porcupine), and OS automation. It needs extra packages that are not in `requirements.txt`.

Additional dependencies:
```bash
pip install eel pygame pvporcupine pyaudio pyautogui pywhatkit hugchat
```

macOS notes:

Run the desktop assistant:
```bash
python run.py
```
`run.py` starts the Eel UI and the hotword listener in separate processes.

## Deployment


### Render (recommended)

### Vercel (serverless)

Note: Serverless has cold starts and execution time limits; long requests may not be ideal.

### Netlify (frontend + proxy)

### Netlify-only backend (serverless)
	- File system is ephemeral; SQLite writes are not persistent between invocations. For production, use an external DB (e.g., Postgres, Supabase) and set `DB_PATH` accordingly or swap to a DB URL.
	- Function timeouts can affect long LLM calls; consider keeping Render/Vercel for backend if you see timeouts.

Environment on Render:

## Security Notes


## Troubleshooting


## Contributing


## Acknowledgments
