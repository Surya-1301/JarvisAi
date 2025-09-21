const state = {
  provider: null,
  models: [],
  serverProvider: null,
  modelProviderMap: {},
  recognizing: false,
  lastAssistant: '',
  micReady: false,
  selectedFile: null,
  uploadInProgress: false,
};

function el(sel){return document.querySelector(sel)}
function addMsg(text, who){
  // remove startup placeholder when any message is added
  removeStartupPlaceholder();
  const m = document.createElement('div');
  m.className = `message ${who}`;
  // Render assistant messages as sanitized HTML
  if(who === 'assistant'){
    m.innerHTML = renderAssistantMessage(text);
  } else {
    m.textContent = text;
  }
  el('#messages').appendChild(m);
  el('#messages').scrollTop = el('#messages').scrollHeight;
  if(who === 'assistant') state.lastAssistant = text;
}

function showStartupPlaceholder(text){
  const container = el('#messages');
  if(!container) return;
  // avoid duplicate
  if(el('.startup-placeholder')) return;
  const p = document.createElement('div');
  p.className = 'startup-placeholder';
  p.id = 'startupPlaceholder';
  p.textContent = text;
  container.appendChild(p);
}

function removeStartupPlaceholder(){
  const p = el('#startupPlaceholder');
  if(p) p.remove();
}

async function loadModels(){
  try{
    const res = await fetch('/models');
    const data = await res.json();
    state.models = Array.isArray(data.allowed_models) ? data.allowed_models : [];
    state.serverProvider = data.provider || null;
    state.modelProviderMap = {};
    
    const sel = el('#model');
    sel.innerHTML = '<option value="" disabled selected>Select a model…</option>';
    
    // Add models returned as allowed_models (if present)
    if(state.models.length > 0){
      const providerGroup = document.createElement('optgroup');
      providerGroup.label = 'Allowed Models';
      state.models.forEach(m=>{
        const opt = document.createElement('option');
        opt.value = m;
        opt.textContent = m;
        providerGroup.appendChild(opt);
      });
      sel.appendChild(providerGroup);
    }

    // If server reports an active provider, show only that provider's models.
    if (data.all_available_models) {
      const active = data.provider || null;
      const renderModelsFor = (providerName, models) => {
        const group = document.createElement('optgroup');
        group.label = providerName.toUpperCase() + (providerName === active ? ' (ACTIVE)' : '');

        // models can be an array of display names or an object mapping ids->descriptions
        if (Array.isArray(models)) {
          models.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m;
            opt.textContent = m;
            state.modelProviderMap[m] = providerName;
            group.appendChild(opt);
          });
        } else if (typeof models === 'object' && models !== null) {
          Object.entries(models).forEach(([modelId, description]) => {
            const opt = document.createElement('option');
            opt.value = modelId;
            opt.textContent = description ? `${modelId} - ${description}` : modelId;
            state.modelProviderMap[modelId] = providerName;
            group.appendChild(opt);
          });
        }

        sel.appendChild(group);
      };

      if (active && data.all_available_models[active]) {
        renderModelsFor(active, data.all_available_models[active]);
      } else {
        // No active provider — show grouped list for all providers
        Object.entries(data.all_available_models).forEach(([providerName, models]) => {
          renderModelsFor(providerName, models);
        });
      }
    }
    // server-side provider_help is intentionally not shown in the chat UI
  }catch(err){
    console.warn('Model load failed', err);
    addMsg('⚠️ Failed to load models. Check your provider configuration.', 'assistant');
  }
}

async function sendChat(){
  const inp = el('#input');
  const text = inp.value.trim();
  removeStartupPlaceholder();
  const model = el('#model').value;
  // client-side validation: ensure selected model matches server provider (if known)
  if(state.serverProvider && model){
    const mapped = state.modelProviderMap[model];
    if(mapped && mapped !== state.serverProvider){
      alert(`Selected model '${model}' belongs to provider '${mapped}', but server provider is '${state.serverProvider}'. Please select a matching model or change provider.`);
      return;
    }
  }
  
  // Check for special commands
  if(text.toLowerCase().includes('show all models') || text.toLowerCase().includes('list models')){
    addMsg(text, 'user');
    inp.value = '';
    await showAllModels();
    return;
  }
  
  if(!model){ inp.blur(); alert('Please select a model.'); return; }
  if(!text) return;
  addMsg(text, 'user');
  inp.value = '';
  try{
    el('#send').disabled = true; el('#send').classList.add('loading');
    const res = await fetch('/chat', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ message:text, model })
    });
    const data = await res.json();
    if(data.status === 'success') addMsg(data.response, 'assistant');
    else addMsg(data.error || 'Error from server', 'assistant');
  }catch(err){
    addMsg('Network error', 'assistant');
  }finally{
    el('#send').disabled = false; el('#send').classList.remove('loading');
  }
}

