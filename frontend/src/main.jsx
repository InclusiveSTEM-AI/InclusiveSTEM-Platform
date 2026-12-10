import React from 'react'
import { createRoot } from 'react-dom/client'
import { AuthProvider } from './components/auth/AuthContext.jsx'
import Shell from './components/layout/Shell.jsx'
import './styles.css'
createRoot(document.getElementById('root')).render(<AuthProvider><Shell /></AuthProvider>)
