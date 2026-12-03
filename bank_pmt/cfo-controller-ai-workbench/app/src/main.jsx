import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { ActorProvider } from './data/actor';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ActorProvider>
      <App />
    </ActorProvider>
  </React.StrictMode>
);
