import { get, patch } from './api';
export const patientService = { dashboard: signal => get('/patient/dashboard', undefined, signal), profile: signal => get('/patient/profile', undefined, signal), update: data => patch('/patient/profile', data) };
