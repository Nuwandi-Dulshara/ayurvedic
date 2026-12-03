import { get, post, id, resource, download } from './api';
export const verificationService = { status: signal => get('/doctor/verification', undefined, signal), resubmit: data => post('/doctor/verification/documents', data), review: resource('/admin/verifications'), document: key => download('/verification/documents/' + id(key)) };
