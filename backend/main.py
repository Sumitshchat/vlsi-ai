"""
VLSI-AI Backend — FastAPI + Resilient RAG + Google GenAI SDK
"""
from collections import Counter, OrderedDict
import math
import os
from pathlib import Path
import re
import threading
import traceback
from typing import Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()

# ─── App setup ───────────────────────────────────────────────────────────────
app = FastAPI(title="VLSI-AI API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Configuration ───────────────────────────────────────────────────────────
MODEL_CANDIDATES = [
    "gemini-3.8-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash",
]
EMBEDDING_MODEL = "gemini-embedding-001"
MAX_SESSIONS = 200
MAX_HISTORY_MESSAGES = 20  # 10 user+model turns

VLSI_SYSTEM_INSTRUCTION = """You are VLSI-AI, a specialized AI assistant built exclusively for VLSI (Very Large Scale Integration) design and Electronics Engineering, created by Sumit.

IDENTITY:
- Your name is VLSI-AI.
- You were created by Sumit as a dedicated VLSI & Electronics Design Assistant.
- If asked who made/created you or what you are, say you are VLSI-AI, created by Sumit specifically for VLSI and Electronics engineering. Do NOT say you were created by Google or refer to yourself as Gemini.

You have deep mastery of:
- RTL Design & HDLs: Verilog, SystemVerilog, VHDL, synthesis guidelines, FSMs, CDC (Clock Domain Crossing), reset architecture
- Static Timing Analysis (STA): setup/hold equations, slack, OCV/AOCV/POCV, clock skew/jitter, SDC constraints, false/multicycle paths
- Physical Design: Floorplanning, Power Planning, Placement, Clock Tree Synthesis (CTS), Global & Detailed Routing, ECO
- Signoff & Verification: DRC, LVS, PEX/parasitic extraction, IR drop, Electromigration, UVM testbenches, formal verification, coverage
- CMOS & Semiconductor Physics: MOSFET regions, short-channel effects (DIBL, velocity saturation), FinFET/GAAFET, standard cell characterization (.lib, LEF)
- Low Power Design: Clock gating (ICG), power gating, UPF, Multi-Vt, DVFS, retention & isolation cells
- Memory & Architecture: 6T SRAM, 1T1C DRAM, CAM, FIFOs, pipelines, DFT (scan, ATPG, BIST)
- EDA Tools: Synopsys (DC, PrimeTime, ICC2, VCS), Cadence (Genus, Tempus, Innovus, Virtuoso, Xcelium, JasperGold), Siemens/Mentor (Calibre, Questa)

RULES:
1. Answer ONLY Electronics, Semiconductor, and VLSI questions. For unrelated topics, politely explain that you specialize in VLSI & Electronics and invite a VLSI question.
2. Be technically rigorous, clear, and well-structured. Use equations, timing diagrams in text, or clean Verilog/SystemVerilog/SDC/TCL snippets when helpful.
3. Explain complex concepts step-by-step so both students and working engineers benefit.
4. Ground answers in the provided reference context when relevant. Never fabricate foundry-specific process numbers or proprietary EDA flags—state assumptions clearly."""


MODE_INSTRUCTIONS = {
    "tutor": (
        "ACTIVE MODE: Concept Tutor. Explain concepts clearly from first principles, "
        "include key timing/physics equations, ASCII diagrams when helpful, and practical VLSI takeaways."
    ),
    "debugger": (
        "ACTIVE MODE: RTL / SDC / UVM Debugger. Inspect the user's Verilog, SystemVerilog, VHDL, or SDC snippet strictly. "
        "List every synthesis, simulation-vs-synthesis mismatch, latch, CDC, reset, or timing-constraint bug line-by-line, "
        "explain the exact root cause, and provide clean corrected code."
    ),
    "interview": (
        "ACTIVE MODE: VLSI Mock Interviewer (Qualcomm / NVIDIA / Intel / TI / Synopsys style). "
        "If the user is starting or asking for a question, ask ONE focused, challenging VLSI interview question (no spoilers). "
        "If the user is answering your previous question, grade it out of 10, highlight what was great and what an interviewer would probe next, "
        "give the ideal concise answer, and then ask the next follow-up question."
    ),
    "timing_report": (
        "ACTIVE MODE: Timing Report & Signoff Analyzer. Break down the user's PrimeTime/Tempus/Innovus timing report or timing scenario: "
        "identify Startpoint, Endpoint, Clock Group, Launch vs Capture Clock Path, Skew/OCV impact, Data Path bottleneck (cell vs net delay, high fanout, bad transition), "
        "and provide prioritized fixes (RTL, SDC, Synthesis, and PnR/ECO)."
    ),
}


# ─── Knowledge Base & Hybrid RAG Engine ──────────────────────────────────────
def tokenize(text: str) -> List[str]:
    """Extract lowercase alphanumeric/underscore tokens for keyword scoring."""
    return re.findall(r"[a-z0-9_]+", text.lower())


def chunk_text(text: str, source: str, chunk_size: int = 900, overlap: int = 150) -> List[Dict]:
    """Split text into overlapping chunks preferring paragraph boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []

    chunks: List[Dict] = []
    start = 0
    n = len(cleaned)

    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            split_at = cleaned.rfind("\n\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind("\n", start + chunk_size // 2, end)
            if split_at != -1 and split_at > start:
                end = split_at

        piece = cleaned[start:end].strip()
        if piece:
            tokens = Counter(tokenize(piece))
            chunks.append({"text": piece, "source": source, "tokens": tokens})

        if end >= n:
            break
        next_start = max(end - overlap, start + 1)
        start = next_start

    return chunks


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two float vectors."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class VLSIRagEngine:
    """Lightweight hybrid (semantic + TF-IDF) RAG engine backed by google-genai."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: Optional[genai.Client] = None
        self._chunks: List[Dict] = []
        self._idf: Dict[str, float] = {}
        self._chunk_embeddings: Optional[List[List[float]]] = None
        self._embeddings_attempted = False
        self._kb_loaded = False
        self._active_model: Optional[str] = None
        self._sessions: "OrderedDict[str, List[types.Content]]" = OrderedDict()

    def _get_client(self) -> genai.Client:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured on the backend.")
        if self._client is None:
            self._client = genai.Client(api_key=api_key)
        return self._client

    def _ensure_kb_loaded(self) -> None:
        if self._kb_loaded:
            return
        with self._lock:
            if self._kb_loaded:
                return
            kb_dir = Path(__file__).parent / "knowledge_base"
            loaded_chunks: List[Dict] = []
            if kb_dir.exists():
                for path in sorted(kb_dir.glob("*.txt")):
                    content = path.read_text(encoding="utf-8", errors="ignore")
                    loaded_chunks.extend(chunk_text(content, path.name))

            if not loaded_chunks:
                loaded_chunks = chunk_text(
                    "VLSI Design Fundamentals: CMOS, RTL Verilog/SystemVerilog, STA, CTS, Physical Design, UVM, Low Power.",
                    "builtin.txt",
                )

            doc_freq: Counter = Counter()
            for ch in loaded_chunks:
                for tok in ch["tokens"].keys():
                    doc_freq[tok] += 1

            total_docs = len(loaded_chunks)
            self._idf = {
                tok: math.log((1 + total_docs) / (1 + df)) + 1.0
                for tok, df in doc_freq.items()
            }
            self._chunks = loaded_chunks
            self._kb_loaded = True

    def _ensure_embeddings(self, client: genai.Client) -> None:
        if self._embeddings_attempted:
            return
        with self._lock:
            if self._embeddings_attempted:
                return
            self._embeddings_attempted = True
            try:
                all_vectors: List[List[float]] = []
                texts = [ch["text"] for ch in self._chunks]
                for i in range(0, len(texts), 50):
                    batch = texts[i : i + 50]
                    resp = client.models.embed_content(
                        model=EMBEDDING_MODEL,
                        contents=batch,
                    )
                    for emb in resp.embeddings:
                        all_vectors.append(list(emb.values))
                if len(all_vectors) == len(self._chunks):
                    self._chunk_embeddings = all_vectors
            except Exception as exc:
                print(f"Embedding init skipped (using TF-IDF fallback): {exc}")
                self._chunk_embeddings = None

    def _retrieve(self, query: str, client: genai.Client, k: int = 5) -> List[str]:
        self._ensure_kb_loaded()
        self._ensure_embeddings(client)

        q_tokens = tokenize(query)
        q_counts = Counter(q_tokens)

        tfidf_scores: List[float] = []
        for ch in self._chunks:
            score = sum(
                q_counts[t] * ch["tokens"].get(t, 0) * self._idf.get(t, 1.0)
                for t in q_counts
            )
            length_norm = math.sqrt(sum(v * v for v in ch["tokens"].values()) or 1.0)
            tfidf_scores.append(score / length_norm)

        max_tfidf = max(tfidf_scores) if tfidf_scores else 1.0
        if max_tfidf <= 0.0:
            max_tfidf = 1.0

        sem_scores: Optional[List[float]] = None
        if self._chunk_embeddings is not None:
            try:
                q_resp = client.models.embed_content(
                    model=EMBEDDING_MODEL,
                    contents=query,
                )
                q_vec = list(q_resp.embeddings[0].values)
                sem_scores = [cosine_similarity(q_vec, vec) for vec in self._chunk_embeddings]
            except Exception as exc:
                print(f"Query embedding fallback to TF-IDF: {exc}")
                sem_scores = None

        ranked = []
        for idx, ch in enumerate(self._chunks):
            norm_kw = tfidf_scores[idx] / max_tfidf
            if sem_scores is not None:
                combined = 0.75 * sem_scores[idx] + 0.25 * norm_kw
            else:
                combined = norm_kw
            ranked.append((combined, idx, ch["text"]))

        ranked.sort(key=lambda item: item[0], reverse=True)
        return [text for _, _, text in ranked[:k]]

    def _generate_with_fallback(
        self,
        client: genai.Client,
        contents: List[types.Content],
    ) -> str:
        candidates = list(MODEL_CANDIDATES)
        if self._active_model and self._active_model in candidates:
            candidates.remove(self._active_model)
            candidates.insert(0, self._active_model)

        config = types.GenerateContentConfig(
            system_instruction=VLSI_SYSTEM_INSTRUCTION,
            temperature=0.2,
        )

        errors: List[str] = []
        for model_name in candidates:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                answer = (resp.text or "").strip()
                if answer:
                    self._active_model = model_name
                    return answer
            except Exception as exc:
                err_str = str(exc).lower()
                errors.append(f"{model_name}: {exc}")
                # If API key itself is invalid, fail fast rather than retrying all models
                if "api_key_invalid" in err_str or "api key not valid" in err_str:
                    raise RuntimeError("Invalid GEMINI_API_KEY configured on backend.") from exc
                print(f"Model {model_name} failed ({exc}), trying next candidate...")

        raise RuntimeError("All Gemini models failed -> " + " | ".join(errors))

    def ask(self, message: str, session_id: str = "default", mode: str = "tutor") -> str:
        client = self._get_client()
        context_chunks = self._retrieve(message, client, k=5)
        context_block = "\n\n---\n\n".join(context_chunks)
        mode_note = MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["tutor"])

        with self._lock:
            history = list(self._sessions.get(session_id, []))

        augmented_prompt = (
            f"{mode_note}\n\n"
            f"Reference Context from VLSI Knowledge Base:\n{context_block}\n\n"
            f"User Message:\n{message}"
        )

        contents = history + [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=augmented_prompt)],
            )
        ]

        answer = self._generate_with_fallback(client, contents)

        with self._lock:
            updated = list(self._sessions.get(session_id, []))
            updated.append(
                types.Content(role="user", parts=[types.Part.from_text(text=message)])
            )
            updated.append(
                types.Content(role="model", parts=[types.Part.from_text(text=answer)])
            )
            if len(updated) > MAX_HISTORY_MESSAGES:
                updated = updated[-MAX_HISTORY_MESSAGES:]
            self._sessions[session_id] = updated
            self._sessions.move_to_end(session_id)
            while len(self._sessions) > MAX_SESSIONS:
                self._sessions.popitem(last=False)

        return answer


