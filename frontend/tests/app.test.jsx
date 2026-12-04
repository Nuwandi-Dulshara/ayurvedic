import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeAll, beforeEach, describe, expect, test, vi } from 'vitest';
import App from '../src/App';
import { assessmentPayload } from '../src/pages/patient/Assessment';
import { portalLinks } from '../src/constants/portalNavigation';
import { authService } from '../src/services/authService';
import { doctorService } from '../src/services/doctorService';
import { predictionService } from '../src/services/predictionService';
import { messageService } from '../src/services/messageService';
import { verificationService } from '../src/services/verificationService';
import { Photo } from '../src/components/common/Photo';
import { Wizard } from '../src/components/forms/Form';

function open(path) { return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>); }
function session(role, verificationStatus = 'approved') {
  vi.spyOn(authService,'session').mockResolvedValue({user:{role,verificationStatus,username:'test-account'}});
}
beforeEach(() => { vi.restoreAllMocks(); window.scrollTo = vi.fn(); });
beforeAll(() => import('../src/pages/admin/AdminPages'));

describe('public navigation and account forms', () => {
 test.each([
  ['/',/a smarter approach/i],['/about',/about ayurgenix/i],['/features',/^features$/i],['/how-it-works',/how it works/i],
  ['/doctors',/find doctors/i],['/doctors/1',/doctor profile/i],['/contact',/contact us/i],['/faq',/frequently asked/i],
  ['/privacy',/privacy policy/i],['/terms',/terms and conditions/i],['/403',/access denied/i],['/503',/service unavailable/i],
  ['/unknown',/page not found/i],['/register',/create your account/i],['/register/patient',/patient registration/i],
  ['/register/doctor',/doctor registration/i],['/forgot-password',/forgot password/i],['/reset-password',/reset password/i],
  ['/verification-pending',/verification pending/i],['/verification-rejected',/verification rejected/i],
  ['/account-suspended',/account suspended/i],['/session-expired',/session expired/i]
 ])('renders %s', async (path,heading) => { open(path);expect(await screen.findByRole('heading',{name:heading,level:1})).toBeVisible(); });
 test('navigates from home and displays a missing photo fallback', async () => {
  open('/'); await userEvent.click(screen.getAllByRole('link',{name:'Find a Doctor',exact:true})[0]);
  expect(await screen.findByRole('heading',{name:'Find doctors',level:1})).toBeVisible();
  render(<Photo name="hero-ayurveda.webp" alt="Missing hero photograph" />);
  expect(screen.getByText('Missing hero photograph')).toBeVisible();
 });
 test('validates patient registration before submission', async () => {
  const submit = vi.spyOn(authService,'registerPatient');
  open('/register/patient');
  await userEvent.click(screen.getByRole('button',{name:'Create patient account'}));
  expect(await screen.findAllByRole('alert')).not.toHaveLength(0);
  expect(submit).not.toHaveBeenCalled();
 });
 test('doctor registration advances only after valid personal details', async () => {
  vi.spyOn(authService,'uploadPolicy').mockResolvedValue({photo:{mimeTypes:['image/jpeg'],maxBytes:5000}});
  open('/register/doctor');
  const user = userEvent.setup();
  await user.click(screen.getByRole('button',{name:'Next'}));
  expect(await screen.findByText('Select a file.')).toBeVisible();
  await user.type(screen.getByLabelText('Full Name',{exact:false}),'Test Applicant');
  fireEvent.change(screen.getByLabelText('Date of Birth',{exact:false}),{target:{value:'1990-01-01'}});
  await user.selectOptions(screen.getByLabelText('Gender',{exact:false}),'Prefer not to say');
  await user.upload(screen.getByLabelText('Profile Photograph',{exact:false}),new File(['x'],'fixture.jpg',{type:'image/jpeg'}));
  await user.type(screen.getByLabelText('NIC or Passport Number',{exact:false}),'fixture-id');
  await user.click(screen.getByRole('button',{name:'Next'}));
  expect(await screen.findByRole('heading',{name:'Contact information'})).toBeVisible();
  await user.click(screen.getByRole('button',{name:'Previous'}));
  expect(screen.getByLabelText('Full Name',{exact:false})).toHaveValue('Test Applicant');
 });
 test('sign-in and logout use the service and return to the expected routes', async () => {
  vi.spyOn(authService,'session').mockResolvedValue({});
  const login = vi.spyOn(authService,'login').mockResolvedValue({user:{role:'patient',username:'test-account'}});
  const logout = vi.spyOn(authService,'logout').mockResolvedValue({});
  const user = userEvent.setup();
  open('/login');
  await user.type(screen.getByLabelText('Username',{exact:false}),'test-account');
  await user.type(screen.getByLabelText(/^Password/),'fixture-password');
  await user.click(screen.getByRole('button',{name:'Login'}));
  expect(await screen.findByRole('heading',{name:'Welcome',level:1})).toBeVisible();
  expect(login).toHaveBeenCalledOnce();
  await user.click(screen.getAllByRole('button',{name:'Logout'})[0]);
  expect(await screen.findByRole('heading',{name:'Welcome back'})).toBeVisible();
  expect(logout).toHaveBeenCalledOnce();
 });
});
describe('protected portals', () => {
 test('review requires a separate confirmation before assessment submission', async () => {
  const submit = vi.fn();
  render(<Wizard steps={[{title:'Information',fields:[]}]} label="Save assessment" submit={submit} />);
  await userEvent.click(screen.getByRole('button',{name:'Review'}));
  expect(await screen.findByRole('heading',{name:'Review your information'})).toBeVisible();
  expect(submit).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button',{name:'Save assessment'}));
  await waitFor(() => expect(submit).toHaveBeenCalledOnce());
 });
 test('guards anonymous visitors and rejects the wrong role', async () => {
  const anonymous = open('/patient/dashboard');
  expect(await screen.findByRole('heading',{name:'Welcome back'})).toBeVisible();
  anonymous.unmount();
  session('patient'); open('/admin/dashboard');
  expect(await screen.findByRole('heading',{name:'Access denied'})).toBeVisible();
 });
 test('unverified doctors land on verification and cannot access consultations', async () => {
  session('doctor','pending');
  vi.spyOn(verificationService,'status').mockResolvedValue({status:'Pending'});
  open('/doctor/consultations');
  expect(await screen.findByRole('heading',{name:'Doctor verification',level:1})).toBeVisible();
  expect(screen.queryByRole('link',{name:'Consultation Requests'})).not.toBeInTheDocument();
 });
 const portalRoutes = Object.entries(portalLinks).flatMap(([role,links]) => links.map(([slug]) => [role,slug]));
 test.each(portalRoutes)('%s portal renders %s',async (role,slug) => {
  session(role); open('/'+role+'/'+slug);
  const heading = await screen.findByRole('heading',{level:1},{timeout:3000});
  expect(heading).toBeVisible();
  expect(heading).not.toHaveTextContent(/Access denied|Page not found|Welcome back/);
 });
 test('signed-in users can open consultation request for a verified doctor', async () => {
  session('patient');
  vi.spyOn(doctorService,'publicProfile').mockResolvedValue({id:'doc',verified:true,fullName:'Test Practitioner'});
  open('/patient/consultations/new?doctorId=doc');
  expect(await screen.findByText('Test Practitioner')).toBeVisible();
  expect(screen.getByRole('button',{name:'Submit Request'})).toBeVisible();
 });
 test('search sends filters to the service and hides unapproved profiles', async () => {
  const directory = vi.spyOn(doctorService,'directory').mockResolvedValue({items:[{id:'x',fullName:'Unapproved Test Account',verified:false}]});
  open('/doctors');
  expect(await screen.findByText('No verified doctors available')).toBeVisible();
  expect(screen.queryByText('Unapproved Test Account')).not.toBeInTheDocument();
  await userEvent.type(screen.getByLabelText('Doctor name'),'fixture');
  await userEvent.click(screen.getByRole('button',{name:'Search doctors'}));
  await waitFor(() => expect(directory).toHaveBeenLastCalledWith(expect.objectContaining({search:'fixture'}),expect.anything()));
 });
 test('shows prediction warnings and uncertainty from API data', async () => {
  session('patient');
  vi.spyOn(predictionService,'detail').mockResolvedValue({status:'insufficient_evidence',emergencyWarning:'Test safety warning'});
  open('/patient/predictions/test');
  expect(await screen.findByText('Test safety warning')).toBeVisible();
  expect(screen.getByText(/insufficient evidence to suggest/i)).toBeVisible();
 });
 test('only symptoms are model inputs', () => {
  expect(assessmentPayload({mainSymptoms:' fever ',additionalSymptoms:'cough',age:40,pregnancyStatus:'Unsure'})).toEqual({
   modelInput:{Symptoms:'fever; cough'},context:{age:40},safetyScreening:{pregnancyStatus:'Unsure'},
  });
 });
 test('does not open messaging for a pending consultation', async () => {
  session('doctor');
  vi.spyOn(messageService,'list').mockResolvedValue({items:[{id:'x',consultationStatus:'pending',participantName:'Test Patient'}]});
  open('/doctor/messages');
  expect(await screen.findByText('No conversations')).toBeVisible();
  expect(screen.queryByText('Test Patient')).not.toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'Send'})).not.toBeInTheDocument();
 });
 test('shows a loading state followed by an unavailable service state',async () => {
  let reject;
  vi.spyOn(doctorService,'directory').mockImplementation(() => new Promise((_resolve,fail) => {reject=fail;}));
  open('/doctors');
  expect(screen.getByRole('progressbar')).toBeVisible();
  await waitFor(() => expect(reject).toBeTypeOf('function'));
  reject(Object.assign(new Error('API unavailable'),{status:503}));
  expect(await screen.findByRole('alert')).toHaveTextContent('API unavailable');
 });
});
