import { createContext, useContext, useEffect, useState } from 'react';
import { authService } from '../services/authService';
const AuthContext = createContext(null);
export const roleHome = user => user?.role === 'doctor' && user.verificationStatus !== 'approved' ? '/doctor/verification' : '/' + user?.role + '/dashboard';
export function AuthProvider({ children }) {
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    const controller = new AbortController();
    authService.session(controller.signal).then(data => {
      if (!controller.signal.aborted) setState({ user: data?.user });
    }, error => {
      if (!controller.signal.aborted) setState({ error: error.status === 401 ? null : error });
    });
    const expired = () => setState(previous => previous.user ? { expired: true } : previous);
    window.addEventListener('ayurgenix:session-expired', expired);
    return () => { controller.abort(); window.removeEventListener('ayurgenix:session-expired', expired); };
  }, []);
  return <AuthContext.Provider value={{ ...state,
    async login(values) { const data = await authService.login(values); if (!['patient','doctor','admin'].includes(data?.user?.role)) throw new Error('The service did not return an authorized role.'); setState({ user: data.user }); return data.user; },
    async logout() { await authService.logout(); setState({}); },
  }}>{children}</AuthContext.Provider>;
}
export const useAuth = () => useContext(AuthContext);
