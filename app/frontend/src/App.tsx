import { useState, useEffect } from 'react';
import { Layout } from './components/layout/Layout';
import { DashboardInfo } from './components/features/dashboard/DashboardInfo';
import { SearchTab } from './components/features/search/SearchTab';
import { HeavyFilesTab } from './components/features/heavy/HeavyFilesTab';
import { EvolutionTab } from './components/features/evolution/EvolutionTab';
import { ConfigTab } from './components/features/config/ConfigTab';
import { CleanupTab } from './components/features/cleanup/CleanupTab';
import { GatePage } from './components/features/gate/GatePage';
import { fetchDBStatus } from './api/db';
import { Spinner } from './components/ui/Spinner';

const App = () => {
  const [currentTab, setCurrentTab] = useState('dashboard');
  const [dbConnected, setDbConnected] = useState<boolean | null>(null);

  useEffect(() => {
    const checkConnection = async () => {
      try {
        const status = await fetchDBStatus();
        setDbConnected(status.connected);
      } catch (err) {
        setDbConnected(false);
      }
    };
    checkConnection();
  }, []);

  if (dbConnected === null) {
    return (
      <div className="min-h-screen bg-[#070a13] flex flex-col items-center justify-center font-mono">
        <Spinner className="w-10 h-10 text-accent mb-4" />
        <span className="text-xs uppercase tracking-widest text-text3 animate-pulse">
          INITIALISATION DES PROTOCOLES MILITAIRES...
        </span>
      </div>
    );
  }

  if (!dbConnected) {
    return <GatePage onConnect={() => setDbConnected(true)} />;
  }

  return (
    <Layout currentTab={currentTab} setCurrentTab={setCurrentTab}>
      {currentTab === 'dashboard' && <DashboardInfo />}
      {currentTab === 'search' && <SearchTab />}
      {currentTab === 'heaviest' && <HeavyFilesTab />}
      {currentTab === 'cleanup' && <CleanupTab />}
      {currentTab === 'evolution' && <EvolutionTab />}
      {currentTab === 'config' && <ConfigTab />}
    </Layout>
  );
};

export default App;
