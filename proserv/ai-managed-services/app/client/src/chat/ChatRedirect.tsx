/**
 * Old full-page chat links (/c/:id) — chats live only in the Ask Genie
 * popup now. Open that conversation in the popup and go to the home page.
 */
import { useEffect } from 'react';
import { Navigate, useParams } from 'react-router';
import { usePersona } from '@/lib/persona';
import { dockController } from './dockController';

export function ChatRedirect() {
  const { id } = useParams();
  const { persona } = usePersona();
  useEffect(() => {
    if (id) setTimeout(() => dockController.openConversation(id), 0);
  }, [id]);
  return <Navigate to={persona === 'vp' ? '/vp' : '/'} replace />;
}
