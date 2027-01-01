import React, { useEffect, useState, useMemo } from 'react';
import {
  FileText,
  Calendar,
  MapPin,
  Clock,
  ArrowLeft,
  Share2,
  Network,
  Shield,
  Crosshair,
  UserCheck,
  Building,
  CheckCircle2,
  Clock3,
  Sparkles,
  Info,
  Users,
  Car,
  Package,
  ShieldAlert,
  Fingerprint,
  Link2,
  Bot,
} from 'lucide-react';
import { CaseDetailResponse } from '../types/case';
import { RelationshipExplanation } from '../types/relationship';
import { GraphData } from '../types/graph';
import {
  CaseIntelligenceGraphResponse,
  CaseEntityNode,
  EntityType,
} from '../types/intelligenceGraph';
import {
  fetchCaseDetail,
  fetchCaseRelationships,
  fetchCaseGraph,
  fetchCaseIntelligenceGraph,
} from '../services/api';
import { RelationshipCard } from '../components/RelationshipCard';
import { GraphViewer } from '../components/GraphViewer';
import { RelationshipDetailModal } from '../components/RelationshipDetailModal';
import { RelationshipDetailDrawer } from '../components/RelationshipDetailDrawer';
import { CaseIntelligenceGraphViewer } from '../components/CaseIntelligenceGraphViewer';
import { CaseTimelinePanel } from '../components/CaseTimelinePanel';
import { CaseEntityDetailDrawer } from '../components/CaseEntityDetailDrawer';
import { CaseChatbotPanel } from '../components/CaseChatbotPanel';

interface CaseDetailsProps {
  caseId: string;
  initialTab?: 'overview' | 'entities' | 'timeline' | 'graph' | 'relationships' | 'temporal' | 'assistant';
  onBack: () => void;
  onSelectCase: (caseId: string) => void;
  onExploreGraph?: (caseId: string) => void;
}

