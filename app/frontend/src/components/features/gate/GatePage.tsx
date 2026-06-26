import React, { useState, useEffect } from 'react';
import { useMutation } from '@tanstack/react-query';
import { connectDB } from '../../../api/db';
import { Spinner } from '../../ui/Spinner';
import { ShieldAlert, Database, Radio, Terminal, Eye, EyeOff, Activity } from 'lucide-react';

interface GatePageProps {
  onConnect: () => void;
}

export const GatePage: React.FC<GatePageProps> = ({ onConnect }) => {
  const [dbUrl, setDbUrl] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [systemLogs, setSystemLogs] = useState<string[]>([
    "SYS_INIT : Module Aéronaval v1.0.4 démarré.",
    "RADAR_SYS : Sonar en veille (recherche de balises).",
    "CONN_SEC : Liaison de données en attente de paramètres SQL."
  ]);

  // Récupérer la dernière URL utilisée du localStorage
  useEffect(() => {
    const savedUrl = localStorage.getItem('nas_db_url');
    if (savedUrl) {
      setDbUrl(savedUrl);
    }
  }, []);

  const addLog = (message: string) => {
    setSystemLogs(prev => [...prev, `[${new Date().toLocaleTimeString('fr-FR')}] ${message}`].slice(-6));
  };

  const { mutateAsync: attemptConnection, isPending } = useMutation({
    mutationFn: connectDB,
    onMutate: () => {
      setErrorMessage(null);
      addLog("LIAISON : Tentative de connexion à la base réseau...");
      addLog("SEC_CHECK : Vérification des informations d'authentification...");
    },
    onSuccess: () => {
      addLog("LIAISON : Connexion réseau établie.");
      addLog("DB_INIT : Schéma SQL vérifié et validé.");
      addLog("STATUS : Liaison sécurisée à 100%. Bienvenue Commandant.");
      localStorage.setItem('nas_db_url', dbUrl);
      
      // Laisser le temps à l'utilisateur de voir le succès militaire
      setTimeout(() => {
        onConnect();
      }, 1000);
    },
    onError: (err: any) => {
      const errorMsg = err.response?.data?.error || err.message;
      setErrorMessage(errorMsg);
      addLog(`CRITICAL : Échec de liaison. Raison : ${errorMsg.slice(0, 45)}...`);
    }
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dbUrl) return;
    try {
      await attemptConnection(dbUrl);
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="min-h-screen bg-[#070a13] text-[#cfd8f0] font-mono flex flex-col items-center justify-center relative overflow-hidden p-4">
      {/* HUD background grid */}
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(16,28,54,0.4)_0%,transparent_100%)] pointer-events-none" />
      <div className="absolute inset-0 bg-[linear-gradient(rgba(108,143,255,0.02)_1px,transparent_1px),linear-gradient(90deg,rgba(108,143,255,0.02)_1px,transparent_1px)] bg-[size:40px_40px] pointer-events-none" />
      
      {/* Scanline overlay */}
      <div className="absolute inset-0 bg-[linear-gradient(rgba(18,24,38,0)_50%,rgba(0,0,0,0.25)_50%)] bg-[size:100%_4px] pointer-events-none opacity-40" />

      {/* Decorative HUD crosshairs / targeting system */}
      <div className="absolute top-8 left-8 w-12 h-12 border-t-2 border-l-2 border-accent/30 pointer-events-none" />
      <div className="absolute top-8 right-8 w-12 h-12 border-t-2 border-r-2 border-accent/30 pointer-events-none" />
      <div className="absolute bottom-8 left-8 w-12 h-12 border-b-2 border-l-2 border-accent/30 pointer-events-none" />
      <div className="absolute bottom-8 right-8 w-12 h-12 border-b-2 border-r-2 border-accent/30 pointer-events-none" />

      {/* Top Banner Designation */}
      <div className="mb-8 flex flex-col items-center z-10">
        <div className="flex items-center gap-4 mb-4 bg-surface2/20 p-2.5 px-4 rounded-xl border border-border2/30">
          <img src="/logo_marine_national.png" alt="Marine Nationale" className="h-14 w-auto object-contain filter drop-shadow-[0_0_8px_rgba(108,143,255,0.2)]" />
          <img src="/logo_CENTEX.png" alt="CENTEX" className="h-14 w-auto object-contain filter drop-shadow-[0_0_8px_rgba(108,143,255,0.2)]" />
        </div>
        <div className="flex items-center gap-3 bg-[rgba(108,143,255,0.05)] border border-accent/20 px-4 py-1.5 rounded-full shadow-inner mb-2 animate-pulse">
          <Radio className="w-4 h-4 text-accent animate-pulse" />
          <span className="text-xs uppercase font-bold tracking-[0.2em] text-accent">Liaison Tactique Aéronavale</span>
        </div>
        <h1 className="text-3xl md:text-4xl font-black text-center uppercase tracking-widest text-text bg-gradient-to-b from-white to-[#a6b6d9] bg-clip-text text-transparent filter drop-shadow">
          CATALOGUE DE MÉTADONNÉES
        </h1>
        <span className="text-[10px] text-text3 uppercase mt-1 tracking-widest">
          SÉCURISÉ // CLASSIFICATION : CONFIDENTIEL DÉFENSE
        </span>
      </div>

      <div className="w-full max-w-[850px] grid grid-cols-1 md:grid-cols-12 gap-6 z-10">
        {/* Left Column: Sonar Radar Widget (Stylish Wow Factor) */}
        <div className="md:col-span-5 bg-[rgba(10,15,30,0.7)] border border-border rounded-xl p-6 shadow-custom backdrop-blur-md flex flex-col items-center justify-between relative overflow-hidden">
          {/* HUD Top Corner Text */}
          <div className="w-full flex justify-between text-[9px] text-accent/50 border-b border-border/30 pb-2 mb-4">
            <span>RADAR COMPONENT V_3.12</span>
            <span>SYSTEM : ACTIVE</span>
          </div>

          {/* Radar Radar Screen */}
          <div className="relative w-44 h-44 rounded-full border border-accent/20 flex items-center justify-center bg-[#070b14]/90 shadow-[0_0_20px_rgba(108,143,255,0.05)]">
            {/* Concentric radar circles */}
            <div className="absolute w-32 h-32 rounded-full border border-accent/10" />
            <div className="absolute w-20 h-20 rounded-full border border-accent/10" />
            <div className="absolute w-8 h-8 rounded-full border border-accent/10" />
            {/* Crosshairs lines */}
            <div className="absolute w-full h-[1px] bg-accent/10" />
            <div className="absolute h-full w-[1px] bg-accent/10" />
            
            {/* Radar dynamic sweeping line */}
            <div className="absolute inset-0 rounded-full overflow-hidden">
              <div className="absolute top-1/2 left-1/2 w-[50%] h-[50%] bg-gradient-to-tr from-accent/0 to-accent/20 origin-top-left -rotate-90 animate-radar-sweep" />
            </div>

            {/* Glowing radar blips */}
            <div className="absolute top-12 left-16 w-1.5 h-1.5 rounded-full bg-accent/80 animate-ping" />
            <div className="absolute bottom-16 right-12 w-1 h-1 rounded-full bg-accent/60" />
            <div className="absolute top-24 right-20 w-1.5 h-1.5 rounded-full bg-accent/40" />

            <div className="absolute text-[8px] font-bold text-accent/60 bottom-3">
              SCANNING BEACON
            </div>
          </div>

          {/* Radar Status readouts */}
          <div className="w-full mt-6 flex flex-col gap-2">
            <div className="flex justify-between items-center bg-[#070b14]/50 border border-border2 p-2.5 rounded-lg text-xs">
              <span className="text-text3 flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-accent animate-pulse" />
                Vignette Generator
              </span>
              <span className="text-[#34d399] font-bold">READY</span>
            </div>
            
            <div className="flex justify-between items-center bg-[#070b14]/50 border border-border2 p-2.5 rounded-lg text-xs">
              <span className="text-text3 flex items-center gap-1.5">
                <Terminal className="w-3.5 h-3.5 text-accent" />
                PostgreSQL Link
              </span>
              <span className={errorMessage ? "text-danger font-bold" : "text-[#fbbf24] font-bold"}>
                {errorMessage ? "DISCONNECTED" : "OFFLINE"}
              </span>
            </div>
          </div>
        </div>

        {/* Right Column: Connection Control Panel */}
        <div className="md:col-span-7 bg-[rgba(10,15,30,0.7)] border border-border rounded-xl p-6 shadow-custom backdrop-blur-md flex flex-col justify-between relative">
          <div className="w-full flex justify-between text-[9px] text-accent/50 border-b border-border/30 pb-2 mb-4">
            <span>SECURE GATEWAY / LINK STATE</span>
            <span>PORT 5000</span>
          </div>

          <div>
            <h2 className="text-xl font-bold text-text mb-1 tracking-wide flex items-center gap-2">
              <Database className="w-5 h-5 text-accent" />
              LIAISON DE DONNÉES
            </h2>
            <p className="text-xs text-text3 mb-6">
              Saisissez la chaîne de connexion de la base de données PostgreSQL de la base aéronavale pour déverrouiller le catalogue.
            </p>

            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              <div className="relative">
                <label className="block text-[10px] font-bold text-accent uppercase tracking-wider mb-2">
                  URL de la base de données PostgreSQL
                </label>
                <div className="relative rounded-lg bg-[#070b14] border border-border2 focus-within:border-accent transition-colors flex items-center pr-3">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    placeholder="postgresql://user:password@host:port/db"
                    value={dbUrl}
                    onChange={(e) => setDbUrl(e.target.value)}
                    className="w-full bg-transparent text-text text-xs font-mono py-3 pl-4 pr-10 outline-none placeholder:text-border2"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="text-text3 hover:text-text focus:outline-none transition-colors"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <span className="text-[9px] text-text3 mt-1.5 block">
                  Ex: <code className="text-accent/80 font-mono">postgresql://postgres:mysecret@localhost:5432/nas_catalog</code>
                </span>
              </div>

              <button
                type="submit"
                disabled={isPending || !dbUrl}
                className="w-full mt-2 bg-gradient-to-r from-accent to-[#5376fa] text-white py-3 rounded-lg font-bold border border-[rgba(255,255,255,0.15)] shadow-custom hover:opacity-95 disabled:opacity-40 transition-all flex items-center justify-center gap-2.5 tracking-wider text-xs uppercase"
              >
                {isPending ? (
                  <>
                    <Spinner className="w-4 h-4 border-white border-t-transparent" />
                    <span>Liaison en cours...</span>
                  </>
                ) : (
                  <>
                    <Radio className="w-4 h-4 animate-pulse" />
                    <span>Établir la liaison de données</span>
                  </>
                )}
              </button>
            </form>
          </div>

          {/* System status feedback logs */}
          <div className="mt-6 bg-[#04060c] border border-border2/50 rounded-lg p-3 font-mono text-[10px] text-text2 min-h-[95px] flex flex-col justify-end gap-1.5 shadow-inner">
            <div className="text-accent/60 font-bold border-b border-border2/30 pb-1.5 mb-1 flex items-center justify-between">
              <span>CONSOLE DE SYSTÈME TACTIQUE</span>
              <span className="animate-pulse">● LIAISON STANDBY</span>
            </div>
            {systemLogs.map((log, index) => (
              <div key={index} className="truncate select-none">
                <span className="text-accent/40 mr-1.5">&gt;</span>
                <span className={log.includes("CRITICAL") ? "text-danger" : log.includes("SUCCESS") || log.includes("établie") ? "text-[#34d399]" : "text-text2"}>
                  {log}
                </span>
              </div>
            ))}
          </div>

          {errorMessage && (
            <div className="mt-4 p-3 rounded-lg bg-danger/10 border border-danger/20 text-danger text-[11px] flex gap-2.5 leading-snug animate-in fade-in duration-200">
              <ShieldAlert className="w-4 h-4 shrink-0 text-danger" />
              <div>
                <span className="font-bold block mb-0.5 uppercase tracking-wide">ALERTE CONFLIT LIAISON :</span>
                <span>{errorMessage}</span>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Footer military metadata info */}
      <div className="mt-8 text-[9px] text-text3 flex items-center gap-2 z-10">
        <span>STATION : PROUST_TACTICAL_CENTER</span>
        <span>|</span>
        <span>LAT: 47.7818 N</span>
        <span>|</span>
        <span>LON: -3.3701 W</span>
        <span>|</span>
        <span>ZONE : METADATA_CATALOG_SYS</span>
      </div>
    </div>
  );
};
