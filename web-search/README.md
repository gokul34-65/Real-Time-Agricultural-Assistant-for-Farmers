# 🔍 AI Web Search — Local Setup Guide

A CLI-based AI-powered web search tool built with **Ollama** + **SearXNG** + **Python**.

---

## 📦 Prerequisites

Make sure the following are installed on your system before getting started:

| Tool | Download |
|------|----------|
| Python 3.10+ | https://www.python.org/downloads/ |
| Docker Desktop | https://www.docker.com/products/docker-desktop/ |
| Ollama | https://ollama.com/download |

---

## 🚀 Setup Instructions

### Step 1 — Clone the repository

```bash
git clone https://github.com/your-username/your-repo-name.git
cd your-repo-name
```

---

### Step 2 — Install Python dependencies

```bash
pip install ollama requests rich
```

---

### Step 3 — Pull your Ollama model

Make sure Ollama is running, then pull your preferred model:

```bash
ollama pull llama3
```

> You can use any model you have locally. Update `OLLAMA_MODEL` in `ai_search.py` to match.

---

### Step 4 — Start SearXNG (Docker)

#### 4a. Check if port 8081 is free

**Windows (PowerShell):**
```powershell
netstat -ano | findstr :8081
```

**Linux/macOS:**
```bash
lsof -i :8081
```

> If something is using port 8081, change the port in both the Docker command and `ai_search.py`.

#### 4b. Start the SearXNG container

```powershell
docker run -d -p 8081:8080 --name searxng `
  -v "${PWD}/settings.yml:/etc/searxng/settings.yml" `
  searxng/searxng
```

**Linux/macOS:**
```bash
docker run -d -p 8081:8080 --name searxng \
  -v "$(pwd)/settings.yml:/etc/searxng/settings.yml" \
  searxng/searxng
```

#### 4c. Enable JSON API in SearXNG

The `settings.yml` file is already included in this repo. But if you need to apply it manually inside the container:

```bash
docker exec -it searxng sh -c "sed -i 's/    - html/    - html\n    - json/' /etc/searxng/settings.yml"
docker restart searxng
```

#### 4d. Verify SearXNG is working

Open this URL in your browser:
```
http://localhost:8081/search?q=test&format=json
```

✅ You should see raw JSON results — if so, SearXNG is ready!

---

### Step 5 — Run the app

```bash
python ai_search.py
```

---

## 🖥️ Usage

```
🔍 AI Web Search (powered by Ollama + SearXNG)
Type 'exit' or 'quit' to stop.

Search: what are the latest subsidies for farmers in india?
⠋ Rewriting query...
Search query: farmer subsidies india 2024
⠋ Searching the web...
⠋ Generating answer...

Answer:
The Government of India provides several subsidies for farmers... [1][2]

Sources:
  [1] PM-KISAN Scheme - https://pmkisan.gov.in
  [2] Agriculture Ministry - https://agricoop.nic.in
```

---

## ⚙️ Configuration

Open `ai_search.py` and update these values at the top of the file:

```python
SEARXNG_URL = "http://localhost:8081/search"   # Change port if needed
OLLAMA_MODEL = "llama3"                         # Change to your Ollama model
```

---

## 🔄 Stopping & Restarting SearXNG

```bash
# Stop
docker stop searxng

# Start again
docker start searxng

# Remove and recreate (if something breaks)
docker rm -f searxng
# Then re-run the docker run command from Step 4b
```

---

## 🐛 Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `Connection refused` | SearXNG not running | Run `docker start searxng` |
| `403 Forbidden` | JSON format not enabled | Re-run Step 4c |
| `Port already in use` | Another app on port 8081 | Change port in Docker command and `ai_search.py` |
| `Read timed out` | Container not started | Run `docker ps` and start container |
| `Model not found` | Ollama model not pulled | Run `ollama pull llama3` |

---

## 📄 settings.yml

Create a `settings.yml` file in the root of your project with the following content:

```yaml
use_default_settings: true

server:
  secret_key: "supersecretkey"
  limiter: false

search:
  safe_search: 0
  formats:
    - html
    - json

engines:
  - name: google
    engine: google
    shortcut: g
    disabled: false
  - name: bing
    engine: bing
    shortcut: b
    disabled: false
  - name: duckduckgo
    engine: duckduckgo
    shortcut: ddg
    disabled: false
```

> ⚠️ The `formats: - json` line is critical. Without it, you'll get a `403 Forbidden` error.

---

## 📁 Project Structure

```
your-repo/
├── ai_search.py       # Main application
├── settings.yml       # SearXNG configuration
└── README.md          # This file
```

---

## 🛠️ Tech Stack

- **[Ollama](https://ollama.com)** — Local LLM inference
- **[SearXNG](https://docs.searxng.org)** — Self-hosted, privacy-respecting search engine
- **[Rich](https://github.com/Textualize/rich)** — Beautiful terminal UI

---

## 📝 License

MIT — free to use and modify.
