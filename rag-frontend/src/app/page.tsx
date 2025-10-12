"use client";

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import FileUpload from '@/components/FileUpload';
import ChatInterface from '@/components/ChatInterface';
import TextTools from '@/components/TextTools';
import Navbar from '@/components/Nav';
import Auth from '@/components/Auth';

export default function Home() {
  const router = useRouter();
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);
  const [activeTab, setActiveTab] = useState('upload');
  const [documentUploaded, setDocumentUploaded] = useState(false);
  const [documentInfo, setDocumentInfo] = useState<any>(null);

  useEffect(() => {
    // Check if user is authenticated
    const token = localStorage.getItem('token');
    setIsAuthenticated(!!token);
  }, []);

  const handleLogout = () => {
    localStorage.removeItem('token');
    setIsAuthenticated(false);
    router.push('/');
  };

  if (isAuthenticated === null) {
    // Show loading state while checking authentication
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-gray-900">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-blue-500"></div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Auth />;
  }

  const handleFileUploadSuccess = (data: any) => {
    setDocumentUploaded(true);
    setDocumentInfo(data);
    setActiveTab('chat');
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {isAuthenticated && <Navbar onLogout={handleLogout} />}
      
      <main className="container mx-auto px-4 pt-24 pb-8">
        <div className="max-w-4xl mx-auto">
          <div className="bg-white rounded-lg shadow-md overflow-hidden">
            <div className="border-b border-gray-200">
              <nav className="flex -mb-px">
                <button
                  onClick={() => setActiveTab('upload')}
                  className={`py-4 px-6 text-center border-b-2 font-medium text-sm ${
                    activeTab === 'upload'
                      ? 'border-blue-500 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  Upload Document
                </button>
                <button
                  onClick={() => setActiveTab('chat')}
                  disabled={!documentUploaded}
                      className={`py-4 px-6 text-center border-b-2 font-medium text-sm ${
                        activeTab === 'chat'
                          ? 'border-blue-500 text-blue-600'
                          : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                      } ${!documentUploaded ? 'opacity-50 cursor-not-allowed' : ''}`}
                >
                  Document Q&A
                </button>
                <button
                  onClick={() => setActiveTab('tools')}
                  disabled={!documentUploaded}
                  className={`py-4 px-6 text-center border-b-2 font-medium text-sm ${
                    activeTab === 'tools'
                      ? 'border-blue-500 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  } ${!documentUploaded ? 'opacity-50 cursor-not-allowed' : ''}`}
                >
                  Text Tools
                </button>
              </nav>
            </div>

            <div className="p-6">
              {activeTab === 'upload' && (
                <FileUpload onUploadSuccess={handleFileUploadSuccess} />
              )}
              {activeTab === 'chat' && (
                <ChatInterface documentInfo={documentInfo} />
              )}
              {activeTab === 'tools' && <TextTools />}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
