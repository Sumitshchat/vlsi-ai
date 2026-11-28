# VLSI-AI 🔬⚡

> **Your personal AI expert for VLSI Design** — RTL, STA, Physical Design, Verification, EDA Tools and more.

A free-to-run, RAG-powered AI chatbot that knows VLSI better than any generalist AI.

---

## 🏗️ Project Structure

```
vlsi-ai/
├── backend/              ← Python FastAPI + RAG + Gemini
│   ├── main.py           ← API server
│   ├── requirements.txt  ← Python dependencies
│   ├── .env.example      ← Copy to .env and add your API key
│   └── knowledge_base/   ← VLSI knowledge text files
│       └── vlsi_core.txt ← Core VLSI knowledge base
└── frontend/             ← Next.js PWA (web + installable app)
    ├── app/
    │   ├── layout.tsx    ← Root layout + PWA metadata
    │   ├── page.tsx      ← Chat UI
    │   └── globals.css   ← Styles
    └── public/
        └── manifest.json ← PWA manifest
```

---

## 🚀 Setup & Run (Step by Step)

### Step 1: Get a FREE Gemini API Key
1. Go to → https://aistudio.google.com/app/apikey
2. Click **"Create API Key"**
3. Copy the key

### Step 2: Backend Setup
```bash
cd backend

# Create virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac/Linux

# Install dependencies
pip install -r requirements.txt

# Set your API key
copy .env.example .env
# Then open .env and paste your Gemini API key

# Run the server
uvicorn main:app --reload --port 8000
```

Backend will be live at: http://localhost:8000

### Step 3: Frontend Setup
```bash
cd frontend

# Install dependencies
npm install

# Run the dev server
npm run dev
```

Frontend will be live at: http://localhost:3000 🎉

---

## 📱 Install as App (PWA)

**On Android Chrome:**
1. Open http://localhost:3000 in Chrome
2. Tap the 3-dot menu → "Add to Home Screen"

**On Desktop Chrome:**
1. Open the site
2. Click the install icon (⊕) in the address bar

**On iOS Safari:**
1. Open the site in Safari
2. Tap Share → "Add to Home Screen"

---

## 🧠 What It Knows

| Topic | Coverage |
|-------|----------|
| RTL Design (Verilog/SystemVerilog/VHDL) | ✅ Deep |
| Static Timing Analysis | ✅ Deep |
| Physical Design Flow | ✅ Deep |
| Clock Tree Synthesis | ✅ Deep |
| UVM Verification | ✅ Deep |
| CMOS Technology | ✅ Deep |
| Low Power Design | ✅ Deep |
| EDA Tools (Cadence/Synopsys) | ✅ Good |
| Memory Design (SRAM/DRAM) | ✅ Good |
| DRC/LVS/Signoff | ✅ Good |

---

## 🌐 Deploy for Free (Production)

### Backend → Render.com (Free)
1. Push project to GitHub
2. Go to https://render.com → New Web Service
3. Connect GitHub repo → select `backend` folder
4. Set env var: `GEMINI_API_KEY=your_key`
5. Build command: `pip install -r requirements.txt`
6. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`

### Frontend → Vercel (Free)
1. Go to https://vercel.com → Import Project
2. Select `frontend` folder
3. Set env var: `NEXT_PUBLIC_API_URL=https://your-render-url.onrender.com`
4. Deploy!

---

## ➕ Expand the Knowledge Base

Add more `.txt` files to `backend/knowledge_base/`:
- Paste content from IEEE papers
- Add EDA tool documentation
- Add process node specs
- Add interview Q&A collections

The RAG system will automatically use them on next startup.

---

## 💡 Tech Stack

| Component | Tech | Cost |
|-----------|------|------|
| LLM | Google Gemini 1.5 Flash | FREE tier |
| RAG | LangChain + FAISS | FREE |
| Backend | Python FastAPI | FREE |
| Frontend | Next.js 14 + Tailwind | FREE |
| App (PWA) | Progressive Web App | FREE |
| Hosting | Vercel + Render | FREE tier |
