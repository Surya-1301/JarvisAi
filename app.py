import os
import sqlite3
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_file
from dotenv import load_dotenv
import httpx
import traceback
import sys
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import uuid

# --- Perplexity & Gemini Integration ---
def perplexity_chat(message, model="sonar-pro"):
    """Call Perplexity's chat/completions endpoint with some resilience.

    The Perplexity API has changed over time; different deployments may expect
    different header names and payload shapes. Try a few common variants and
    return the first successful textual response. If all attempts fail, raise
    a clear runtime error including the last response body.
    """
    api_key = os.getenv("PERPLEXITY_API_KEY")
    if not api_key:
        raise RuntimeError("Perplexity API key not configured")

    url = "https://api.perplexity.ai/chat/completions"

    # Common header variations we've seen (Bearer vs x-api-key)
    header_variants = [
        {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        {"x-api-key": api_key, "Content-Type": "application/json"},
    ]

    # Try a few payload shapes: messages (chat-style), input/prompt, and query
    payload_variants = [
        {"model": model, "messages": [{"role": "user", "content": message}]},
        {"model": model, "input": message},
        {"model": model, "prompt": message},
        {"query": message, "model": model},
        {"prompt": message},
    ]

    last_response = None
    last_exception = None

    with httpx.Client(timeout=30) as client:
        for headers in header_variants:
            for payload in payload_variants:
                try:
                    resp = client.post(url, headers=headers, json=payload)
                except Exception as e:
                    last_exception = e
                    continue

                last_response = resp
                if resp.status_code >= 400:
                    # If unauthorized, return early with a clear message
                    if resp.status_code in (401, 403):
                        # Try to extract JSON body if present, otherwise use text
                        body_text = None
                        try:
                            body_text = resp.json()
                        except Exception:
                            body_text = resp.text
                        raise RuntimeError(f"Perplexity API returned {resp.status_code} (unauthorized). Check PERPLEXITY_API_KEY and permissions. Response: {body_text}")
                    # otherwise try next payload/header combination
                    continue

                # Successful HTTP response; try to extract a sensible text field
                try:
                    data = resp.json()
                except Exception:
                    return resp.text

                # Common response shapes: choices[].message.content, text, answer, result
                extractors = [
                    lambda d: d.get("choices", [{}])[0].get("message", {}).get("content"),
                    lambda d: d.get("choices", [{}])[0].get("text"),
                    lambda d: d.get("answer"),
                    lambda d: d.get("text"),
                    lambda d: d.get("result"),
                    lambda d: d.get("content"),
                ]

                for fn in extractors:
                    try:
                        val = fn(data)
                        if val:
                            return val
                    except Exception:
                        continue

                # Fallback to returning full JSON as string
                return resp.text

    # If we reach here, all attempts failed
    if last_response is not None:
        body = None
        try:
            body = last_response.json()
        except Exception:
            body = last_response.text
        raise RuntimeError(f"Perplexity API request failed (status={last_response.status_code}): {body}")
    elif last_exception is not None:
        raise RuntimeError(f"Perplexity API request failed: {last_exception}")
    else:
        raise RuntimeError("Perplexity API request failed for unknown reasons")

def gemini_chat(message):
    api_key = os.getenv("GEMINI_API_KEY")
    url = f"https://generativelanguage.googleapis.com/v1/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [
            {"parts": [{"text": message}]}
        ]
    }
    with httpx.Client(timeout=30) as client:
        response = client.post(url, json=payload)
    response.raise_for_status()
    return response.json()["candidates"][0]["content"]["parts"][0]["text"]

# --- File Processing Import ---
try:
    from backend.file_processor import FileProcessor, FileDatabase
    file_processor = FileProcessor()
    file_db = FileDatabase()
except ImportError as e:
    print(f"Warning: File processing disabled - {e}")
    file_processor = None
    file_db = None

# Load environment variables
load_dotenv()

# Print key runtime info (without leaking secrets)
print("=== Runtime Info ===")
print("Working Dir:", os.getcwd())
print("Python:", sys.version.split(" ")[0])

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")

# File upload configuration
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'uploads'


