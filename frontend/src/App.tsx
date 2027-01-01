import React, { useState } from 'react';
import { Sidebar, NavTab } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { Bot } from 'lucide-react';
import { Dashboard } from './pages/Dashboard';
import { Cases } from './pages/Cases';
import { CaseDetails } from './pages/CaseDetails';
import { GraphExplorer } from './pages/GraphExplorer';
import { Entities } from './pages/Entities';
import { Patterns } from './pages/Patterns';
import { UploadReport } from './pages/UploadReport';
export function App() {
  const [currentTab, setCurrentTab] = useState<NavTab>('dashboard');
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [graphFocusId, setGraphFocusId] = useState<string>('IND-CASE-00001');
  const [caseDetailInitialTab, setCaseDetailInitialTab] = useState<'overview' | 'assistant'>('overview');

  const handleSelectCase = (caseId: string) => {
    setSelectedCaseId(caseId);
    setGraphFocusId(caseId);
    setCaseDetailInitialTab('overview');
    setCurrentTab('case-detail');
  };


  const handleExploreGraph = (entityOrCaseId: string) => {
    setGraphFocusId(entityOrCaseId);
    setCurrentTab('graph');
  };

  const handleBackToCases = () => {
    setCurrentTab('cases');
  };

  return (
    <div className="app-container">
      {/* Vertical Sidebar */}
      <Sidebar
        currentTab={currentTab}
        onSelectTab={(tab) => {
          if (tab === 'case-detail') {
            if (!selectedCaseId) {
              setSelectedCaseId('DETAIL-CASE-001');
            }
            setCaseDetailInitialTab('assistant');
          }
          setCurrentTab(tab);
        }}
        selectedCaseId={selectedCaseId}
      />

      {/* Main View Area */}
      <div className="main-content">
        {/* Global TopBar with Search */}
        <TopBar
          onSelectCase={handleSelectCase}
          onNavigate={(tab) => {
            if (tab === 'case-detail' && !selectedCaseId) {
              setSelectedCaseId('DETAIL-CASE-001');
            }
            setCurrentTab(tab as NavTab);
          }}
          onRebuildComplete={() => {
            window.location.reload();
          }}
        />

        {/* Page Content */}
        {currentTab === 'dashboard' && (
          <Dashboard
            onSelectCase={handleSelectCase}
            onNavigate={(tab) => {
              if (tab === 'case-detail' && !selectedCaseId) {
                setSelectedCaseId('DETAIL-CASE-001');
              }
              setCurrentTab(tab as NavTab);
            }}
          />
        )}

        {currentTab === 'upload' && (
          <UploadReport
            onSelectCase={handleSelectCase}
            onExploreGraph={handleExploreGraph}
          />
        )}

        {currentTab === 'cases' && (
          <Cases
            onSelectCase={handleSelectCase}
            onExploreGraph={handleExploreGraph}
          />
        )}

        {currentTab === 'case-detail' && (
          <CaseDetails
            key={`${selectedCaseId || 'DETAIL-CASE-001'}-${caseDetailInitialTab}`}
            caseId={selectedCaseId || 'DETAIL-CASE-001'}
            initialTab={caseDetailInitialTab}
            onSelectCase={handleSelectCase}
            onBack={handleBackToCases}
          />
        )}

        {currentTab === 'graph' && (
          <GraphExplorer
            initialCenterId={graphFocusId}
            initialMode="network"
            onSelectCase={handleSelectCase}
          />
        )}

        {currentTab === 'intelligence-graph' && (
          <GraphExplorer
            initialCenterId={selectedCaseId || 'DETAIL-CASE-001'}
            initialMode="intelligence"
            onSelectCase={handleSelectCase}
          />
        )}

        {currentTab === 'entities' && (
          <Entities
            onSelectCase={handleSelectCase}
            onExploreGraph={handleExploreGraph}
          />
        )}

        {currentTab === 'patterns' && (
          <Patterns
            onSelectCase={handleSelectCase}
            onExploreGraph={handleExploreGraph}
          />
        )}
      </div>

      {/* Floating Persistent AI Assistant Launcher (Bottom Right) */}
      {currentTab !== 'case-detail' && (
        <button
          onClick={() => {
            if (!selectedCaseId) {
              setSelectedCaseId('DETAIL-CASE-001');
            }
            setCaseDetailInitialTab('assistant');
            setCurrentTab('case-detail');
          }}
          style={{
            position: 'fixed',
            bottom: '24px',
            right: '28px',
            zIndex: 999,
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            backgroundColor: '#0284c7',
            color: '#ffffff',
            padding: '12px 20px',
            borderRadius: '30px',
            boxShadow: '0 8px 24px rgba(2, 132, 199, 0.4)',
            border: '2px solid rgba(255, 255, 255, 0.3)',
            cursor: 'pointer',
            fontWeight: 700,
            fontSize: '14px',
            transition: 'transform 0.2s, box-shadow 0.2s',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.transform = 'translateY(-2px)';
            e.currentTarget.style.boxShadow = '0 12px 28px rgba(2, 132, 199, 0.5)';
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.transform = 'translateY(0)';
            e.currentTarget.style.boxShadow = '0 8px 24px rgba(2, 132, 199, 0.4)';
          }}
        >
          <Bot size={20} />
          <span>Ask Case AI Assistant</span>
          <span style={{
            fontSize: '10px',
            backgroundColor: 'rgba(255,255,255,0.25)',
            padding: '2px 6px',
            borderRadius: '8px',
          }}>
            LIVE
          </span>
        </button>
      )}
    </div>
  );
}

export default App;
