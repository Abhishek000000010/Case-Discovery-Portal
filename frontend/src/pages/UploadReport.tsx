import React, { useState, useRef } from 'react';
import {
  UploadCloud,
  FileText,
  CheckCircle2,
  AlertCircle,
  Share2,
  FolderSearch,
  Sparkles,
  Scale,
  MapPin,
  ShieldAlert,
  Calendar,
} from 'lucide-react';
import { uploadCasePdf } from '../services/api';

interface UploadReportProps {
  onSelectCase: (caseId: string) => void;
  onExploreGraph: (caseId: string) => void;
}

export const UploadReport: React.FC<UploadReportProps> = ({
  onSelectCase,
  onExploreGraph,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [titleOverride, setTitleOverride] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    setResult(null);
    const selected = e.target.files?.[0];
    if (selected) {
      if (!selected.name.toLowerCase().endsWith('.pdf')) {
        setError('Please select a valid .pdf crime report or court judgment.');
        return;
      }
      setFile(selected);
    }
  };

  const handleUpload = async () => {
    if (!file) {
      setError('Please choose a PDF file first.');
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await uploadCasePdf(file, titleOverride);
      setResult(data);
    } catch (err: any) {
      setError(err?.message || 'Failed to upload and analyze PDF.');
    } finally {
      setLoading(false);
    }
  };

  const rec = result?.extracted_record;

  return (
    <div style={{ padding: '24px 32px', maxWidth: '1080px', margin: '0 auto', width: '100%' }}>
      <div style={{ marginBottom: '24px' }}>
        <h1 style={{ fontSize: '22px', fontWeight: 700, color: 'var(--text-primary)', margin: 0 }}>
          Upload Crime Report (PDF)
        </h1>
        <p style={{ fontSize: '13px', color: 'var(--text-muted)', marginTop: '6px' }}>
          Upload a real PDF judgment or FIR. The portal automatically extracts clean text with PyMuPDF,
          identifies sections, weapons, location, and dates, saves it to the database, and finds related cases.
        </p>
      </div>

      {/* Upload Card */}
      <div
        style={{
          backgroundColor: '#ffffff',
          border: '1px solid var(--border-subtle)',
          borderRadius: '10px',
          padding: '24px',
          marginBottom: '24px',
        }}
      >
        <div
          onClick={() => fileInputRef.current?.click()}
          style={{
            border: '2px dashed #bae6fd',
            backgroundColor: '#f0f9ff',
            borderRadius: '8px',
            padding: '32px 20px',
            textAlign: 'center',
            cursor: 'pointer',
            marginBottom: '16px',
          }}
        >
          <UploadCloud size={36} color="#0284c7" style={{ marginBottom: '10px' }} />
          <div style={{ fontSize: '14px', fontWeight: 600, color: '#0369a1' }}>
            {file ? file.name : 'Click to choose a Crime Report / Court Judgment PDF'}
          </div>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
            {file ? `${(file.size / 1024).toFixed(1)} KB selected` : 'Supports digital text PDFs (.pdf)'}
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            onChange={handleFileChange}
            style={{ display: 'none' }}
          />
        </div>

        <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
          <input
            type="text"
            placeholder="Optional case title override (e.g., State v. Accused Name)"
            value={titleOverride}
            onChange={(e) => setTitleOverride(e.target.value)}
            style={{
              flex: 1,
              minWidth: '240px',
              padding: '10px 12px',
              borderRadius: '6px',
              border: '1px solid var(--border-subtle)',
              fontSize: '13px',
            }}
          />
          <button
            onClick={handleUpload}
            disabled={loading || !file}
            style={{
              padding: '10px 20px',
              borderRadius: '6px',
              border: 'none',
              backgroundColor: loading || !file ? '#94a3b8' : '#0284c7',
              color: '#ffffff',
              fontSize: '13px',
              fontWeight: 600,
              cursor: loading || !file ? 'not-allowed' : 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
            }}
          >
            <Sparkles size={16} />
            {loading ? 'Extracting & Analyzing...' : 'Upload, Extract & Compare'}
          </button>
        </div>

        {error && (
          <div
            style={{
              marginTop: '14px',
              padding: '10px 12px',
              borderRadius: '6px',
              backgroundColor: '#fef2f2',
              color: '#b91c1c',
              fontSize: '13px',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
            }}
          >
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}
      </div>

      {/* Extracted Result */}
      {rec && (
        <div
          style={{
            backgroundColor: '#ffffff',
            border: '1px solid #bbf7d0',
            borderRadius: '10px',
            padding: '24px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '12px', marginBottom: '18px' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#15803d', fontSize: '13px', fontWeight: 600, marginBottom: '4px' }}>
                <CheckCircle2 size={16} />
                <span>Added to Database ({result.total_cases_now} total cases)</span>
              </div>
              <h2 style={{ margin: 0, fontSize: '18px', fontWeight: 700, color: 'var(--text-primary)' }}>
                {rec.title}
              </h2>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', marginTop: '2px' }}>
                {rec.case_id} • {rec.pages} pages • {rec.case_type}
              </div>
            </div>

            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                onClick={() => onSelectCase(rec.case_id)}
                style={{
                  padding: '8px 14px',
                  borderRadius: '6px',
                  border: '1px solid #0284c7',
                  backgroundColor: '#ffffff',
                  color: '#0284c7',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                }}
              >
                <FolderSearch size={14} />
                View Case Details
              </button>
              <button
                onClick={() => onExploreGraph(rec.case_id)}
                style={{
                  padding: '8px 14px',
                  borderRadius: '6px',
                  border: 'none',
                  backgroundColor: '#0284c7',
                  color: '#ffffff',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                }}
              >
                <Share2 size={14} />
                Explore Graph
              </button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px', marginBottom: '16px' }}>
            <div style={{ padding: '12px', backgroundColor: '#f8fafc', borderRadius: '6px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <MapPin size={12} /> State / Location
              </div>
              <div style={{ fontSize: '13px', fontWeight: 600, marginTop: '4px' }}>{rec.location_state || 'India'}</div>
            </div>
            <div style={{ padding: '12px', backgroundColor: '#f8fafc', borderRadius: '6px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Scale size={12} /> Sections Cited
              </div>
              <div style={{ fontSize: '13px', fontWeight: 600, marginTop: '4px' }}>
                {(rec.sections_cited || []).slice(0, 6).join(', ') || 'None detected'}
              </div>
            </div>
            <div style={{ padding: '12px', backgroundColor: '#f8fafc', borderRadius: '6px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <ShieldAlert size={12} /> Weapons Mentioned
              </div>
              <div style={{ fontSize: '13px', fontWeight: 600, marginTop: '4px' }}>
                {(rec.weapons_mentioned || []).join(', ') || 'None detected'}
              </div>
            </div>
            <div style={{ padding: '12px', backgroundColor: '#f8fafc', borderRadius: '6px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                <Calendar size={12} /> Dates Found
              </div>
              <div style={{ fontSize: '13px', fontWeight: 600, marginTop: '4px' }}>
                {(rec.dates_mentioned || []).slice(0, 2).join(', ') || rec.decision_date}
              </div>
            </div>
          </div>

          <div style={{ padding: '12px 14px', backgroundColor: '#f8fafc', borderRadius: '6px', marginBottom: '18px' }}>
            <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--text-muted)', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '4px' }}>
              <FileText size={12} /> Extracted Summary
            </div>
            <div style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.5 }}>{rec.summary}</div>
          </div>

          {/* Related Cases */}
          <div>
            <h3 style={{ fontSize: '14px', fontWeight: 700, marginBottom: '10px' }}>
              Similar Existing Cases ({result.related_cases_count})
            </h3>
            {result.related_cases && result.related_cases.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {result.related_cases.map((rel: any, idx: number) => {
                  const targetId = rel.target_case || rel.case_b_id || rel.target_case_id || rel.related_case_id;
                  const score = rel.confidence ?? rel.confidence_score ?? rel.score ?? 0;
                  const label = rel.relationship_type_label || rel.relationship_type || 'Similar Incident Profile';
                  return (
                    <div
                      key={targetId || idx}
                      onClick={() => targetId && onSelectCase(targetId)}
                      style={{
                        padding: '10px 14px',
                        border: '1px solid var(--border-subtle)',
                        borderRadius: '6px',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        cursor: 'pointer',
                        backgroundColor: '#ffffff',
                      }}
                    >
                      <div>
                        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', fontWeight: 700, color: '#0284c7' }}>
                          {targetId}
                        </span>
                        <span style={{ fontSize: '12px', color: 'var(--text-muted)', marginLeft: '10px' }}>
                          {label}
                        </span>
                      </div>
                      <span style={{ fontSize: '12px', fontWeight: 700, color: '#15803d' }}>
                        {Math.round(score * 100)}% match
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                No high-confidence matches yet—try exploring the graph or lowering the confidence threshold.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
