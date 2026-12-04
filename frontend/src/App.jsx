import { Component, Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { PublicLayout } from './layouts/PublicLayout';
import { AuthLayout } from './layouts/AuthLayout';
import { PatientLayout } from './layouts/PatientLayout';
import { DoctorLayout } from './layouts/DoctorLayout';
import { AdminLayout } from './layouts/AdminLayout';
import { Protected } from './routes/Protected';
import { About, Contact, FAQ, Features, Home, HowItWorks, Legal } from './pages/public/PublicPages';
import { DoctorProfile, FindDoctors } from './pages/public/Doctors';
import { AccountStatus, DoctorRegister, Login, PasswordPage, PatientRegister, Register, RegistrationSuccess } from './pages/auth/AuthPages';
import { Assessment, PredictionHistory, PredictionResult } from './pages/patient/Assessment';
import { Dashboard, Profile, Settings } from './pages/patient/Dashboard';
import { Appointments, Consultations, MedicalRecords, Messages, Notifications, RequestConsultation } from './pages/patient/Care';
import { Verification } from './pages/doctor/Verification';
import { Availability, DoctorPatients, DoctorRecords, MedicalNotes } from './pages/doctor/DoctorPages';
import { Feedback } from './components/common/UI';
import { ErrorPage } from './pages/errors/ErrorPage';

const adminPage = name => lazy(() => import('./pages/admin/AdminPages').then(module => ({ default: module[name] })));
const AdminConsultations = adminPage('AdminConsultations');
const AdminDashboard = adminPage('AdminDashboard');
const AdminDoctors = adminPage('AdminDoctors');
const AdminPatients = adminPage('AdminPatients');
const AdminVerification = adminPage('AdminVerification');
const AuditLogs = adminPage('AuditLogs');
const Catalog = adminPage('Catalog');
const Datasets = adminPage('Datasets');
const Enquiries = adminPage('Enquiries');
const ModelPerformance = adminPage('ModelPerformance');
const Models = adminPage('Models');
const Reports = adminPage('Reports');

class ErrorBoundary extends Component {
 state = { failed: false };
 static getDerivedStateFromError() { return {failed:true}; }
 render() {
   return this.state.failed ? <ErrorPage code="503" /> : this.props.children;
 }
}
export function AppRoutes() {
 return <Suspense fallback={<main className="wrap section"><Feedback title="Loading page"><progress aria-label="Loading page" /></Feedback></main>}><Routes>
   <Route element={<PublicLayout />}>
     <Route index element={<Home />} /><Route path="about" element={<About />} /><Route path="features" element={<Features />} /><Route path="how-it-works" element={<HowItWorks />} />
     <Route path="doctors" element={<FindDoctors />} /><Route path="doctors/:doctorId" element={<DoctorProfile />} /><Route path="contact" element={<Contact />} /><Route path="faq" element={<FAQ />} />
     <Route path="privacy" element={<Legal />} /><Route path="terms" element={<Legal terms />} /><Route path="403" element={<ErrorPage code="403" />} /><Route path="503" element={<ErrorPage code="503" />} /><Route path="*" element={<ErrorPage code="404" />} />
   </Route>
   <Route element={<AuthLayout />}>
     <Route path="login" element={<Login />} /><Route path="register" element={<Register />} /><Route path="register/patient" element={<PatientRegister />} /><Route path="register/doctor" element={<DoctorRegister />} />
     <Route path="forgot-password" element={<PasswordPage />} /><Route path="reset-password" element={<PasswordPage reset />} /><Route path="registration-success" element={<RegistrationSuccess />} />
     <Route path="verification-pending" element={<AccountStatus title="Verification pending">The verification page shows the latest status after sign-in.</AccountStatus>} />
     <Route path="verification-rejected" element={<AccountStatus title="Verification rejected">Sign in to review the decision and available next steps.</AccountStatus>} />
     <Route path="account-suspended" element={<AccountStatus title="Account suspended">Contact the platform through the contact page for assistance.</AccountStatus>} />
     <Route path="session-expired" element={<AccountStatus title="Session expired">Sign in again to continue.</AccountStatus>} />
   </Route>
   <Route element={<Protected role="patient" />}>
     <Route path="patient" element={<PatientLayout />}>
       <Route index element={<Navigate to="dashboard" replace />} /><Route path="dashboard" element={<Dashboard />} /><Route path="health-assessment" element={<Assessment />} />
       <Route path="predictions" element={<PredictionHistory />} /><Route path="predictions/:predictionId" element={<PredictionResult />} />
       <Route path="doctors" element={<FindDoctors patient />} /><Route path="doctors/:doctorId" element={<DoctorProfile patient />} />
       <Route path="consultations" element={<Consultations />} /><Route path="consultations/new" element={<RequestConsultation />} />
       <Route path="appointments" element={<Appointments />} /><Route path="messages" element={<Messages />} /><Route path="records" element={<MedicalRecords />} /><Route path="medical-records" element={<Navigate to="/patient/records" replace />} />
       <Route path="notifications" element={<Notifications />} /><Route path="profile" element={<Profile />} /><Route path="settings" element={<Settings />} />
     </Route>
   </Route>
   <Route element={<Protected role="doctor" allowUnverified />}>
     <Route path="doctor" element={<DoctorLayout />}>
       <Route path="verification" element={<Verification />} />
       <Route element={<Protected role="doctor" />}>
         <Route index element={<Navigate to="dashboard" replace />} /><Route path="dashboard" element={<Dashboard doctor />} /><Route path="consultations" element={<Consultations doctor />} />
         <Route path="patients" element={<DoctorPatients />} /><Route path="records" element={<DoctorRecords />} /><Route path="appointments" element={<Appointments doctor />} />
         <Route path="patient-records" element={<Navigate to="/doctor/records" replace />} />
         <Route path="availability" element={<Availability />} /><Route path="messages" element={<Messages />} /><Route path="notes" element={<MedicalNotes />} />
         <Route path="notifications" element={<Notifications />} /><Route path="profile" element={<Profile doctor />} /><Route path="settings" element={<Settings />} />
       </Route>
     </Route>
   </Route>
   <Route element={<Protected role="admin" />}>
     <Route path="admin" element={<AdminLayout />}>
       <Route index element={<Navigate to="dashboard" replace />} /><Route path="dashboard" element={<AdminDashboard />} /><Route path="patients" element={<AdminPatients />} />
       <Route path="doctors" element={<AdminDoctors />} /><Route path="verification" element={<AdminVerification />} />
       <Route path="specializations" element={<Catalog type="specializations" />} /><Route path="diseases" element={<Catalog type="diseases" />} /><Route path="symptoms" element={<Catalog type="symptoms" />} />
       <Route path="datasets" element={<Datasets />} /><Route path="models" element={<Models />} /><Route path="model-performance" element={<ModelPerformance />} />
       <Route path="consultations" element={<AdminConsultations />} /><Route path="reports" element={<Reports />} /><Route path="audit" element={<AuditLogs />} /><Route path="enquiries" element={<Enquiries />} /><Route path="settings" element={<Settings />} />
       <Route path="verifications" element={<Navigate to="/admin/verification" replace />} /><Route path="audit-logs" element={<Navigate to="/admin/audit" replace />} /><Route path="contact-enquiries" element={<Navigate to="/admin/enquiries" replace />} />
     </Route>
   </Route>
 </Routes></Suspense>;
}
export default function App() { return <ErrorBoundary><AuthProvider><AppRoutes /></AuthProvider></ErrorBoundary>; }
