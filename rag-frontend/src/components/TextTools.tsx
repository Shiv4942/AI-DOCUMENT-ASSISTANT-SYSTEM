import { useState } from 'react';

// Icons
const EditIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
  </svg>
);

const FileIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
  </svg>
);

const GlobeIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3.055 11H5a2 2 0 012 2v1a2 2 0 002 2 2 2 0 012 2v2.945M8 3.935V5.5A2.5 2.5 0 0010.5 8h.5a2 2 0 012 2 2 2 0 104 0 2 2 0 012-2h1.064M15 20.488V18a2 2 0 012-2h3.064M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
  </svg>
);

const SparklesIcon = () => (
  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z" />
  </svg>
);

const CopyIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
  </svg>
);

const CheckIcon = () => (
  <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
    <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
  </svg>
);

const LANGUAGES = [
  { code: 'en', name: 'English', flag: '🇬🇧' },
  { code: 'es', name: 'Spanish', flag: '🇪🇸' },
  { code: 'fr', name: 'French', flag: '🇫🇷' },
  { code: 'de', name: 'German', flag: '🇩🇪' },
  { code: 'it', name: 'Italian', flag: '🇮🇹' },
  { code: 'pt', name: 'Portuguese', flag: '🇵🇹' },
  { code: 'ru', name: 'Russian', flag: '🇷🇺' },
  { code: 'zh', name: 'Chinese', flag: '🇨🇳' },
  { code: 'hi', name: 'Hindi', flag: '🇮🇳' },
];