export const CaseDetails: React.FC<CaseDetailsProps> = ({
  caseId,
  initialTab,
  onBack,
  onSelectCase,
  onExploreGraph,
}) => {
  const [detail, setDetail] = useState<CaseDetailResponse | null>(null);
  const [relationships, setRelationships] = useState<RelationshipExplanation[]>([]);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [intelData, setIntelData] = useState<CaseIntelligenceGraphResponse | null>(null);

  const [selectedRelForModal, setSelectedRelForModal] = useState<RelationshipExplanation | null>(null);
  const [investigationPair, setInvestigationPair] = useState<{
    sourceId: string | null;
    targetId: string | null;
    isOpen: boolean;
  }>({ sourceId: null, targetId: null, isOpen: false });

  const [activeTab, setActiveTab] = useState<'overview' | 'entities' | 'timeline' | 'graph' | 'relationships' | 'temporal' | 'assistant'>(initialTab || 'overview');
  const [minConfidence, setMinConfidence] = useState(0.25);
  const [loading, setLoading] = useState(true);

  // Entity Drawer & Timeline interaction state
  const [selectedEntityNode, setSelectedEntityNode] = useState<CaseEntityNode | null>(null);
  const [selectedTimelineEventId, setSelectedTimelineEventId] = useState<string | null>(null);

  const [activeEntityFilters, setActiveEntityFilters] = useState<Record<EntityType, boolean>>({
    CASE: true,
    PERSON: true,
    LOCATION: true,
    WEAPON: true,
    VEHICLE: true,
    OBJECT: true,
    EVENT: true,
    EVIDENCE: true,
  });

  useEffect(() => {
    async function loadData() {
      try {
        setLoading(true);
        const [detailData, relsData, graphRes] = await Promise.all([
          fetchCaseDetail(caseId),
          fetchCaseRelationships(caseId, minConfidence),
          fetchCaseGraph(caseId, 12, minConfidence),
        ]);
        setDetail(detailData);
        setRelationships(relsData);
        setGraphData(graphRes);

        // Also check if this case has detailed entity graph
        try {
          const intelRes = await fetchCaseIntelligenceGraph(caseId, 'full');
          setIntelData(intelRes);
        } catch {
          setIntelData(null);
        }
      } catch (err) {
        console.error('Error loading case detail:', err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [caseId, minConfidence]);

  if (loading || !detail) {
    return (
      <div className="page-wrapper" style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '60vh' }}>
        <div style={{ color: 'var(--text-accent)', fontFamily: 'var(--font-mono)' }}>
          Retrieving incident dossier and relationship graph for {caseId}...
        </div>
      </div>
    );
  }

  const { case: c } = detail;
  const isClosed = c.investigation.case_closed;
  const sev = isClosed ? 'low' : 'high';

  // Extract entity categories from intelData
  const persons = intelData ? intelData.nodes.filter((n) => n.type === 'PERSON') : [];
  const victims = persons.filter((p) => (p.role || '').toLowerCase() === 'victim');
  const suspects = persons.filter((p) => ['suspect', 'accused', 'person_of_interest'].includes((p.role || '').toLowerCase()));
  const witnesses = persons.filter((p) => (p.role || '').toLowerCase() === 'witness');
  const otherPersons = persons.filter((p) => !victims.includes(p) && !suspects.includes(p) && !witnesses.includes(p));

  const weapons = intelData ? intelData.nodes.filter((n) => n.type === 'WEAPON') : [];
  const vehicles = intelData ? intelData.nodes.filter((n) => n.type === 'VEHICLE') : [];
  const objects = intelData ? intelData.nodes.filter((n) => n.type === 'OBJECT') : [];
  const evidence = intelData ? intelData.nodes.filter((n) => n.type === 'EVIDENCE') : [];
  const locations = intelData ? intelData.nodes.filter((n) => n.type === 'LOCATION') : [];
  const timeline = intelData ? intelData.timeline : [];

  // Clickable link handler from Chatbot source chips
  const handleSelectEntityFromChatbot = (entityId: string, entityType: string) => {
    if (entityType === 'EVENT') {
      setSelectedTimelineEventId(entityId);
      setActiveTab('timeline');
      return;
    }
    if (intelData) {
      const node = intelData.nodes.find((n) => n.id === entityId);
      if (node) {
        setSelectedEntityNode(node);
        setActiveTab('graph');
        return;
      }
    }
    setActiveTab('entities');
  };

  return (
    <div className="page-wrapper animate-fade-in">
      {/* Back button & Breadcrumb */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '14px' }}>
        <button
          onClick={onBack}
          className="btn btn-ghost"
          style={{ padding: '4px 8px', fontSize: '12px' }}
        >
          <ArrowLeft size={14} />
          <span>Back to Case Catalog</span>
        </button>
        <span style={{ color: 'var(--text-muted)' }}>/</span>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--accent-cyan)' }}>
          {c.case_id}
        </span>
        {intelData && (
          <span
            style={{
              marginLeft: '8px',
              fontSize: '11px',
              padding: '2px 8px',
              borderRadius: '4px',
              backgroundColor: '#f3e8ff',
              color: '#7e22ce',
              border: '1px solid #e9d5ff',
              fontWeight: 700,
              display: 'inline-flex',
              alignItems: 'center',
              gap: '4px',
            }}
          >
            <Fingerprint size={12} /> Case Intelligence Docket
          </span>
        )}
      </div>

      {/* Case Dossier Banner */}
      <div className="glass-panel" style={{ padding: '22px', marginBottom: '20px', borderLeft: '4px solid var(--accent-cyan)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '14px', marginBottom: '12px' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px', flexWrap: 'wrap' }}>
              <h1 style={{ fontSize: '24px', fontWeight: 800, fontFamily: 'var(--font-mono)', color: 'var(--text-primary)', margin: 0 }}>
                {c.case_id}
              </h1>
              <span style={{
                fontSize: '11px',
                fontWeight: 700,
                padding: '3px 8px',
                borderRadius: '4px',
                backgroundColor: '#e0f2fe',
                color: '#0369a1',
                border: '1px solid #bae6fd',
              }}>
                {c.incident.crime_domain}
              </span>
              <span className={`badge badge-${sev}`}>
                {isClosed ? 'Closed Case' : 'Under Active Investigation'}
              </span>
              <span style={{
                fontSize: '11px',
                fontWeight: 700,
                padding: '3px 8px',
                borderRadius: '4px',
                backgroundColor: isClosed ? '#dcfce7' : '#fef9c3',
                color: isClosed ? '#15803d' : '#854d0e',
                border: isClosed ? '1px solid #bbf7d0' : '1px solid #fef08a',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '4px',
              }}>
                {isClosed ? <CheckCircle2 size={12} /> : <Clock3 size={12} />}
                {isClosed ? 'Resolved' : 'Open Investigation'}
              </span>
            </div>

            <div style={{ fontSize: '15px', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '8px' }}>
              {c.incident.crime_description} <span style={{ color: 'var(--text-muted)', fontSize: '13px', fontWeight: 400 }}>(Code {c.incident.crime_code})</span>
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '16px', fontSize: '13px', color: 'var(--text-secondary)' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <MapPin size={14} color="var(--accent-emerald)" />
                Jurisdiction: <strong style={{ color: 'var(--text-primary)' }}>{c.location.city}</strong>
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <Calendar size={14} color="var(--accent-cyan)" />
                Date: <strong style={{ color: 'var(--text-primary)' }}>{c.incident.date_reported || c.incident.date_of_occurrence || 'N/A'}</strong>
              </span>
              {c.incident.time_of_occurrence && (
                <span style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                  <Clock size={14} color="var(--text-muted)" />
                  Occurrence: {c.incident.time_of_occurrence}
                </span>
              )}
              <span style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <Crosshair size={14} color="var(--accent-purple)" />
                Weapon: <strong style={{ color: 'var(--text-primary)' }}>{c.weapon.used || (weapons[0]?.label || 'Unspecified')}</strong>
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            {(c.source as { source_url?: string } | undefined)?.source_url && (
              <a
                href={(c.source as { source_url?: string }).source_url}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '8px 14px',
                  borderRadius: '6px',
                  backgroundColor: '#0f172a',
                  border: '1px solid #0f172a',
                  color: '#ffffff',
                  fontWeight: 600,
                  fontSize: '13px',
                  textDecoration: 'none',
                }}
              >
                <FileText size={15} />
                <span>View Official Judgment PDF</span>
              </a>
            )}
            <span style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '8px 14px',
              borderRadius: '6px',
              backgroundColor: '#e0f2fe',
              border: '1px solid #bae6fd',
              color: '#0369a1',
              fontFamily: 'var(--font-mono)',
              fontWeight: 700,
              fontSize: '13px',
            }}>
              <Share2 size={15} />
              <span>{relationships.length} Similar Incident Profiles</span>
            </span>
          </div>
        </div>

        {/* Semantic Profile representation */}
        {c.derived_features.semantic_text && (
          <div style={{
            fontSize: '12.5px',
            color: 'var(--text-secondary)',
            backgroundColor: '#f8fafc',
            border: '1px solid var(--border-subtle)',
            borderRadius: '6px',
            padding: '10px 14px',
            fontFamily: 'var(--font-sans)',
            marginTop: '10px',
          }}>
            <strong style={{ color: 'var(--text-primary)', textTransform: 'uppercase', fontSize: '11px', letterSpacing: '0.04em' }}>
              Structured Incident Profile:
            </strong>{' '}
            {c.derived_features.semantic_text}
          </div>
        )}
      </div>

      {/* Navigation Tabs */}
      <div style={{ display: 'flex', gap: '6px', borderBottom: '1px solid var(--border-subtle)', marginBottom: '18px', flexWrap: 'wrap' }}>
        {[
          { id: 'overview', label: 'Summary & Overview', icon: FileText },
          { id: 'assistant', label: 'Case AI Assistant', icon: Bot },
          { id: 'entities', label: `People & Entities (${persons.length + weapons.length + vehicles.length + evidence.length})`, icon: Users },
          { id: 'timeline', label: `Event Timeline (${timeline.length})`, icon: Clock },
          { id: 'graph', label: 'Interactive Knowledge Graph', icon: Network },
          { id: 'relationships', label: `Similar Incident Profiles (${relationships.length})`, icon: Share2 },
          { id: 'temporal', label: 'Temporal & Reporting Metrics', icon: Calendar },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                padding: '9px 14px',
                border: 'none',
                background: 'transparent',
                borderBottom: isActive ? '2px solid #0284c7' : '2px solid transparent',
                color: isActive ? '#0284c7' : 'var(--text-muted)',
                fontWeight: isActive ? 700 : 500,
                fontSize: '13px',
                cursor: 'pointer',
              }}
            >
              <Icon size={15} />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Tab: Assistant */}
      {activeTab === 'assistant' && (
        <div style={{ marginBottom: '24px' }}>
          <CaseChatbotPanel
            caseId={c.case_id}
            onSelectEntity={handleSelectEntityFromChatbot}
            onSelectCase={onSelectCase}
          />
        </div>
      )}

      {/* Tab 1: Overview */}
      {activeTab === 'overview' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
            {/* Classification */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, color: 'var(--accent-cyan)', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: '14px', display: 'flex', alignItems: 'center', gap: '7px' }}>
                <Shield size={16} /> Statutory Crime Classification
              </h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-subtle)' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Crime Code</span>
                  <span style={{ fontSize: '13px', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>{c.incident.crime_code}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-subtle)' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Crime Description</span>
                  <span style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-primary)', textAlign: 'right' }}>{c.incident.crime_description}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-subtle)' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Crime Domain</span>
                  <span style={{ fontSize: '12px', fontWeight: 600, color: '#0369a1', backgroundColor: '#e0f2fe', padding: '2px 8px', borderRadius: '4px' }}>
                    {c.incident.crime_domain}
                  </span>
                </div>
              </div>
            </div>

            {/* Jurisdiction */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, color: 'var(--accent-emerald)', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: '14px', display: 'flex', alignItems: 'center', gap: '7px' }}>
                <Building size={16} /> Jurisdiction & Location
              </h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-subtle)' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>City</span>
                  <span style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-primary)' }}>{c.location.city}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-subtle)' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Police Deployment</span>
                  <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-mono)' }}>
                    {c.investigation.police_deployed !== null && c.investigation.police_deployed !== undefined ? `${c.investigation.police_deployed} officers` : 'Standard Patrol'}
                  </span>
                </div>
              </div>
            </div>

            {/* Victim & Weapon Profile */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, color: 'var(--accent-purple)', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: '14px', display: 'flex', alignItems: 'center', gap: '7px' }}>
                <UserCheck size={16} /> Victim Demographic & Weapon
              </h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border-subtle)' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Victim Profile</span>
                  <span style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)' }}>
                    {victims.length > 0 ? victims[0].label : (c.victim.gender ? `${c.victim.gender}, Age: ${c.victim.age ?? 'N/A'}` : 'Unspecified')}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0' }}>
                  <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Weapon Logged</span>
                  <span style={{ fontSize: '13px', fontWeight: 700, color: '#9333ea' }}>
                    {weapons.length > 0 ? weapons[0].label : (c.weapon.used || 'None recorded')}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Entities (People, Weapons, Vehicles, Evidence, Locations) */}
      {activeTab === 'entities' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {/* People Section */}
          <div className="glass-panel" style={{ padding: '20px' }}>
            <h3 style={{ fontSize: '14px', fontWeight: 700, marginBottom: '14px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Users size={16} color="#0284c7" /> Documented Individuals & Roles
            </h3>

            {persons.length === 0 ? (
              <div style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
                Victim: {c.victim.gender || 'Unspecified'} (Age: {c.victim.age ?? 'Unrecorded'}). Suspect details not individually cataloged in public municipal docket.
              </div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '12px' }}>
                {persons.map((p) => {
                  const roleLower = (p.role || '').toLowerCase();
                  const isVictim = roleLower === 'victim';
                  const isSuspect = ['suspect', 'accused', 'person_of_interest'].includes(roleLower);
                  const isWitness = roleLower === 'witness';

                  const badgeColor = isVictim ? '#0284c7' : (isSuspect ? '#dc2626' : (isWitness ? '#16a34a' : '#6b7280'));
                  const badgeBg = isVictim ? '#e0f2fe' : (isSuspect ? '#fee2e2' : (isWitness ? '#dcfce7' : '#f1f5f9'));

                  return (
                    <div
                      key={p.id}
                      style={{
                        padding: '12px 14px',
                        border: '1px solid var(--border-subtle)',
                        borderRadius: '8px',
                        backgroundColor: '#ffffff',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '6px',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: '11px', fontFamily: 'var(--font-mono)', color: 'var(--text-muted)' }}>{p.id}</span>
                        <span style={{
                          fontSize: '11px',
                          fontWeight: 700,
                          padding: '2px 8px',
                          borderRadius: '4px',
                          backgroundColor: badgeBg,
                          color: badgeColor,
                          textTransform: 'uppercase',
                        }}>
                          {p.role || 'Individual'}
                        </span>
                      </div>
                      <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-primary)' }}>
                        {p.label}
                      </div>
                      {p.sublabel && (
                        <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
                          {p.sublabel}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Physical Items & Evidence Grid */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
            {/* Weapons */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Crosshair size={15} color="#9333ea" /> Weapons Involved ({weapons.length})
              </h3>
              {weapons.length === 0 ? (
                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>
                  {c.weapon.used ? `Logged in report: ${c.weapon.used}` : 'No weapons recorded in register.'}
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {weapons.map((w) => (
                    <div key={w.id} style={{ padding: '8px 12px', backgroundColor: '#faf5ff', borderRadius: '6px', border: '1px solid #f3e8ff' }}>
                      <div style={{ fontWeight: 700, fontSize: '13px', color: '#6b21a8' }}>{w.label}</div>
                      <div style={{ fontSize: '11.5px', color: '#7e22ce' }}>ID: {w.id} {w.sublabel ? `• ${w.sublabel}` : ''}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Vehicles */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Car size={15} color="#0284c7" /> Vehicles Documented ({vehicles.length})
              </h3>
              {vehicles.length === 0 ? (
                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>No vehicles logged in case docket.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {vehicles.map((v) => (
                    <div key={v.id} style={{ padding: '8px 12px', backgroundColor: '#f0f9ff', borderRadius: '6px', border: '1px solid #e0f2fe' }}>
                      <div style={{ fontWeight: 700, fontSize: '13px', color: '#0369a1' }}>{v.label}</div>
                      <div style={{ fontSize: '11.5px', color: '#0284c7' }}>ID: {v.id} {v.sublabel ? `• ${v.sublabel}` : ''}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Evidence Items */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <ShieldAlert size={15} color="#dc2626" /> Forensic Evidence ({evidence.length})
              </h3>
              {evidence.length === 0 ? (
                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>Physical evidence items not individually cataloged.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {evidence.map((e) => (
                    <div key={e.id} style={{ padding: '8px 12px', backgroundColor: '#fef2f2', borderRadius: '6px', border: '1px solid #fee2e2' }}>
                      <div style={{ fontWeight: 700, fontSize: '13px', color: '#991b1b' }}>{e.label}</div>
                      <div style={{ fontSize: '11.5px', color: '#b91c1c' }}>ID: {e.id} {e.sublabel ? `• ${e.sublabel}` : ''}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Locations */}
            <div className="glass-panel" style={{ padding: '18px' }}>
              <h3 style={{ fontSize: '13px', fontWeight: 700, marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <MapPin size={15} color="#16a34a" /> Locations ({locations.length})
              </h3>
              {locations.length === 0 ? (
                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>City: {c.location.city}</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {locations.map((loc) => (
                    <div key={loc.id} style={{ padding: '8px 12px', backgroundColor: '#f0fdf4', borderRadius: '6px', border: '1px solid #dcfce7' }}>
                      <div style={{ fontWeight: 700, fontSize: '13px', color: '#166534' }}>{loc.label}</div>
                      <div style={{ fontSize: '11.5px', color: '#15803d' }}>ID: {loc.id} • Role: {loc.role || 'Locus'}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Event Timeline */}
      {activeTab === 'timeline' && (
        <div>
          {timeline.length > 0 ? (
            <CaseTimelinePanel
              timeline={timeline}
              selectedEventId={selectedTimelineEventId}
              onSelectEvent={(id) => setSelectedTimelineEventId(id)}
            />
          ) : (
            <div className="glass-panel" style={{ padding: '30px', textAlign: 'center', color: 'var(--text-muted)' }}>
              <Clock size={28} style={{ margin: '0 auto 8px', opacity: 0.5 }} />
              <div>Sequential event timeline is available in Detailed Intelligence cases.</div>
            </div>
          )}
        </div>
      )}

      {/* Tab 4: Interactive Graph */}
      {activeTab === 'graph' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          {intelData ? (
            <CaseIntelligenceGraphViewer
              nodes={intelData.nodes}
              edges={intelData.edges}
              caseId={c.case_id}
              selectedEventId={selectedTimelineEventId}
              onSelectEvent={(id) => setSelectedTimelineEventId(id)}
              activeTypes={activeEntityFilters}
              height="620px"
            />
          ) : (
            <div style={{ height: '620px', borderRadius: '8px', overflow: 'hidden', border: '1px solid var(--border-subtle)' }}>
              <GraphViewer
                data={graphData || { nodes: [], edges: [] }}
                centerNodeId={c.case_id}
                onSelectCase={(nodeId) => onSelectCase(nodeId)}
              />
            </div>
          )}
        </div>
      )}

      {/* Tab 5: Relationships (Case Relationship Network) */}
      {activeTab === 'relationships' && (
        <div>
          <div className="glass-panel" style={{ padding: '14px 18px', marginBottom: '18px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <span style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-primary)' }}>
                Similarity Threshold:
              </span>
              <input
                type="range"
                min="0.10"
                max="0.90"
                step="0.05"
                value={minConfidence}
                onChange={(e) => setMinConfidence(parseFloat(e.target.value))}
                style={{ width: '130px', accentColor: '#0284c7' }}
              />
              <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, fontSize: '13px', color: '#0284c7' }}>
                {(minConfidence * 100).toFixed(0)}%
              </span>
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
              Showing {relationships.length} correlated incident profiles
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {relationships.map((rel) => (
              <RelationshipCard
                key={rel.relationship_id}
                relationship={rel}
                currentCaseId={c.case_id}
                onSelectCase={(targetId) => onSelectCase(targetId)}
                onInspectRelationship={(targetRel) => setSelectedRelForModal(targetRel)}
                onWhyRelated={(src, tgt) =>
                  setInvestigationPair({ sourceId: src, targetId: tgt, isOpen: true })
                }
              />
            ))}
          </div>
        </div>
      )}

      {/* Tab 6: Temporal Metrics */}
      {activeTab === 'temporal' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          <div className="glass-panel" style={{ padding: '20px' }}>
            <h3 style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Clock size={16} color="var(--accent-cyan)" /> Temporal Occurrence & Registration Dynamics
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '14px', marginBottom: '20px' }}>
              <div style={{ padding: '14px', backgroundColor: '#f8fafc', borderRadius: '6px', border: '1px solid var(--border-subtle)' }}>
                <div style={{ fontSize: '11px', color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: '4px' }}>Date Reported</div>
                <div style={{ fontSize: '16px', fontWeight: 800, fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                  {c.incident.date_reported || 'N/A'}
                </div>
              </div>
              <div style={{ padding: '14px', backgroundColor: '#f8fafc', borderRadius: '6px', border: '1px solid var(--border-subtle)' }}>
                <div style={{ fontSize: '11px', color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: '4px' }}>Occurrence Timestamp</div>
                <div style={{ fontSize: '16px', fontWeight: 800, fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                  {c.incident.time_of_occurrence || 'Date recorded'}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* CASE INVESTIGATION ASSISTANT CHATBOT (Always docked at bottom of case)    */}
      {/* ========================================================================= */}
      {activeTab !== 'assistant' && (
        <CaseChatbotPanel
          caseId={c.case_id}
          onSelectEntity={handleSelectEntityFromChatbot}
          onSelectCase={onSelectCase}
        />
      )}

      {/* Modals & Drawers */}
      {selectedRelForModal && (
        <RelationshipDetailModal
          relationship={selectedRelForModal}
          onClose={() => setSelectedRelForModal(null)}
          onSelectCase={(targetId) => {
            setSelectedRelForModal(null);
            onSelectCase(targetId);
          }}
        />
      )}

      <RelationshipDetailDrawer
        sourceCaseId={investigationPair.sourceId}
        targetCaseId={investigationPair.targetId}
        isOpen={investigationPair.isOpen}
        onClose={() => setInvestigationPair((prev) => ({ ...prev, isOpen: false }))}
        onSelectCase={(targetId) => {
          setInvestigationPair((prev) => ({ ...prev, isOpen: false }));
          onSelectCase(targetId);
        }}
      />

      {selectedEntityNode && intelData && (
        <CaseEntityDetailDrawer
          node={selectedEntityNode}
          edges={intelData.edges}
          allNodes={intelData.nodes}
          onClose={() => setSelectedEntityNode(null)}
          onSelectConnectedNode={(nodeId) => {
            const found = intelData.nodes.find((n) => n.id === nodeId);
            if (found) setSelectedEntityNode(found);
          }}
        />
      )}
    </div>
  );
};
