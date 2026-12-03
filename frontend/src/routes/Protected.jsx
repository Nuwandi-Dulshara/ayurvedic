import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { roleHome, useAuth } from '../context/AuthContext';
import { Feedback } from '../components/common/UI';
export function Protected({role,allowUnverified=false}) {
 const auth = useAuth();
 const {pathname,search} = useLocation();
 if (auth.loading) return <main className="wrap section"><Feedback title="Checking your session"><progress aria-label="Checking session" /></Feedback></main>;
 if (auth.expired) return <Navigate to="/session-expired" replace />;
 if (!auth.user) return <Navigate to="/login" state={{from:pathname+search}} replace />;
 if (auth.user.suspended === true || auth.user.accountStatus === 'suspended') return <Navigate to="/account-suspended" replace />;
 if (auth.user.role !== role) return <Navigate to="/403" replace />;
 if (!allowUnverified && role === 'doctor' && auth.user.verificationStatus !== 'approved') return <Navigate to={roleHome(auth.user)} replace />;
 return <Outlet />;
}