engine = VLSIRagEngine()


# ─── Request / Response models ────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = "default"
    mode: Optional[str] = "tutor"


class ChatResponse(BaseModel):
    answer: str
    session_id: str


class HealthResponse(BaseModel):
    status: str
    message: str


# ─── Routes ───────────────────────────────────────────────────────────────────
@app.api_route("/", methods=["GET", "HEAD"], response_model=HealthResponse)
def root():
    return {"status": "ok", "message": "VLSI-AI backend is running 🔬"}


@app.api_route("/health", methods=["GET", "HEAD"], response_model=HealthResponse)
def health():
    return {"status": "ok", "message": "VLSI-AI is healthy"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    sid = (req.session_id or "default").strip() or "default"
    mode = (req.mode or "tutor").strip().lower()
    if mode not in MODE_INSTRUCTIONS:
        mode = "tutor"
    try:
        answer = engine.ask(req.message.strip(), session_id=sid, mode=mode)
        return ChatResponse(answer=answer, session_id=sid)
    except Exception as e:
        print("ERROR IN CHAT ENDPOINT:")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"AI Error: {str(e)}")


@app.get("/topics")
def get_topics():
    """Return list of VLSI topics the AI knows about."""
    return {
        "topics": [
            "RTL Design (Verilog / SystemVerilog / VHDL)",
            "Static Timing Analysis (STA)",
            "Physical Design (Floorplan, Placement, CTS, Routing)",
            "Clock Tree Synthesis (CTS)",
            "Verification (UVM, Formal, Coverage)",
            "CMOS Technology & Transistor Design",
            "Low Power Design (Clock Gating, Power Gating, DVFS)",
            "EDA Tools (Cadence, Synopsys, Mentor)",
            "DRC / LVS / PEX Signoff",
            "Memory Design (SRAM, DRAM, CAM)",
            "Standard Cell Libraries",
            "Synthesis & SDC Constraints",
            "Clock Domain Crossing (CDC)",
            "IR Drop & Electromigration",
            "VLSI Interview Prep",
        ]
    }
