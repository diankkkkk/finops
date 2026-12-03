import React, { createContext, useContext, useEffect, useState } from 'react';
import { fetchUsers } from './api';

// Users + roles now live in Lakebase (rwa_recon.users). The frontend keeps a
// loading state and exposes the canonical list via context so any component
// can render dropdowns / chips consistently.

const ActorContext = createContext({
  actor: null,
  setActor: () => {},
  users: [],
  usersLoading: true,
  usersError: null,
});

export function ActorProvider({ children }) {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actor, setActorState] = useState(() => localStorage.getItem('rwa-actor') || null);

  useEffect(() => {
    (async () => {
      try {
        const u = await fetchUsers();
        setUsers(u);
        // If saved actor is missing from the DB, default to the first one.
        if (!u.some(x => x.display_name === actor)) {
          const first = u[0]?.display_name;
          if (first) setActorState(first);
        }
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    })();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setActor = (a) => {
    setActorState(a);
    try { localStorage.setItem('rwa-actor', a); } catch {}
  };

  return (
    <ActorContext.Provider value={{ actor, setActor, users, usersLoading: loading, usersError: error }}>
      {children}
    </ActorContext.Provider>
  );
}

export const useActor = () => useContext(ActorContext);

// Helpers — used by components that only have the display_name in hand.
export function findUser(users, name) {
  return users.find(u => u.display_name === name) || null;
}

export function actorRole(name, users = []) {
  return findUser(users, name)?.role || 'analyst';
}

export function actorLimit(name, users = []) {
  const u = findUser(users, name);
  return u ? u.approval_limit_gbp : null;
}

// Format the approval limit for display
export function formatLimit(limitGbp) {
  if (limitGbp == null) return 'Unlimited';
  if (limitGbp >= 1_000_000_000) return `£${(limitGbp / 1e9).toFixed(1)}bn`;
  if (limitGbp >= 1_000_000)     return `£${(limitGbp / 1e6).toFixed(0)}m`;
  if (limitGbp >= 1_000)         return `£${(limitGbp / 1e3).toFixed(0)}k`;
  return `£${limitGbp}`;
}
