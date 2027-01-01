import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  Send,
  Sparkles,
  Bot,
  User,
  ShieldCheck,
  Cpu,
  Settings,
  Trash2,
  ChevronDown,
  ChevronUp,
  Link2,
  AlertTriangle,
  FileCheck,
  Network,
} from 'lucide-react';
import { ChatMessage, ValidatedChatbotResponse, ChatbotConfig } from '../types/chatbot';
import { askCaseChatbot, fetchSuggestedQuestions, fetchChatbotConfig, clearChatbotHistory } from '../services/api';
import { ChatbotConfigModal } from './ChatbotConfigModal';

interface CaseChatbotPanelProps {
  caseId: string;
  onSelectEntity?: (entityId: string, entityType: string) => void;
  onSelectCase?: (caseId: string) => void;
}

export const CaseChatbotPanel: React.FC<CaseChatbotPanelProps> = ({
  caseId,
  onSelectEntity,
  onSelectCase,
}) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputQuestion, setInputQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [suggestedQuestions, setSuggestedQuestions] = useState<string[]>([]);
  const [isConfigOpen, setIsConfigOpen] = useState(false);
  const [config, setConfig] = useState<ChatbotConfig | null>(null);
  const [isExpanded, setIsExpanded] = useState(true);

  const [executionMode, setExecutionMode] = useState<'auto' | 'instant' | 'ollama'>('auto');

  // Per-case isolated session ID
  const sessionIdRef = useRef<string>(`session-${caseId}-${Date.now()}`);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // When caseId changes, isolate memory and reset conversation
  useEffect(() => {
    sessionIdRef.current = `session-${caseId}-${Date.now()}`;
    setMessages([
      {
        id: `intro-${Date.now()}`,
        role: 'assistant',
        content: `I am your **Case Investigation Assistant** for case **${caseId}**.\n\nAll my responses are strictly grounded in this case dossier with **zero hallucination**. I distinguish documented case facts from algorithmic analysis and cite verifiable evidence.`,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ]);

    loadSuggestedQuestions();
    loadConfig();
  }, [caseId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  async function loadSuggestedQuestions() {
    try {
      const q = await fetchSuggestedQuestions(caseId);
      setSuggestedQuestions(q);
    } catch {
      setSuggestedQuestions([
        'Summarize this case',
        'Who is involved?',
        'Show the timeline',
        'What evidence exists?',
        'Why is this case connected to other cases?',
        'What are the strongest relationships?',
      ]);
    }
  }

  async function loadConfig() {
    try {
      const cfg = await fetchChatbotConfig();
      setConfig(cfg);
    } catch {
      // ignore
    }
  }

  async function handleSendQuestion(textToSend?: string) {
    const q = (textToSend || inputQuestion).trim();
    if (!q || loading) return;

    setInputQuestion('');

    const userMessage: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: q,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMessage]);
    setLoading(true);

    try {
      // Build lightweight conversation history for this case, excluding intro messages
      const history = messages
        .filter((m) => !m.id.startsWith('intro'))
        .map((m) => ({ role: m.role, content: m.content }));

      // Race with a 12s timeout: if Ollama is slow on CPU, automatically fetch instant verified answer
      const fetchPromise = askCaseChatbot(
        caseId,
        q,
        sessionIdRef.current,
        history,
        executionMode
      );

      const timeoutPromise = new Promise<null>((resolve) => {
        setTimeout(() => resolve(null), 12000);
      });

      let resp: ValidatedChatbotResponse | null = await Promise.race([fetchPromise, timeoutPromise]);

      if (!resp) {
        // Timed out waiting for slow local model; retrieve via instant analyzer
        resp = await askCaseChatbot(
          caseId,
          q,
          sessionIdRef.current,
          history,
          'instant'
        );
      }

      const assistantMessage: ChatMessage = {
        id: `assistant-${Date.now()}`,
        role: 'assistant',
        content: resp.answer,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        responseMeta: resp,
      };

      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err: any) {
      // If error occurred, attempt instant fallback before failing
      try {
        const instantResp = await askCaseChatbot(
          caseId,
          q,
          sessionIdRef.current,
          [],
          'instant'
        );
        const fallbackMessage: ChatMessage = {
          id: `assistant-${Date.now()}`,
          role: 'assistant',
          content: instantResp.answer,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          responseMeta: instantResp,
        };
        setMessages((prev) => [...prev, fallbackMessage]);
      } catch {
        const errorMessage: ChatMessage = {
          id: `err-${Date.now()}`,
          role: 'assistant',
          content: `Investigation query failed: ${err.message || 'Server communication error.'}`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        };
        setMessages((prev) => [...prev, errorMessage]);
      }
    } finally {
      setLoading(false);
    }
  }

  function handleClearChat() {
    clearChatbotHistory(sessionIdRef.current, caseId);
    setMessages([
      {
        id: `intro-${Date.now()}`,
        role: 'assistant',
        content: `Investigation memory cleared for **${caseId}**. Ask a new question about this case below.`,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ]);
  }

  // Model status badge styling
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant' && m.responseMeta);
  const activeSource = lastAssistant?.responseMeta?.source || (config?.has_primary_api_key ? 'primary_llm' : (config?.ollama_available ? 'local_ollama' : 'local_analyzer'));
  const activeLabel = lastAssistant?.responseMeta?.source_label || (activeSource === 'primary_llm' ? `Online Model (${config?.primary_llm_provider || 'Gemini'})` : (activeSource === 'local_ollama' ? `Local Ollama (${config?.ollama_model || 'llama3'})` : 'Offline Local Analyzer'));
  const isFallback = lastAssistant?.responseMeta?.is_fallback || false;

  return (
    <div
      className="glass-panel"
      style={{
        marginTop: '28px',
        border: '1px solid #bae6fd',
        borderRadius: '10px',
        backgroundColor: '#ffffff',
        overflow: 'hidden',
        boxShadow: '0 4px 16px rgba(2, 132, 199, 0.08)',
      }}
    >
      {/* Chatbot Top Bar */}
      <div
        style={{
          padding: '14px 18px',
          borderBottom: isExpanded ? '1px solid var(--border-subtle)' : 'none',
          backgroundColor: '#f8fafc',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '10px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <div
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '8px',
              backgroundColor: '#0284c7',
              color: '#ffffff',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Bot size={18} />
          </div>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <h3 style={{ fontSize: '14px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                Ask About This Case ({caseId})
              </h3>
              <span
                style={{
                  fontSize: '10.5px',
                  fontWeight: 700,
                  padding: '2px 7px',
                  borderRadius: '4px',
                  backgroundColor: '#dcfce7',
                  color: '#15803d',
                  border: '1px solid #bbf7d0',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px',
                }}
              >
                <ShieldCheck size={11} /> Grounded Assistant
              </span>
            </div>
            <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
              Interactive case exploration powered by Case Dossier, Timeline & Relationship Engine
            </div>
          </div>
        </div>

        {/* Right side telemetry & controls */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          {/* Execution Mode Selector */}
          <div style={{ display: 'inline-flex', backgroundColor: '#e2e8f0', borderRadius: '6px', padding: '2px', gap: '2px' }}>
            <button
              type="button"
              onClick={() => setExecutionMode('auto')}
              style={{
                fontSize: '11px',
                fontWeight: executionMode === 'auto' ? 700 : 500,
                padding: '3px 8px',
                borderRadius: '4px',
                border: 'none',
                backgroundColor: executionMode === 'auto' ? '#ffffff' : 'transparent',
                color: executionMode === 'auto' ? '#0284c7' : '#64748b',
                boxShadow: executionMode === 'auto' ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                cursor: 'pointer',
              }}
              title="Auto Mode: Queries AI model with automatic instant fallback"
            >
              Auto
            </button>
            <button
              type="button"
              onClick={() => setExecutionMode('instant')}
              style={{
                fontSize: '11px',
                fontWeight: executionMode === 'instant' ? 700 : 500,
                padding: '3px 8px',
                borderRadius: '4px',
                border: 'none',
                backgroundColor: executionMode === 'instant' ? '#ffffff' : 'transparent',
                color: executionMode === 'instant' ? '#16a34a' : '#64748b',
                boxShadow: executionMode === 'instant' ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                cursor: 'pointer',
              }}
              title="Instant Grounded Mode: 0ms deterministic answers from verified case facts"
            >
              ⚡ Instant (0s)
            </button>
            <button
              type="button"
              onClick={() => setExecutionMode('ollama')}
              style={{
                fontSize: '11px',
                fontWeight: executionMode === 'ollama' ? 700 : 500,
                padding: '3px 8px',
                borderRadius: '4px',
                border: 'none',
                backgroundColor: executionMode === 'ollama' ? '#ffffff' : 'transparent',
                color: executionMode === 'ollama' ? '#7e22ce' : '#64748b',
                boxShadow: executionMode === 'ollama' ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                cursor: 'pointer',
              }}
              title="Local Neural AI: Direct execution on local Ollama"
            >
              🧠 Local AI
            </button>
          </div>

          {/* Model indicator badge (Section 10 Requirement) */}
          <span
            style={{
              fontSize: '11px',
              fontWeight: 600,
              padding: '4px 10px',
              borderRadius: '20px',
              backgroundColor: activeSource === 'primary_llm' ? '#e0f2fe' : (activeSource === 'local_ollama' ? '#f3e8ff' : '#fef3c7'),
              color: activeSource === 'primary_llm' ? '#0369a1' : (activeSource === 'local_ollama' ? '#7e22ce' : '#92400e'),
              border: activeSource === 'primary_llm' ? '1px solid #bae6fd' : (activeSource === 'local_ollama' ? '1px solid #e9d5ff' : '1px solid #fde68a'),
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              fontFamily: 'var(--font-mono)',
            }}
            title={lastAssistant?.responseMeta?.fallback_reason || 'Operational model mode'}
          >
            {activeSource === 'local_ollama' ? <Cpu size={12} /> : (activeSource === 'primary_llm' ? <Sparkles size={12} /> : <FileCheck size={12} />)}
            <span>
              {isFallback ? `Offline mode — answered using ${activeLabel}` : `AI Source: ${activeLabel}`}
            </span>
          </span>

          <button
            onClick={() => setIsConfigOpen(true)}
            className="btn btn-ghost"
            style={{ padding: '6px 8px', fontSize: '12px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
            title="Configure Primary LLM and Local Ollama Fallback"
          >
            <Settings size={14} />
            <span style={{ fontSize: '11px' }}>AI Model</span>
          </button>

          <button
            onClick={handleClearChat}
            className="btn btn-ghost"
            style={{ padding: '6px 8px', fontSize: '12px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}
            title="Clear conversation history for this case"
          >
            <Trash2 size={14} />
          </button>

          <button
            onClick={() => setIsExpanded(!isExpanded)}
            className="btn btn-ghost"
            style={{ padding: '6px', borderRadius: '4px' }}
          >
            {isExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </button>
        </div>
      </div>

      {/* Expandable Chat Body */}
      {isExpanded && (
        <div style={{ display: 'flex', flexDirection: 'column' }}>
          {/* Quick Suggested Questions Chips (Section 14 Requirement) */}
          <div
            style={{
              padding: '10px 18px',
              backgroundColor: '#f8fafc',
              borderBottom: '1px solid var(--border-subtle)',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              overflowX: 'auto',
              whiteSpace: 'nowrap',
            }}
          >
            <span style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-muted)', marginRight: '4px', display: 'flex', alignItems: 'center', gap: '4px' }}>
              <Sparkles size={12} color="#0284c7" /> Suggested Questions:
            </span>
            {suggestedQuestions.map((q, idx) => (
              <button
                key={idx}
                onClick={() => handleSendQuestion(q)}
                disabled={loading}
                style={{
                  fontSize: '11.5px',
                  fontWeight: 500,
                  padding: '4px 10px',
                  borderRadius: '16px',
                  border: '1px solid #bae6fd',
                  backgroundColor: '#ffffff',
                  color: '#0369a1',
                  cursor: loading ? 'not-allowed' : 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px',
                  transition: 'all 0.15s ease',
                  flexShrink: 0,
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.backgroundColor = '#e0f2fe';
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.backgroundColor = '#ffffff';
                }}
              >
                {q}
              </button>
            ))}
          </div>

          {/* Conversation Stream */}
          <div
            style={{
              padding: '18px',
              maxHeight: '440px',
              minHeight: '220px',
              overflowY: 'auto',
              display: 'flex',
              flexDirection: 'column',
              gap: '16px',
              backgroundColor: '#fafbfc',
            }}
          >
            {messages.map((m) => {
              const isUser = m.role === 'user';
              const meta = m.responseMeta;

              return (
                <div
                  key={m.id}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: isUser ? 'flex-end' : 'flex-start',
                    maxWidth: '100%',
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'flex-start',
                      gap: '10px',
                      maxWidth: '85%',
                      flexDirection: isUser ? 'row-reverse' : 'row',
                    }}
                  >
                    <div
                      style={{
                        width: '28px',
                        height: '28px',
                        borderRadius: '50%',
                        backgroundColor: isUser ? '#0284c7' : '#047857',
                        color: '#ffffff',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        flexShrink: 0,
                        fontSize: '12px',
                      }}
                    >
                      {isUser ? <User size={15} /> : <Bot size={15} />}
                    </div>

                    <div
                      style={{
                        backgroundColor: isUser ? '#0284c7' : '#ffffff',
                        color: isUser ? '#ffffff' : 'var(--text-primary)',
                        padding: '12px 16px',
                        borderRadius: isUser ? '14px 14px 2px 14px' : '14px 14px 14px 2px',
                        border: isUser ? 'none' : '1px solid var(--border-subtle)',
                        boxShadow: '0 2px 6px rgba(0,0,0,0.04)',
                        fontSize: '13px',
                        lineHeight: 1.55,
                        whiteSpace: 'pre-line',
                      }}
                    >
                      {/* Fact vs Derived Analysis Badge */}
                      {!isUser && meta && (
                        <div style={{ marginBottom: '8px', display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                          {meta.is_derived_analysis ? (
                            <span
                              style={{
                                fontSize: '10px',
                                fontWeight: 700,
                                textTransform: 'uppercase',
                                padding: '2px 6px',
                                borderRadius: '4px',
                                backgroundColor: '#fef3c7',
                                color: '#b45309',
                                border: '1px solid #fde68a',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '3px',
                              }}
                            >
                              <Network size={10} /> Derived Analysis ({meta.analysis_basis.join(', ')})
                            </span>
                          ) : (
                            <span
                              style={{
                                fontSize: '10px',
                                fontWeight: 700,
                                textTransform: 'uppercase',
                                padding: '2px 6px',
                                borderRadius: '4px',
                                backgroundColor: '#dcfce7',
                                color: '#15803d',
                                border: '1px solid #bbf7d0',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '3px',
                              }}
                            >
                              <CheckCircleIcon /> Documented Case Fact
                            </span>
                          )}
                        </div>
                      )}

                      <div>
                        {m.content.split('\n').map((line, lIdx) => {
                          const trimmed = line.trim();
                          const isH3 = trimmed.startsWith('### ');
                          const isH2 = trimmed.startsWith('## ');
                          const cleanLine = isH3 ? trimmed.slice(4) : isH2 ? trimmed.slice(3) : line;
                          const parts = cleanLine.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((part, pIdx) => {
                            if (part.startsWith('**') && part.endsWith('**')) {
                              return <strong key={pIdx}>{part.slice(2, -2)}</strong>;
                            }
                            if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
                              return <em key={pIdx}>{part.slice(1, -1)}</em>;
                            }
                            return <React.Fragment key={pIdx}>{part}</React.Fragment>;
                          });
                          if (isH3 || isH2) {
                            return (
                              <div key={lIdx} style={{ fontWeight: 700, fontSize: isH2 ? '15px' : '14px', marginTop: lIdx > 0 ? '8px' : 0, marginBottom: '4px', color: 'var(--text-primary)' }}>
                                {parts}
                              </div>
                            );
                          }
                          return (
                            <div key={lIdx} style={{ minHeight: trimmed === '' ? '6px' : undefined }}>
                              {parts}
                            </div>
                          );
                        })}
                      </div>

                      {/* Clickable Source Badges (Section 4 & 15 Requirement) */}
                      {!isUser && meta && meta.sources && meta.sources.length > 0 && (
                        <div
                          style={{
                            marginTop: '12px',
                            paddingTop: '10px',
                            borderTop: '1px solid var(--border-subtle)',
                            fontSize: '11px',
                          }}
                        >
                          <div style={{ fontWeight: 700, color: 'var(--text-muted)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '4px' }}>
                            <Link2 size={11} /> Clickable Verified Sources:
                          </div>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                            {meta.sources.map((src, sIdx) => (
                              <button
                                key={sIdx}
                                onClick={() => {
                                  if (onSelectEntity) {
                                    onSelectEntity(src.id, src.type);
                                  }
                                }}
                                style={{
                                  fontSize: '11px',
                                  padding: '3px 8px',
                                  borderRadius: '4px',
                                  backgroundColor: '#f1f5f9',
                                  border: '1px solid #cbd5e1',
                                  color: '#0f172a',
                                  cursor: 'pointer',
                                  fontWeight: 600,
                                  display: 'inline-flex',
                                  alignItems: 'center',
                                  gap: '4px',
                                }}
                                title={`Click to spotlight ${src.id} in graph / investigation dossier`}
                              >
                                <span style={{ color: '#0284c7' }}>#{src.id}</span>
                                <span>{src.label}</span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>

                  <span
                    style={{
                      fontSize: '10px',
                      color: 'var(--text-muted)',
                      marginTop: '4px',
                      padding: isUser ? '0 8px 0 0' : '0 0 0 38px',
                    }}
                  >
                    {m.timestamp}
                  </span>
                </div>
              );
            })}

            {loading && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '6px 0' }}>
                <div
                  style={{
                    width: '28px',
                    height: '28px',
                    borderRadius: '50%',
                    backgroundColor: '#047857',
                    color: '#ffffff',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Bot size={15} />
                </div>
                <div
                  style={{
                    backgroundColor: '#ffffff',
                    padding: '10px 16px',
                    borderRadius: '12px',
                    border: '1px solid var(--border-subtle)',
                    fontSize: '12.5px',
                    color: 'var(--text-muted)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px',
                  }}
                >
                  <span
                    style={{
                      width: '8px',
                      height: '8px',
                      borderRadius: '50%',
                      backgroundColor: '#0284c7',
                      animation: 'pulse 1s infinite',
                    }}
                  />
                  <span>Grounding answer in case dossier and relationship indices...</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Chat Input Section */}
          <div
            style={{
              padding: '14px 18px',
              borderTop: '1px solid var(--border-subtle)',
              backgroundColor: '#ffffff',
              display: 'flex',
              gap: '10px',
              alignItems: 'center',
            }}
          >
            <input
              type="text"
              value={inputQuestion}
              onChange={(e) => setInputQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSendQuestion();
                }
              }}
              placeholder={`Ask about case ${caseId} (e.g. "Who is the suspect?", "Show the timeline", "Was Nitin convicted?")...`}
              disabled={loading}
              style={{
                flex: 1,
                padding: '11px 16px',
                borderRadius: '8px',
                border: '1px solid var(--border-subtle)',
                fontSize: '13px',
                outline: 'none',
                fontFamily: 'inherit',
                backgroundColor: '#f8fafc',
              }}
            />

            <button
              onClick={() => handleSendQuestion()}
              disabled={loading || !inputQuestion.trim()}
              className="btn btn-primary"
              style={{
                padding: '11px 18px',
                borderRadius: '8px',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                fontWeight: 600,
                fontSize: '13px',
                cursor: loading || !inputQuestion.trim() ? 'not-allowed' : 'pointer',
              }}
            >
              <Send size={15} />
              <span>Send</span>
            </button>
          </div>
        </div>
      )}

      {/* Model Configuration Modal */}
      <ChatbotConfigModal
        isOpen={isConfigOpen}
        onClose={() => setIsConfigOpen(false)}
        onConfigUpdated={(updated) => setConfig(updated)}
      />
    </div>
  );
};

function CheckCircleIcon() {
  return (
    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
      <path d="M20 6L9 17l-5-5" />
    </svg>
  );
}
