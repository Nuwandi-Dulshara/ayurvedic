import { Outlet, useLocation } from 'react-router-dom';
import { useEffect } from 'react';
import { Footer, Navbar } from '../components/navigation/PublicNavigation';
export function PublicLayout() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return <><a className="skip" href="#main">Skip to content</a><Navbar /><main id="main"><Outlet /></main><Footer /></>;
}