def init_db():
    try:
        db_path = os.getenv("DB_PATH", "jarvis.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Try to add is_admin column if missing
        try:
            cur.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
            conn.commit()
        except Exception:
            pass
        conn.commit()
    except Exception as e:
        print("DB init error:", e)
    finally:
        try:
            conn.close()
        except Exception:
            pass


init_db()
def ensure_admin_user():
    try:
        uname = os.getenv("ADMIN_USERNAME", "admin")
        pwd = os.getenv("ADMIN_PASSWORD", "Rebel_0102")
        if not uname or not pwd:
            return
        db_path = os.getenv("DB_PATH", "jarvis.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute('SELECT id FROM users WHERE username = ?', (uname,))
        row = cur.fetchone()
        pwd_hash = generate_password_hash(pwd)
        if row:
            cur.execute('UPDATE users SET password_hash = ?, is_admin = 1 WHERE id = ?', (pwd_hash, row[0]))
        else:
            cur.execute('INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 1)', (uname, pwd_hash))
        conn.commit()
    except Exception as e:
        print('Admin seed error:', e)
    finally:
        try:
            conn.close()
        except Exception:
            pass

ensure_admin_user()

# Provider selection and configuration
provider = os.getenv("LLM_PROVIDER")
if provider:
    provider = provider.lower()
model_name = os.getenv("MODEL_NAME")  # optional override
allowed_models_env = os.getenv("COPILOT_ALLOWED_MODELS")  # comma-separated or '*'

# Ensure Copilot API base and token vars exist to avoid NameErrors when provider
# is inferred at request time (we'll still validate presence when making requests).
copilot_api_base = os.getenv('COPILOT_API_BASE', os.getenv('COPILOT_API_BASE_URL', ''))
copilot_token = os.getenv('GITHUB_TOKEN') or os.getenv('COPILOT_TOKEN')

print("\n=== LLM Provider Configuration ===")
print("Provider:", provider or "Not configured")

if provider == "copilot":
    # GitHub Models via Azure AI Inference (GitHub Copilot compatible)
    # Use direct HTTP calls; endpoint typically doesn't include `/v1` and uses Bearer token.
    copilot_token = os.getenv("GITHUB_TOKEN") or os.getenv("COPILOT_TOKEN")
    copilot_api_base = os.getenv("COPILOT_API_BASE", "https://models.inference.ai.azure.com")
    # No default model: require explicit selection per request or via env var
    effective_model = model_name or os.getenv("COPILOT_MODEL")
    print("Using Copilot (GitHub Models)")
    print("API key present:", bool(copilot_token))
    print("API base:", copilot_api_base)
    # Build allowed models list for UI population — restrict to the Copilot-supported set
    # Use the exact Copilot model display names requested by the user
    default_model_list = [
        "GPT-4o (Most Capable)",
        "GPT-4o Mini (Fast & Efficient)",
        "GPT-5 (Most Capable)",
        "GPT-5 Mini (Fast & Efficient)",
        "O1 Preview (Reasoning)",
        "O1 Mini (Reasoning)",
        "Llama 3.1 405B",
        "Mistral Large",
        "Phi-3 Mini",
        "Phi-3 Small",
        "Phi-3 Medium",
    ]
    if allowed_models_env:
        if allowed_models_env.strip() == "*":
            allowed_models = default_model_list
        else:
            allowed_models = [m.strip() for m in allowed_models_env.split(",") if m.strip()]
    else:
        allowed_models = default_model_list
elif provider == "perplexity":
    # Perplexity platform
    perplexity_api_key = os.getenv("PERPLEXITY_API_KEY")
    effective_model = model_name or "sonar-pro"  # Default Perplexity model
    print("Using Perplexity")
    print("API key present:", bool(perplexity_api_key))
    allowed_models = ["sonar-pro", "sonar", "sonar-reasoning", "sonar-deep-research"]
else:
    # No provider configured — provide a concise professional help message
    provider_help = (
        "No LLM provider configured. Chat features are disabled until you set an LLM provider. "
        "To enable chat, set the environment variable `LLM_PROVIDER` to one of: `copilot`, `perplexity`, or `gemini` "
        "and configure the corresponding API key (e.g. `GITHUB_TOKEN`, `PERPLEXITY_API_KEY`, or `GEMINI_API_KEY`). "
        "After updating environment variables, restart the application."
    )
    print(provider_help)
    effective_model = None
    allowed_models = []

@app.route('/')
def home():
    return render_template('home.html')

# -------- File Upload & Processing Endpoints --------

@app.route('/upload', methods=['POST', 'OPTIONS'])
def upload_file():
    if request.method == 'OPTIONS':
        return ('', 204)
    
    try:
        # Check if user is logged in
        if not session.get('user_id'):
            return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
        
        # Check if file processing is available
        if not file_processor or not file_db:
            return jsonify({'status': 'error', 'error': 'File processing not available'}), 503
        
        # Check if file was uploaded
        if 'file' not in request.files:
            return jsonify({'status': 'error', 'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'status': 'error', 'error': 'No file selected'}), 400
        
        # Validate file
        is_allowed, category = file_processor.allowed_file(file.filename)
        if not is_allowed:
            allowed_extensions = []
            for ext_list in file_processor.ALLOWED_EXTENSIONS.values():
                allowed_extensions.extend(ext_list)
            return jsonify({
                'status': 'error', 
                'error': f'File type not allowed. Supported types: {", ".join(allowed_extensions)}'
            }), 400
        
        # Generate secure filename
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        
        # Determine subdirectory based on category
        file_dir = os.path.join(app.config['UPLOAD_FOLDER'], category)
        os.makedirs(file_dir, exist_ok=True)
        file_path = os.path.join(file_dir, unique_filename)
        
        # Save file
        file.save(file_path)
        
        # Process file
        try:
            result = file_processor.process_file(file_path, filename, session['user_id'])
            
            # Save to database
            file_id = file_db.save_file_record(result)
            
            response_data = {
                'status': 'success',
                'message': 'File uploaded and processed successfully',
                'file_id': file_id,
                'filename': filename,
                'category': category,
                'extracted_text_length': len(result.get('extracted_text', '')),
                'extraction_method': result.get('extraction_method', '')
            }
            
            # Include preview of extracted text if available
            extracted_text = result.get('extracted_text', '')
            if extracted_text:
                preview_length = 200
                response_data['text_preview'] = extracted_text[:preview_length] + \
                    ('...' if len(extracted_text) > preview_length else '')
            
            return jsonify(response_data)
            
        except Exception as e:
            # Clean up file on processing error
            if os.path.exists(file_path):
                os.remove(file_path)
            raise e
            
    except Exception as e:
        error_msg = f"Upload error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.route('/search-files', methods=['GET', 'OPTIONS'])
def search_files():
    if request.method == 'OPTIONS':
        return ('', 204)
    
    try:
        # Check if user is logged in
        if not session.get('user_id'):
            return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
        
        # Check if file processing is available
        if not file_db:
            return jsonify({'status': 'error', 'error': 'File search not available'}), 503
        
        # Get search query
        query = request.args.get('q', '').strip()
        if not query:
            return jsonify({'status': 'error', 'error': 'Search query required'}), 400
        
        # Search files
        results = file_db.search_files(query, session['user_id'])
        
        return jsonify({
            'status': 'success',
            'query': query,
            'results': results,
            'count': len(results)
        })
        
    except Exception as e:
        error_msg = f"Search error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.route('/my-files', methods=['GET', 'OPTIONS'])
def my_files():
    if request.method == 'OPTIONS':
        return ('', 204)
    
    try:
        # Check if user is logged in
        if not session.get('user_id'):
            return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
        
        # Check if file processing is available
        if not file_db:
            return jsonify({'status': 'error', 'error': 'File listing not available'}), 503
        
        # Get user files
        files = file_db.get_user_files(session['user_id'])
        
        return jsonify({
            'status': 'success',
            'files': files,
            'count': len(files)
        })
        
    except Exception as e:
        error_msg = f"File listing error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.route('/delete-file/<int:file_id>', methods=['DELETE', 'OPTIONS'])
def delete_file(file_id):
    if request.method == 'OPTIONS':
        return ('', 204)
    
    try:
        # Check if user is logged in
        if not session.get('user_id'):
            return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
        
        # Check if file processing is available
        if not file_db:
            return jsonify({'status': 'error', 'error': 'File deletion not available'}), 503
        
        # Delete file
        success = file_db.delete_file(file_id, session['user_id'])
        
        if success:
            return jsonify({'status': 'success', 'message': 'File deleted successfully'})
        else:
            return jsonify({'status': 'error', 'error': 'File not found or access denied'}), 404
        
    except Exception as e:
        error_msg = f"File deletion error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    return response

@app.route('/chat', methods=['GET', 'POST', 'OPTIONS'])
def chat():
    if request.method == 'GET':
        if not session.get('user_id'):
            return redirect(url_for('login_page'))
        return render_template('index.html')
    if request.method == 'OPTIONS':
        return ('', 204)
    try:
        if not session.get('user_id'):
            return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
        data = request.json
        user_message = data.get('message', '')
        requested_model = data.get('model') if isinstance(data, dict) else None
        
        # Note: If `LLM_PROVIDER` is not set, we'll attempt to infer the provider
        # from the selected model below. Do not block here.

        print(f"\n=== Processing Message ===")
        print(f"Message: {user_message}")
        # Use a local active_provider so we can infer provider from model
        # without creating an unbound local when assigning later.
        active_provider = provider
        # Model selection: request override > env
        selected_model = requested_model or effective_model
        if not selected_model:
            return jsonify({
                'error': 'No model selected. Please choose a model before sending.',
                'allowed_models': allowed_models if active_provider == 'copilot' else None,
                'status': 'error'
            }), 400
        # Only enforce allowed_models if we have a non-empty allowed_models list
        if active_provider == "copilot" and allowed_models_env and allowed_models_env.strip() != "*" and allowed_models:
            if selected_model not in allowed_models:
                return jsonify({
                    'error': f"Model '{selected_model}' not in allowed set.",
                    'allowed_models': allowed_models,
                    'status': 'error'
                }), 400
        print(f"Provider: {active_provider} | Model: {selected_model}")

        # Map known models to their providers to catch mismatches early
        # Use lists for deterministic ordering and easier JSON serialization
        all_models = {
            "copilot": [
                "GPT-4o (Most Capable)",
                "GPT-4o Mini (Fast & Efficient)",
                "GPT-5 (Most Capable)",
                "GPT-5 Mini (Fast & Efficient)",
                "O1 Preview (Reasoning)",
                "O1 Mini (Reasoning)",
                "Llama 3.1 405B",
                "Mistral Large",
                "Phi-3 Mini",
                "Phi-3 Small",
                "Phi-3 Medium",
            ],
            "perplexity": [
               "Sonar Pro (Best for Search)",
                "Sonar (Standard)",
                "Sonar Reasoning",
                "Sonar Deep Research"
            ],
            "gemini": [
               "Gemini 2.0 Flash (Latest)",
                "Gemini 1.5 Pro",
                "Gemini 1.5 Flash",
                "Gemini 1.0 Pro"
            ]
        }

        # Build maps: display name -> provider, and display name -> API id
        model_provider_map = {}
        model_name_to_id = {}

        # Copilot display -> API id mapping (ids used when calling Copilot endpoints)
        copilot_name_to_id = {
            "GPT-4o (Most Capable)": "gpt-4o",
            "GPT-4o Mini (Fast & Efficient)": "gpt-4o-mini",
            "GPT-5 (Most Capable)": "gpt-5",
            "GPT-5 Mini (Fast & Efficient)": "gpt-5-mini",
            "O1 Preview (Reasoning)": "o1-preview",
            "O1 Mini (Reasoning)": "o1-mini",
            "Llama 3.1 405B": "Llama-3.1-405B-Instruct",
            "Mistral Large": "Mistral-large",
            "Phi-3 Mini": "Phi-3-mini-4k-instruct",
            "Phi-3 Small": "Phi-3-small-8k-instruct",
            "Phi-3 Medium": "Phi-3-medium-4k-instruct",
        }

        perplexity_name_to_id = {
            "Sonar Pro (Best for Search)": "sonar-pro",
            "Sonar (Standard)": "sonar",
            "Sonar Reasoning": "sonar-reasoning",
            "Sonar Deep Research": "sonar-deep-research",
        }

        gemini_name_to_id = {
            "Gemini 2.0 Flash (Latest)": "gemini-2.0-flash",
            "Gemini 1.5 Pro": "gemini-1.5-pro",
            "Gemini 1.5 Flash": "gemini-1.5-flash",
            "Gemini 1.0 Pro": "gemini-1.0-pro",
        }

        for m in all_models.get('copilot', []):
            model_provider_map[m] = 'copilot'
            if m in copilot_name_to_id:
                model_name_to_id[m] = copilot_name_to_id[m]
        for m in all_models.get('perplexity', []):
            model_provider_map[m] = 'perplexity'
            if m in perplexity_name_to_id:
                model_name_to_id[m] = perplexity_name_to_id[m]
        for m in all_models.get('gemini', []):
            model_provider_map[m] = 'gemini'
            if m in gemini_name_to_id:
                model_name_to_id[m] = gemini_name_to_id[m]

        # If selected_model maps to a provider but no provider is set, infer it
        mapped = model_provider_map.get(selected_model)
        if mapped and not active_provider:
            active_provider = mapped

        # If selected_model is clearly associated with a different provider, reject
        if mapped and active_provider and mapped != active_provider:
            return jsonify({
                'status': 'error',
                'error': f"Model '{selected_model}' belongs to provider '{mapped}', but current provider is '{active_provider}'. Select a matching model or change provider."
            }), 400

        # Get response from selected provider or model
        try:
            # Perplexity provider
            if active_provider == "perplexity":
                # ensure API key present
                if not os.getenv('PERPLEXITY_API_KEY'):
                    return jsonify({'status': 'error', 'error': 'Perplexity API key not configured.'}), 500
                # map display name to API id if available
                model_id = model_name_to_id.get(selected_model, selected_model)
                content = perplexity_chat(user_message, model_id)
                return jsonify({"response": content, "status": "success"})
            # Gemini models (when used with other providers)
            elif selected_model in ["gemini-2.5-flash", "gemini-2.5-pro"] or selected_model.startswith("gemini-") or active_provider == 'gemini':
                if not os.getenv('GEMINI_API_KEY'):
                    return jsonify({'status': 'error', 'error': 'Gemini API key not configured.'}), 500
                content = gemini_chat(user_message)
                return jsonify({"response": content, "status": "success"})
            # Copilot models
            elif active_provider == "copilot":
                # Use the canonical all_models mapping to determine what Copilot supports
                copilot_supported = list(all_models.get('copilot', []))
                # Fallback: if allowed_models was explicitly provided via env, intersect
                if allowed_models:
                    # Keep only models that are known Copilot models
                    copilot_supported = [m for m in allowed_models if m in copilot_supported]
                if selected_model not in copilot_supported:
                    return jsonify({
                        'error': f"Model '{selected_model}' is not supported by Copilot.",
                        'allowed_models': copilot_supported,
                        'status': 'error'
                    }), 400
                token = (os.getenv('GITHUB_TOKEN') or os.getenv('COPILOT_TOKEN'))
                if not token:
                    return jsonify({'status': 'error', 'error': 'Copilot token not configured. Set GITHUB_TOKEN or COPILOT_TOKEN.'}), 500

                url_base = (os.getenv('COPILOT_API_BASE') or os.getenv('COPILOT_API_BASE_URL') or '').rstrip('/')
                # If no API base is configured, instruct the user to set it instead of building invalid URLs
                if not url_base:
                    return jsonify({
                        'status': 'error',
                        'error': "Copilot API base not configured. Set the environment variable `COPILOT_API_BASE` to your inference host (include scheme, e.g. 'https://models.inference.ai.azure.com')."
                    }), 500

                # Use API model id when calling Copilot endpoints
                api_model_id = model_name_to_id.get(selected_model, selected_model)

                # Try several endpoint patterns to handle GitHub/Azure/Inference endpoints
                url_variants = [
                    f"{url_base}/chat/completions",
                    f"{url_base}/v1/chat/completions",
                    f"{url_base}/v1/models/{api_model_id}:predict",
                ]
                auth_scheme = os.getenv('COPILOT_AUTH_SCHEME', 'bearer').lower()
                if auth_scheme == 'api-key':
                    headers = {"api-key": token, "Content-Type": "application/json"}
                else:
                    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

                base_payload = {
                    "model": api_model_id,
                    "messages": [
                        {"role": "system", "content": "You are Jarvis, a helpful AI assistant."},
                        {"role": "user", "content": user_message},
                    ],
                    "temperature": 0.7,
                }
                token_param = os.getenv('COPILOT_TOKEN_PARAM')
                if not token_param:
                    sml = api_model_id.lower()
                    token_param = 'max_completion_tokens' if (sml.startswith('o3') or sml.startswith('o4')) else 'max_tokens'

                def build_payload(tp):
                    p = dict(base_payload)
                    p[tp] = 512
                    return p

                last_err = None
                last_resp = None
                with httpx.Client(timeout=60) as client:
                    for try_url in url_variants:
                        try:
                            r = client.post(try_url, headers=headers, json=build_payload(token_param))
                        except Exception as e:
                            last_err = e
                            continue

                        last_resp = r
                        # If bad status, attempt token_param swap for common error messages
                        if r.status_code == 400 and 'max_tokens' in r.text and token_param == 'max_tokens':
                            r = client.post(try_url, headers=headers, json=build_payload('max_completion_tokens'))
                        elif r.status_code == 400 and 'max_completion_tokens' in r.text and token_param == 'max_completion_tokens':
                            r = client.post(try_url, headers=headers, json=build_payload('max_tokens'))

                        # If successful-ish, break and use this response
                        if r.status_code < 400:
                            last_resp = r
                            break

                if last_resp is None:
                    if last_err:
                        raise RuntimeError(f"Copilot request failed: {last_err}")
                    else:
                        raise RuntimeError("Copilot request failed: no response")

                if last_resp.status_code >= 400:
                    # Return the response text to help debugging (may contain HTML from gateways)
                    body_text = None
                    try:
                        body_text = last_resp.json()
                    except Exception:
                        body_text = last_resp.text

                    # Handle rate limit from Copilot gracefully: return 429 with retry info
                    if last_resp.status_code == 429:
                        retry_after = None
                        # Prefer Retry-After header if present
                        try:
                            ra = last_resp.headers.get('Retry-After')
                            if ra:
                                retry_after = int(ra)
                        except Exception:
                            retry_after = None

                        # Fallback: try to extract seconds from message text
                        if retry_after is None and isinstance(body_text, (str,)):
                            import re
                            m = re.search(r'wait (\d+) seconds', body_text)
                            if m:
                                try:
                                    retry_after = int(m.group(1))
                                except Exception:
                                    retry_after = None

                        return jsonify({
                            'status': 'error',
                            'error': 'Copilot rate limit reached. Please retry after a short delay.',
                            'copilot_status': body_text,
                            'retry_after': retry_after
                        }), 429

                    # For other errors, raise to be handled by outer handler
                    raise RuntimeError(f"Copilot API error {last_resp.status_code}: {body_text}")

                # Try to parse known response shapes robustly
                try:
                    data = last_resp.json()
                except Exception:
                    return jsonify({"response": last_resp.text, "status": "success"})

                # Common shapes: choices[].message.content, choices[].text, output_text, result
                content = None
                try:
                    content = data.get('choices', [{}])[0].get('message', {}).get('content')
                except Exception:
                    content = None
                if not content:
                    try:
                        content = data.get('choices', [{}])[0].get('text')
                    except Exception:
                        pass
                if not content:
                    content = data.get('output') or data.get('result') or data.get('text') or data.get('answer')

                if not content:
                    # As a last resort, return the whole JSON body as string
                    return jsonify({"response": str(data), "status": "success"})

                return jsonify({"response": content, "status": "success"})
        # Error handling
        except RuntimeError as e:
            # Surface friendly error messages for known runtime issues
            msg = str(e)
            print("Provider Runtime Error:", msg)
            if 'Perplexity API returned' in msg or 'Perplexity API request failed' in msg:
                return jsonify({'status': 'error', 'error': msg, 'hint': 'Check PERPLEXITY_API_KEY environment variable.'}), 502
            return jsonify({'status': 'error', 'error': msg}), 500
        except Exception as e:
            print("Unexpected Error:", str(e))
            raise
            
    except Exception as e:
        error_msg = f"Error: {str(e)}\n{traceback.format_exc()}"
        print(error_msg, file=sys.stderr)  # Print to stderr for better visibility in logs
        return jsonify({
            'error': str(e),
            'status': 'error'
        }), 500

@app.route('/models', methods=['GET', 'OPTIONS'])
def models():
    if request.method == 'OPTIONS':
        return ('', 204)
    # Comprehensive model list organized by provider
    # Return the exact display names requested by the user for each provider
    all_models = {
        "copilot": [
            "GPT-4o (Most Capable)",
            "GPT-4o Mini (Fast & Efficient)",
            "GPT-5 (Most Capable)",
            "GPT-5 Mini (Fast & Efficient)",
            "O1 Preview (Reasoning)",
            "O1 Mini (Reasoning)",
            "Llama 3.1 405B",
            "Mistral Large",
            "Phi-3 Mini",
            "Phi-3 Small",
            "Phi-3 Medium",
        ],
        "perplexity": [
            "Sonar Pro (Best for Search)",
            "Sonar (Standard)",
            "Sonar Reasoning",
            "Sonar Deep Research"
        ],
        "gemini": [
            "Gemini 2.0 Flash (Latest)",
            "Gemini 1.5 Pro",
            "Gemini 1.5 Flash",
            "Gemini 1.0 Pro"
        ]
    }
    
    # Get current provider's models
    # Return the full list of models (show all models)
    # Provide a short, friendly help message when provider is not configured
    help_msg = None
    try:
        help_msg = provider_help
    except NameError:
        help_msg = None

    return jsonify({
        'provider': provider,
        'show_all_models': True,
        'all_available_models': all_models,
        'allowed_models': allowed_models if provider == 'copilot' else None,
        'note': 'Showing all models (no filtering).',
        'total_models': sum(len(models) for models in all_models.values()),
        'provider_help': help_msg
    })

@app.route('/login', methods=['GET', 'POST'])
def login_page():
    if request.method == 'GET':
        return render_template('login.html')
    # POST
    username = (request.form.get('username') or '').strip()
    password = request.form.get('password') or ''
    if not username or not password:
        return render_template('login.html', error='Username and password are required.')
    try:
        conn = sqlite3.connect('jarvis.db')
        cur = conn.cursor()
        cur.execute('SELECT id, password_hash, COALESCE(is_admin, 0) FROM users WHERE username = ?', (username,))
        row = cur.fetchone()
    finally:
        conn.close()
    if not row or not check_password_hash(row[1], password):
        return render_template('login.html', error='Invalid username or password.')
    session['user_id'] = row[0]
    session['username'] = username
    session['is_admin'] = bool(row[2])
    return redirect(url_for('chat'))

@app.route('/signup', methods=['GET', 'POST'])
def signup_page():
    if request.method == 'GET':
        return render_template('signup.html')
    # POST
    username = (request.form.get('username') or '').strip()
    password = request.form.get('password') or ''
    confirm = request.form.get('confirm') or ''
    if not username or not password:
        return render_template('signup.html', error='Username and password are required.')
    if password != confirm:
        return render_template('signup.html', error='Passwords do not match.')
    try:
        conn = sqlite3.connect('jarvis.db')
        cur = conn.cursor()
        is_admin = 1 if username.lower() == 'admin' else 0
        cur.execute('INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)', (username, generate_password_hash(password), is_admin))
        conn.commit()
        cur.execute('SELECT id FROM users WHERE username = ?', (username,))
        user = cur.fetchone()
    except sqlite3.IntegrityError:
        return render_template('signup.html', error='Username already exists.')
    finally:
        conn.close()
    session['user_id'] = user[0]
    session['username'] = username
    session['is_admin'] = bool(is_admin)
    return redirect(url_for('chat'))

@app.route('/logout', methods=['POST', 'GET'])
def logout():
    session.clear()
    return redirect(url_for('home'))

# -------- Admin Dashboard --------
def _ensure_admin():
    if not session.get('user_id'):
        return redirect(url_for('login_page'))
    if not session.get('is_admin'):
        return redirect(url_for('home'))
    return None

@app.route('/admin')
def admin_root():
    guard = _ensure_admin()
    if guard:
        return guard
    return redirect(url_for('admin_files'))

@app.route('/admin/users')
def admin_users():
    guard = _ensure_admin()
    if guard:
        return guard
    db_path = os.getenv("DB_PATH", "jarvis.db")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('SELECT id, username, COALESCE(is_admin,0), created_at FROM users ORDER BY id ASC')
    users = [
        { 'id': r[0], 'username': r[1], 'is_admin': bool(r[2]), 'created_at': r[3] }
        for r in cur.fetchall()
    ]
    conn.close()
    return render_template('admin_users.html', users=users)

@app.route('/admin/files')
def admin_files():
    guard = _ensure_admin()
    if guard:
        return guard
    
    try:
        # Check if file processing is available
        if not file_db:
            return render_template('admin_files.html', 
                                   total_files=0, total_size_mb=0, unique_users=0, files_today=0, users=[],
                                   error='File processing not available')
        
        # Get statistics
        db_path = os.getenv("DB_PATH", "jarvis.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        # Basic stats
        cur.execute('SELECT COUNT(*), COALESCE(SUM(file_size), 0) FROM uploaded_files')
        total_files, total_size = cur.fetchone()
        total_size_mb = round(total_size / (1024 * 1024), 2) if total_size else 0
        
        cur.execute('SELECT COUNT(DISTINCT user_id) FROM uploaded_files')
        unique_users = cur.fetchone()[0]
        
        cur.execute('SELECT COUNT(*) FROM uploaded_files WHERE DATE(uploaded_at) = DATE("now")')
        files_today = cur.fetchone()[0]
        
        # Get all users for filter
        cur.execute('SELECT id, username FROM users ORDER BY username')
        users = [{'id': r[0], 'username': r[1]} for r in cur.fetchall()]
        
        conn.close()
        
        return render_template('admin_files.html',
                               total_files=total_files,
                               total_size_mb=total_size_mb,
                               unique_users=unique_users,
                               files_today=files_today,
                               users=users)
        
    except Exception as e:
        print(f"Admin files error: {e}")
        return render_template('admin_files.html', 
                               total_files=0, total_size_mb=0, unique_users=0, files_today=0, users=[],
                               error='Database error')

@app.route('/admin/files', methods=['GET'])
def admin_files_api():
    guard = _ensure_admin()
    if guard:
        return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
    
    try:
        # Check if file processing is available
        if not file_db:
            return jsonify({'status': 'error', 'error': 'File processing not available'}), 503
        
        # Get query parameters
        query = request.args.get('q', '').strip()
        category = request.args.get('category', '').strip()
        user_id = request.args.get('user_id', '').strip()
        limit = int(request.args.get('limit', 100))
        
        # Build SQL query
        db_path = os.getenv("DB_PATH", "jarvis.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        sql = '''
            SELECT f.id, f.filename, f.category, f.file_size, f.extraction_method, 
                   f.uploaded_at, u.username, f.extracted_text
            FROM uploaded_files f
            LEFT JOIN users u ON f.user_id = u.id
            WHERE 1=1
        '''
        params = []
        
        if query:
            sql += ' AND (f.filename LIKE ? OR f.extracted_text LIKE ?)'
            search_query = f'%{query}%'
            params.extend([search_query, search_query])
        
        if category:
            sql += ' AND f.category = ?'
            params.append(category)
        
        if user_id:
            sql += ' AND f.user_id = ?'
            params.append(int(user_id))
        
        sql += ' ORDER BY f.uploaded_at DESC LIMIT ?'
        params.append(limit)
        
        cur.execute(sql, params)
        rows = cur.fetchall()
        
        files = []
        for row in rows:
            files.append({
                'id': row[0],
                'filename': row[1],
                'category': row[2],
                'file_size': row[3],
                'extraction_method': row[4],
                'uploaded_at': row[5],
                'username': row[6]
            })
        
        conn.close()
        
        return jsonify({'status': 'success', 'files': files})
        
    except Exception as e:
        error_msg = f"Admin files API error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.route('/admin/file-content/<int:file_id>')
def admin_file_content(file_id):
    guard = _ensure_admin()
    if guard:
        return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
    
    try:
        # Check if file processing is available
        if not file_db:
            return jsonify({'status': 'error', 'error': 'File processing not available'}), 503
        
        # Get file content
        db_path = os.getenv("DB_PATH", "jarvis.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        cur.execute('''
            SELECT filename, category, file_size, extraction_method, extracted_text
            FROM uploaded_files 
            WHERE id = ?
        ''', (file_id,))
        
        row = cur.fetchone()
        conn.close()
        
        if not row:
            return jsonify({'status': 'error', 'error': 'File not found'}), 404
        
        return jsonify({
            'status': 'success',
            'filename': row[0],
            'category': row[1],
            'file_size': row[2],
            'extraction_method': row[3],
            'extracted_text': row[4]
        })
        
    except Exception as e:
        error_msg = f"Admin file content error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.route('/admin/delete-file/<int:file_id>', methods=['DELETE'])
def admin_delete_file(file_id):
    guard = _ensure_admin()
    if guard:
        return jsonify({'status': 'error', 'error': 'Unauthorized'}), 401
    
    try:
        # Check if file processing is available
        if not file_db:
            return jsonify({'status': 'error', 'error': 'File processing not available'}), 503
        
        # Delete file (admin can delete any file)
        success = file_db.delete_file(file_id)
        
        if success:
            return jsonify({'status': 'success', 'message': 'File deleted successfully'})
        else:
            return jsonify({'status': 'error', 'error': 'File not found'}), 404
        
    except Exception as e:
        error_msg = f"Admin file deletion error: {str(e)}"
        print(error_msg, file=sys.stderr)
        return jsonify({'status': 'error', 'error': str(e)}), 500

@app.route('/admin/users/<int:user_id>', methods=['GET', 'POST'])
def admin_edit_user(user_id: int):
    guard = _ensure_admin()
    if guard:
        return guard
    db_path = os.getenv("DB_PATH", "jarvis.db")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    if request.method == 'POST':
        new_username = (request.form.get('username') or '').strip()
        new_password = request.form.get('password') or ''
        is_admin_flag = 1 if request.form.get('is_admin') == 'on' else 0
        if not new_username:
            conn.close()
            return render_template('admin_edit_user.html', error='Username is required.', user={'id': user_id, 'username': new_username, 'is_admin': bool(is_admin_flag)})
        try:
            if new_password:
                cur.execute('UPDATE users SET username = ?, password_hash = ?, is_admin = ? WHERE id = ?',
                            (new_username, generate_password_hash(new_password), is_admin_flag, user_id))
            else:
                cur.execute('UPDATE users SET username = ?, is_admin = ? WHERE id = ?',
                            (new_username, is_admin_flag, user_id))
            conn.commit()
            # If editing current user, sync session
            if session.get('user_id') == user_id:
                session['username'] = new_username
                session['is_admin'] = bool(is_admin_flag)
            conn.close()
            return redirect(url_for('admin_users'))
        except sqlite3.IntegrityError:
            conn.close()
            return render_template('admin_edit_user.html', error='Username already exists.', user={'id': user_id, 'username': new_username, 'is_admin': bool(is_admin_flag)})
    # GET
    cur.execute('SELECT id, username, COALESCE(is_admin,0) FROM users WHERE id = ?', (user_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return redirect(url_for('admin_users'))
    user = { 'id': row[0], 'username': row[1], 'is_admin': bool(row[2]) }
    return render_template('admin_edit_user.html', user=user)

@app.route('/admin/users/<int:user_id>/delete', methods=['POST'])
def admin_delete_user(user_id: int):
    guard = _ensure_admin()
    if guard:
        return guard
    db_path = os.getenv("DB_PATH", "jarvis.db")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    # Prevent deleting the last admin account
    cur.execute('SELECT COUNT(*) FROM users WHERE COALESCE(is_admin,0)=1')
    admin_count = cur.fetchone()[0]
    cur.execute('SELECT COALESCE(is_admin,0) FROM users WHERE id = ?', (user_id,))
    row = cur.fetchone()
    is_target_admin = bool(row[0]) if row else False
    if is_target_admin and admin_count <= 1:
        conn.close()
        return redirect(url_for('admin_users'))
    cur.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    if session.get('user_id') == user_id:
        session.clear()
        return redirect(url_for('home'))
    return redirect(url_for('admin_users'))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5050))
    print(f"\n=== Starting Server ===")
    print(f"Port: {port}")
    app.run(host='0.0.0.0', port=port) 