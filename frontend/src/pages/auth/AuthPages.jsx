import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useFieldArray } from 'react-hook-form';
import { Button, Feedback, PageHeader } from '../../components/common/UI';
import { Photo } from '../../components/common/Photo';
import { ActionForm, Fields, Wizard, field } from '../../components/forms/Form';
import { roleHome, useAuth } from '../../context/AuthContext';
import { useResource } from '../../hooks/useResource';
import { authService } from '../../services/authService';
const required = (name, label, type = 'text', options = {}) => field(name,label,type,{required:true,...options});
export const gender = ['Female','Male','Non-binary','Prefer not to say'];
const today = () => new Date().toISOString().slice(0,10);
const birth = required('dateOfBirth','Date of Birth','date',{max:today(),validate: value => (Boolean(Date.parse(value)) && value <= today()) || 'Enter a valid date of birth.'});
const email = required('email','Email Address','email',{autoComplete:'email'});
const mobile = required('mobile','Mobile Number','tel',{autoComplete:'tel',validate:value => /^[+\d ().-]{7,22}$/.test(value) || 'Enter a valid telephone number.'});
const password = required('password','Password','password',{minLength:8,autoComplete:'new-password'});
const confirm = required('confirmPassword','Confirm Password','password',{autoComplete:'new-password',validate:(value, form) => value === form.password || 'Passwords must match.'});
const consent = required('consent','I accept the Terms and Privacy Policy','checkbox');
const personal = [required('fullName','Full Name','text',{autoComplete:'name'}), birth, required('gender','Gender','select',{options:gender})];
const terms = <p>Review the <Link to="/terms">Terms and Conditions</Link> and <Link to="/privacy">Privacy Policy</Link>.</p>;
const noConfirmation = ({confirmPassword, ...data}) => data;
function useRegistration() {
 const navigate = useNavigate();
 return result => {
   if (!result?.username) throw new Error('The service did not return the generated username.');
   navigate('/registration-success',{state:{username:result.username,verificationStatus:result.verificationStatus,instructions:result.instructions},replace:true});
 };
}
export function Register() {
 return <section className="section"><PageHeader title="Create your account">Choose how you will use AyurGenix AI.</PageHeader><div className="editorial">
 <article className="panel stack"><Photo name="patient-register.webp" alt="Patient arriving for Ayurvedic care" /><h2>Register as a Patient</h2><p>Prepare a health assessment and manage your consultations.</p><Button to="/register/patient">Patient registration</Button></article>
 <article className="panel stack"><Photo name="doctor-register.webp" alt="Practitioner in an Ayurvedic clinic" /><h2>Register as an Ayurvedic Doctor</h2><p>Submit your professional profile and verification documents.</p><Button to="/register/doctor">Doctor registration</Button></article></div></section>;
}
export function PatientRegister() {
 const finish = useRegistration();
 return <section className="narrow section"><PageHeader title="Patient registration">The service will generate a username after registration, for example P-0001.</PageHeader><div className="panel"><ActionForm label="Create patient account" submit={async data => finish(await authService.registerPatient(noConfirmation(data)))} fields={[...personal,email,mobile,required('address','Address','textarea'),password,confirm,consent]}>{terms}</ActionForm></div></section>;
}
function fileField(name,label,policy,{multiple=false,mandatory=true}={}) {
 return field(name,label,'file',{required:mandatory,multiple,accept:policy?.mimeTypes?.join(','),
   validate: files => {
     if (!files?.length) return true;
     if (!policy?.mimeTypes?.length || !Number.isFinite(policy?.maxBytes)) return 'The service has not provided upload requirements.';
     return Array.from(files).every(file => policy.mimeTypes.includes(file.type) && file.size <= policy.maxBytes) || 'Choose an approved file type within the upload limit.';
   },help:policy?.maxBytes ? 'Maximum bytes per file: ' + policy.maxBytes : undefined});
}
export function Qualifications({form}) {
 const {fields,append,remove} = useFieldArray({control:form.control,name:'qualifications'});
 return <div className="stack">{fields.map((item,index) => <div className="panel" key={item.id}><Fields form={form} fields={[required('qualifications.'+index+'.degree','Degree or Diploma'),required('qualifications.'+index+'.institution','Institution'),required('qualifications.'+index+'.year','Graduation Year','number',{min:1900,max:new Date().getFullYear()})]} /><Button variant="outline" onClick={() => remove(index)}>Remove qualification</Button></div>)}<div><Button variant="outline" onClick={() => append({degree:'',institution:'',year:''})}>Add qualification</Button></div></div>;
}
export function DoctorRegister() {
 const finish = useRegistration();
 const policy = useResource(authService.uploadPolicy);
 const files = ['profilePhoto','registrationCertificate','qualificationCertificates','identityDocument','supportingDocuments'];
 const steps = [
 {title:'Personal information',fields:[...personal,fileField('profilePhoto','Profile Photograph',policy.data?.photo),required('identityNumber','NIC or Passport Number')]},
 {title:'Contact information',fields:[email,mobile,required('address','Residential Address','textarea')]},
 {title:'Professional information',fields:[required('registrationNumber','Medical Registration Number'),required('registeringAuthority','Registering Authority'),required('specializations','Specializations'),required('yearsOfExperience','Years of Experience','number',{min:0}),required('clinicName','Hospital or Clinic Name')]},
 {title:'Educational qualifications',fields:[]},
 {title:'Clinic and consultation details',fields:[required('district','District'),required('city','City'),required('clinicAddress','Clinic Address','textarea'),required('consultationType','Consultation Type','select',{options:['Physical','Online','Both']}),required('consultationFee','Consultation Fee','number',{min:0}),required('availableDays','Available Days'),required('languages','Spoken Languages')]},
 {title:'Verification documents',fields:[fileField('registrationCertificate','Medical Registration Certificate',policy.data?.document),fileField('qualificationCertificates','Qualification Certificates',policy.data?.document,{multiple:true}),fileField('identityDocument','Identity Document',policy.data?.document),fileField('supportingDocuments','Additional Supporting Documents',policy.data?.document,{multiple:true,mandatory:false})]},
 {title:'Account security',fields:[password,confirm,consent,required('declaration','I confirm the professional information is accurate','checkbox')]},
 ];
 return <section className="section"><PageHeader title="Doctor registration">The service will generate your username after registration, for example D-0001.</PageHeader>
 {policy.error && <Feedback title="File upload policy unavailable">Documents can be validated when the service provides the allowed file types and limits.</Feedback>}
 <div className="panel"><Wizard steps={steps} label="Submit registration" dynamicFields={(step,form) => step === 3 ? ['qualifications'] : []} extraReview={values => <div><h3>Educational qualifications</h3><ul>{values.qualifications?.map((q,i) => <li key={i}>{q.degree}, {q.institution}, {q.year}</li>)}</ul></div>} submit={async values => {
   if (!values.qualifications?.length || values.qualifications.some(q => !q.degree?.trim() || !q.institution?.trim() || !Number(q.year))) throw new Error('Provide at least one complete qualification.');
   const data = noConfirmation(values);
   for (const key of files) data[key] = Array.from(values[key] || []);
   finish(await authService.registerDoctor(data));
 }}>{(step, form) => step === 3 ? <Qualifications form={form} /> : step === 6 ? terms : null}</Wizard></div></section>;
}
export function Login() {
 const auth = useAuth();
 const navigate = useNavigate();
 const {state} = useLocation();
 if (auth.user) return <Navigate to={auth.user.suspended || auth.user.accountStatus === 'suspended' ? '/account-suspended' : roleHome(auth.user)} replace />;
 return <section className="auth-split"><div className="auth-photo"><Photo name="login-ayurveda.webp" alt="Ayurvedic care and consultation" eager /><div><h2>AyurGenix AI</h2><p>Access your assessments, appointments and consultations.</p></div></div><div className="panel login-panel">
 <PageHeader title="Welcome back">Sign in to your AyurGenix AI account.</PageHeader>
 <ActionForm label="Login" fields={[required('username','Username','text',{autoComplete:'username'}),required('password','Password','password',{autoComplete:'current-password'}),field('rememberMe','Remember Me','checkbox')]} submit={async values => {
   const user = await auth.login(values);
   const requested = state?.from;
   const destination = user.role === 'doctor' && user.verificationStatus !== 'approved' ? roleHome(user) : requested?.startsWith('/' + user.role + '/') ? requested : roleHome(user);
   navigate(destination,{replace:true});
 }}><Link to="/forgot-password">Forgot password?</Link></ActionForm><p>New to AyurGenix AI? <Link to="/register">Register</Link></p></div></section>;
}
export function PasswordPage({ reset = false }) {
 const [query] = useSearchParams();
 const token = query.get('token');
 return <section className="narrow section"><PageHeader title={reset ? 'Reset password' : 'Forgot password'} /><div className="panel">
 {reset && !token ? <Feedback kind="error" title="Reset link required">Open the password reset link provided by the service.</Feedback> : <ActionForm label={reset ? 'Reset password' : 'Request reset link'} fields={reset ? [password,confirm] : [email]} submit={values => reset ? authService.reset({...noConfirmation(values),token}) : authService.forgot(values)} />}
 <Link to="/login">Back to login</Link></div></section>;
}
export function RegistrationSuccess() {
 const {state} = useLocation();
 const [notice,setNotice] = useState('');
 if (!state?.username) return <Navigate to="/register" replace />;
 return <section className="narrow section"><PageHeader title="Registration complete" /><div className="panel stack"><p>Your username is <strong>{state.username}</strong>.</p>{state.verificationStatus && <p>Verification status: {state.verificationStatus}</p>}{state.instructions && <p>{state.instructions}</p>}<div className="actions"><Button variant="outline" onClick={async () => {try {await navigator.clipboard.writeText(state.username);setNotice('Username copied.');} catch {setNotice('Copy the username from the text above.');}}}>Copy Username</Button><Button to="/login">Go to Login</Button></div><div role="status">{notice}</div></div></section>;
}
export function AccountStatus({title,children}) { return <section className="narrow section"><PageHeader title={title} /><Feedback title="Account access">{children}</Feedback><Button to="/login">Go to Login</Button></section>; }