async function showAllModels(){
  try{
    const res = await fetch('/models');
    const data = await res.json();
    
    if(data.all_available_models){
      let modelInfo = `🤖 **ALL AVAILABLE AI MODELS**\n\n`;
      modelInfo += `📍 **Current Provider:** ${(data.provider || 'None').toUpperCase()}\n`;
      modelInfo += `📊 **Total Models:** ${data.total_models}\n\n`;
      
      Object.entries(data.all_available_models).forEach(([providerName, models]) => {
        const isActive = providerName === data.provider;
        modelInfo += `${isActive ? '🟢' : '⚪'} **${providerName.toUpperCase()}** ${isActive ? '(ACTIVE)' : ''}\n`;
        
        Object.entries(models).forEach(([modelId, description]) => {
          modelInfo += `   • ${modelId} - ${description}\n`;
        });
        modelInfo += '\n';
      });
      
      modelInfo += `💡 **How to Switch Providers:**\n`;
      modelInfo += `   1. Edit your .env file\n`;
      modelInfo += `   2. Set LLM_PROVIDER to: copilot, perplexity, or gemini\n`;
      modelInfo += `   3. Restart the application\n\n`;
      modelInfo += `🔑 **API Keys Required:**\n`;
      modelInfo += `   • Copilot: GITHUB_TOKEN\n`;
      modelInfo += `   • Perplexity: PERPLEXITY_API_KEY\n`;
      modelInfo += `   • Gemini: GEMINI_API_KEY`;
      
  addMsg(modelInfo, 'assistant');
    } else {
      addMsg('❌ Unable to load model information.', 'assistant');
    }
  }catch(err){
    console.error('Failed to show models:', err);
    addMsg('❌ Error loading model information.', 'assistant');
  }
}

