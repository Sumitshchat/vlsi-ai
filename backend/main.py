"""
VLSI-AI Backend — FastAPI + RAG + Gemini
"""
import os
import json
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional

load_dotenv()

# ─── App setup ───────────────────────────────────────────────────────────────
app = FastAPI(title="VLSI-AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.getenv("FRONTEND_URL", "http://localhost:3000"),
        "https://*.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── RAG Engine (lazy loaded on first request) ────────────────────────────────
rag_chain = None

def get_rag_chain():
    global rag_chain
    if rag_chain is not None:
        return rag_chain

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set in .env")

    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
    from langchain_community.vectorstores import FAISS
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    from langchain.schema import Document
    from langchain.chains import ConversationalRetrievalChain
    from langchain.memory import ConversationBufferWindowMemory
    from langchain.prompts import PromptTemplate

    # ── Load knowledge base ──────────────────────────────────────────────────
    kb_dir = Path(__file__).parent / "knowledge_base"
    docs = []
    for txt_file in kb_dir.glob("*.txt"):
        content = txt_file.read_text(encoding="utf-8")
        docs.append(Document(page_content=content, metadata={"source": txt_file.name}))

    if not docs:
        raise RuntimeError("No knowledge base files found in knowledge_base/")

    # ── Split into chunks ────────────────────────────────────────────────────
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    chunks = splitter.split_documents(docs)

    # ── Embeddings + Vector store ────────────────────────────────────────────
    embeddings = GoogleGenerativeAIEmbeddings(
        model="models/embedding-001",
        google_api_key=api_key
    )
    vectorstore = FAISS.from_documents(chunks, embeddings)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 5})

    # ── LLM ──────────────────────────────────────────────────────────────────
    llm = ChatGoogleGenerativeAI(
        model="gemini-1.5-flash",
        google_api_key=api_key,
        temperature=0.2,
    )

    # ── System prompt ─────────────────────────────────────────────────────────
    VLSI_PROMPT = PromptTemplate(
        input_variables=["context", "chat_history", "question"],
        template="""You are VLSI-AI, the world's most expert AI assistant specialized exclusively in VLSI (Very Large Scale Integration) design and Electronics Engineering.

You have deep mastery of:
- RTL Design (Verilog, SystemVerilog, VHDL)
- Static Timing Analysis (STA), setup/hold, clock domain crossing
- Physical Design: Floorplanning, Placement, CTS, Routing
- Verification: UVM, formal verification, coverage
- EDA Tools: Cadence, Synopsys, Mentor/Siemens
- CMOS circuits, transistor-level design
- Low power design, DFT, signoff flows
- Memory design (SRAM, DRAM, CAM)
- Standard cell libraries, process technology

RULES:
1. Answer ONLY electronics/VLSI questions. For anything else, politely redirect.
2. Always be precise and technically accurate.
3. Use code examples (Verilog/SystemVerilog/TCL) when helpful.
4. Explain complex topics step-by-step.
5. If you're unsure, say so — never make up technical specs.

Context from VLSI knowledge base:
{context}

Conversation history:
{chat_history}

Question: {question}

VLSI Expert Answer:"""
    )

    # ── Memory ────────────────────────────────────────────────────────────────
    memory = ConversationBufferWindowMemory(
        memory_key="chat_history",
        return_messages=True,
        output_key="answer",
        k=10,
    )

    # ── Chain ─────────────────────────────────────────────────────────────────
    rag_chain = ConversationalRetrievalChain.from_llm(
        llm=llm,
        retriever=retriever,
        memory=memory,
        combine_docs_chain_kwargs={"prompt": VLSI_PROMPT},
        return_source_documents=False,
        verbose=False,
    )
    return rag_chain


# ─── Request / Response models ────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = "default"

class ChatResponse(BaseModel):
    answer: str
    session_id: str

class HealthResponse(BaseModel):
    status: str
    message: str


# ─── Routes ───────────────────────────────────────────────────────────────────
@app.get("/", response_model=HealthResponse)
def root():
    return {"status": "ok", "message": "VLSI-AI backend is running 🔬"}


@app.get("/health", response_model=HealthResponse)
def health():
    return {"status": "ok", "message": "VLSI-AI is healthy"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    try:
        chain = get_rag_chain()
        result = chain.invoke({"question": req.message})
        return ChatResponse(
            answer=result.get("answer", "I could not generate a response. Please try again."),
            session_id=req.session_id or "default",
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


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