export default function TextTools() {
  const [activeTab, setActiveTab] = useState('generate');
  const [input, setInput] = useState('');
  const [output, setOutput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  
  const [sourceLanguage, setSourceLanguage] = useState('auto');
  const [targetLanguage, setTargetLanguage] = useState('es');
  const [summaryType, setSummaryType] = useState('concise');

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;
    
    setIsLoading(true);
    setError('');
    setOutput('');
    
    setTimeout(async () => {
      try {
        let endpoint = '';
        let body = {};
        
        switch (activeTab) {
          case 'generate':
            endpoint = '/generate-text';
            body = {
              prompt: input,
              max_tokens: 512,
              temperature: 0.7,
              use_document_context: true
            };
            break;
          case 'summarize':
            endpoint = '/summarize';
            body = {
              text: input,
              summary_type: summaryType,
              max_tokens: 300,
              use_document: true
            };
            break;
          case 'translate':
            endpoint = '/translate';
            body = {
              text: input,
              source_language: sourceLanguage,
              target_language: targetLanguage,
            };
            break;
        }
        
        const response = await fetch(`http://localhost:8000${endpoint}`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${localStorage.getItem('token') || ''}`,
          },
          body: JSON.stringify(body),
        });
        
        if (!response.ok) {
          const errorData = await response.json();
          throw new Error(errorData.detail || 'Request failed');
        }
        
        const data = await response.json();
        
        switch (activeTab) {
          case 'generate':
            setOutput(data.generated_text || 'No response from server');
            break;
          case 'summarize':
            setOutput(data.summary || 'No summary available');
            break;
          case 'translate':
            setOutput(data.translated_text || 'Translation failed');
            break;
        }
        
      } catch (err) {
        console.error('Error:', err);
        setError(err instanceof Error ? err.message : 'An error occurred');
      } finally {
        setIsLoading(false);
      }
    }, 100);
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(output);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const tabs = [
    { id: 'generate', label: 'Generate', icon: <EditIcon />, color: 'from-blue-500 to-cyan-500' },
    { id: 'summarize', label: 'Summarize', icon: <FileIcon />, color: 'from-purple-500 to-pink-500' },
    { id: 'translate', label: 'Translate', icon: <GlobeIcon />, color: 'from-emerald-500 to-teal-500' }
  ];

  const activeTabData = tabs.find(tab => tab.id === activeTab);

  return (
    <div className="space-y-8">
      {/* Hero Section */}
      <div className="text-center space-y-3">
        <div className="inline-flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-blue-100 to-purple-100 rounded-full">
          <SparklesIcon />
          <span className="text-sm font-semibold bg-gradient-to-r from-blue-600 to-purple-600 bg-clip-text text-transparent">
            AI-Powered Text Tools
          </span>
        </div>
        <h2 className="text-3xl font-bold text-gray-900">Transform Your Text</h2>
        <p className="text-gray-600 max-w-2xl mx-auto">
          Generate, summarize, and translate content with advanced AI technology
        </p>
      </div>

      {/* Tab Navigation */}
      <div className="bg-gray-100 rounded-2xl p-2 inline-flex gap-2 w-full max-w-md mx-auto">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => {
              setActiveTab(tab.id);
              setInput('');
              setOutput('');
              setError('');
            }}
            className={`flex-1 flex items-center justify-center gap-2 px-4 py-3 rounded-xl font-medium transition-all ${
              activeTab === tab.id
                ? 'bg-white text-gray-900 shadow-md scale-105'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            <div className={activeTab === tab.id ? `bg-gradient-to-r ${tab.color} bg-clip-text text-transparent` : ''}>
              {tab.icon}
            </div>
            <span className="hidden sm:inline">{tab.label}</span>
          </button>
        ))}
      </div>

      {/* Error Alert */}
      {error && (
        <div className="bg-red-50 border-l-4 border-red-500 p-4 rounded-lg">
          <div className="flex items-start">
            <svg className="w-5 h-5 text-red-500 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
            </svg>
            <div className="ml-3">
              <p className="text-sm font-medium text-red-800">{error}</p>
            </div>
          </div>
        </div>
      )}

      {/* Main Content Card */}
      <div className="bg-white rounded-2xl shadow-xl border border-gray-200 overflow-hidden">
        {/* Card Header */}
        <div className={`bg-gradient-to-r ${activeTabData?.color} p-6 text-white`}>
          <div className="flex items-center gap-3">
            <div className="p-3 bg-white/20 rounded-xl backdrop-blur-sm">
              {activeTabData?.icon}
            </div>
            <div>
              <h3 className="text-xl font-bold">{activeTabData?.label} Text</h3>
              <p className="text-white/90 text-sm">
                {activeTab === 'generate' && 'Create content from prompts'}
                {activeTab === 'summarize' && 'Condense long text into key points'}
                {activeTab === 'translate' && 'Convert text between languages'}
              </p>
            </div>
          </div>
        </div>

        {/* Card Body */}
        <div className="p-6 space-y-6">
          {/* Options for Summarize */}
          {activeTab === 'summarize' && (
            <div className="bg-gradient-to-br from-purple-50 to-pink-50 p-4 rounded-xl border border-purple-200">
              <label className="block text-sm font-semibold text-gray-700 mb-2">
                Summary Style
              </label>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                {['concise', 'detailed', 'bullet', 'key-points'].map((type) => (
                  <button
                    key={type}
                    onClick={() => setSummaryType(type)}
                    className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                      summaryType === type
                        ? 'bg-gradient-to-r from-purple-600 to-pink-600 text-white shadow-lg scale-105'
                        : 'bg-white text-gray-700 hover:bg-gray-50 border border-gray-200'
                    }`}
                  >
                    {type.split('-').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ')}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Options for Translate */}
          {activeTab === 'translate' && (
            <div className="bg-gradient-to-br from-emerald-50 to-teal-50 p-4 rounded-xl border border-emerald-200">
              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-2">
                    From
                  </label>
                  <select
                    value={sourceLanguage}
                    onChange={(e) => setSourceLanguage(e.target.value)}
                    className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-emerald-500 focus:border-transparent bg-white font-medium text-gray-900"
                  >
                    <option value="auto">🌐 Auto-detect</option>
                    {LANGUAGES.map((lang) => (
                      <option key={`src-${lang.code}`} value={lang.code}>
                        {lang.flag} {lang.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-2">
                    To
                  </label>
                  <select
                    value={targetLanguage}
                    onChange={(e) => setTargetLanguage(e.target.value)}
                    className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-emerald-500 focus:border-transparent bg-white font-medium text-gray-900"
                  >
                    {LANGUAGES.map((lang) => (
                      <option key={`tgt-${lang.code}`} value={lang.code}>
                        {lang.flag} {lang.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          )}

          {/* Input Section */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-semibold text-gray-700 mb-2">
                {activeTab === 'generate' && '✨ Enter your prompt'}
                {activeTab === 'summarize' && '📄 Text to summarize'}
                {activeTab === 'translate' && '🌍 Text to translate'}
              </label>
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                rows={6}
                className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none shadow-sm hover:border-gray-400 transition-colors text-gray-900"
                placeholder={
                  activeTab === 'generate' 
                    ? 'Example: Write a blog post about the benefits of AI...' 
                    : activeTab === 'summarize'
                    ? 'Paste your long text here...'
                    : 'Enter text in any language...'
                }
                disabled={isLoading}
              />
              <div className="flex justify-between items-center mt-2">
                <p className="text-xs text-gray-500">
                  {input.length} characters
                </p>
                {input && (
                  <button
                    type="button"
                    onClick={() => setInput('')}
                    className="text-xs text-gray-500 hover:text-gray-700"
                  >
                    Clear
                  </button>
                )}
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={!input.trim() || isLoading}
                className={`px-6 py-3 rounded-xl font-semibold text-white shadow-lg hover:shadow-xl transform hover:-translate-y-0.5 transition-all disabled:opacity-50 disabled:cursor-not-allowed disabled:transform-none bg-gradient-to-r ${activeTabData?.color}`}
              >
                {isLoading ? (
                  <span className="flex items-center gap-2">
                    <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                    </svg>
                    Processing...
                  </span>
                ) : (
                  <span className="flex items-center gap-2">
                    <SparklesIcon />
                    {activeTab === 'generate' && 'Generate'}
                    {activeTab === 'summarize' && 'Summarize'}
                    {activeTab === 'translate' && 'Translate'}
                  </span>
                )}
              </button>
            </div>
          </form>

          {/* Output Section */}
          {output && (
            <div className="mt-6">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-gray-700">
                  <SparklesIcon />
                  <span>Result</span>
                </div>
                <button
                  onClick={handleCopy}
                  className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                    copied
                      ? 'bg-green-100 text-green-700 border border-green-300'
                      : 'bg-gray-100 text-gray-700 hover:bg-gray-200 border border-gray-300'
                  }`}
                >
                  {copied ? (
                    <>
                      <CheckIcon />
                      Copied!
                    </>
                  ) : (
                    <>
                      <CopyIcon />
                      Copy
                    </>
                  )}
                </button>
              </div>
              <div className={`bg-gradient-to-br ${
                activeTab === 'generate' ? 'from-blue-50 to-cyan-50 border-blue-200' :
                activeTab === 'summarize' ? 'from-purple-50 to-pink-50 border-purple-200' :
                'from-emerald-50 to-teal-50 border-emerald-200'
              } p-6 rounded-xl border-2`}>
                <div className="bg-white rounded-lg p-4 shadow-sm">
                  <p className="text-gray-800 leading-relaxed whitespace-pre-line">{output}</p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Info Cards */}
      <div className="grid md:grid-cols-3 gap-4">
        <div className="bg-gradient-to-br from-blue-50 to-cyan-50 p-4 rounded-xl border border-blue-200">
          <div className="flex items-center gap-2 mb-2">
            <EditIcon />
            <h4 className="font-semibold text-gray-900">Smart Generation</h4>
          </div>
          <p className="text-sm text-gray-600">Create contextual content based on your prompts and documents</p>
        </div>
        <div className="bg-gradient-to-br from-purple-50 to-pink-50 p-4 rounded-xl border border-purple-200">
          <div className="flex items-center gap-2 mb-2">
            <FileIcon />
            <h4 className="font-semibold text-gray-900">Quick Summaries</h4>
          </div>
          <p className="text-sm text-gray-600">Extract key insights from long documents instantly</p>
        </div>
        <div className="bg-gradient-to-br from-emerald-50 to-teal-50 p-4 rounded-xl border border-emerald-200">
          <div className="flex items-center gap-2 mb-2">
            <GlobeIcon />
            <h4 className="font-semibold text-gray-900">Multi-Language</h4>
          </div>
          <p className="text-sm text-gray-600">Translate between 9+ languages with AI accuracy</p>
        </div>
      </div>
    </div>
  );
}