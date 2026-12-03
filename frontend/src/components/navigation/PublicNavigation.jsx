import { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { Button } from '../common/UI';
import { publicLinks, disclaimer } from '../../constants/publicContent';
import { roleHome, useAuth } from '../../context/AuthContext';
import availableImages from 'virtual:available-images';
export function Brand() {
  const [available, setAvailable] = useState(availableImages.includes('ayurgenix-logo.svg'));
  return <Link className="brand" to="/" aria-label="AyurGenix AI home">{available ? <img src={import.meta.env.BASE_URL + 'images/branding/ayurgenix-logo.svg'} width="135" height="36" alt="AyurGenix AI" onError={() => setAvailable(false)} /> : <span>AyurGenix <b>AI</b></span>}</Link>;
}
export function Navbar() {
  const [menuFor, setMenuFor] = useState(null);
  const { key } = useLocation();
  const open = menuFor === key;
  const { user } = useAuth();
  return <header className="site-header"><div className="wrap nav-inner"><Brand /><button type="button" className="menu-button" aria-expanded={open} aria-controls="site-navigation" onClick={() => setMenuFor(open ? null : key)}>Menu</button><div id="site-navigation" className={'site-nav ' + (open ? 'open' : '')}><nav aria-label="Main navigation">{publicLinks.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>)}</nav><div className="actions">{user ? <Button to={roleHome(user)}>Dashboard</Button> : <><Button to="/login" variant="outline">Login</Button><Button to="/register">Register</Button></>}</div></div></div></header>;
}
export function ContactDetails() {
  const email = import.meta.env.VITE_CONTACT_EMAIL;
  const phone = import.meta.env.VITE_CONTACT_PHONE;
  return <>{email && <a href={'mailto:' + email}>{email}</a>}{phone && <a href={'tel:' + phone}>{phone}</a>}</>;
}
export function Footer() {
  return <footer className="site-footer"><div className="wrap"><div className="footer-grid"><div><Brand /><p>Ayurvedic healthcare, symptom assessment and professional consultations.</p><ContactDetails /></div><nav aria-label="Explore"><h2>Explore</h2>{publicLinks.map(([to, label]) => <Link key={to} to={to}>{label}</Link>)}</nav><nav aria-label="Account"><h2>Accounts</h2><Link to="/login">Login</Link><Link to="/register/patient">Patient registration</Link><Link to="/register/doctor">Doctor registration</Link><Link to="/faq">Frequently asked questions</Link></nav><nav aria-label="Legal"><h2>Legal</h2><Link to="/privacy">Privacy Policy</Link><Link to="/terms">Terms and Conditions</Link></nav></div><p className="footer-note">{disclaimer}</p><p>© {new Date().getFullYear()} AyurGenix AI</p></div></footer>;
}
