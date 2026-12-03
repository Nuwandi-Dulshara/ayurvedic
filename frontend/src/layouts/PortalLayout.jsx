import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { portalLabel, portalLinks } from '../constants/portalNavigation';
import { roleHome, useAuth } from '../context/AuthContext';
import { Brand } from '../components/navigation/PublicNavigation';
import { Breadcrumb, Button, Feedback, Modal } from '../components/common/UI';
function Sidebar({links,role,logout}) {
 return <><nav aria-label={portalLabel[role]}>{links.map(([slug,label]) => <NavLink key={slug} to={'/'+role+'/'+slug}>{label}</NavLink>)}</nav><Button variant="light" onClick={logout}>Logout</Button></>;
}
export function PortalLayout({role}) {
 const {user,logout} = useAuth();
 const location = useLocation();
 const [drawer,setDrawer] = useState(null);
 const [error,setError] = useState();
 const [busy,setBusy] = useState(false);
 const navigate = useNavigate();
 const limited = role === 'doctor' && user.verificationStatus !== 'approved';
 const links = limited ? portalLinks.doctor.filter(([slug]) => slug === 'verification') : portalLinks[role];
 const current = links.find(([slug]) => location.pathname.split('/')[2] === slug)?.[1];
 useEffect(() => { window.scrollTo(0,0); },[location.pathname]);
 async function signOut() {
   if (busy) return;
   setBusy(true);
   try {await logout();navigate('/login',{replace:true});}
   catch (problem) {setError(problem);}
   finally {setBusy(false);}
 }
 return <div className="portal"><a className="skip" href="#main">Skip to content</a><aside className="portal-sidebar"><Brand /><p>{portalLabel[role]}</p><Sidebar links={links} role={role} logout={signOut} /></aside>
 <div className="portal-body"><header className="portal-header"><div className="actions"><Button className="portal-menu" variant="outline" aria-haspopup="dialog" aria-expanded={drawer === location.key} onClick={() => setDrawer(location.key)}>Menu</Button><span>{portalLabel[role]}</span></div><details key={location.key} className="account-menu"><summary>{user.fullName || user.username || 'My account'}</summary><div>{!limited && <Link to={'/'+role+'/'+(role === 'admin' ? 'settings' : 'profile')}>Account details</Link>}<Button variant="outline" disabled={busy} onClick={signOut}>Logout</Button></div></details></header>
 <main id="main" className="portal-main">{error && <Feedback kind="error" title="Logout unavailable">{error.message}</Feedback>}{current && current !== 'Dashboard' && !limited && <Breadcrumb title={current} home={roleHome(user)} />}<Outlet /></main></div>
 {drawer === location.key && <Modal title={portalLabel[role]} onClose={() => setDrawer(null)}><div className="drawer"><Sidebar links={links} role={role} logout={signOut} /></div></Modal>}</div>;
}