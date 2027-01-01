import React, { useState, useEffect } from 'react';
import { X, Cpu, Server, CheckCircle2, AlertCircle, RefreshCw, Key, Shield } from 'lucide-react';
import { ChatbotConfig } from '../types/chatbot';
import { fetchChatbotConfig, updateChatbotConfig } from '../services/api';

interface ChatbotConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfigUpdated?: (config: ChatbotConfig) => void;
}

export const ChatbotConfigModal: React.FC<ChatbotConfigModalProps> = ({
  isOpen,
  onClose,
  onConfigUpdated,
}) => {
  const [config, setConfig] = useState<ChatbotConfig | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form states
  const [primaryEnabled, setPrimaryEnabled] = useState(true);
  const [primaryProvider, setPrimaryProvider] = useState('gemini');
  const [primaryApiKey, setPrimaryApiKey] = useState('');
  const [primaryModel, setPrimaryModel] = useState('gemini-2.5-flash');

  const [ollamaEnabled, setOllamaEnabled] = useState(true);
  const [ollamaBaseUrl, setOllamaBaseUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState('llama3');
  const [ollamaTimeout, setOllamaTimeout] = useState(60);

  useEffect(() => {
    if (isOpen) {
      loadConfig();
    }
  }, [isOpen]);

  async function loadConfig() {
    try {
      setLoading(true);
      setError(null);
      const cfg = await fetchChatbotConfig();
      setConfig(cfg);
      setPrimaryEnabled(cfg.primary_llm_enabled);
      setPrimaryProvider(cfg.primary_llm_provider || 'gemini');
      setPrimaryModel(cfg.primary_llm_model || 'gemini-2.5-flash');
      setOllamaEnabled(cfg.ollama_enabled);
      setOllamaBaseUrl(cfg.ollama_base_url || 'http://localhost:11434');
      setOllamaModel(cfg.ollama_model || 'llama3');
      setOllamaTimeout(cfg.ollama_timeout || 60);
    } catch (err: any) {
      setError('Failed to fetch current chatbot configuration from server.');
    } finally {
      setLoading(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    try {
      setSaving(true);
      setError(null);
      setSaveSuccess(false);
      const updates: any = {
        primary_llm_enabled: primaryEnabled,
        primary_llm_provider: primaryProvider,
        primary_llm_model: primaryModel,
        ollama_enabled: ollamaEnabled,
        ollama_base_url: ollamaBaseUrl,
        ollama_model: ollamaModel,
        ollama_timeout: ollamaTimeout,
      };
      if (primaryApiKey.trim()) {
        updates.primary_llm_api_key = primaryApiKey.trim();
      }
      const updated = await updateChatbotConfig(updates);
      setConfig(updated);
      setSaveSuccess(true);
      if (onConfigUpdated) onConfigUpdated(updated);
      setTimeout(() => setSaveSuccess(false), 3000);
    } catch (err: any) {
      setError(err.message || 'Failed to save configuration.');
    } finally {
      setSaving(false);
    }
  }

  if (!isOpen) return null;

  return (
    <div
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        width: '100vw',
        height: '100vh',
        backgroundColor: 'rgba(15, 23, 42, 0.65)',
        backdropFilter: 'blur(4px)',
        zIndex: 9999,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '20px',
      }}
      onClick={onClose}
    >
      <div
        className="glass-panel animate-fade-in"
        style={{
          width: '100%',
          maxWidth: '580px',
          backgroundColor: '#ffffff',
          borderRadius: '12px',
          boxShadow: '0 20px 40px rgba(0, 0, 0, 0.2)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          maxHeight: '90vh',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div
          style={{
            padding: '16px 20px',
            borderBottom: '1px solid var(--border-subtle)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            backgroundColor: '#f8fafc',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div
              style={{
                width: '32px',
                height: '32px',
                borderRadius: '8px',
                backgroundColor: '#e0f2fe',
                color: '#0284c7',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Cpu size={18} />
            </div>
            <div>
              <h2 style={{ fontSize: '15px', fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                Investigation AI & Model Architecture
              </h2>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                Configure Primary Online LLM with Automatic Local Ollama Fallback
              </div>
            </div>
          </div>
          <button
            onClick={onClose}
            className="btn btn-ghost"
            style={{ padding: '4px', borderRadius: '6px' }}
          >
            <X size={18} />
          </button>
        </div>

        {/* Modal Body */}
        <form onSubmit={handleSave} style={{ overflowY: 'auto', padding: '20px', display: 'flex', flexDirection: 'column', gap: '18px' }}>
          {error && (
            <div
              style={{
                padding: '10px 14px',
                borderRadius: '6px',
                backgroundColor: '#fee2e2',
                color: '#991b1b',
                fontSize: '12px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
              }}
            >
              <AlertCircle size={16} />
              <span>{error}</span>
            </div>
          )}

          {saveSuccess && (
            <div
              style={{
                padding: '10px 14px',
                borderRadius: '6px',
                backgroundColor: '#dcfce7',
                color: '#166534',
                fontSize: '12px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
              }}
            >
              <CheckCircle2 size={16} />
              <span>Settings updated successfully! Model probe verified.</span>
            </div>
          )}

          {/* Section 1: Primary Online LLM */}
          <div style={{ border: '1px solid var(--border-subtle)', borderRadius: '8px', padding: '14px', backgroundColor: '#fcfcfd' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Server size={16} color="var(--accent-cyan)" />
                <strong style={{ fontSize: '13px', color: 'var(--text-primary)' }}>Primary Online LLM</strong>
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={primaryEnabled}
                  onChange={(e) => setPrimaryEnabled(e.target.checked)}
                />
                Enabled
              </label>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '10px' }}>
              <div>
                <label style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'block', marginBottom: '4px' }}>
                  Provider
                </label>
                <select
                  value={primaryProvider}
                  onChange={(e) => setPrimaryProvider(e.target.value)}
                  disabled={!primaryEnabled}
                  style={{
                    width: '100%',
                    padding: '7px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--border-subtle)',
                    fontSize: '12.5px',
                  }}
                >
                  <option value="gemini">Google Gemini (Recommended)</option>
                  <option value="openai">OpenAI (GPT-4o / GPT-4o-mini)</option>
                  <option value="groq">Groq (Llama-3-70B)</option>
                </select>
              </div>

              <div>
                <label style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'block', marginBottom: '4px' }}>
                  Model Name
                </label>
                <input
                  type="text"
                  value={primaryModel}
                  onChange={(e) => setPrimaryModel(e.target.value)}
                  disabled={!primaryEnabled}
                  placeholder="gemini-2.5-flash / gpt-4o-mini"
                  style={{
                    width: '100%',
                    padding: '7px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--border-subtle)',
                    fontSize: '12px',
                  }}
                />
              </div>
            </div>

            <div>
              <label style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '4px' }}>
                <Key size={12} /> API Key {config?.has_primary_api_key && <span style={{ color: '#16a34a' }}>(Configured in env)</span>}
              </label>
              <input
                type="password"
                value={primaryApiKey}
                onChange={(e) => setPrimaryApiKey(e.target.value)}
                disabled={!primaryEnabled}
                placeholder={config?.has_primary_api_key ? '••••••••••••••••••••••••' : 'Enter API Key to enable online model'}
                style={{
                  width: '100%',
                  padding: '7px 10px',
                  borderRadius: '6px',
                  border: '1px solid var(--border-subtle)',
                  fontSize: '12px',
                  fontFamily: 'monospace',
                }}
              />
            </div>
          </div>

          {/* Section 2: Local Ollama Fallback */}
          <div style={{ border: '1px solid var(--border-subtle)', borderRadius: '8px', padding: '14px', backgroundColor: '#fcfcfd' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Cpu size={16} color="var(--accent-purple)" />
                <strong style={{ fontSize: '13px', color: 'var(--text-primary)' }}>Local Ollama Fallback</strong>
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={ollamaEnabled}
                  onChange={(e) => setOllamaEnabled(e.target.checked)}
                />
                Enabled
              </label>
            </div>

            <div style={{ marginBottom: '10px' }}>
              <div
                style={{
                  padding: '8px 12px',
                  borderRadius: '6px',
                  backgroundColor: config?.ollama_available ? '#f0fdf4' : '#fffbeb',
                  border: config?.ollama_available ? '1px solid #bbf7d0' : '1px solid #fef3c7',
                  fontSize: '11.5px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                }}
              >
                <span style={{ color: config?.ollama_available ? '#166534' : '#92400e', fontWeight: 600 }}>
                  {config?.ollama_available
                    ? `✓ Ollama Daemon Running (${config.available_ollama_models.length} model(s) installed)`
                    : '⚠ Ollama Offline (Auto-fallback to Extractive Local Analyzer)'}
                </span>
                <button
                  type="button"
                  onClick={loadConfig}
                  className="btn btn-ghost"
                  style={{ padding: '2px 6px', fontSize: '11px', display: 'flex', alignItems: 'center', gap: '4px' }}
                >
                  <RefreshCw size={11} /> Recheck
                </button>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr', gap: '12px', marginBottom: '10px' }}>
              <div>
                <label style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'block', marginBottom: '4px' }}>
                  Ollama Base URL
                </label>
                <input
                  type="text"
                  value={ollamaBaseUrl}
                  onChange={(e) => setOllamaBaseUrl(e.target.value)}
                  disabled={!ollamaEnabled}
                  placeholder="http://localhost:11434"
                  style={{
                    width: '100%',
                    padding: '7px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--border-subtle)',
                    fontSize: '12px',
                    fontFamily: 'monospace',
                  }}
                />
              </div>

              <div>
                <label style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'block', marginBottom: '4px' }}>
                  Local Model
                </label>
                <input
                  type="text"
                  value={ollamaModel}
                  onChange={(e) => setOllamaModel(e.target.value)}
                  disabled={!ollamaEnabled}
                  placeholder="llama3 / mistral"
                  style={{
                    width: '100%',
                    padding: '7px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--border-subtle)',
                    fontSize: '12px',
                  }}
                />
              </div>
            </div>
          </div>

          {/* Guaranteed Zero-Crash Notice */}
          <div
            style={{
              padding: '10px 12px',
              borderRadius: '6px',
              backgroundColor: '#f8fafc',
              border: '1px solid var(--border-subtle)',
              fontSize: '11px',
              color: 'var(--text-secondary)',
              display: 'flex',
              alignItems: 'flex-start',
              gap: '8px',
            }}
          >
            <Shield size={14} color="#0284c7" style={{ marginTop: '2px', flexShrink: 0 }} />
            <div>
              <strong>Guaranteed Resilience & Zero-Hallucination:</strong> If the primary API experiences network timeouts, quota limits, or disconnection, the system automatically falls back to local Ollama. If Ollama is also offline, the local deterministic extractive analyzer answers without crashing.
            </div>
          </div>

          {/* Action buttons */}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '10px' }}>
            <button
              type="button"
              onClick={onClose}
              className="btn btn-ghost"
              style={{ padding: '8px 16px', fontSize: '13px' }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="btn btn-primary"
              style={{ padding: '8px 18px', fontSize: '13px', display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              {saving ? <RefreshCw size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
              <span>{saving ? 'Saving...' : 'Apply & Save Config'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
