import { useState } from 'react';
import { Layout } from './components/layout/Layout';
import { DashboardInfo } from './components/features/dashboard/DashboardInfo';
import { SearchTab } from './components/features/search/SearchTab';
import { HeavyFilesTab } from './components/features/heavy/HeavyFilesTab';
import { CleanupTab } from './components/features/cleanup/CleanupTab';
import { EvolutionTab } from './components/features/evolution/EvolutionTab';


const App = () => {
  const [currentTab, setCurrentTab] = useState('dashboard');

  return (
    <Layout currentTab={currentTab} setCurrentTab={setCurrentTab}>
      {currentTab === 'dashboard' && <DashboardInfo />}
      {currentTab === 'search' && <SearchTab />}
      {currentTab === 'heaviest' && <HeavyFilesTab />}
      {currentTab === 'cleanup' && <CleanupTab />}
      {currentTab === 'evolution' && <EvolutionTab />}

    </Layout>
  );
};

export default App;
