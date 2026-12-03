import React, { useState, useEffect, useRef } from "react";
import CenterControl from "./components/CenterControl.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import AccountPlanPanel from "./components/AdaptiveResearchPanel.jsx";
import VoiceAssistant from "./components/VoiceAssistant.jsx";
import OnboardingFlow from "./components/OnboardingFlow.jsx";
import useTTS from "./hooks/useTTS.js";
import { apiPost } from "./api.js";

// Generate unique session ID
const generateSessionId = () => {
  return `session_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
};

export default function App() {
  const [started, setStarted] = useState(false);
  const [messages, setMessages] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [currentCompanyIndex, setCurrentCompanyIndex] = useState(0);
  const [comparisonRequest, setComparisonRequest] = useState(0);
  const [isGeneratingBestPlan, setIsGeneratingBestPlan] = useState(false);
  const { speak, cancel, isSpeaking } = useTTS();

  // New state for enhanced features
  const [sessionId, setSessionId] = useState(() => {
    const saved = sessionStorage.getItem("researchiq_session");
    if (saved) return saved;
    const id = generateSessionId();
    sessionStorage.setItem("researchiq_session", id);
    return id;
  });
  const [showOnboarding, setShowOnboarding] = useState(() => {
    return !localStorage.getItem("onboarding_completed");
  });
  const [userPreferences, setUserPreferences] = useState(() => {
    const saved = localStorage.getItem("user_preferences");
    return saved
      ? JSON.parse(saved)
      : {
          verbosity: "balanced",
          voiceEnabled: true,
        };
  });
  const [isTyping, setIsTyping] = useState(false);
  const submissionLock = useRef(false);
  const busy = isTyping || isGeneratingBestPlan;

  const currentCompany = companies[currentCompanyIndex] || null;

  // Save preferences to localStorage
  useEffect(() => {
    localStorage.setItem("user_preferences", JSON.stringify(userPreferences));
  }, [userPreferences]);

  async function handleSendPrompt(text) {
    if (submissionLock.current || !text?.trim()) return;
    if (/^(?:please\s+)?compare\s+(?:the\s+|all\s+|these\s+)?(?:researched\s+)?companies[.!?]?$/i.test(text.trim())) {
      const ready=companies.filter(c=>!c.is_recommendation).length>=2;
      setMessages(prev=>[...prev,{role:"user",text,id:Date.now()},{role:"assistant",text:ready?"The side-by-side comparison is ready on your dashboard.":"Research at least two companies first, then choose Compare companies.",id:Date.now()+1}]);
      if(ready)setComparisonRequest(n=>n+1);
      return;
    }
    submissionLock.current = true;
    // local echo
    const userMsg = { role: "user", text, id: Date.now() };
    setMessages((prev) => [...prev, userMsg]);
    setStarted(true);
    setIsTyping(true);

    try {
      const j = await apiPost("/api/chat", {
          prompt: text,
          companies: companies,
          session_id: sessionId,
          preferences: userPreferences,
      });
      // Research details stay in the API response and dashboard, not the chat.
      const companyName = typeof j.company?.name === "string" ? j.company.name.trim() : "";
      const displayReply = j.chat_reply || (companyName && !j.error
        ? `Research for ${companyName} is ready on the dashboard.`
        : j.reply);
      const botMsg = { role: "assistant", text: displayReply, id: Date.now() + 1 };

      setMessages((prev) => [...prev, botMsg]);


      // Handle company data
      if (j.company && Object.keys(j.company).length > 0) {
        const newCompany = {...j.company, researched_at: new Date().toISOString()};

        // Check if this company already exists (by name)
        const existingIndex = companies.findIndex(
          (c) => !c.is_recommendation && (c.name?.toLowerCase() === newCompany.name?.toLowerCase() || (c.cik && newCompany.cik && String(c.cik)===String(newCompany.cik) && c.financial_scope===newCompany.financial_scope))
        );

        if (existingIndex >= 0) {
          // Update existing company
          setCompanies((prev) => {
            const updated = [...prev];
            updated[existingIndex] = {
              ...updated[existingIndex],
              ...newCompany,
            };
            return updated;
          });
          setCurrentCompanyIndex(existingIndex);
        } else {
          // Add new company
          setCompanies((prev) => [...prev, newCompany]);
          setCurrentCompanyIndex(companies.length);
        }
      }

      // Speak the reply if voice enabled
      if (displayReply && userPreferences.voiceEnabled) {
        speak(displayReply);
      }
    } catch (e) {
      const errorMsg = "Error: " + e.message;
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: errorMsg, id: Date.now() + 2 },
      ]);
      if (userPreferences.voiceEnabled) {
        speak("I encountered an error. Please try again.");
      }
    } finally {
      submissionLock.current = false;
      setIsTyping(false);
    }
  }

  async function handleGenerateBestPlan() {
    if (submissionLock.current) return;
    if (companies.filter(c => !c.is_recommendation).length < 2) {
      alert(
        "Please research at least 2 companies before generating the best plan."
      );
      return;
    }

    submissionLock.current = true;
    setIsGeneratingBestPlan(true);
    const userMsg = {
      role: "user",
      text: "Generate the best account plan from all researched companies",
      id: Date.now(),
    };
    setMessages((prev) => [...prev, userMsg]);

    try {
      const j = await apiPost("/api/generate-best-plan", {
          companies: companies.filter(c => !c.is_recommendation),
      });
      const botMsg = { role: "assistant", text: j.reply, id: Date.now() + 1 };
      setMessages((prev) => [...prev, botMsg]);

      if (j.bestPlan) {
        // Add the best plan as a new company
        setCompanies((prev) => [...prev, {...j.bestPlan,is_recommendation:true}]);
        setCurrentCompanyIndex(companies.length);
      }

      if (j.reply) {
        speak(j.reply);
      }
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: "Error generating best plan: " + e.message,
          id: Date.now() + 2,
        },
      ]);
    } finally {
      submissionLock.current = false;
      setIsGeneratingBestPlan(false);
    }
  }

  function handleCompleteOnboarding() {
    localStorage.setItem("onboarding_completed", "true");
    setShowOnboarding(false);
  }

  function handleClearConversation() {
    if (submissionLock.current) return;
    if (window.confirm("Clear conversation history? This cannot be undone.")) {
      setMessages([]);
      const nextSession = generateSessionId();
      sessionStorage.setItem("researchiq_session", nextSession);
      setSessionId(nextSession);
    }
  }

  function navigateCompany(direction) {
    if (direction === "next" && currentCompanyIndex < companies.length - 1) {
      setCurrentCompanyIndex((prev) => prev + 1);
    } else if (direction === "prev" && currentCompanyIndex > 0) {
      setCurrentCompanyIndex((prev) => prev - 1);
    }
  }

  return (
    <div className="research-app min-h-screen bg-app p-6 font-sans text-slate-900">
      <div className="research-shell max-w-[1600px] mx-auto h-full flex flex-col">
        {/* Header */}
        <header className="research-shell-header flex items-center justify-between mb-8">
          <div className="flex items-center gap-3">
            <img src="/researchiq-logo.png" alt="ResearchIQ logo" className="researchiq-logo" />
            <div>
              <h1 className="text-xl font-bold tracking-tight researchiq-wordmark">
                ResearchIQ
              </h1>
              <div className="text-xs text-slate-500 font-medium">
                Company Research System
              </div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => window.open("/docs.html", "_blank")}
              className="px-4 py-2 cursor-pointer rounded-lg bg-white text-sm font-medium text-slate-600 shadow-sm border border-slate-200 hover:bg-slate-50 transition"
            >
              Documentation
            </button>
          </div>
        </header>

        <main className="flex-1">
          {/* Start center control */}
          {!started && (
            <div className="h-[calc(100vh-200px)] flex items-center justify-center">
              <CenterControl onSend={handleSendPrompt} disabled={busy} />
            </div>
          )}

          {/* Split view after start */}
          {started && (
            <div className="research-layout grid grid-cols-1 lg:grid-cols-12 gap-6 h-full">
              <div className="research-chat lg:col-span-4">
                <ChatPanel
                  activeCompany={currentCompany?.is_recommendation?null:currentCompany?.name}
                  messages={messages}
                  onSend={handleSendPrompt}
                  isTyping={busy}
                  preferences={userPreferences}
                  onPreferencesChange={setUserPreferences}
                  onClearConversation={handleClearConversation}
                />
              </div>
              <div className="lg:col-span-8">
                <AccountPlanPanel
                  data={currentCompany}
                  companies={companies}
                  currentIndex={currentCompanyIndex}
                  comparisonRequest={comparisonRequest}
                  onNavigate={navigateCompany}
                  onSelectCompany={setCurrentCompanyIndex}
                  onRequestAnalysis={handleSendPrompt}
                  onGenerateBestPlan={handleGenerateBestPlan}
                  generatingPlan={isGeneratingBestPlan}
                  busy={busy}
                />
              </div>
            </div>
          )}
        </main>
      </div>

      {/* Onboarding Flow */}
      {showOnboarding && (
        <OnboardingFlow
          onComplete={handleCompleteOnboarding}
          onSkip={handleCompleteOnboarding}
        />
      )}

      {/* Persistent Voice Assistant */}
      {userPreferences.voiceEnabled && !busy && (
        <VoiceAssistant
          onSend={handleSendPrompt}
          isSpeaking={isSpeaking}
          onStopSpeaking={cancel}
        />
      )}
    </div>
  );
}
