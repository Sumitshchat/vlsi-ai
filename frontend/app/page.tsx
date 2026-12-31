"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import {
  Send,
  Bot,
  User,
  Cpu,
  Trash2,
  ChevronDown,
  Zap,
  BookOpen,
  Code2,
  CircuitBoard,
  Target,
  Activity,
} from "lucide-react";

// ─── Types ───────────────────────────────────────────────────────────────────
type ModeId = "tutor" | "debugger" | "interview" | "timing_report";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
}

const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  .trim()
  .replace(/\/+$/, "");

function createSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `sess_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

// ─── Modes & Suggestions ─────────────────────────────────────────────────────
const MODES: { id: ModeId; label: string; shortLabel: string; icon: any; placeholder: string }[] = [
  {
    id: "tutor",
    label: "Concept Tutor",
    shortLabel: "Tutor",
    icon: BookOpen,
    placeholder: "Ask any VLSI concept (STA, CDC, CMOS, Physical Design, UVM)...",
  },
  {
    id: "debugger",
    label: "RTL / SDC Debugger",
    shortLabel: "Debugger",
    icon: Code2,
    placeholder: "Paste Verilog, SystemVerilog, or SDC constraints to debug...",
  },
  {
    id: "interview",
    label: "Mock Interview",
    shortLabel: "Interview",
    icon: Target,
    placeholder: "Type 'Start RTL/STA interview' or type your answer...",
  },
  {
    id: "timing_report",
    label: "Timing Analyzer",
    shortLabel: "Timing",
    icon: Activity,
    placeholder: "Paste a PrimeTime/Tempus timing report or setup/hold slack scenario...",
  },
];

const SUGGESTIONS_BY_MODE: Record<ModeId, { icon: string; text: string }[]> = {
  tutor: [
    { icon: "⚡", text: "Explain setup and hold time violations with equations" },
    { icon: "🔬", text: "Why does 2-FF sync fail on multi-bit buses and how does Gray-code FIFO fix it?" },
    { icon: "📐", text: "Explain OCV, AOCV, POCV, and CPPR in Static Timing Analysis" },
    { icon: "🔋", text: "Explain clock gating (ICG), power gating, and Multi-Vt techniques" },
    { icon: "🧠", text: "Explain 6T SRAM cell ratio (CR) and pull-up ratio (PR) sizing" },
    { icon: "🛠️", text: "What is Antenna Effect and Electromigration and how do we fix them?" },
  ],
  debugger: [
    {
      icon: "🐛",
      text: "Debug this Verilog FSM for latches and blocking/non-blocking bugs:\nalways @(posedge clk) q = d;\nalways @(*) begin if (en) out = in; end",
    },
    {
      icon: "⏱️",
      text: "Review this SDC: set_multicycle_path 2 -setup -from [get_clocks clk1] -to [get_clocks clk2]",
    },
    {
      icon: "🔄",
      text: "Write a synthesizable glitch-free 2:1 clock mux in SystemVerilog",
    },
    {
      icon: "🧪",
      text: "Write an SVA assertion checking that ack arrives 1 to 3 cycles after req",
    },
  ],
  interview: [
    { icon: "🎯", text: "Start a Qualcomm/NVIDIA style RTL & STA mock interview" },
    { icon: "💻", text: "Ask me a hard Clock Domain Crossing (CDC) interview question" },
    { icon: "⚡", text: "Give me a setup/hold numerical problem with clock skew" },
    { icon: "🏗️", text: "Quiz me on Physical Design, CTS, and IR drop" },
  ],
  timing_report: [
    {
      icon: "📊",
      text: "FF1 T_cq=1.2ns, T_comb=5.5ns, FF2 T_setup=0.8ns, T_hold=0.4ns, skew=+0.5ns. Find max frequency and hold slack.",
    },
    {
      icon: "🚨",
      text: "I have a -0.45ns setup violation on a 16-stage mux path with HVT cells and high fanout. How do I close timing?",
    },
    {
      icon: "⏱️",
      text: "How do I fix a -0.18ns hold violation on a shift-register path without hurting setup?",
    },
    {
      icon: "🔍",
      text: "How do I debug a PrimeTime report showing large transition time and net delay?",
    },
  ],
};

// ─── Main Page ────────────────────────────────────────────────────────────────
export default function Home() {
  const [mode, setMode] = useState<ModeId>("tutor");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [showScroll, setShowScroll] = useState(false);
  const sessionIdRef = useRef<string>(createSessionId());
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const chatContainerRef = useRef<HTMLDivElement>(null);

  const currentMode = MODES.find((m) => m.id === mode) || MODES[0];
  const suggestions = SUGGESTIONS_BY_MODE[mode];

  // Auto-scroll to bottom
  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  // Show scroll-down button
  useEffect(() => {
    const el = chatContainerRef.current;
    if (!el) return;
    const handler = () => {
      setShowScroll(el.scrollHeight - el.scrollTop - el.clientHeight > 200);
    };
    el.addEventListener("scroll", handler);
    return () => el.removeEventListener("scroll", handler);
  }, []);

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
    }
  }, [input]);

  const sendMessage = useCallback(
    async (text?: string) => {
      const msg = (text ?? input).trim();
      if (!msg || loading) return;
      setInput("");

      const userMsg: Message = {
        id: Date.now().toString(),
        role: "user",
        content: msg,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, userMsg]);
      setLoading(true);

      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 50000);

      try {
        const res = await fetch(`${API_URL}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: controller.signal,
          body: JSON.stringify({
            message: msg,
            session_id: sessionIdRef.current,
            mode,
          }),
        });

        if (!res.ok) {
          const errBody = await res.json().catch(() => null);
          const detail = errBody?.detail || `Server error (${res.status})`;
          throw new Error(detail);
        }

        const data = await res.json();

        const aiMsg: Message = {
          id: (Date.now() + 1).toString(),
          role: "assistant",
          content: data.answer,
          timestamp: new Date(),
        };
        setMessages((prev) => [...prev, aiMsg]);
      } catch (err: any) {
        const isAbort = err?.name === "AbortError";
        const isNetworkErr =
          err instanceof TypeError ||
          String(err?.message || "").toLowerCase().includes("failed to fetch");
        const errorText = isAbort
          ? "⚠️ **Request Timed Out** — The server took too long to respond (free-tier cold start or busy AI model). Please try again."
          : isNetworkErr
          ? "⚠️ **Backend Unreachable** — The VLSI-AI server may be waking up from sleep (~30s on free tier). Please wait a moment and try again."
          : `⚠️ **Backend Error** — ${err?.message || "Unexpected error occurred."}`;

        const errMsg: Message = {
          id: (Date.now() + 1).toString(),
          role: "assistant",
          content: errorText,
          timestamp: new Date(),
        };
        setMessages((prev) => [...prev, errMsg]);
      } finally {
        clearTimeout(timeoutId);
        setLoading(false);
      }
    },
    [input, loading, mode]
  );

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const clearChat = () => {
    setMessages([]);
    sessionIdRef.current = createSessionId();
  };

  return (
    <div className="flex flex-col h-screen bg-slate-950 overflow-hidden">
      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur-md shrink-0">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="relative">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shadow-lg shadow-indigo-500/30">
                <CircuitBoard className="w-5 h-5 text-white" />
              </div>
              <div className="absolute -bottom-0.5 -right-0.5 w-3 h-3 bg-emerald-400 rounded-full border-2 border-slate-900" />
            </div>
            <div>
              <h1 className="text-base font-bold text-white leading-tight">VLSI-AI</h1>
              <p className="text-xs text-slate-400 leading-tight">Expert VLSI Design Assistant</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden sm:flex items-center gap-1.5 text-xs text-emerald-400 bg-emerald-400/10 px-2.5 py-1 rounded-full border border-emerald-400/20">
              <Zap className="w-3 h-3" /> VLSI Expert AI
            </span>
            {messages.length > 0 && (
              <button
                onClick={clearChat}
                className="p-2 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-400/10 transition-colors"
                title="Clear chat"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>

        {/* ── Mode Selector Bar ──────────────────────────────────────────────── */}
        <div className="flex items-center gap-1.5 px-4 pb-2.5 overflow-x-auto">
          {MODES.map((m) => {
            const Icon = m.icon;
            const active = mode === m.id;
            return (
              <button
                key={m.id}
                onClick={() => setMode(m.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                  active
                    ? "bg-indigo-600 text-white shadow-sm shadow-indigo-500/30"
                    : "bg-slate-800/70 text-slate-400 hover:text-slate-200 hover:bg-slate-800 border border-slate-700/60"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{m.label}</span>
                <span className="sm:hidden">{m.shortLabel}</span>
              </button>
            );
          })}
        </div>
      </header>

      {/* ── Chat Area ──────────────────────────────────────────────────────── */}
      <div
        ref={chatContainerRef}
        className="flex-1 overflow-y-auto px-4 py-6 space-y-6 scroll-smooth"
      >
        {messages.length === 0 ? (
          /* Welcome screen */
          <div className="max-w-2xl mx-auto text-center space-y-8 pt-6">
            <div className="space-y-3">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center mx-auto shadow-2xl shadow-indigo-500/40">
                <Cpu className="w-9 h-9 text-white" />
              </div>
              <h2 className="text-2xl font-bold text-white">Welcome to VLSI-AI</h2>
              <p className="text-slate-400 text-sm max-w-md mx-auto leading-relaxed">
                Your specialized AI assistant for <span className="text-indigo-400 font-medium">VLSI design</span> —
                STA, CDC, RTL/SystemVerilog, UVM, Physical Design, and interview prep.
              </p>
            </div>

            {/* Suggestions for active mode */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left">
              {suggestions.map((s) => (
                <button
                  key={s.text}
                  onClick={() => sendMessage(s.text)}
                  className="flex items-start gap-3 p-3 rounded-xl bg-slate-900 border border-slate-800 hover:border-indigo-500/50 hover:bg-slate-800 transition-all text-sm text-slate-300 hover:text-white text-left group"
                >
                  <span className="text-lg shrink-0 mt-0.5">{s.icon}</span>
                  <span className="leading-snug line-clamp-3">{s.text}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          /* Messages */
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3 max-w-3xl mx-auto fade-in ${
                msg.role === "user" ? "flex-row-reverse" : "flex-row"
              }`}
            >
              {/* Avatar */}
              <div
                className={`shrink-0 w-8 h-8 rounded-lg flex items-center justify-center ${
                  msg.role === "user"
                    ? "bg-indigo-600"
                    : "bg-gradient-to-br from-indigo-500 to-purple-600"
                }`}
              >
                {msg.role === "user" ? (
                  <User className="w-4 h-4 text-white" />
                ) : (
                  <Bot className="w-4 h-4 text-white" />
                )}
              </div>

              {/* Bubble */}
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  msg.role === "user"
                    ? "bg-indigo-600 text-white rounded-tr-sm"
                    : "bg-slate-900 border border-slate-800 text-slate-100 rounded-tl-sm"
                }`}
              >
                {msg.role === "assistant" ? (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      code({ node, className, children, ...props }: any) {
                        const match = /language-(\w+)/.exec(className || "");
                        const isBlock = !props.inline;
                        return isBlock && match ? (
                          <SyntaxHighlighter
                            style={oneDark}
                            language={match[1]}
                            PreTag="div"
                            customStyle={{ margin: "0.75rem 0", borderRadius: "8px" }}
                          >
                            {String(children).replace(/\n$/, "")}
                          </SyntaxHighlighter>
                        ) : (
                          <code className={className} {...props}>
                            {children}
                          </code>
                        );
                      },
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                ) : (
                  <span className="whitespace-pre-wrap">{msg.content}</span>
                )}
              </div>
            </div>
          ))
        )}

        {/* Loading indicator */}
        {loading && (
          <div className="flex gap-3 max-w-3xl mx-auto fade-in">
            <div className="shrink-0 w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center">
              <Bot className="w-4 h-4 text-white" />
            </div>
            <div className="bg-slate-900 border border-slate-800 rounded-2xl rounded-tl-sm px-4 py-3">
              <div className="flex items-center gap-1.5">
                <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Scroll to bottom button */}
      {showScroll && (
        <button
          onClick={scrollToBottom}
          className="absolute bottom-24 right-6 w-9 h-9 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center shadow-lg hover:bg-slate-700 transition-colors"
        >
          <ChevronDown className="w-4 h-4 text-slate-300" />
        </button>
      )}

      {/* ── Input Area ─────────────────────────────────────────────────────── */}
      <div className="shrink-0 px-4 pb-4 pt-2 border-t border-slate-800 bg-slate-950">
        <div className="max-w-3xl mx-auto">
          <div className="flex gap-2 items-end bg-slate-900 border border-slate-700 rounded-2xl px-3 py-2 focus-within:border-indigo-500/60 transition-colors">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={currentMode.placeholder}
              rows={1}
              className="flex-1 bg-transparent resize-none text-sm text-slate-100 placeholder-slate-500 outline-none py-1.5 max-h-40"
            />
            <button
              onClick={() => sendMessage()}
              disabled={!input.trim() || loading}
              className="shrink-0 w-9 h-9 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-700 disabled:text-slate-500 flex items-center justify-center transition-colors mb-0.5"
            >
              <Send className="w-4 h-4 text-white" />
            </button>
          </div>
          <p className="text-center text-xs text-slate-600 mt-2">
            VLSI-AI specializes in RTL design, STA, physical design, verification &amp; EDA tools.
          </p>
        </div>
      </div>
    </div>
  );
}
