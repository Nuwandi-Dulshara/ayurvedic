import { Outlet } from 'react-router-dom';
import { Brand } from '../components/navigation/PublicNavigation';
export function AuthLayout() { return <div className="auth-shell"><header className="wrap auth-header"><Brand /></header><main className="wrap auth-main"><Outlet /></main></div>; }