// Basic renderer to convert plain text with simple markdown-like patterns
function renderAssistantMessage(text){
  if(!text) return '';
  // Escape HTML first
  const esc = (s) => s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');

  // Preserve long paragraphs and newlines, but convert simple patterns
  // Code blocks: ```...``` -> <pre><code>...</code></pre>
  let out = esc(text);
  out = out.replace(/```([\s\S]*?)```/g, function(_, code){
    return `<pre class="assistant-code"><code>${esc(code)}</code></pre>`;
  });

  // Inline code: `code` -> <code>
  out = out.replace(/`([^`]+?)`/g, '<code class="inline-code">$1</code>');

  // Bold-like markers: **text** -> <strong>
  out = out.replace(/\*\*([^*]+?)\*\*/g, '<strong>$1</strong>');

  // Lists starting with • or - or numbered lists
  // Convert lines starting with '   • ' or '   - ' into <li>
  const lines = out.split(/\n/);
  let inList = false;
  const processed = [];
  lines.forEach(line => {
    if(/^\s*[\u2022\*\-]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)){
      if(!inList){ processed.push('<ul class="assistant-list">'); inList = true; }
      processed.push('<li>' + line.replace(/^\s*[\u2022\*\-]\s+|^\s*\d+\.\s+/, '') + '</li>');
    } else {
      if(inList){ processed.push('</ul>'); inList = false; }
      if(line.trim() === '') processed.push('<p class="assistant-paragraph"></p>');
      else processed.push('<p class="assistant-paragraph">' + line + '</p>');
    }
  });
  if(inList) processed.push('</ul>');

  out = processed.join('');
  return out;
}

// --- Voice: STT (mic) ---
let recognition;
async function ensureMicPermission(){
  try{
    if(state.micReady) return true;
    if(!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return true; // not strictly required for WebSpeech
    await navigator.mediaDevices.getUserMedia({ audio:true });
    state.micReady = true;
    return true;
  }catch(err){
    alert('Microphone permission is required. Please allow access.');
    return false;
  }
}
function initSTT(){
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if(!SR) return null;
  const r = new SR();
  r.continuous = false;
  r.interimResults = true;
  r.lang = navigator.language || 'en-US';
  r.onstart = ()=>{ 
    state.recognizing = true; 
    el('#mic').classList.add('loading'); 
    addMsg('🎤 Listening... (say "search for" + query to search files)', 'assistant');
  };
  r.onerror = (event)=>{ 
    state.recognizing = false; 
    el('#mic').classList.remove('loading'); 
    if(event.error !== 'no-speech'){
      addMsg(`🎤 Voice recognition error: ${event.error}`, 'assistant');
    }
  };
  r.onend = ()=>{ 
    state.recognizing = false; 
    el('#mic').classList.remove('loading'); 
  };
  r.onresult = async (event)=>{
    let finalTranscript = '';
    for(let i=event.resultIndex; i<event.results.length; i++){
      const res = event.results[i];
      if(res.isFinal) finalTranscript += res[0].transcript;
    }
    if(finalTranscript){
      const transcript = finalTranscript.trim();
      
      // Check if this is a search command
      const searchKeywords = ['search for', 'find', 'look for', 'search', 'find me', 'show me'];
      const isSearchCommand = searchKeywords.some(keyword => 
        transcript.toLowerCase().includes(keyword.toLowerCase())
      );
      
      // Check if this is a model command
      const isModelCommand = transcript.toLowerCase().includes('show all models') || 
                           transcript.toLowerCase().includes('list models') ||
                           transcript.toLowerCase().includes('show models');
      
      if(isModelCommand){
        addMsg(`🎤 Voice command: "${transcript}"`, 'user');
        await showAllModels();
      } else if(isSearchCommand){
        // Extract search query by removing search keywords
        let searchQuery = transcript;
        searchKeywords.forEach(keyword => {
          const regex = new RegExp(keyword, 'gi');
          searchQuery = searchQuery.replace(regex, '').trim();
        });
        
        // Clean up common connecting words
        searchQuery = searchQuery.replace(/^(for|me|about|on|in)\s+/i, '').trim();
        
        if(searchQuery){
          // Populate search input and trigger search
          const searchInput = el('#searchInput');
          if(searchInput){
            searchInput.value = searchQuery;
            addMsg(`🎤 Voice command: "${transcript}"`, 'user');
            addMsg(`🔍 Searching for: "${searchQuery}"`, 'assistant');
            searchFiles();
          }
        } else {
          addMsg(`🎤 Voice command: "${transcript}"`, 'user');
          addMsg('Please specify what you want to search for.', 'assistant');
        }
      } else {
        // Regular chat input
        el('#input').value = transcript;
        sendChat();
      }
    }
  };
  return r;
}

function toggleMic(){ /* removed in UI; kept for safety */
  if(!recognition){ recognition = initSTT(); }
  if(!recognition){ alert('Speech Recognition not supported in this browser.'); return; }
  if(state.recognizing){ recognition.stop(); }
  else { recognition.start(); }
}

async function startMic(){
  if(!recognition){ recognition = initSTT(); }
  if(!recognition){ alert('Speech Recognition not supported in this browser.'); return; }
  const ok = await ensureMicPermission();
  if(!ok) return;
  if(!state.recognizing){ recognition.start(); }
}

function stopMic(){
  if(recognition && state.recognizing){ recognition.stop(); }
}

// --- Voice: TTS (speaker) ---
function speak(text){
  if(!('speechSynthesis' in window)){ alert('Speech Synthesis not supported.'); return; }
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = navigator.language || 'en-US';
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utter);
}

function handleSpeak(){
  const toRead = state.lastAssistant || 'No assistant message yet.';
  speak(toRead);
}

// --- File Upload Functions ---
function setupFileUpload(){
  const fileInput = el('#fileInput');
  const uploadInlineBtn = el('#uploadInlineBtn');

  if(fileInput){
    fileInput.addEventListener('change', async (e)=>{
      const file = e.target.files[0];
      if(!file) return;
      handleFileSelection(file);
      await uploadFile();
    });
  }

  if(uploadInlineBtn){
    uploadInlineBtn.addEventListener('click', ()=>{
      const uploadPanel = el('.upload-section') || el('#uploadArea');
      if(uploadPanel){
        uploadPanel.scrollIntoView({behavior:'smooth', block:'center'});
        uploadPanel.classList.add('pulse');
        setTimeout(()=> uploadPanel.classList.remove('pulse'), 1200);
      }
      setTimeout(()=> fileInput && fileInput.click(), 200);
    });
  }
}

function handleFileSelection(file){
  if(!file) return;
  state.selectedFile = file;
  showUploadStatus(`Selected: ${file.name} (${formatFileSize(file.size)})`, 'success');
}

function formatFileSize(bytes){
  if(bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B','KB','MB','GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

function showUploadStatus(message, type=''){
  const uploadStatus = el('#uploadStatus');
  if(!uploadStatus) return;
  uploadStatus.textContent = message;
  uploadStatus.className = `upload-status ${type}`;
}

async function uploadFile(){
  if(!state.selectedFile || state.uploadInProgress) return;
  const uploadBtn = el('#uploadBtn');
  const fileInput = el('#fileInput');

  state.uploadInProgress = true;
  if(uploadBtn){ uploadBtn.disabled = true; uploadBtn.classList.add('loading'); }
  showUploadStatus('Uploading and processing...', 'processing');

  try{
    const formData = new FormData();
    formData.append('file', state.selectedFile);

    const response = await fetch('/upload', { method:'POST', body: formData });
    const data = await response.json();

    if(data.status === 'success'){
      showUploadStatus(`✅ ${data.message}. Extracted ${data.extracted_text_length} characters using ${data.extraction_method}.`, 'success');
      if(data.text_preview){
        addMsg(`📄 File processed: ${data.filename}\n\n📝 Preview:\n${data.text_preview}`, 'assistant');
      } else {
        addMsg(`📄 File uploaded: ${data.filename} (${data.category})`, 'assistant');
      }
      state.selectedFile = null;
      if(fileInput) fileInput.value = '';
    } else {
      showUploadStatus(`❌ ${data.error}`, 'error');
    }

  } catch(err){
    console.error('Upload error:', err);
    showUploadStatus('❌ Upload failed. Please try again.', 'error');
  } finally {
    state.uploadInProgress = false;
    if(uploadBtn){ uploadBtn.disabled = !state.selectedFile; uploadBtn.classList.remove('loading'); }
  }
}

// --- File Search Functions ---
function setupFileSearch(){
  const searchBtn = el('#searchBtn');
  const searchInput = el('#searchInput');
  const myFilesBtn = el('#myFilesBtn');

  if(searchBtn) searchBtn.addEventListener('click', searchFiles);
  if(myFilesBtn) myFilesBtn.addEventListener('click', loadMyFiles);
  
  if(searchInput){
    searchInput.addEventListener('keydown', (e)=>{
      if(e.key === 'Enter') searchFiles();
    });
  }
}

async function searchFiles(){
  const searchInput = el('#searchInput');
  const query = searchInput?.value?.trim();
  
  if(!query){
    alert('Please enter a search query');
    return;
  }

  const searchBtn = el('#searchBtn');
  if(searchBtn){
    searchBtn.disabled = true;
    searchBtn.classList.add('loading');
  }

  try{
    const response = await fetch(`/search-files?q=${encodeURIComponent(query)}`);
    const data = await response.json();

    if(data.status === 'success'){
      displaySearchResults(data.results, `Search results for "${query}"`);
    } else {
      showSearchError(data.error);
    }

  } catch(err){
    console.error('Search error:', err);
    showSearchError('Search failed. Please try again.');
  } finally {
    if(searchBtn){
      searchBtn.disabled = false;
      searchBtn.classList.remove('loading');
    }
  }
}

async function loadMyFiles(){
  const myFilesBtn = el('#myFilesBtn');
  if(myFilesBtn){
    myFilesBtn.disabled = true;
    myFilesBtn.classList.add('loading');
  }

  try{
    const response = await fetch('/my-files');
    const data = await response.json();

    if(data.status === 'success'){
      displayFileList(data.files, 'My uploaded files');
    } else {
      showSearchError(data.error);
    }

  } catch(err){
    console.error('File list error:', err);
    showSearchError('Failed to load files. Please try again.');
  } finally {
    if(myFilesBtn){
      myFilesBtn.disabled = false;
      myFilesBtn.classList.remove('loading');
    }
  }
}

function displaySearchResults(results, title){
  // hide startup placeholder when showing results
  removeStartupPlaceholder();
  const resultsDiv = el('#searchResults');
  if(!resultsDiv) return;

  resultsDiv.innerHTML = '';
  resultsDiv.classList.remove('hidden');

  const titleEl = document.createElement('div');
  titleEl.className = 'section-title';
  titleEl.textContent = `${title} (${results.length} found)`;
  resultsDiv.appendChild(titleEl);

  if(results.length === 0){
    const noResults = document.createElement('div');
    noResults.className = 'upload-status';
    noResults.textContent = 'No files found matching your query.';
    resultsDiv.appendChild(noResults);
    return;
  }

  results.forEach(result => {
    const resultEl = document.createElement('div');
    resultEl.className = 'search-result';
    
    resultEl.innerHTML = `
      <div class="result-filename">${escapeHtml(result.filename)}</div>
      <div class="result-meta">
        ${result.category} • ${formatFileSize(result.file_size)} • ${result.extraction_method} • ${result.uploaded_at}
      </div>
      <div class="result-snippet">${escapeHtml(result.snippet)}</div>
    `;
    
    resultsDiv.appendChild(resultEl);
  });
}

function displayFileList(files, title){
  // hide startup placeholder when showing file list
  removeStartupPlaceholder();
  const resultsDiv = el('#searchResults');
  if(!resultsDiv) return;

  resultsDiv.innerHTML = '';
  resultsDiv.classList.remove('hidden');

  const titleEl = document.createElement('div');
  titleEl.className = 'section-title';
  titleEl.textContent = `${title} (${files.length} files)`;
  resultsDiv.appendChild(titleEl);

  if(files.length === 0){
    const noFiles = document.createElement('div');
    noFiles.className = 'upload-status';
    noFiles.textContent = 'No files uploaded yet.';
    resultsDiv.appendChild(noFiles);
    return;
  }

  const fileList = document.createElement('div');
  fileList.className = 'file-list';

  files.forEach(file => {
    const fileEl = document.createElement('div');
    fileEl.className = 'file-item';
    
    fileEl.innerHTML = `
      <div class="file-info">
        <div class="file-name">${escapeHtml(file.filename)}</div>
        <div class="file-details">
          ${file.category} • ${formatFileSize(file.file_size)} • ${file.extraction_method} • ${file.uploaded_at}
        </div>
      </div>
      <div class="file-actions">
        <button class="btn btn-small btn-outline" onclick="deleteFile(${file.id})" title="Delete file">🗑️</button>
      </div>
    `;
    
    fileList.appendChild(fileEl);
  });

  resultsDiv.appendChild(fileList);
}

function showSearchError(message){
  const resultsDiv = el('#searchResults');
  if(!resultsDiv) return;

  resultsDiv.innerHTML = `<div class="upload-status error">${escapeHtml(message)}</div>`;
  resultsDiv.classList.remove('hidden');
}

async function deleteFile(fileId){
  if(!confirm('Are you sure you want to delete this file?')) return;

  try{
    const response = await fetch(`/delete-file/${fileId}`, {
      method: 'DELETE'
    });
    
    const data = await response.json();
    
    if(data.status === 'success'){
      // Reload file list
      loadMyFiles();
      addMsg('📄 File deleted successfully', 'assistant');
    } else {
      alert(`Delete failed: ${data.error}`);
    }
    
  } catch(err){
    console.error('Delete error:', err);
    alert('Delete failed. Please try again.');
  }
}

function escapeHtml(text){
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

window.addEventListener('DOMContentLoaded', ()=>{
  loadModels();
  el('#send').addEventListener('click', sendChat);
  el('#input').addEventListener('keydown', (e)=>{ if(e.key==='Enter') sendChat(); removeStartupPlaceholder(); });
  
  // Setup file upload and search
  setupFileUpload();
  setupFileSearch();
  
  const micBtn = el('#mic');
  const speakBtn = el('#speak');
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  // Do not show voice startup messages in UI
  if(!SR){
    // voice not supported; no startup message shown
  } else {
    // voice supported; no startup message shown
  }
  if(micBtn){
    micBtn.addEventListener('mousedown', startMic);
    micBtn.addEventListener('mouseup', stopMic);
    micBtn.addEventListener('mouseleave', stopMic);
    micBtn.addEventListener('touchstart', (e)=>{ e.preventDefault(); startMic(); }, { passive:false });
    micBtn.addEventListener('touchend', (e)=>{ e.preventDefault(); stopMic(); }, { passive:false });
  }
  if(speakBtn) speakBtn.addEventListener('click', handleSpeak);

  // show centered startup placeholder in chat area
  showStartupPlaceholder('What are you working on?');
});
