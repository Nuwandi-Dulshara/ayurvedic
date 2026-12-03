import { get, multipart, request } from './api';
const submit = (path, data) => request('post', '/auth/' + path, { data, session: false });
export const authService = {
  session: signal => request('get', '/auth/session', { signal, session: false }),
  login: data => submit('login', data), logout: () => submit('logout'),
  registerPatient: data => submit('register/patient', data),
  registerDoctor: data => submit('register/doctor', multipart(data)),
  forgot: data => submit('forgot-password', data), reset: data => submit('reset-password', data),
  uploadPolicy: signal => get('/configuration/uploads', undefined, signal),
  contact: data => request('post', '/contact', { data, session: false }),
};